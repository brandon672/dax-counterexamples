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

    def test_suggestion_reports_are_private_and_only_verified_formulas_download(self):
        inputs = []
        def suggest(task, formula, output):
            self.unlock.wait(4)
            raw = formula.read_bytes()
            inputs.append(raw)
            status = raw.decode("utf-8").splitlines()[-1]
            output.mkdir()
            report = {"status":status, "reason":"检查业务口径", "development":{"cells":6, "original_pass":4},
                      "verification":None}
            if status != "abstained":
                report["verification"] = {"cells":20, "original_pass":16, "proposed_pass":20 if status=="verified" else 18,
                                          "improvements":4 if status=="verified" else 2, "regressions":0}
            (output/"suggestion.json").write_text(json.dumps(report,ensure_ascii=False),"utf-8")
            # A stray file on disk must not grant permission to download it.
            (output/"suggested.dax").write_text("COALESCE(1, 0)","utf-8")
            return 0

        self.app.suggestion_runner = suggest
        alice, bob = self.session(), self.session()
        for verdict in ("verified", "abstained", "withheld"):
            with self.subTest(verdict=verdict):
                self.unlock.clear()
                post = json.dumps({"action":"suggest","task":"02","formula":"// multiline\n"+verdict}).encode()
                if verdict == "verified":
                    self.assertEqual(self.req("/api/jobs",post,{**alice,"X-DAX-Token":"bad"})[0],403)
                code, _, body = self.req("/api/jobs",post,alice)
                self.assertEqual(code,202)
                job = json.loads(body)["id"]
                job_path, result_path = "/api/jobs/"+job, "/results/"+job+"/"
                self.assertEqual(self.req(result_path+"suggested.dax",headers=alice)[0],404)
                self.assertEqual(self.req("/api/jobs",b'{"task":"02","formula":"1"}',bob)[0],409)
                self.unlock.set()
                self.app.worker.join(5)
                self.assertEqual(inputs[-1], ("// multiline\n"+verdict).encode())
                state = json.loads(self.req(job_path,headers=alice)[2])
                self.assertEqual((state["status"], state["action"], state["development"]["cells"]),
                                 (verdict, "suggest", 6))
                self.assertEqual(self.req(state["data"],headers=alice)[0],200)
                self.assertEqual(self.req(state["data"],headers=bob)[0],404)
                self.assertEqual(self.req(result_path+"suggested.dax",headers=bob)[0],404)
                self.assertEqual(self.req(result_path+"evaluation.json",headers=alice)[0],404)
                if verdict == "verified":
                    code, headers, raw = self.req(state["formulaDownload"],headers=alice)
                    self.assertEqual((code,raw),(200,b"COALESCE(1, 0)"))
                    self.assertIn('filename="suggested.dax"',headers["Content-Disposition"])
                else:
                    self.assertNotIn("formulaDownload",state)
                    self.assertEqual(self.req(result_path+"suggested.dax",headers=alice)[0],404)

    def test_suggestion_engine_error(self):
        def unavailable(task, formula, output):
            (formula.parent/"engine.log").write_text("Cannot start engine. Check PBI_DESKTOP_BIN.","utf-8")
            return 2

        self.app.suggestion_runner = unavailable
        headers = self.session()
        self.assertEqual(self.req("/api/jobs",b'{"task":"02","formula":"1","action":"invalid"}',headers)[0],400)
        post = b'{"task":"02","formula":"1","action":"suggest"}'
        _, _, body = self.req("/api/jobs",post,headers)
        self.app.worker.join(5)
        state = json.loads(self.req("/api/jobs/"+json.loads(body)["id"],headers=headers)[2])
        self.assertEqual(state["status"],"error")
        self.assertIn("Power BI Desktop",state["message"])
        self.assertNotIn("formulaDownload",state)
        self.app.enabled = False
        self.assertEqual(self.req("/api/jobs",post,headers)[0],409)

    def test_authors_can_lock_and_revise_without_a_native_engine(self):
        headers = self.session()
        self.app.enabled = False
        code, _, body = self.req("/ledgers", headers=headers)
        self.assertEqual(code, 200)
        self.assertIn(b'name="dax-token"', body)
        self.assertNotIn(b"__TOKEN__", body)
        code, _, body = self.req("/api/ledger/template?task=07", headers=headers)
        draft = json.loads(body)
        self.assertEqual((code, draft["tables"]), (200, {"Sales":[]}))
        def post(path, payload):
            code, _, body = self.req("/api/ledger/"+path, json.dumps(payload).encode(), headers)
            return code, json.loads(body)
        code, first = post("lock", {"draft":draft})
        self.assertEqual(code, 200)
        draft["title"] = "我的第二版"
        code, second = post("lock", {"draft":draft, "previous":first})
        self.assertEqual((code, second["history"][:-1]), (200, first["history"]))
        self.assertEqual(post("inspect", {"envelope":second}), (200, {"draft":draft}))
        self.assertEqual(post("review", {"envelope":second})[0], 409)
        self.assertEqual(post("review", {"envelope":draft})[0], 400)
        second["history"][0]["draft"]["title"] = "another submission"
        self.assertEqual(post("inspect", {"envelope":second})[0], 400)
        self.assertEqual(self.req("/api/ledger/validate", b'{"draft":null,"draft":null}', headers)[0], 400)
        self.assertEqual(self.app.jobs, {})

    def test_ledger_results_are_scoped_to_the_submission_session(self):
        from ledger import read_file, review_to_directory
        from pathlib import Path
        original = Path(__file__).resolve().parents[1] / "examples/ledgers/margin"
        def replay(locked, out):
            review_to_directory(read_file(locked), out, read_file(original/"native.json"))
            return 0
        self.app.ledger_runner = replay
        alice, bob = self.session(), self.session()
        body = json.dumps({"envelope":read_file(original/"lock.json")}).encode()
        self.assertEqual(self.req("/api/ledger/review", body, {**alice, "X-DAX-Token":"wrong"})[0],403)
        code, _, result = self.req("/api/ledger/review", body, alice)
        self.assertEqual(code, 202)
        self.app.worker.join(10)
        job = json.loads(result)["id"]
        state = json.loads(self.req("/api/jobs/"+job,headers=alice)[2])
        self.assertEqual(state["status"], "reviewed")
        for key in ("report", "record", "data", "locked"):
            self.assertEqual(self.req(state[key], headers=alice)[0], 200)
            self.assertEqual(self.req(state[key], headers=bob)[0], 404)
