"""Replay the EXT-1 intake file by file. Offline by default, no DAX or model inference."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE / "intake.zip"
SEAL = HERE / "intake.sha256"
START = "47a620570c006d8106d3902525858683466baeb1"
REG = "2c9b2e936f198be67a3d0aeb2f97e07cf78a50dcdf0de8e1ae34e5bef85236cc"
TAIL = "6c92de2c7d3d559957be10d322cb2a763b90a69532c6dddf112b77b565b7e545"
FILES = ("sources.csv", "sources.md", "protocol.md", "registration.py", "design.py", "finite.py",
         "freeze.json", "dry-run.json", "intake.py", "capture.py", "attempts.py", "census.py")
SOURCES = tuple(f"S{i:02}" for i in range(1, 9))
RECEIPTS = tuple(s + ".json" for s in SOURCES) + ("chain.json",)


def require(flag, why):
    if not flag:
        raise ValueError("EXT-1: " + why)


def digest(data):
    return sha256(data).hexdigest()


def identity(value):
    return digest(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode())


def encode(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode()


def sheet(rows):
    out = StringIO()
    writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode()


def unchain(record, prior):
    body = {k: v for k, v in record.items() if k != "digest"}
    require(record["previous"] == prior and identity(body) == record["digest"], "chain mismatch")
    return record["digest"]


def derive(payload):
    reg = json.loads(payload["freeze.json"])
    require(identity({k: v for k, v in reg.items() if k != "bundle_sha256"}) == REG == reg["bundle_sha256"],
            "registration mismatch")
    for name in FILES:
        key = "studies/external-validation/" + name
        if key in reg["checks"]:
            require(digest(payload[name]) == reg["checks"][key], "registered artifact changed")
    registry = list(csv.DictReader(StringIO(payload["sources.csv"].decode())))
    require([s["id"] for s in registry] == list(SOURCES), "source register order")
    previous, left = START, 5
    records, summary, inventory, singles, occurrences = [], [], [], Counter(), Counter()
    for source in registry:
        sid = source["id"]
        rec = json.loads(payload[sid + ".json"])
        require(left > 0 and rec["registration"] == REG and rec["source"] == source and rec["id"] == sid,
                "source outside intake queue")
        previous = unchain(rec, previous)
        clearance = rec["clearance"]
        require(clearance["revision"] == source["revision"] and clearance["license_blob"] == source["license_blob"]
                and clearance["model_blob"] == rec["blob"] and clearance["id"] == sid, "source identity")
        tables, links = (rec["schema"][k] for k in ("tables", "relationships"))
        measures = rec["measures"]
        require(rec["total"] == sum(t["measures"] for t in tables) == len(measures), "missing definitions")
        require(rec["scanned"] == sum(m["scanned"] for m in measures) == rec["extracted"], "scan mismatch")
        require(rec["projected"] == sum(m["projected"] for m in measures) == 0,
                "unexpected nonempty roster, stop before analysis")
        require(rec["disposition"] == ("no_projection" if measures else "empty"), "wrong disposition")
        left -= int(bool(rec["projected"]))
        homes, blockers = Counter(), Counter()
        for i, m in enumerate(measures):
            issues = m["issues"]
            require(m["id"] == f"{sid}-{i+1:04d}" and issues and issues == sorted(set(issues))
                    and 0 <= m["home"] < len(tables), "unexplained or invalid exclusion")
            homes[m["home"]] += 1
            blockers.update(issues)
            if len(issues) == 1:
                singles.update(issues)
            inventory.append(dict(source=sid, version=source["revision"], target=m["id"], home=m["home"],
                                  direct=m["direct"], dependencies=m["dependencies"], reasons="|".join(issues),
                                  origin="source metadata", review="structural exclusion", assigned_stratum="NA"))
        require(dict(blockers) == rec["reasons"] and
                all(homes[i] == t["measures"] for i, t in enumerate(tables)), "reasons or measure homes")
        occurrences.update(blockers)
        for link in links:
            for t, c in (link["start"], link["end"]):
                require(0 <= t < len(tables) and 0 <= c < len(tables[t]["columns"]), "invalid schema endpoint")
        physical = [t for t in tables if t["kind"] != "automatic"]
        edges = [l for l in links if all(tables[l[k][0]]["kind"] != "automatic" for k in ("start", "end"))]
        summary.append(dict(source=sid, family=source["family"], domain=source["domain"], license=source["spdx"],
                            sha256=rec["sha256"], tables=len(physical), auto_calendars=len(tables)-len(physical),
                            columns=sum(len(t["columns"]) for t in physical), relationships=len(edges),
                            active=sum(e["active"] for e in edges), both_directions=sum(e["both"] for e in edges),
                            total=rec["total"], extracted=rec["extracted"], scanned=rec["scanned"],
                            projected=rec["projected"], with_dependencies=sum(bool(m["dependencies"]) for m in measures),
                            overlapping_flags=sum(len(m["issues"]) > 1 for m in measures),
                            status=rec["disposition"], review="structural only"))
        records.append(rec)
    chain = json.loads(payload["chain.json"])
    require(chain[0]["sources"] == [rec["digest"] for rec in records], "intake lock mismatch")
    for label, stage in zip(("structural_census", "empty_sampling_frame", "not_started"), chain, strict=True):
        require(stage["stage"] == label, "unexpected stage")
        previous = unchain(stage, previous)
    require(previous == TAIL and not chain[1]["eligible"] and not chain[2]["versions"], "locked roster changed")
    reasons = [dict(reason=k, flagged=n, sole_flag=singles[k],
                    families=sum(k in r["reasons"] for r in records)) for k, n in sorted(occurrences.items())]
    omissions = [dict(omitted=s["source"], remaining=len(inventory)-s["total"], reconstructed=0,
                      fraction=0.0) for s in summary]
    # No finite population of tested versions exists. In particular, there
    # is no experiment with zero false alarms or all misses.
    result = dict(status="stopped_at_structural_eligibility", definitions=len(inventory),
                  files=len(records), nonempty=sum(bool(x["total"]) for x in summary),
                  projected=0, multiple_blockers=len(inventory)-sum(singles.values()),
                  with_dependencies=sum(s["with_dependencies"] for s in summary),
                  registered_tasks=0, adjudicated=0, attempted={k: 0 for k in "ABCD"},
                  formal_native_requests=0, model_generations=0, retries=0, paid_usd=0,
                  unestimable={k: None for k in (
                      "execution_rate", "input_coverage", "defect_recall", "strict_unique", "false_alarm_rate",
                      "fault_categories", "first_hit", "normalized_area", "misses", "shrink_ratio",
                      "proof_cost", "residual_family_mean", "primary_hypothesis")},
                  leave_one_source_out=omissions)
    curves = [dict(policy=method, detector=d, k=k, evaluated=0, detection="NA", mean_qfc="NA", median_qfc="NA")
              for method in ("random", "round_robin", "static_ast", "adaptive") for d in ("P", "F", "PF")
              for k in (1, 2, 3, 5, 8, 12, 20, 72)]
    output = {"sources-summary.csv": sheet(summary), "excluded.csv": sheet(inventory),
              "blockers.csv": sheet(reasons), "results.json": encode(result), "budget-grid.csv": sheet(curves)}
    for item in ("responses", "native-receipts", "trajectories", "witnesses", "deletion-proofs"):
        output[item + ".json"] = encode(dict(state="not_reached", records=[]))
    return output


def files_from(folder):
    return {**{k: (HERE / k).read_bytes().replace(b"\r\n", b"\n") for k in FILES},
            **{k: (folder / k).read_bytes() for k in RECEIPTS}}


def build(destination, folder):
    payload = files_from(folder)
    payload.update(derive(payload))
    payload["manifest.json"] = encode({k: digest(v) for k, v in payload.items()})
    with ZipFile(destination, "x", compression=ZIP_DEFLATED) as archive:
        for key in sorted(payload):
            entry = ZipInfo(key, date_time=(1980, 1, 1, 0, 0, 0))
            entry.compress_type = ZIP_DEFLATED
            archive.writestr(entry, payload[key])
    print(digest(destination.read_bytes()), destination.name)


def independent_count(data, name):
    """Independently count object arrays without resolving or evaluating any expression."""
    from io import BytesIO
    if name.lower().endswith(".pbit"):
        with ZipFile(BytesIO(data)) as z:
            raw = z.read("DataModelSchema")
    else:
        raw = data
    obj = json.loads(raw)
    for key in ("createOrReplace", "create", "database", "model"):
        if key in obj:
            obj = obj[key]
    return [len(t.get("measures", [])) for t in obj["tables"]]


def reacquire(payload):
    # Network is opt-in. Recheck existing intake identities, with no replacement sources.
    import intake
    intake.check()
    for sid in SOURCES:
        rec = json.loads(payload[sid + ".json"])
        source = rec["source"]
        license_data = intake.read_pinned(source, "LICENSE")
        require(digest(license_data) == rec["license_sha256"] and
                intake.blob(license_data) == source["license_blob"], "license mismatch")
        data = intake.read_pinned(source, source["path"])
        require(digest(data) == rec["sha256"], "model content changed")
        counts = independent_count(data, source["path"])
        require(counts == [t["measures"] for t in rec["schema"]["tables"]], "raw count mismatch")
        new = intake.profile(data, source)
        require(new == {k: rec[k] for k in new}, "projection or metadata drift")
        print(sid, len(counts), "tables including auto dates,", sum(counts), "definitions, identical profile")


def verify(payload):
    manifest = json.loads(payload["manifest.json"])
    require(manifest == {k: digest(v) for k, v in payload.items() if k != "manifest.json"}, "member digest")
    output = derive(payload)
    require(set(payload) == set(FILES) | set(RECEIPTS) | set(output) | {"manifest.json"}, "unexpected member")
    require(all(payload[k] == v for k, v in output.items()), "derived table drift")
    return json.loads(output["results.json"])


def load():
    with ZipFile(ARCHIVE) as archive:
        require(len(set(archive.namelist())) == len(archive.namelist()), "duplicate member")
        require(sum(m.file_size for m in archive.infolist()) < 4_000_000, "archive size")
        return {k: archive.read(k) for k in archive.namelist()}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    options = cli.add_mutually_exclusive_group(required=True)
    options.add_argument("--check", action="store_true", help="Offline verification of sealed intake records")
    options.add_argument("--refetch", action="store_true", help="Also re-read only the eight public pins")
    args = cli.parse_args()
    if ARCHIVE.exists():
        require(digest(ARCHIVE.read_bytes()) == SEAL.read_text("ascii").split()[0], "archive digest")
        payload = load()
        for name in FILES:
            require(payload[name] == (HERE / name).read_bytes().replace(b"\r\n", b"\n"), "file drift " + name)
        import registration
        registration.check()
    else:
        # An extracted artifact can replay the public summary without Git, Tabular or the main tree.
        require(not args.refetch, "Refetch requires the full pinned checkout.")
        manifest = json.loads((HERE / "manifest.json").read_bytes())
        require(all(Path(k).name == k and "/" not in k and "\\" not in k for k in manifest), "invalid member")
        payload = {k: (HERE / k).read_bytes() for k in [*manifest, "manifest.json"]}
    summary = verify(payload)
    print("EXT-1 structural census:", summary["files"], "sources,", summary["definitions"],
          "definitions,", summary["projected"], "projections. Detector results are NA.")
    if args.refetch:
        reacquire(payload)


if __name__ == "__main__":
    main()
