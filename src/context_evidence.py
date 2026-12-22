"""Seal three stages of native evidence and recompute every derived byte offline."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from lab_paths import ROOT
import search_study
import verification_study as proof


BUNDLE = ROOT / "studies/context-search/evidence.zip"
DIGEST = "646de4d4aef07239194df671a85639fb7e45286e1df1022c08ca02b72a6b360b"
FORMAT = "context-evidence-v3"
RUNS = ("search", "bounded", "minimal")
TABLES = ("budgets", "trajectories", "quadrants", "bounded", "minimal")
STATES = ("metamorphic_violation", "oracle_only_discrepancy", "runtime_error",
          "consistent_and_exact")


def encode(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")


def quadrants(records):
    rows = []
    for f in records:
        hits = Counter(r["state"] for r in f["rows"])
        if hits.keys() - set(STATES):
            raise ValueError("Uncalibrated or unknown verdict.")
        row = {k: f[k] for k in ("group", "task", "label")}
        rows.append(dict(row, **{state: hits[state] for state in STATES}))
    return rows


def reconstruct(native):
    """Results, witness selection and QFC all come from this particular capture."""
    versions = {r["result"]["version"] for session in native.values()
                for r in session["receipts"].values()}
    if len(versions) != 1:
        raise ValueError("Expected a single engine version across the capture.")
    pools, records, engine = search_study.reconstruct(native["search"])
    report = search_study.experiment(pools, records, engine)
    bounded = proof.reconstruct(native["bounded"], "bounded-native-v1", proof._bounded)
    jobs = proof.joint_runner(pools, records, bounded)
    minimal = proof.reconstruct(native["minimal"], "joint-native-v1", jobs)
    return {"report": report, "quadrants": quadrants(records),
            "verification": {"bounded": bounded, "minimal": minimal}}


def artifacts(data):
    report = data["report"]
    return {"budgets": encode({k: v for k, v in report.items() if k != "traces"}),
            "trajectories": encode(report["traces"]), "quadrants": encode(data["quadrants"]),
            **{k: encode(data["verification"][k]["results"]) for k in ("bounded", "minimal")}}


def _manifest(files):
    return encode({"format": FORMAT, "sha256": {k: sha256(v).hexdigest() for k, v in files.items()}})


def index_entry(kind, digest):
    """Legacy filenames identify a fixed component, never an arbitrary file path."""
    if kind not in RUNS:
        raise ValueError("Unknown evidence component.")
    return encode(dict(format="context-index-v1", bundle=BUNDLE.name, sha256=digest, component=kind))


def component(kind, *, index=None):
    """Restore a component from the pinned archive for a historical CLI entry."""
    expected = index_entry(kind, DIGEST)
    if index is not None:
        with ZipFile(index) as archive:
            if archive.namelist() != ["index.json"] or archive.read("index.json") != expected:
                raise ValueError("Invalid context evidence index.")
    files = _read(BUNDLE)
    data = json.loads(files[f"native/{kind}.json"])
    if kind != "search":
        data["results"] = json.loads(files[f"derived/{kind}.json"])
    return data


def _read(path):
    expected = {f"native/{k}.json" for k in RUNS} | {f"derived/{k}.json" for k in TABLES}
    if path.resolve() == BUNDLE.resolve() and sha256(path.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("The pinned context evidence digest changed.")
    with ZipFile(path) as bundle:
        if sorted(bundle.namelist()) != sorted([*expected, "manifest.json"]):
            raise ValueError("Unexpected context evidence inventory.")
        files = {name: bundle.read(name) for name in expected}
        if bundle.read("manifest.json") != _manifest(files):
            raise ValueError("Evidence member digest mismatch.")
    return files


def replay(path=BUNDLE, *, out=None):
    files = _read(path)
    # Derived tables never enter the evaluator. Compare bytes only after recomputation.
    result = reconstruct({k: json.loads(files[f"native/{k}.json"]) for k in RUNS})
    rebuilt = artifacts(result)
    for name, body in rebuilt.items():
        if files[f"derived/{name}.json"] != body:
            raise ValueError(f"Rebuilt {name} differ from the sealed evidence.")
    if out is not None:
        out.mkdir(exist_ok=False, parents=True)
        for name, body in rebuilt.items():
            (out / f"{name}.json").write_bytes(body)
    return result


def _load(path, name):
    with ZipFile(path) as z:
        if sorted(z.namelist()) != sorted([name, "sha256.txt"]):
            raise ValueError("Unexpected capture inventory.")
        body = z.read(name)
        if sha256(body).hexdigest().encode() != z.read("sha256.txt"):
            raise ValueError("Invalid capture digest.")
        return json.loads(body)


def seal(path, search, minimal):
    """Preserve native metadata. Never trust derived verdicts from a staging ZIP."""
    if path.exists() or path.suffix.lower() != ".zip":
        raise ValueError("Choose a fresh ZIP for the final evidence.")
    source = {"search": (component("search") if search.resolve() == search_study.BUNDLE.resolve()
                         else _load(search, "search.json")),
              "bounded": _load(proof._scope_path(minimal), "certificates.json"),
              "minimal": _load(minimal, "certificates.json")}
    staged = {k: encode(source[k].pop("results")) for k in ("bounded", "minimal")}
    files = {f"native/{k}.json": encode(v) for k, v in source.items()}
    result = reconstruct(source)
    derived = artifacts(result)
    if any(derived[k] != body for k, body in staged.items()):
        raise ValueError("The native proofs do not match these search inputs.")
    files.update({f"derived/{k}.json": body for k, body in derived.items()})
    files["manifest.json"] = _manifest(files)
    path.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=path.parent, prefix=".seal-") as root:
        candidate = Path(root) / "evidence.zip"
        with ZipFile(candidate, "w") as z:
            for name, body in sorted(files.items()):
                item = ZipInfo(name)  # fixed DOS epoch, no host timestamps or paths
                item.create_system = 3
                item.external_attr = 0o100644 << 16
                z.writestr(item, body, compress_type=ZIP_DEFLATED, compresslevel=9)
        replay(candidate)
        path.hardlink_to(candidate)
    return result


def capture(path):
    if path.exists() or path.suffix.lower() != ".zip":
        raise ValueError("Choose a fresh ZIP for the final evidence.")
    with TemporaryDirectory(prefix="dax-seal-") as root:
        search = Path(root) / "search.zip"
        minimal = Path(root) / "proof.zip"
        search_study.capture(search)
        proof.capture(minimal, search_path=search)
        return seal(path, search, minimal)


def show(data):
    rows = data["quadrants"]
    print("Recomputed all five artifacts byte for byte.")
    print("Group / formulas /", " / ".join(STATES))
    for group in ("draft", "control", "reference"):
        group_rows = [row for row in rows if row["group"] == group]
        print(group, len(group_rows), *(sum(row[k] for row in group_rows) for k in STATES))
    print("Logical probes / endpoint / strategy / k=5 / All / mean QFC / median QFC")
    for row in data["report"]["summary"]:
        if row["group"] == "draft" and row["unit"] == "probes":
            print(row["mode"], row["strategy"], next(c["mean"] for c in row["curve"] if c["budget"] == 5),
                  row["reachable"], row["mean_qfc"], row["median_qfc"])
    print(len(data["report"]["traces"]), "paired trajectories.")
    proof.show(data["verification"])
