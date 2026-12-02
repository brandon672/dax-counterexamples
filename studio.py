"""DAX Counterexample Lab 本地工作台，仅使用 Python 标准库。"""

import argparse
from functools import partial
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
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
from zipfile import ZIP_DEFLATED, ZipFile

from benchdata.catalog import public_specs
from ledger import new_json
from ledger_model import loads, lock as lock_ledger, template, validate_draft, validate_lock
from matrix import MODELS as MATRIX_MODELS, SOURCES as MATRIX_INPUTS

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "studio"
BODY_LIMIT = 64 * 1024
LEDGER_BODY_LIMIT = 16 * 1024 * 1024
FORMULA_LIMIT = 24 * 1024
SUPPORTED = sys.platform == "win32"
JOB_URL = re.compile(r"^/(api/jobs|results)/([0-9a-f]{32})(?:/(report\.html|evaluation\.json|suggestion\.json|suggested\.dax|native\.json|lock\.json|matrix-archive\.zip))?$")
LEDGER_POST = {"/api/ledger/validate", "/api/ledger/inspect", "/api/ledger/lock", "/api/ledger/review", "/api/ledger/matrix"}


def run_formula(action, task, formula_path, output):
    command = [sys.executable, str(ROOT/"bench.py"), action, "--task", task,
               "--formula", str(formula_path), "--out", str(output)]
    return run_logged(command, formula_path.parent)


def run_ledger(envelope_path, output):
    command = [sys.executable, str(ROOT/"ledger.py"), "review", str(envelope_path), "--out", str(output)]
    return run_logged(command, envelope_path.parent)


def run_matrix(envelope_path, source, output):
    if "model" in source:
        candidate_args = ["--model", source["model"]]
    else:
        formula_path = envelope_path.parent/"input.dax"
        formula_path.write_text(source["formula"], encoding="utf-8", newline="")
        candidate_args = ["--formula", str(formula_path)]
    command = [sys.executable, str(ROOT/"matrix.py"), "run", str(envelope_path),
               *candidate_args, "--axis", "both", "--out", str(output)]
    return run_logged(command, envelope_path.parent)


def matrix_result(output, job_id, submission):
    envelope, source = submission["envelope"], submission["source"]
    files = [f"{name}.json" for name in (*MATRIX_INPUTS, "manifest", "evaluation")]
    files.extend(["report.md", "report.html"])
    if not all((output/name).is_file() for name in files) or loads((output/"lock.json").read_bytes()) != envelope:
        raise ValueError("矩阵复核结果缺少归档文件，或记录的账本与锁定版本不一致。")
    candidate = loads((output/"candidate.json").read_bytes())
    expected_source = MATRIX_MODELS[source["model"]] if "model" in source else "user"
    if candidate["source"] != expected_source or ("formula" in source and candidate["raw"] != source["formula"].removeprefix("\ufeff")):
        raise ValueError("矩阵归档中的候选公式与本次提交不一致。")
    with ZipFile(output/"matrix-archive.zip", "x", compression=ZIP_DEFLATED) as archive:
        for name in files:
            archive.write(output/name, arcname=name)
    return {"status":"reviewed", "message":"矩阵复核完成。",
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
    text = f"{passed} / {len(checks)} 项检查通过。"
    first = next((cell for cell in checks if cell.get("state") != "pass"), None)
    if first:
        text += f" 首个问题出现在 {first['case']} · {first['scope']}。"
        if first.get("state") == "mismatch":
            expected = "BLANK" if first.get("expected") is None else first["expected"]
            actual = "BLANK" if first.get("actual") is None else first["actual"]
            text += f" 期望 {expected}，实际 {actual}。"
    return text


def suggestion_result(output, job_id):
    report = json.loads((output/"suggestion.json").read_text("utf-8"))
    status = report["status"]
    if status not in {"verified", "abstained", "withheld"}:
        raise ValueError("无法识别空值修正结果。")
    development = report["development"]
    state = {"status":status, "message":report["reason"], "data":f"/results/{job_id}/suggestion.json",
             "development":{key:development[key] for key in ("cells", "original_pass")}}
    verification = report["verification"]
    if verification is not None:
        state["verification"] = {key:verification[key] for key in
                                 ("cells", "original_pass", "proposed_pass", "improvements", "regressions")}
    if status == "verified":
        if verification is None or not (output/"suggested.dax").is_file():
            raise ValueError("复核结果缺少完整的修正记录或公式文件。")
        state["formulaDownload"] = f"/results/{job_id}/suggested.dax"
    return state


class Studio:
    def __init__(self, workspace, runner=check_formula, enabled=SUPPORTED, suggestion_runner=suggest_formula,
                 ledger_runner=run_ledger, matrix_runner=run_matrix):
        self.workspace = Path(workspace)
        self.runner = runner
        self.suggestion_runner = suggestion_runner
        self.ledger_runner = ledger_runner
        self.matrix_runner = matrix_runner
        self.enabled = enabled
        self.sessions = {}
        self.jobs = {}
        self.lock = Lock()
        self.catalog = public_specs()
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
                raise ValueError("本会话中已经保存不同的锁定内容。")

    def start(self, owner, task, formula, action="check"):
        with self.lock:
            if not self.enabled:
                return 409, {"error":"原生执行需要 Windows 和 Power BI Desktop，可查看离线示例报告。"}
            if self.worker is not None and self.worker.is_alive():
                return 409, {"error":"本机已有验证在运行，请稍后重试。"}
            if len(self.jobs) >= 100:
                return 429, {"error":"本次会话已达 100 次运行。请保存所需结果后重新启动工作台。"}
            job_id = secrets.token_hex(16)
            self.jobs[job_id] = {"owner":owner, "task":task, "status":"running", "action":action}
            self.worker = Thread(target=self._run, args=(job_id,task,formula,action), daemon=False)
            self.worker.start()
            return 202, {"id":job_id, "status":"running"}

    def _run(self, job_id, task, submission, action):
        folder = self.workspace/job_id
        update = {"status":"error", "message":"本次验证未能生成完整报告。"}
        try:
            folder.mkdir()
            output = folder/"output"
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
                    raise ValueError("账本复核结果不完整。")
                update = {"status":"reviewed", "message":"账本复核完成。",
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
                    update["message"] = ("原生引擎启动失败。请检查 Windows PowerShell、Power BI Desktop 安装和项目目录写权限。"
                                         "自定义安装可用 PBI_DESKTOP_BIN 指向 Desktop 的 bin 目录。")
                else:
                    update["message"] += "\n" + tail
        except subprocess.TimeoutExpired:
            update["message"] = "本次验证超时，请检查本机引擎后重试。"
        except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
            update["message"] = "本地执行失败：" + str(exc)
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

    def __init__(self, *args, app, **kwargs):
        self.app = app
        super().__init__(*args, **kwargs)

    def log_message(self, *_):
        pass

    def _reply(self, code, body, mime="application/json; charset=utf-8", *, cookie="", document=False, download=None):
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
        # Some HTTP clients send the request body separately from the headers.
        # Give small pending bodies a bounded drain so socket close preserves the error response on Windows.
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
            return self._error(403,"仅接受本机工作台地址。")
        address = urlsplit(self.path)
        path = address.path
        download_report = parse_qs(address.query).get("download") == ["1"]
        if path in {"/", "/ledgers"}:
            owner, token = self.app.session(self._cookie(), create=True)
            if not owner:
                return self._error(429,"会话数量已达上限，请重启工作台。")
            html = (ASSETS/("ledger.html" if path == "/ledgers" else "index.html")).read_text("utf-8").replace("__TOKEN__",token)
            return self._reply(200, html, "text/html; charset=utf-8", cookie=owner)
        assets = {"/studio.css":("studio.css","text/css"), "/studio.js":("studio.js","text/javascript"),
                  "/ledger.css":("ledger.css","text/css"), "/ledger.js":("ledger.js","text/javascript")}
        if path in assets:
            name, mime = assets[path]
            return self._reply(200,(ASSETS/name).read_bytes(),mime+"; charset=utf-8")
        if path == "/favicon.ico":
            return self._reply(204,b"","image/x-icon")
        demos = {"/docs/index.html":ROOT/"docs/index.html",
                 "/docs/matrix-example.html":ROOT/"studies/matrix-context/example/report.html"}
        if path in demos:
            demo = demos[path]
            if not demo.is_file():
                return self._error(404,"当前检出缺少该演示报告。")
            filename = "matrix-example.html" if path == "/docs/matrix-example.html" and download_report else None
            return self._reply(200,demo.read_bytes(),"text/html; charset=utf-8", document=True, download=filename)
        owner, _ = self.app.session(self._cookie())
        if not owner:
            return self._error(403,"请先打开工作台建立会话。")
        if path == "/api/catalog":
            return self._reply(200,{"tasks":self.app.catalog,"enabled":self.app.enabled})
        if path == "/api/ledger/template":
            task = parse_qs(address.query).get("task", [])
            if len(task) != 1 or task[0] not in {"05", "07"}:
                return self._error(400, "请指定题 05 或 07。")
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
                if file == "matrix-archive.zip":
                    return self._reply(200,data,"application/zip",download=file)
                if file == "report.html" and state["action"] == "matrix" and download_report:
                    return self._reply(200,data,"text/html; charset=utf-8",document=True,download="matrix-report.html")
                mime = {"report.html":"text/html", "suggested.dax":"text/plain"}.get(file, "application/json")
                return self._reply(200,data,mime+"; charset=utf-8",document=file=="report.html",
                                   download=None if file=="report.html" else file)
        self._error(404,"未找到该资源。")

    def do_POST(self):
        if not self._host() or self.headers.get("Origin") != "http://"+self.headers.get("Host",""):
            return self._reject_post(403,"请求来源与本地工作台不匹配。")
        owner, token = self.app.session(self._cookie())
        if not owner or not secrets.compare_digest(self.headers.get("X-DAX-Token","").encode(),token.encode()):
            return self._reject_post(403,"会话验证失败，请刷新页面。")
        if self.path != "/api/jobs" and self.path not in LEDGER_POST:
            return self._reject_post(404,"未找到该接口。")
        if self.headers.get_content_type() != "application/json":
            return self._reject_post(415,"请求须为 JSON。")
        try:
            length = int(self.headers.get("Content-Length","-1"))
            limit = LEDGER_BODY_LIMIT if self.path in LEDGER_POST else BODY_LIMIT
            if not 0 < length <= limit:
                return self._reject_post(413,f"请求体为空或超过 {limit//1024} KiB。")
            body = self.rfile.read(length)
            if self.path in LEDGER_POST:
                return self._ledger_post(owner, body)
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
                return self._error(413,"公式超过 24 KiB。")
        except (KeyError, ValueError, TypeError, UnicodeError, RecursionError):
            return self._error(400,"请选择有效题目并输入 DAX 公式。")
        code, result = self.app.start(owner,task,formula,action)
        self._reply(code,result)

    def _ledger_post(self, owner, body):
        try:
            payload = loads(body)
            if not isinstance(payload, dict):
                raise ValueError("请求应为 JSON 对象。")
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
                    raise ValueError("矩阵复核需要第 07 题的锁定账本。")
                model, formula = payload.get("model"), payload.get("formula")
                if set(payload) == {"envelope", "model"} and isinstance(model, str) and model in MATRIX_MODELS:
                    source = {"model":model}
                elif set(payload) == {"envelope", "formula"} and isinstance(formula, str) and formula.strip():
                    if len(formula.encode("utf-8")) > FORMULA_LIMIT:
                        return self._error(413,"公式超过 24 KiB。")
                    source = {"formula":formula}
                else:
                    raise ValueError("请选择 Qwen、Phi 其中一份模型初稿，或输入自己的 DAX 公式。")
                self.app.remember_ledger(owner, envelope)
                code, state = self.app.start(owner, draft["task"], {"envelope":envelope, "source":source}, "matrix")
                return self._reply(code, state)
            self.app.remember_ledger(owner, envelope)
            code, state = self.app.start(owner, draft["task"], envelope, "ledger")
            return self._reply(code, state)
        except (ValueError, KeyError, TypeError, UnicodeError, RecursionError) as exc:
            return self._error(400, str(exc))
        except OSError:
            return self._error(500, "本机写入失败，请检查工作目录后重试。")


def serve(port=8765):
    with tempfile.TemporaryDirectory(prefix="dax-studio-") as workspace:
        app = Studio(workspace)
        with ThreadingHTTPServer(("127.0.0.1",port), partial(Handler,app=app)) as server:
            print(f"本地工作台 http://127.0.0.1:{server.server_port}/", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                if app.worker is not None:
                    app.worker.join()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="打开 DAX 本地验证工作台")
    parser.add_argument("--port",type=int,default=8765)
    serve(parser.parse_args().port)
