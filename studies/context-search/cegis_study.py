"""Durable public rounds followed by a separate, locked native evaluation."""
import json
import os
from pathlib import Path
import sys
from datetime import datetime, timezone
from tempfile import TemporaryDirectory

import cegis_repair as p
import cegis_local as local


PANELS = ("commercial", "qwen")
FORMAT = "cegis-local-v1"


def jobs_for(panel):
    if panel == "commercial":
        return p.panel()
    if panel == "qwen":
        from cegis_qwen import jobs
        return jobs()
    raise ValueError("Unknown panel.")


def public_only(workspace):
    """Install in the collection/lock CLI process only. End that process before scoring."""
    forbidden = {"cases", "context_native", "minimize_cases", "core_tasks", "advanced_tasks", "study"}
    if forbidden.intersection(sys.modules):
        raise ValueError("Public phase requires a fresh interpreter.")
    safe = {p.HERE / "cegis-screens.json", p.HERE / "cegis-qwen.json",
            p.HERE.parent / "repair/requests.json", p.HERE.parents[1] / "src/inference_manifest.json"}
    root = workspace.resolve()

    def guard(event, args):
        if event == "import" and args[0].split(".")[0] in forbidden:
            raise PermissionError("Task factory disabled in the public phase.")
        if event == "open" and isinstance(args[0], (str, bytes)):
            path = Path(os.fsdecode(args[0]))
            if path.suffix.lower() in (".zip", ".json", ".dax", ".jsonl"):
                allowed_runtime = path.name == "llama-b8500-bin-win-vulkan-x64.zip"
                if not allowed_runtime and path.resolve() not in safe and not path.resolve().is_relative_to(root):
                    raise PermissionError(f"Non-public input {path.name}.")
        if event == "socket.connect" and args[1][0] != "127.0.0.1":
            raise PermissionError("Only local inference is permitted.")
    sys.addaudithook(guard)


def _write(path, value):
    """Create once. A completed model response survives a later engine failure."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent, prefix=".save-") as folder:
        tmp = Path(folder) / "stage"
        with tmp.open("wb") as out:
            out.write(p.compact(value).encode())
            out.flush()
            os.fsync(out.fileno())
        path.hardlink_to(tmp)


def _read(path):
    return json.loads(path.read_bytes())


class Tape:
    """Order and multiplicity matter, including when two arms agree."""
    def __init__(self, session=None, records=None):
        self.session = session
        self.records = [] if records is None else records
        self.offset = 0

    def evaluate(self, request):
        if self.session is not None:
            self.records.append(self.session.evaluate(request))
        if self.offset >= len(self.records):
            raise ValueError("Missing native receipt.")
        raw = self.records[self.offset]
        self.offset += 1
        if raw["input_sha256"] != p.digest(request):
            raise ValueError("Native request changed.")
        return raw

    def finish(self):
        if self.offset != len(self.records):
            raise ValueError("Unconsumed native receipt.")


def plan(jobs):
    for key in jobs:
        for arm in p.ARMS:
            for turn in range(1, p.ROUNDS + 1):
                yield key, arm, turn


def _judge(t, record, tape):
    proposal = local.validate(t.request(), record)
    t.advance_native(proposal, tape)
    tape.finish()
    return t.log[-1]


def collect(workspace, panel, model):
    jobs = jobs_for(panel)
    quote = p.check_budget(model, jobs)
    if model != p.LOCAL or quote["reserved_nusd"] != 0:
        raise ValueError("Live collection supports only the local Qwen repairer.")
    if (workspace / "lock.json").exists():
        raise ValueError("Public selection already locked.")
    from minimize_native import NativeSession
    root = workspace / panel
    print(panel, "reservation", quote, flush=True)
    with local.runner() as call, NativeSession() as engine:
        for i, (key, arm, turn) in enumerate(plan(jobs), 1):
            if turn == 1:
                trial = p.Trial(jobs[key], arm, model)
            req = trial.request()
            response = root / f"{i:03}.model.json"
            outcome = root / f"{i:03}.decision.json"
            if not response.exists():
                if outcome.exists():
                    raise ValueError("Missing model checkpoint.")
                _write(response, dict(key=key, arm=arm, turn=turn, request=req, raw=call(req)))
            row = _read(response)
            if [row[k] for k in ("key", "arm", "turn", "request")] != [key, arm, turn, req]:
                raise ValueError("Stale public checkpoint.")
            if outcome.exists():
                data = _read(outcome)
                event = _judge(trial, row["raw"], Tape(records=data["native"]))
                if data["event"] != event:
                    raise ValueError("Checkpoint decision changed.")
            else:
                tape = Tape(session=engine)
                event = _judge(trial, row["raw"], tape)
                _write(outcome, dict(native=tape.records, event=event))
            print(f"{i}/{quote['calls']} {key} {arm} t{turn}",
                  "rejected" if event["rejected"] else "accepted",
                  len(event["passed"]), "passing obligations", flush=True)


def checkpoints(workspace):
    """A missing turn, an orphan or an extra proposal invalidates a panel."""
    data = {}
    for panel in PANELS:
        root = workspace / panel
        rows, files = [], set()
        for i, _ in enumerate(plan(jobs_for(panel)), 1):
            model = root / f"{i:03}.model.json"
            decision = root / f"{i:03}.decision.json"
            files.update([model, decision])
            rows.append(dict(model=_read(model), decision=_read(decision)))
        if set(root.iterdir()) != files:
            raise ValueError("Unexpected trial inventory.")
        data[panel] = rows
    return data


def rebuild(public):
    """Check raw model payloads, query identity and every public decision before scoring."""
    if set(public) != set(PANELS):
        raise ValueError("Both complete panels are required.")
    frozen, panels, response_ids = {}, {}, set()
    for panel in PANELS:
        trials, jobs = {}, jobs_for(panel)
        quote = p.check_budget(p.LOCAL, jobs)
        if len(public[panel]) != quote["calls"]:
            raise ValueError("Missing or extra model turns.")
        for (key, arm, turn), row in zip(plan(jobs), public[panel], strict=True):
            if turn == 1:
                t = trials[key, arm] = p.Trial(jobs[key], arm, p.LOCAL)
            model, decision = row["model"], row["decision"]
            if [model[k] for k in ("key", "arm", "turn", "request")] != [key, arm, turn, t.request()]:
                raise ValueError("Model request does not match the public history.")
            event = _judge(t, model["raw"], Tape(records=decision["native"]))
            identity = model["raw"]["response"]["id"]
            if not identity or identity in response_ids:
                raise ValueError("Missing or reused response ID.")
            response_ids.add(identity)
            if p.digest(event) != p.digest(decision["event"]):
                raise ValueError("Guard decision does not match the native evidence.")
        selection = p._lock(trials, jobs=jobs)
        frozen[panel] = dict(jobs_sha256=p.digest(jobs), requests=quote["calls"],
                             trials=len(trials), selection_sha256=p.digest(sorted(selection.items())))
        panels[panel] = jobs, trials
    lock = dict(format=FORMAT, public_sha256=p.digest(public), panels=frozen)
    return lock, panels


def lock(workspace):
    """Durably bind both panels. This command never imports the private evaluator."""
    public = checkpoints(workspace)
    frozen, _ = rebuild(public)
    frozen["locked_utc"] = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    _write(workspace / "lock.json", frozen)
    print(p.compact(frozen))
    print("Lock SHA-256", p.digest(frozen))


def unlock(public, frozen):
    expected, panels = rebuild(public)
    if p.digest(dict(expected, locked_utc=frozen["locked_utc"])) != p.digest(frozen):
        raise ValueError("The public lock changed.")
    cutoff = datetime.fromisoformat(frozen["locked_utc"])
    for records in public.values():
        for item in records:
            raw = item["model"]["raw"]
            if not (datetime.fromisoformat(raw["started_utc"]) <=
                    datetime.fromisoformat(raw["finished_utc"]) <= cutoff):
                raise ValueError("Repair outside the public collection window.")
            if any(datetime.fromisoformat(r["recorded_utc"]) > cutoff
                   for r in item["decision"]["native"]):
                raise ValueError("A public decision postdates the lock.")
    return panels


def adjudicate(panels, tape):
    # No importer for the private test set runs until both panels have passed unlock().
    from minimize_cases import study
    tasks = {t["id"]: t for t in study.task_list()}
    results = {}
    for panel, (jobs, trials) in panels.items():
        results[panel] = p.final_scores(trials, tape, jobs=jobs)
        for key, transition in results[panel]["transitions"].items():
            task = tasks[jobs[key]["task"]["id"]]
            ledgers = {r["id"]: r for r in task["ledgers"]}
            transition["coordinates"] = [
                [split, entity, day] for split in ("holdout-a", "holdout-b")
                for entity, day in study.coordinates(ledgers[split])]
    tape.finish()
    return results


def statistics(public):
    summary = {}
    for panel, events in public.items():
        totals = {}
        for arm in p.ARMS:
            subset = [r for r in events if r["model"]["arm"] == arm]
            decisions = [r["decision"]["event"] for r in subset]
            responses = [r["model"]["raw"]["response"] for r in subset]
            totals[arm] = dict(calls=len(subset),
                unchanged=sum(d["expression"] == r["model"]["request"]["input"].rsplit(
                    "\nCurrent expression:\n", 1)[1].rsplit("\n", 1)[0]
                    for d, r in zip(decisions, subset, strict=True)),
                rejected=sum(d["rejected"] for d in decisions),
                losses=sum(len(d["regressions"]) for d in decisions),
                failed_proposals=sum(p.ERROR in d["actual"].values() for d in decisions),
                native_queries=sum(len(r["decision"]["native"]) for r in subset),
                prompt_tokens=sum(r["usage"]["prompt_tokens"] for r in responses),
                completion_tokens=sum(r["usage"]["completion_tokens"] for r in responses),
                truncated=sum(r["choices"][0]["finish_reason"] == "length" for r in responses))
        summary[panel] = totals
    return summary


def report(data):
    print("Verified public lock", data["lock_sha256"])
    for panel in PANELS:
        print(panel, "arm / exact / gained / lost / correct / error cells / rejected")
        for arm in p.ARMS:
            totals = data["scores"][panel]["totals"][arm]
            print(arm, *(totals[k] for k in ("exact_solved", "gained_cells", "lost_cells",
                                             "correct_cells", "errors")),
                  data["public"][panel][arm]["rejected"])


ARCHIVE = p.HERE / "cegis-results.zip"
ARCHIVE_SHA256 = "e9abe3490f17bfb0fb6c6e9649836cb8d530a6b93cc9382a3cfab8c0f2805694"
MEMBERS = ("public", "lock", "terminal", "report")


def _bytes(data):
    return p.compact(data).encode("utf-8")


def _manifest(documents):
    return {"format": FORMAT, "sha256": {k: p.digest(v) for k, v in documents.items()}}


def _archive(path, documents):
    from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
    if path.exists() or path.suffix.lower() != ".zip":
        raise ValueError("Choose a fresh ZIP destination.")
    with TemporaryDirectory(dir=path.parent, prefix=".seal-") as folder:
        temp = Path(folder) / "archive.zip"
        with ZipFile(temp, "w") as z:
            for name, data in {**documents, "manifest": _manifest(documents)}.items():
                member = ZipInfo(name + ".json")
                member.create_system = 3
                member.external_attr = 0o100644 << 16
                z.writestr(member, _bytes(data), compress_type=ZIP_DEFLATED, compresslevel=9)
        replay(temp)
        path.hardlink_to(temp)


def _load(archive):
    from zipfile import ZipFile
    from hashlib import sha256
    if archive.resolve() == ARCHIVE.resolve() and sha256(archive.read_bytes()).hexdigest() != ARCHIVE_SHA256:
        raise ValueError("Pinned CEGIS evidence changed.")
    with ZipFile(archive) as z:
        if sorted(z.namelist()) != sorted(n + ".json" for n in (*MEMBERS, "manifest")):
            raise ValueError("Wrong CEGIS archive inventory.")
        raw = {n: z.read(n + ".json") for n in MEMBERS}
        docs = {n: json.loads(v) for n, v in raw.items()}
        if (any(raw[k] != _bytes(v) for k, v in docs.items())
                or z.read("manifest.json") != _bytes(_manifest(docs))):
            raise ValueError("Noncanonical or altered CEGIS archive.")
        return docs


def _report(public, frozen, panels, tape):
    scores = adjudicate(panels, tape)
    # Native timestamps have whole-second precision.
    cutoff = datetime.fromisoformat(frozen["locked_utc"]).replace(microsecond=0)
    if any(datetime.fromisoformat(r["recorded_utc"]) < cutoff for r in tape.records):
        raise ValueError("Terminal observation predates the public lock.")
    for panel, result in scores.items():
        if result["selection_sha256"] != frozen["panels"][panel]["selection_sha256"]:
            raise ValueError("The evaluated selection differs from the public lock.")
    return dict(lock_sha256=p.digest(frozen), public=statistics(public), scores=scores)


def score(workspace, archive):
    # Collection and lock are separate processes. There is no model call in this phase.
    if archive.exists() or archive.suffix.lower() != ".zip":
        raise ValueError("Choose a fresh ZIP destination.")
    frozen = _read(workspace / "lock.json")
    public = checkpoints(workspace)
    panels = unlock(public, frozen)
    from minimize_native import NativeSession
    with NativeSession() as session:
        tape = Tape(session=session)
        result = _report(public, frozen, panels, tape)
    _archive(archive, dict(public=public, lock=frozen, terminal=tape.records, report=result))


def replay(archive=ARCHIVE):
    docs = _load(archive)
    public, frozen = docs["public"], docs["lock"]
    panels = unlock(public, frozen)
    result = _report(public, frozen, panels, Tape(records=docs["terminal"]))
    if _bytes(result) != _bytes(docs["report"]):
        raise ValueError("Reconstructed held-out transitions differ.")
    report(result)
    return result


def run(args):
    if args.command in ("collect", "lock"):
        public_only(args.workspace)
    if args.command == "collect":
        collect(args.workspace, args.panel, args.model)
    elif args.command == "lock":
        lock(args.workspace)
    elif args.command == "score":
        score(args.workspace, args.archive)
    else:
        replay(args.archive)
