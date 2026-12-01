"""Exercise session isolation, validation and result handling on a real HTTP listener.

The injected runner is used only by these tests. Production runs bench.py as a separate process.
"""

from functools import partial
from http.server import ThreadingHTTPServer
import json
import re
import tempfile
from threading import Event, Thread
import unittest
from urllib import error, request

from studio import Handler, Studio


class LocalStudioTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.unlock = Event()

        def runner(task, formula, output):
            self.unlock.wait(4)
            output.mkdir()
            (output/"report.html").write_text("<h1>Report</h1>","utf-8")
            wrong = formula.read_text("utf-8") == "wrong"
            cell = {"case":"01-base","scope":"all","expected":2,"actual":3 if wrong else 2,
                    "state":"mismatch" if wrong else "pass"}
            (output/"evaluation.json").write_text(json.dumps({"task":task,"formulas":[{"checks":[cell]}]}),"utf-8")
            return int(wrong)

        self.app = Studio(self.temp.name, runner, enabled=True)
        self.server = ThreadingHTTPServer(("127.0.0.1",0), partial(Handler,app=self.app))
        self.server.daemon_threads = True
        self.thread = Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.client = request.build_opener(request.ProxyHandler({}))

    def tearDown(self):
        self.unlock.set()
        if self.app.worker:
            self.app.worker.join(5)
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(5)
        self.temp.cleanup()

    def req(self, path, data=None, headers=None):
        target = request.Request(self.base+path, data=data, headers=headers or {})
        try:
            response = self.client.open(target,timeout=5)
        except error.HTTPError as exc:
            response = exc
        with response:
            return response.status, response.headers, response.read()

    def session(self):
        code, headers, body = self.req("/")
        self.assertEqual(code,200)
        token = re.search(rb'name="dax-token" content="([^"]+)"',body)[1].decode()
        return {"Cookie":headers["Set-Cookie"].split(";")[0], "X-DAX-Token":token,
                "Origin":self.base, "Content-Type":"application/json"}

    def test_browser_flow_and_result_isolation(self):
        alice, bob = self.session(), self.session()
        status, _, body = self.req("/api/catalog",headers=alice)
        self.assertEqual(status,200)
        catalog = json.loads(body)["tasks"]
        self.assertEqual(len(catalog),12)
        self.assertFalse(any("gold" in item or "cases" in item for item in catalog))
        for formula, verdict in (("wrong","findings"),("correct","passed")):
            self.unlock.clear()
            payload = json.dumps({"task":"01","formula":formula}).encode()
            code, _, body = self.req("/api/jobs",payload,alice)
            self.assertEqual(code,202)
            job = json.loads(body)["id"]
            path = "/api/jobs/"+job
            self.assertEqual(json.loads(self.req(path,headers=alice)[2])["status"],"running")
            self.assertEqual(self.req("/api/jobs",payload,bob)[0],409)
            self.assertEqual(self.req(path,headers=bob)[0],404)
            self.unlock.set()
            self.app.worker.join(5)
            state = json.loads(self.req(path,headers=alice)[2])
            self.assertEqual(state["status"],verdict)
            self.assertIn("期望 2，实际 3" if formula=="wrong" else "1 / 1",state["message"])
            self.assertEqual(self.req(state["report"],headers=alice)[0],200)
            self.assertEqual(self.req(state["data"],headers=alice)[0],200)
            self.assertEqual(self.req(state["report"],headers=bob)[0],404)

    def test_validation(self):
        headers = self.session()
        body = b'{"task":"01","formula":"1"}'
        self.assertEqual(self.req("/api/jobs",body,{**headers,"Origin":"http://wrong.invalid"})[0],403)
        self.assertEqual(self.req("/api/jobs",body,{**headers,"X-DAX-Token":"invalid"})[0],403)
        self.assertEqual(self.req("/api/jobs",b"x"*65537,headers)[0],413)
        self.assertEqual(self.req("/api/jobs",b'{"task":"00","formula":"1"}',headers)[0],400)
        self.assertEqual(self.req("/api/jobs",b'{"task":"01","formula":" "}',headers)[0],400)
        self.assertEqual(self.req("/api/catalog",headers={"Host":"outside.invalid"})[0],403)
        self.assertEqual(self.req("/api/catalog")[0],403)
        self.app.enabled = False
        self.assertEqual(self.req("/api/jobs",body,headers)[0],409)
