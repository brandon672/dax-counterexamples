"""Exercise session isolation, validation and result handling on a real HTTP listener.

The injected runner is used only by these tests. Production runs bench.py as a separate process.
"""

from contextlib import nullcontext, redirect_stdout
from http.server import ThreadingHTTPServer
from io import BytesIO, StringIO
import json
from pathlib import Path
import re
import tempfile
from threading import Event, Thread
import unittest
from unittest.mock import Mock, patch
from urllib import error, request
from zipfile import ZipFile

if not __package__:
    import _checkout

from studio import Handler, Studio, listener, serve


class StudioLifecycleTests(unittest.TestCase):
    def test_late_job_drains_before_workspace_removal_on_every_exit(self):
        original_close = ThreadingHTTPServer.server_close
        self.assertGreater(Handler.timeout, 0)
        for failure in (None, KeyboardInterrupt, RuntimeError):
            worker = Mock()

            def drain(server):
                # Emulate the last in-flight POST starting a job as the
                # listener closes, after serve_forever has already returned.
                original_close(server)
                self.assertFalse(server.daemon_threads)
                app = server.RequestHandlerClass.keywords["app"]
                app.worker = worker
                worker.join.side_effect = (app.workspace / "last-result").touch

            expected = self.assertRaises(RuntimeError) if failure is RuntimeError else nullcontext()
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as root, \
                    patch.object(tempfile, "tempdir", root), redirect_stdout(StringIO()), \
                    patch.object(ThreadingHTTPServer, "serve_forever", side_effect=failure), \
                    patch.object(ThreadingHTTPServer, "server_close", drain):
                with expected:
                    serve(port=0)
                worker.join.assert_called_once_with()
                self.assertEqual(list(Path(root).iterdir()), [])


class LocalStudioTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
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
        self.server = self.enterContext(listener(self.app))
        self.thread = Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.03}, daemon=True)
        self.thread.start()
        self.addCleanup(self.thread.join)
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.unlock.set)
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.client = request.build_opener(request.ProxyHandler({}))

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
        self.assertEqual(catalog[6]["title"], "Weighted gross margin")
        self.assertNotRegex(body.decode("utf-8"), r"[\u3400-\u9fff]")
        self.assertIn("D[Date] → Sales[SaleDate]", catalog[6]["prompt"])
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
            self.assertIn("Expected 2, observed 3" if formula=="wrong" else "1 / 1",state["message"])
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

    def test_matrix_job_accepts_only_one_source_and_an_intact_task07_lock(self):
        from ledger_model import lock, template
        alice = self.session()
        envelope = lock(template("07"))
        def start(data, headers=alice):
            return self.req("/api/ledger/matrix", json.dumps(data).encode(), headers)[0]
        for source in ({}, {"model":"unknown"}, {"model":"qwen","formula":"1"}, {"formula":"  "},
                       {"model":[]}, {"formula":8}, {"formula":"1", "axis":"fact"}):
            self.assertEqual(start({"envelope":envelope, **source}), 400, source)
        valid = {"envelope":envelope, "model":"phi"}
        self.assertEqual(start(valid, {**alice, "Origin":"http://wrong.invalid"}), 403)
        self.assertEqual(start(valid, {**alice, "X-DAX-Token":"bad"}), 403)
        self.assertEqual(start({"envelope":template("07"), "model":"qwen"}), 400)
        self.assertEqual(start({"envelope":lock(template("05")), "model":"qwen"}), 400)
        self.assertEqual(start({"envelope":envelope, "formula":"余"*8193}), 413)
        self.app.enabled = False
        self.assertEqual(start(valid), 409)
        envelope["history"][-1]["draft"]["title"] = "changed after lock"
        self.assertEqual(start(valid), 400)
        self.assertEqual(self.app.jobs, {})
        code, _, sample = self.req("/docs/matrix-example.html")
        self.assertEqual(code, 200)
        public_example = Path(__file__).resolve().parents[1]/"studies/matrix-context/example"
        self.assertEqual(sample, (public_example/"report.html").read_bytes())
        example_lock = json.loads((public_example/"lock.json").read_bytes())
        self.assertTrue(all(revision["draft"]["author"]["share"] is True for revision in example_lock["history"]))
        code, headers, download = self.req("/docs/matrix-example.html?download=1")
        self.assertEqual((code, headers["Content-Disposition"]), (200, 'attachment; filename="matrix-example.html"'))
        self.assertEqual(download, sample)

    def test_matrix_result_is_private_and_archive_replays_offline(self):
        from ledger import read_file
        from matrix import replay
        sample = Path(__file__).resolve().parents[1]/"studies/matrix-context/example"
        locked = read_file(sample/"lock.json")
        received = []
        def use_recording(path, source, out):
            received.append((read_file(path), source))
            self.unlock.wait(4)
            replay(sample, out)
            return 0
        self.app.matrix_runner = use_recording
        alice, bob = self.session(), self.session()
        payload = json.dumps({"envelope":locked, "model":"qwen"}).encode()
        code, _, result = self.req("/api/ledger/matrix", payload, alice)
        self.assertEqual(code, 202)
        job = json.loads(result)["id"]
        self.assertEqual(self.req("/api/ledger/matrix", payload, bob)[0], 409)
        self.assertEqual(json.loads(self.req("/api/jobs/"+job, headers=alice)[2])["status"], "running")
        self.assertEqual(self.req(f"/results/{job}/report.html", headers=alice)[0], 404)
        self.unlock.set()
        self.app.worker.join(10)
        state = json.loads(self.req("/api/jobs/"+job, headers=alice)[2])
        self.assertEqual(received, [(locked, {"model":"qwen"})])
        self.assertEqual(state["status"], "reviewed", state.get("message"))
        self.assertEqual((state["digest"], state["version"]),
                         (locked["history"][-1]["digest"], len(locked["history"])))
        for url in ("/api/jobs/"+job, state["report"], state["report"]+"?download=1", state["archive"]):
            self.assertEqual(self.req(url, headers=bob)[0], 404)
            self.assertEqual(self.req(url)[0], 403)
        html = self.req(state["report"], headers=alice)[2].decode("utf-8")
        self.assertEqual(html.splitlines(), (sample/"report.html").read_text("utf-8").splitlines())
        code, headers, data = self.req(state["report"]+"?download=1", headers=alice)
        self.assertEqual((code, headers["Content-Disposition"]), (200, 'attachment; filename="matrix-report.html"'))
        self.assertEqual(data.decode("utf-8"), html)
        code, headers, data = self.req(state["archive"], headers=alice)
        self.assertEqual((code, headers.get_content_type()), (200, "application/zip"))
        with ZipFile(BytesIO(data)) as archive:
            self.assertEqual(set(archive.namelist()), {"lock.json", "candidate.json", "request.json",
                             "native.json", "manifest.json", "evaluation.json", "report.md", "report.html"})
            folder = Path(self.temp.name)/"download"
            archive.extractall(folder)
        self.assertEqual(replay(folder, folder.parent/"rebuilt"), read_file(sample/"evaluation.json"))

    def test_old_matrix_report_cannot_be_published_for_a_new_revision_or_formula(self):
        from ledger import read_file
        from ledger_model import lock
        from matrix import replay
        sample = Path(__file__).resolve().parents[1]/"studies/matrix-context/example"
        original = read_file(sample/"lock.json")
        draft = dict(original["history"][-1]["draft"], title="第二版")
        latest = lock(draft, original)
        def old_output(locked, source, out):
            replay(sample, out)
            return 0
        self.app.matrix_runner = old_output
        alice = self.session()
        submissions = [({"envelope":latest, "model":"qwen"}, "locked revision"),
                       ({"envelope":original, "model":"phi"}, "candidate measure")]
        for payload, reason in submissions:
            code, _, result = self.req("/api/ledger/matrix", json.dumps(payload).encode(), alice)
            self.assertEqual(code, 202)
            self.app.worker.join(5)
            job = json.loads(result)["id"]
            state = json.loads(self.req("/api/jobs/"+job, headers=alice)[2])
            self.assertEqual(state["status"], "error")
            self.assertIn(reason, state["message"])
            self.assertEqual(self.req(f"/results/{job}/report.html", headers=alice)[0], 404)
            self.assertEqual(self.req(f"/results/{job}/matrix-archive.zip", headers=alice)[0], 404)

    def test_matrix_job_preserves_custom_text_and_routes_revision_and_model_to_cli(self):
        from ledger import read_file
        from ledger_model import lock, template
        draft = template("07")
        first = lock(draft)
        draft["title"] = "修订后的账本"
        latest = lock(draft, first)
        formula = '我的毛利率 :=\r\n DIVIDE(SUM(Sales[Revenue]), 2)\r\n'
        commands = []
        def check_command(cmd, folder):
            raw = Path(cmd[5]).read_bytes() if "--formula" in cmd else None
            commands.append((cmd, read_file(Path(cmd[3])), raw))
            return 1
        alice = self.session()
        with patch("studio.run_logged", side_effect=check_command):
            for source in ({"formula":formula}, {"model":"phi"}):
                data = json.dumps({"envelope":latest, **source}).encode()
                code, _, result = self.req("/api/ledger/matrix", data, alice)
                self.assertEqual(code, 202)
                self.app.worker.join(5)
                status = json.loads(self.req("/api/jobs/"+json.loads(result)["id"], headers=alice)[2])
                self.assertEqual(status["status"], "error")
                self.assertNotIn("archive", status)
        self.assertEqual([cmd[4] for cmd, _, _ in commands], ["--formula", "--model"])
        self.assertEqual(commands[0][2], formula.encode("utf-8"))
        self.assertEqual(commands[1][0][5], "phi")
        for cmd, envelope, _ in commands:
            self.assertEqual(envelope, latest)
            self.assertEqual(cmd[6:8], ["--axis", "both"])
