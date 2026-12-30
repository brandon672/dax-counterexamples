"""Serve the local workbench and serialize native jobs across browser sessions."""

import argparse
from contextlib import contextmanager
from functools import partial
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
from threading import Lock, Thread
from urllib.parse import parse_qs, urlsplit
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile

from lab_paths import ROOT, SOURCE_DIR
from benchdata.catalog import english_specs
from blank_policy import suggestion_message
from ledger import new_json
from ledger_model import loads, lock as lock_ledger, template, validate_draft, validate_lock
from matrix import MODELS as MATRIX_MODELS, SOURCES as MATRIX_INPUTS

ASSETS = SOURCE_DIR / "studio_ui"
BODY_LIMIT = 64 * 1024
LEDGER_BODY_LIMIT = 16 * 1024 * 1024
FORMULA_LIMIT = 24 * 1024
SCHEMA_LIMIT = 32 * 1024
PROBE_BODY_LIMIT = 96 * 1024
SUPPORTED = sys.platform == "win32"
JOB_URL = re.compile(r"^/(api/jobs|results)/([0-9a-f]{32})(?:/(report\.html|evaluation\.json|suggestion\.json|suggested\.dax|native\.json|lock\.json|matrix-archive\.zip|evidence\.zip))?$")
LEDGER_POST = {"/api/ledger/validate", "/api/ledger/inspect", "/api/ledger/lock", "/api/ledger/review", "/api/ledger/matrix"}
PROBE_POST = {"/api/probe/risks", "/api/probe/run"}
MODEL_UPLOADS = {f"/api/probe/import?format={fmt}": f"model.{fmt}" for fmt in ("bim", "pbit")}
PROBE_TASKS = {
    "01": "Closing balance", "02": "Cash received", "03": "Paying customers",
    "04": "Daily mean revenue", "05": "Daily peak revenue", "06": "Gross margin",
    "07": "Returning buyers", "08": "Comparable growth", "09": "Open orders",
    "10": "Comparable stores",
}


def probe_options(enabled):
    from context_axioms import POOL_CONTRACTS
    from context_bounded import DATES
    from context_native import schema_contract
    from probe_templates import templates
    demo = ROOT / "examples/custom-schema"
    tasks = [dict(id=key, title=title, model=schema_contract(key), bounded=key in DATES,
                  axioms=POOL_CONTRACTS[key]) for key, title in PROBE_TASKS.items()]
    return dict(enabled=enabled, tasks=tasks, templates=templates(), example={
        "schema": (demo / "model.json").read_text("utf-8-sig"),
        "formula": (demo / "measure.dax").read_text("utf-8-sig").strip(),
    })


def run_probe(plan, output):
    from probe import execute_plan
    return execute_plan(plan, output)


def probe_result(output, job_id, summary):
    if (summary["status"] not in {"violation", "runtime_error", "no_violation"}
            or not all((output / file).is_file() and not (output / file).is_symlink()
                       for file in ("report.html", "evidence.zip"))):
        raise ValueError("The probe did not produce a complete result.")
    return {"status": "reviewed", "summary": summary,
            "report": f"/results/{job_id}/report.html", "archive": f"/results/{job_id}/evidence.zip"}


def run_formula(action, task, formula_path, output):
    command = [sys.executable, str(SOURCE_DIR / "bench.py"), action, "--task", task,
               "--formula", str(formula_path), "--out", str(output)]
    return run_logged(command, formula_path.parent)


def run_ledger(envelope_path, output):
    command = [sys.executable, str(SOURCE_DIR / "ledger.py"), "review", str(envelope_path), "--out", str(output)]
    return run_logged(command, envelope_path.parent)


def run_matrix(envelope_path, source, output):
    if "model" in source:
        candidate_args = ["--model", source["model"]]
    else:
        formula_path = envelope_path.parent/"input.dax"
        formula_path.write_text(source["formula"], encoding="utf-8", newline="")
        candidate_args = ["--formula", str(formula_path)]
    command = [sys.executable, str(SOURCE_DIR / "matrix.py"), "run", str(envelope_path),
               *candidate_args, "--axis", "both", "--out", str(output)]
    return run_logged(command, envelope_path.parent)


def matrix_result(output, job_id, submission):
    envelope, source = submission["envelope"], submission["source"]
    files = [f"{name}.json" for name in (*MATRIX_INPUTS, "manifest", "evaluation")]
    files.extend(["report.md", "report.html"])
    if not all((output/name).is_file() for name in files) or loads((output/"lock.json").read_bytes()) != envelope:
        raise ValueError("The matrix archive is incomplete or its ledger differs from the locked revision.")
    candidate = loads((output/"candidate.json").read_bytes())
    expected_source = MATRIX_MODELS[source["model"]] if "model" in source else "user"
    if candidate["source"] != expected_source or ("formula" in source and candidate["raw"] != source["formula"].removeprefix("\ufeff")):
        raise ValueError("The archived candidate measure differs from the submission.")
    with ZipFile(output/"matrix-archive.zip", "x", compression=ZIP_DEFLATED) as archive:
        for name in files:
            archive.write(output/name, arcname=name)
    return {"status":"reviewed", "message":"Matrix review complete.",
            "digest":envelope["history"][-1]["digest"], "version":len(envelope["history"]),
            "report":f"/results/{job_id}/report.html", "archive":f"/results/{job_id}/matrix-archive.zip"}


def run_logged(command, folder):
    with (folder/"engine.log").open("w", encoding="utf-8") as log:
        return subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                              stdin=subprocess.DEVNULL, timeout=1200, check=False,
                              env={**os.environ, "PYTHONIOENCODING":"utf-8"},
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).returncode


check_formula = partial(run_formula, "check")
suggest_formula = partial(run_formula, "suggest")


def result_message(output):
    report = json.loads((output/"evaluation.json").read_text("utf-8"))
    formulas = report.get("formulas", [])
    if not formulas or not formulas[0].get("checks"):
        return ""
    checks = formulas[0]["checks"]
    passed = sum(cell.get("state") == "pass" for cell in checks)
    text = f"{passed} / {len(checks)} checks passed."
    first = next((cell for cell in checks if cell.get("state") != "pass"), None)
    if first:
        text += f" First failure at {first['case']} · {first['scope']}."
        if first.get("state") == "mismatch":
            expected = "BLANK" if first.get("expected") is None else first["expected"]
            actual = "BLANK" if first.get("actual") is None else first["actual"]
            text += f" Expected {expected}, observed {actual}."
    return text


def suggestion_result(output, job_id):
    report = json.loads((output/"suggestion.json").read_text("utf-8"))
    status = report["status"]
    if status not in {"verified", "abstained", "withheld"}:
        raise ValueError("Unknown BLANK repair status.")
    development = report["development"]
    state = {"status":status, "message":suggestion_message(report), "data":f"/results/{job_id}/suggestion.json",
             "development":{key:development[key] for key in ("cells", "original_pass")}}
    verification = report["verification"]
    if verification is not None:
        state["verification"] = {key:verification[key] for key in
                                 ("cells", "original_pass", "proposed_pass", "improvements", "regressions")}
    if status == "verified":
        if verification is None or not (output/"suggested.dax").is_file():
            raise ValueError("The repair record or verified measure is missing.")
        state["formulaDownload"] = f"/results/{job_id}/suggested.dax"
    return state


class Studio:
    def __init__(self, workspace, runner=check_formula, enabled=SUPPORTED, suggestion_runner=suggest_formula,
                 ledger_runner=run_ledger, matrix_runner=run_matrix, probe_runner=run_probe):
        self.workspace = Path(workspace)
        self.runner = runner
        self.suggestion_runner = suggestion_runner
        self.ledger_runner = ledger_runner
        self.matrix_runner = matrix_runner
        self.probe_runner = probe_runner
        self.enabled = enabled
        self.sessions = {}
        self.jobs = {}
        self.lock = Lock()
        self.catalog = english_specs()
        self.task_ids = {t["id"] for t in self.catalog}
        self.worker = None

    def session(self, cookie, create=False):
        with self.lock:
            if cookie in self.sessions:
                return cookie, self.sessions[cookie]
            if not create or len(self.sessions) >= 128:
                return None, None
            cookie = secrets.token_hex(24)
            self.sessions[cookie] = secrets.token_urlsafe(32)
            return cookie, self.sessions[cookie]

    def remember_ledger(self, owner, envelope):
        digest = envelope["history"][-1]["digest"]
        path = self.workspace/"locked"/owner/(digest + ".json")
        try:
            new_json(path, envelope)
        except FileExistsError:
            # The same digest can also arrive via a previously downloaded submission.
            stored = loads(path.read_bytes())
            validate_lock(stored)
            if stored != envelope:
                raise ValueError("This session already has different contents for the same locked revision.")

    def start(self, owner, task, formula, action="check"):
        with self.lock:
            if not self.enabled:
                return 409, {"error":"Native execution requires Power BI Desktop on Windows. The example report opens offline."}
            if self.worker is not None and self.worker.is_alive():
                return 409, {"error":"A check is already running. Try again when it finishes."}
            if len(self.jobs) >= 100:
                return 429, {"error":"The workbench has reached its limit of 100 runs. Save your results and restart it."}
            job_id = secrets.token_hex(16)
            self.jobs[job_id] = {"owner":owner, "task":task, "status":"running", "action":action}
            worker = Thread(target=self._run, args=(job_id,task,formula,action), daemon=False)
            worker.start()
            self.worker = worker
            return 202, {"id":job_id, "status":"running"}

    def _run(self, job_id, task, submission, action):
        folder = self.workspace/job_id
        update = {"status":"error", "message":"The check did not produce a complete report."}
        try:
            folder.mkdir()
            output = folder/"output"
            if action == "probe":
                summary = self.probe_runner(submission, output)
                update = probe_result(output, job_id, summary)
                return
            if action in {"ledger", "matrix"}:
                envelope_path = folder/"lock.json"
                if action == "matrix":
                    new_json(envelope_path, submission["envelope"])
                    code = self.matrix_runner(envelope_path, submission["source"], output)
                else:
                    new_json(envelope_path, submission)
                    code = self.ledger_runner(envelope_path, output)
            else:
                formula_path = folder/"input.dax"
                formula_path.write_text(submission, encoding="utf-8", newline="")
                runner = self.suggestion_runner if action == "suggest" else self.runner
                code = runner(task, formula_path, output)
            if action == "matrix" and code == 0:
                update = matrix_result(output, job_id, submission)
            elif action == "ledger" and code == 0:
                files = {"report":"report.html", "data":"evaluation.json", "record":"native.json", "locked":"lock.json"}
                if not all((output/file).is_file() for file in files.values()):
                    raise ValueError("The ledger review is missing one or more result files.")
                update = {"status":"reviewed", "message":"Ledger review complete.",
                          **{key:f"/results/{job_id}/{file}" for key,file in files.items()}}
            elif action == "suggest" and code == 0:
                update = suggestion_result(output, job_id)
            elif action == "check" and code in (0,1) and (output/"report.html").is_file() and (output/"evaluation.json").is_file():
                update = {"status":"passed" if code == 0 else "findings",
                          "report":f"/results/{job_id}/report.html", "data":f"/results/{job_id}/evaluation.json",
                          "message":result_message(output)}
            elif (folder/"engine.log").is_file():
                tail = (folder/"engine.log").read_bytes()[-1000:].decode("utf-8","replace").strip()
                if "PBI_DESKTOP_BIN" in tail or "local Power BI Desktop installation" in tail:
                    update["message"] = ("The native engine could not start. Check Windows PowerShell, the Power BI Desktop installation, and write access to this directory. "
                                         "For a custom installation, set PBI_DESKTOP_BIN to the Desktop bin directory.")
                else:
                    update["message"] += "\n" + tail
        except subprocess.TimeoutExpired:
            update["message"] = "The check timed out. Check the local engine and try again."
        except (OSError, ValueError, KeyError, TypeError, IndexError, RuntimeError,
                ArithmeticError, subprocess.SubprocessError) as exc:
            update["message"] = "Local execution failed: " + str(exc)
        finally:
            # The browser stops polling only after the job leaves the running state.
            with self.lock:
                self.jobs[job_id].update(update)

    def status(self, owner, job_id):
        with self.lock:
            job = self.jobs.get(job_id)
            if job is None or owner != job["owner"]:
                return None
            return {k:v for k,v in job.items() if k != "owner"}


class Handler(BaseHTTPRequestHandler):
    server_version = "DAXLab"
    timeout = 15  # An idle connection can delay the shutdown join.

    def __init__(self, *args, app, **kwargs):
        self.app = app
        super().__init__(*args, **kwargs)

    def log_message(self, *_):
        pass

    def _reply(self, code, body, mime="application/json; charset=utf-8", *, cookie="", document=False, download=None,
               embed=False):
        if isinstance(body, dict):
            body = json.dumps(body,ensure_ascii=False).encode("utf-8")
        elif isinstance(body,str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        policy = "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
        if document:
            policy = "sandbox allow-scripts allow-downloads; default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'"
        if embed:
            # A probe report includes submitted text. Its HTML controls work
            # in a sandbox without scripts or access to the Studio origin.
            policy = "sandbox; default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'self'"
        self.send_header("Content-Security-Policy",policy)
        if cookie:
            self.send_header("Set-Cookie",f"dax_session={cookie}; Path=/; HttpOnly; SameSite=Strict")
        if download:
            self.send_header("Content-Disposition",f'attachment; filename="{download}"')
        self.end_headers()
        self.wfile.write(body)

    def _error(self, status, message):
        self._reply(status, {"error":message})

    def _reject_post(self, status, message):
        self._error(status, message)
        # On Windows, closing with unread request bytes can reset the socket
        # before the browser receives the error. Limit the drain in size and time.
        try:
            remaining = min(int(self.headers.get("Content-Length", "0")), BODY_LIMIT + 1)
            if remaining > 0:
                self.connection.settimeout(0.5)
                self.rfile.read(remaining)
        except (OSError, ValueError):
            pass

    def _host(self):
        port = self.server.server_address[1]
        return self.headers.get("Host") in {f"127.0.0.1:{port}",f"localhost:{port}"}

    def _cookie(self):
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie",""))
        except (ValueError,CookieError):
            return None
        entry = cookie.get("dax_session")
        return entry.value if entry else None

    def do_GET(self):
        if not self._host():
            return self._error(403,"Use the workbench's local address.")
        address = urlsplit(self.path)
        path = address.path
        download_report = parse_qs(address.query).get("download") == ["1"]
        pages = {"/": "index.html", "/ledgers": "ledger.html", "/probe": "probe.html"}
        if path in pages:
            owner, token = self.app.session(self._cookie(), create=True)
            if not owner:
                return self._error(429,"The session limit has been reached. Restart the workbench.")
            html = (ASSETS/pages[path]).read_text("utf-8").replace("__TOKEN__",token)
            return self._reply(200, html, "text/html; charset=utf-8", cookie=owner)
        assets = {"/studio.css":("studio.css","text/css"), "/studio.js":("studio.js","text/javascript"),
                  "/probe.css":("probe.css","text/css"), "/probe.js":("probe.js","text/javascript"),
                  "/ledger.css":("ledger.css","text/css"), "/ledger.js":("ledger.js","text/javascript")}
        if path in assets:
            name, mime = assets[path]
            return self._reply(200,(ASSETS/name).read_bytes(),mime+"; charset=utf-8")
        if path == "/favicon.ico":
            return self._reply(204,b"","image/x-icon")
        demos = {"/docs/index.html":ROOT/"docs/benchmark/index.html",
                 "/docs/benchmark/index.html":ROOT/"docs/benchmark/index.html",
                 "/docs/huai-street/index.html":ROOT/"docs/huai-street/index.html",
                 "/docs/matrix-example.html":ROOT/"studies/matrix-context/example/report.html"}
        if path in demos:
            demo = demos[path]
            if not demo.is_file():
                return self._error(404,"This checkout does not contain the example report.")
            filename = "matrix-example.html" if path == "/docs/matrix-example.html" and download_report else None
            return self._reply(200,demo.read_bytes(),"text/html; charset=utf-8", document=True, download=filename)
        owner, _ = self.app.session(self._cookie())
        if not owner:
            return self._error(403,"Open the workbench to start a session.")
        if path == "/api/catalog":
            return self._reply(200,{"tasks":self.app.catalog,"enabled":self.app.enabled})
        if path == "/api/probe/options":
            return self._reply(200, probe_options(self.app.enabled))
        if path in {"/api/probe/preview", "/api/probe/preview.zip"}:
            from probe import replay_custom
            from probe_report import render
            try:
                raw = (ROOT / "examples/custom-schema/sample.zip").read_bytes()
                recording = replay_custom(BytesIO(raw))
            except (BadZipFile, OSError, ValueError, KeyError, TypeError):
                return self._error(500, "Could not verify the bundled support billing recording.")
            if path.endswith(".zip"):
                return self._reply(200, raw, "application/zip", download="support-recording.zip")
            return self._reply(200, render(recording, recorded=True), "text/html; charset=utf-8",
                               document=True, embed=True,
                               download="support-recording.html" if download_report else None)
        if path == "/api/ledger/template":
            task = parse_qs(address.query).get("task", [])
            if len(task) != 1 or task[0] not in {"05", "07"}:
                return self._error(400, "Choose task 05 or 07.")
            return self._reply(200, template(task[0]))
        match = JOB_URL.fullmatch(path)
        if match:
            action, job_id, file = match.groups()
            state = self.app.status(owner,job_id)
            if state and action=="api/jobs" and not file:
                return self._reply(200,state)
            if state and action=="results" and file and path in (state.get("report"), state.get("data"), state.get("formulaDownload"),
                                                                  state.get("record"), state.get("locked"), state.get("archive")):
                data = (self.app.workspace/job_id/"output"/file).read_bytes()
                if file in {"matrix-archive.zip", "evidence.zip"}:
                    return self._reply(200,data,"application/zip",download=file)
                if file == "report.html" and state["action"] == "probe":
                    return self._reply(200, data, "text/html; charset=utf-8", document=True, embed=True,
                                       download="probe-report.html" if download_report else None)
                if file == "report.html" and state["action"] == "matrix" and download_report:
                    return self._reply(200,data,"text/html; charset=utf-8",document=True,download="matrix-report.html")
                mime = {"report.html":"text/html", "suggested.dax":"text/plain"}.get(file, "application/json")
                return self._reply(200,data,mime+"; charset=utf-8",document=file=="report.html",
                                   download=None if file=="report.html" else file)
        self._error(404,"Resource not found.")

    def do_POST(self):
        if not self._host() or self.headers.get("Origin") != "http://"+self.headers.get("Host",""):
            return self._reject_post(403,"The request origin differs from the local workbench.")
        owner, token = self.app.session(self._cookie())
        if not owner or not secrets.compare_digest(self.headers.get("X-DAX-Token","").encode(),token.encode()):
            return self._reject_post(403,"This session could not be verified. Refresh the page.")
        if self.path in MODEL_UPLOADS:
            return self._import_model(MODEL_UPLOADS[self.path])
        if self.path != "/api/jobs" and self.path not in LEDGER_POST | PROBE_POST:
            return self._reject_post(404,"Endpoint not found.")
        if self.headers.get_content_type() != "application/json":
            return self._reject_post(415,"Send the request as JSON.")
        try:
            length = int(self.headers.get("Content-Length","-1"))
            limit = (LEDGER_BODY_LIMIT if self.path in LEDGER_POST else
                     PROBE_BODY_LIMIT if self.path in PROBE_POST else BODY_LIMIT)
            if not 0 < length <= limit:
                return self._reject_post(413,f"The request body is empty or exceeds {limit//1024} KiB.")
            body = self.rfile.read(length)
            if self.path in LEDGER_POST:
                return self._ledger_post(owner, body)
            if self.path in PROBE_POST:
                return self._probe_post(owner, body)
            payload = json.loads(body)
            if not isinstance(payload,dict):
                raise ValueError
            task, formula = payload["task"], payload["formula"]
            action = payload.get("action", "check")
            if action not in {"check", "suggest"}:
                raise ValueError
            if task not in self.app.task_ids or not isinstance(formula,str) or not formula.strip():
                raise ValueError
            if len(formula.encode("utf-8")) > FORMULA_LIMIT:
                return self._error(413,"The measure exceeds 24 KiB.")
        except (KeyError, ValueError, TypeError, UnicodeError, RecursionError):
            return self._error(400,"Choose a task and enter a DAX measure.")
        code, result = self.app.start(owner,task,formula,action)
        self._reply(code,result)

    def _import_model(self, filename):
        from model_fidelity import import_model
        from pbi_import import MAX_MODEL_BYTES

        if self.headers.get_content_type() != "application/octet-stream":
            return self._reject_post(415, "Send the model as application/octet-stream.")
        lengths = self.headers.get_all("Content-Length", [])
        if (self.headers.get("Transfer-Encoding") or len(lengths) != 1
                or not re.fullmatch(r"[0-9]{1,9}", lengths[0]) or not 0 < int(lengths[0]) <= MAX_MODEL_BYTES):
            return self._reject_post(413, "Supply a nonempty model up to 16 MiB.")
        # Keep templates in memory. Their connection settings and query text
        # have no place in a job's synthetic model or downloadable evidence.
        try:
            result = import_model(self.rfile.read(int(lengths[0])), filename)
            # Many targets can share a large dependency closure. Bound the
            # expanded browser response independently of the input ZIP size.
            encoder = json.JSONEncoder(ensure_ascii=False, separators=(",", ":"), allow_nan=False)
            payload = bytearray()
            for part in encoder.iterencode(result):
                payload.extend(part.encode("utf-8"))
                if len(payload) > MAX_MODEL_BYTES:
                    return self._error(413, "The expanded import exceeds 16 MiB. Export a smaller model.")
        except (ValueError, RecursionError) as exc:
            return self._error(400, str(exc)[:400].encode("utf-8", "replace").decode())
        return self._reply(200, payload)

    def _probe_post(self, owner, body):
        from probe import GENERATORS, parse_schema, plan_risks, probe_plan
        preview = self.path == "/api/probe/risks"
        try:
            data = loads(body.decode("utf-8"))
            if (not isinstance(data, dict) or ("task" in data) == ("schema" in data)
                    or data.keys() - {"task", "schema", "formula", "budget", "bounded", "generator"}):
                return self._error(400, "Choose a built-in task or supply a schema.")
            if "generator" in data and ("schema" not in data or data["generator"] not in GENERATORS.values()):
                return self._error(400, "Choose a supported row generator for a custom schema.")
            formula = data.get("formula")
            if not isinstance(formula, str) or not formula.strip() or "\x00" in formula:
                return self._error(400, "Enter a measure definition or DAX expression.")
            if len(formula.encode("utf-8")) > FORMULA_LIMIT:
                return self._error(413, "The measure exceeds 24 KiB.")
            task, model = data.get("task"), data.get("schema")
            if "task" in data and (not isinstance(task, str) or task not in PROBE_TASKS):
                return self._error(400, "Choose a built-in task from 01 to 10.")
            if "schema" in data:
                if not isinstance(model, (dict, str)):
                    return self._error(400, "Supply a JSON model object or JSON text.")
                if isinstance(model, dict):
                    model = json.dumps(model, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
                if len(model.encode("utf-8")) > SCHEMA_LIMIT:
                    return self._error(413, "The schema exceeds 32 KiB.")
            budget, bound = data.get("budget", 5), data.get("bounded")
            if type(budget) is not int or not 1 <= budget <= 60:
                return self._error(400, "Choose a probe budget from 1 to 60.")
            if bound is not None and (type(bound) is not int or bound not in (1, 2, 3)):
                return self._error(400, "Choose a row bound from 1 to 3.")
        except (ValueError, TypeError, RecursionError):
            return self._error(400, "The probe request must be valid UTF-8 JSON with unique fields.")
        try:
            schema = parse_schema(model.removeprefix("\ufeff")) if model is not None else None
            plan = probe_plan(task=task, schema=schema, expression=formula, budget=budget, bounded=bound,
                              generator=data.get("generator"))
            if preview:
                result = {"valid": True, "ranking": plan_risks(plan), "measure_name": plan.get("measure_name")}
                if schema is not None:
                    from dax_conditions import analyze
                    from probe_schema import contract
                    scan = analyze(contract(schema), plan["expression"])
                    result["conditions"] = [atom["text"] for atom in scan["atoms"]]
                    result["unsupported"] = scan["unsupported"]
                return self._reply(200, result)
        except (ValueError, KeyError, TypeError, RecursionError) as exc:
            # A partial edit is a preview result, while the same input at
            # submission time is an invalid job request.
            detail = str(exc)[:400].encode("utf-8", "replace").decode()
            return self._reply(200 if preview else 400, {"valid": False, "error": detail})
        code, state = self.app.start(owner, task or "custom", plan, "probe")
        self._reply(code, state)

    def _ledger_post(self, owner, body):
        try:
            payload = loads(body)
            if not isinstance(payload, dict):
                raise ValueError("The request must be a JSON object.")
            if self.path == "/api/ledger/lock":
                envelope = lock_ledger(payload["draft"], payload.get("previous"))
                self.app.remember_ledger(owner, envelope)
                return self._reply(200, envelope)
            if self.path == "/api/ledger/validate":
                return self._reply(200, {"draft":validate_draft(payload["draft"])})
            envelope = payload["envelope"]
            draft = validate_lock(envelope)
            if self.path == "/api/ledger/inspect":
                return self._reply(200, {"draft":draft})
            if self.path == "/api/ledger/matrix":
                if draft["task"] != "07":
                    raise ValueError("Matrix review requires a locked ledger for task 07.")
                model, formula = payload.get("model"), payload.get("formula")
                if set(payload) == {"envelope", "model"} and isinstance(model, str) and model in MATRIX_MODELS:
                    source = {"model":model}
                elif set(payload) == {"envelope", "formula"} and isinstance(formula, str) and formula.strip():
                    if len(formula.encode("utf-8")) > FORMULA_LIMIT:
                        return self._error(413,"The measure exceeds 24 KiB.")
                    source = {"formula":formula}
                else:
                    raise ValueError("Choose the Qwen or Phi draft, or enter your own DAX measure.")
                self.app.remember_ledger(owner, envelope)
                code, state = self.app.start(owner, draft["task"], {"envelope":envelope, "source":source}, "matrix")
                return self._reply(code, state)
            self.app.remember_ledger(owner, envelope)
            code, state = self.app.start(owner, draft["task"], envelope, "ledger")
            return self._reply(code, state)
        except (ValueError, KeyError, TypeError, UnicodeError, RecursionError) as exc:
            return self._error(400, str(exc))
        except OSError:
            return self._error(500, "Could not write to the working directory. Check its permissions and try again.")


@contextmanager
def listener(app, port=0):
    """Drain handlers before joining the last job they could have started."""
    try:
        with ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, app=app)) as server:
            # ThreadingHTTPServer defaults to daemon handlers. A late POST
            # could otherwise recreate a job folder after workspace cleanup.
            server.daemon_threads = False
            yield server
    finally:
        if app.worker is not None:
            app.worker.join()


def serve(port=8765):
    with tempfile.TemporaryDirectory(prefix="dax-studio-") as workspace:
        with listener(Studio(workspace), port) as server:
            print(f"Local workbench at http://127.0.0.1:{server.server_port}/", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Start the local DAX workbench")
    parser.add_argument("--port",type=int,default=8765)
    serve(parser.parse_args().port)
