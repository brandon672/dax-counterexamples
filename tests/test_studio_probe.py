"""Loopback-only tests for Context Probe, with a stand-in for the native job."""
from base64 import b64encode
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from threading import Event, Thread
import unittest
from unittest.mock import patch
from urllib import error, request

if not __package__:
    import _checkout
    from test_pbi_import import fixture, pbit
else:
    from .test_pbi_import import fixture, pbit

import probe
from studio import PROBE_BODY_LIMIT, Studio, listener


class ProbeRouteTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.unlock = Event()
        self.plans = []

        def runner(plan, output):
            self.plans.append(plan)
            self.unlock.wait(5)
            output.mkdir()
            (output / "report.html").write_text("<h1>Test</h1>", "utf-8")
            (output / "evidence.zip").write_bytes(b"archive")
            return dict(status="violation", axiom="additive_partition", steps=4, checks=3)

        self.app = Studio(temp.name, enabled=True, probe_runner=runner)
        self.httpd = self.enterContext(listener(self.app))
        self.thread = Thread(target=self.httpd.serve_forever, kwargs={"poll_interval": 0.03}, daemon=True)
        self.thread.start()
        self.addCleanup(self.thread.join)
        self.addCleanup(self.httpd.shutdown)
        self.addCleanup(self.unlock.set)
        self.url = "http://127.0.0.1:" + str(self.httpd.server_port)
        self.client = request.build_opener(request.ProxyHandler({}))
        self.alice = self.session()
        self.example = self.call("/api/probe/options", self.alice)[2]["example"]

    def call(self, path, headers=None, body=None):
        if body is not None and not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        req = request.Request(self.url + path, data=body, headers=headers or {})
        try:
            response = self.client.open(req, timeout=10)
        except error.HTTPError as exc:
            response = exc
        with response:
            raw = response.read()
            if response.headers.get_content_type() == "application/json":
                raw = json.loads(raw)
            return response.status, response.headers, raw

    def session(self):
        code, headers, content = self.call("/probe")
        self.assertEqual(code, 200)
        token = re.search(rb'name="dax-token" content="([^"]+)"', content)[1].decode()
        return {"X-DAX-Token": token, "Origin": self.url, "Content-Type": "application/json",
                "Cookie": headers["Set-Cookie"].split(";")[0]}

    def test_contract_options_and_local_diagnostics_without_native_support(self):
        self.app.enabled = False
        for path in ("/", "/ledgers"):
            self.assertIn(b'href="/probe"', self.call(path)[2])
        for path in ("/probe.css", "/probe.js"):
            self.assertEqual(self.call(path)[0], 200)
        self.assertEqual(self.call("/api/probe/options")[0], 403)
        options = self.call("/api/probe/options", self.alice)[2]
        self.assertFalse(options["enabled"])
        self.assertEqual([t["id"] for t in options["tasks"]], [f"{n:02}" for n in range(1, 11)])
        self.assertEqual([t["id"] for t in options["tasks"] if t["bounded"]], ["01", "03", "04", "07"])
        self.assertNotIn("ledgers", json.dumps(options))
        with patch("minimize_native.NativeSession.__enter__", side_effect=AssertionError("Engine started")):
            for item in options["tasks"]:
                payload = {"task": item["id"], "formula": "MAX('D'[Date])"}
                code, _, result = self.call("/api/probe/risks", self.alice, payload)
                self.assertEqual(code, 200)
                signals = {r["family"]: r["score"] for r in result["ranking"]}
                self.assertEqual((signals["idle_entity_extension"], signals["idle_date_extension"]), (0, 3))
        for schema in (self.example["schema"], "\ufeff" + self.example["schema"], json.loads(self.example["schema"])):
                payload = dict(self.example, schema=schema)
                code, _, result = self.call("/api/probe/risks", self.alice, payload)
                self.assertEqual(code, 200)
                plan = probe.probe_plan(schema=json.loads(self.example["schema"]), expression=payload["formula"])
                self.assertEqual(result["ranking"], probe.plan_risks(plan))
        self.assertEqual(self.call("/api/probe/run", self.alice, self.example)[0], 409)
        self.assertFalse(self.app.jobs)

    def test_template_definitions_and_expressions_share_static_and_native_inputs(self):
        templates = self.call("/api/probe/options", self.alice)[2]["templates"]
        self.assertEqual([t["id"] for t in templates], ["support", "retail", "inventory"])
        for template in templates:
            form = dict(schema=template["schema"], formula=template["formula"])
            name, body = form["formula"].split("=", 1)
            full, bare = [self.call("/api/probe/risks", self.alice, payload)[2]
                          for payload in (form, dict(form, formula=body))]
            self.assertEqual(full["ranking"], bare["ranking"])
            self.assertEqual(full["measure_name"], name.strip())
            self.assertIsNone(bare["measure_name"])
        formula = "/* = */ DEFINE MEASURE 'Work Logs'[Status] = [Total] = 0"
        code, _, _ = self.call("/api/probe/run", self.alice, dict(self.example, formula=formula))
        self.assertEqual(code, 202)
        self.unlock.set()
        self.app.worker.join(5)
        self.assertEqual(self.plans[0]["expression"], "[Total] = 0")
        self.assertEqual(self.plans[0]["measure_name"], "Status")

    def test_imported_models_feed_diagnostics_without_a_job(self):
        self.app.enabled = False
        headers = {**self.alice, "Content-Type": "application/octet-stream"}
        model = fixture()
        for fmt, body in (("pbit", pbit(model)), ("bim", json.dumps(model).encode("utf-8-sig"))):
            with self.subTest(fmt=fmt):
                code, h, result = self.call("/api/probe/import?format=" + fmt, headers, body)
                self.assertEqual(code, 200)
                self.assertEqual(h["Cache-Control"], "no-store")
                self.assertNotIn("private-", json.dumps(result))
                first, second = result["measures"]
                self.assertEqual(first["definition"], "Revenue = SUM ( Sales[Amount] )")
                self.assertIn("USERELATIONSHIP", second["definition"])
                spec = result["schema"]
                spec["axioms"] = ["additive_partition@entity"]
                payload = dict(schema=spec, formula=second["definition"])
                code, _, risk = self.call("/api/probe/risks", self.alice, payload)
                self.assertEqual((code, risk["valid"], risk["measure_name"]), (200, True, "Cash Received"))
        self.assertFalse(self.app.jobs)
        self.assertFalse(list(self.app.workspace.iterdir()))

    def test_template_import_bounds_origin_format_and_size(self):
        route = "/api/probe/import?format=pbit"
        raw = pbit(fixture())
        headers = {**self.alice, "Content-Type": "application/octet-stream"}
        for change in [{"Cookie": ""}, {"X-DAX-Token": "wrong"}, {"Origin": "https://other.invalid"}]:
            self.assertEqual(self.call(route, {**headers, **change}, raw)[0], 403)
        self.assertEqual(self.call(route, self.alice, raw)[0], 415)
        self.assertEqual(self.call(route + "&path=local", headers, raw)[0], 404)
        self.assertEqual(self.call(route, headers, b"broken ZIP")[0], 400)
        with patch("pbi_import.MAX_MODEL_BYTES", 64):
            self.assertEqual(self.call(route, headers, raw)[0], 413)
        self.assertFalse(self.app.jobs)

    def test_bundled_preview_replays_real_evidence_without_a_native_engine(self):
        self.app.enabled = False
        route = "/api/probe/preview"
        for suffix in ("", ".zip"):
            self.assertEqual(self.call(route + suffix)[0], 403)
        with patch("minimize_native.NativeSession.__enter__", side_effect=AssertionError("Engine started")):
            code, h, page = self.call(route, self.alice)
            self.assertEqual(code, 200)
            self.assertIn("sandbox;", h["Content-Security-Policy"])
            self.assertNotIn(b"<script", page.lower())
            self.assertIn(b"Recorded run", page)
            self.assertIn(b"1-minimal certificate", page)
            self.assertIn(b"8 checks", page)
            for part in ("a", "b", "union"):
                self.assertIn(f'for="pick-{part}"'.encode(), page)
            _, h, saved = self.call(route + "?download=1", self.alice)
            self.assertIn("attachment", h["Content-Disposition"])
            self.assertEqual(page, saved)
            _, h, data = self.call(route + ".zip", self.alice)
            self.assertEqual(h.get_content_type(), "application/zip")
            self.assertEqual(data, (probe.ROOT / "examples/custom-schema/sample.zip").read_bytes())
        with patch("probe.replay_custom", side_effect=ValueError("bad certificate")):
            self.assertEqual(self.call(route, self.alice)[0], 500)
        self.assertFalse(self.app.jobs)

    @unittest.skipUnless(os.environ.get("DAXLAB_TEST_BROWSER") == "1", "opt in with Node and Playwright")
    def test_browser_without_desktop(self):
        self.app.enabled = False
        doc = fixture()
        payload = dict(bim=json.dumps(doc), pbit=b64encode(pbit(doc)).decode(), schema=self.example["schema"])
        script = Path(__file__).with_name("studio_probe_browser.cjs")
        subprocess.run(["node", str(script), self.url], input=json.dumps(payload),
                       encoding="utf8", check=True, timeout=100)
        self.assertFalse(self.app.jobs)

    def test_preview_errors_and_request_boundaries(self):
        preview, run = "/api/probe/risks", "/api/probe/run"
        invalid = dict(self.example, schema='{"schema":{},"schema":{}}')
        code, _, data = self.call(preview, self.alice, invalid)
        self.assertEqual((code, data["valid"]), (200, False))
        self.assertIn("Duplicate", data["error"])
        for item in (invalid, {"task": "01", "formula": ""}, {"task": "11", "formula": "1"},
                     {"task": "03", "formula": "Revenue = // unfinished"},
                     {"schema": [], "formula": "1"}, {"formula": "1"}, dict(self.example, task="02"),
                     dict(self.example, bounded=1), dict(self.example, formula="a\x00b"),
                     dict(self.example, output="../out"), dict(self.example, budget=True),
                     dict(self.example, budget=61), dict(self.example, budget=0),
                     {"task": "03", "formula": "1", "bounded": True},
                     {"task": "05", "formula": "1", "bounded": 2},
                     b'{"task":"02","task":"03","formula":"1"}'):
            self.assertEqual(self.call(run, self.alice, item)[0], 400)
        for path in (preview, run):
            for header in ({"Origin": "https://other.invalid"}, {"X-DAX-Token": "x"}):
                self.assertEqual(self.call(path, {**self.alice, **header}, self.example)[0], 403)
            for item in (b" " * (PROBE_BODY_LIMIT + 1), dict(self.example, schema="x" * 32769),
                         dict(self.example, formula="\u00fc" * 12289)):
                self.assertEqual(self.call(path, self.alice, item)[0], 413)
        self.assertFalse(self.app.jobs)

    def test_shared_single_worker_private_results_and_sandbox(self):
        bob = self.session()
        code, _, started = self.call("/api/probe/run", self.alice, self.example)
        self.assertEqual(code, 202)
        path = "/api/jobs/" + started["id"]
        self.assertEqual(self.call(path, self.alice)[2]["status"], "running")
        self.assertEqual(self.call(path, bob)[0], 404)
        self.assertEqual(self.call("/api/jobs", bob, dict(task="01", formula="1"))[0], 409)
        self.unlock.set()
        self.app.worker.join(5)
        data = self.call(path, self.alice)[2]
        self.assertEqual(self.plans[0]["schema"], json.loads(self.example["schema"]))
        self.assertEqual(self.plans[0]["strategy"], "adaptive")
        self.assertEqual(data["summary"]["axiom"], "additive_partition")
        self.assertNotIn("owner", data)
        for key in ("archive", "report"):
            self.assertEqual(self.call(data[key], bob)[0], 404)
        report = self.call(data["report"], self.alice)
        csp = report[1]["Content-Security-Policy"]
        self.assertIn("sandbox;", csp)
        self.assertNotIn("allow-same-origin", csp)
        self.assertIn("frame-ancestors 'self'", csp)
        download = self.call(data["report"] + "?download=1", self.alice)
        self.assertIn("attachment", download[1]["Content-Disposition"])
        self.assertEqual(report[2], download[2])
        archive = self.call(data["archive"], self.alice)
        self.assertEqual(archive[1]["Content-Type"], "application/zip")
        self.assertEqual(archive[2], b"archive")
        code, _, started = self.call("/api/probe/run", self.alice,
                                     dict(task="03", formula="SUM(Sales[Value])", budget=1, bounded=2))
        self.assertEqual(code, 202)
        self.app.worker.join(5)
        self.assertEqual((self.plans[-1]["task"], self.plans[-1]["bounded"]), ("03", 2))

    def test_failed_job_exposes_no_partial_results(self):
        def broken(plan, output):
            output.mkdir()
            (output / "report.html").write_text("incomplete", "utf-8")
            raise RuntimeError("Engine unavailable")
        self.app.probe_runner = broken
        _, _, started = self.call("/api/probe/run", self.alice, self.example)
        self.app.worker.join(5)
        state = self.call("/api/jobs/" + started["id"], self.alice)[2]
        self.assertEqual(state["status"], "error")
        self.assertNotIn("report", state)
        self.assertEqual(self.call("/results/" + started["id"] + "/report.html", self.alice)[0], 404)

    def test_unexpected_worker_exit_sets_terminal_status(self):
        def broken(plan, output):
            raise AssertionError("Unexpected worker failure")
        self.app.probe_runner = broken
        job = "a" * 32
        self.app.jobs[job] = {"owner": "owner", "status": "running", "action": "probe"}
        with self.assertRaises(AssertionError):
            self.app._run(job, "custom", self.example, "probe")
        state = self.app.status("owner", job)
        self.assertEqual(state["status"], "error")
        self.assertNotIn("archive", state)
