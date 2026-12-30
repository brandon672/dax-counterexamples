"""Verify the local registration or print a deterministic, offline cost sheet.

No collection mode. The dry run accepts no files, user expressions or model identifiers.
"""
import argparse
import csv
from hashlib import sha256
import json
from math import sqrt
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
# The condition sampler is loaded lazily during rehearsal.
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
import design
import finite
from context_axioms import IDLE, ADD
import probe_schema
from request_identity import input_hash


BASE = "5ab2397265fdf2796c6b0586e6a713505b9a3ba4"
LOCKED = ("protocol.md", "sources.csv", "sources.md", "registration.py", "design.py", "finite.py",
          "dry-run.json")
MODULES = """condition_pool context_axioms context_external context_native context_policy context_risk
context_search dax_conditions dax_input measure_graph model_audit model_fidelity pbi_import pointwise
probe_schema probe_quality shape_cases shape_native minimize_native matrix_queries minimize_cases
request_identity daxlab context_reduce ddmin ledger_model lab_paths inference matrix_score""".split()


def sources():
    with (HERE / "sources.csv").open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    if (len({s["repo"].split("/")[0].lower() for s in rows}) != 8
            or len({s["family"] for s in rows}) != 8 or len(rows) != 8):
        raise ValueError("Eight distinct candidate families expected.")
    for i, s in enumerate(rows, 1):
        if (s["id"] != f"S{i:02}" or s["tier"] != ("priority" if i <= 5 else "reserve")
                or not all(re.fullmatch("[a-f0-9]{40}", s[k]) for k in ("revision", "license_blob"))
                or s["spdx"] not in {"MIT", "Apache-2.0"} or not s["path"].endswith((".pbit", ".bim"))):
            raise ValueError("Invalid candidate metadata.")
    return rows


def digest(path):
    return sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def fingerprint(commit):
    if not re.fullmatch("[a-f0-9]{40}", commit):
        raise ValueError("Record the full evaluator commit.")
    files = [HERE / f for f in LOCKED] + [ROOT / "src" / f"{m}.py" for m in MODULES]
    files += [ROOT / "src/inference_manifest.json", *sorted((ROOT / "src/engine").glob("*.ps1"))]
    checks = {f.relative_to(ROOT).as_posix(): digest(f) for f in files}
    record = dict(format="external-validation-v1", status="local-pre-outcome", base=BASE,
                  evaluator_commit=commit, protocol_sha256=digest(HERE / "protocol.md"),
                  checks=checks)
    return dict(record, bundle_sha256=input_hash(record))


def budget(tasks, historical, mutations, finite_formulas):
    if (not 0 <= tasks <= 40 or not 0 <= historical <= tasks or not 0 <= mutations <= tasks
            or not 0 <= finite_formulas <= min(20, 2 * tasks + historical + mutations)):
        raise ValueError("Outside the registered cap.")
    formulas = tasks * 2 + historical + mutations
    calls = dict(ordinary=72 * formulas, conditioned=12 * formulas,
                 scalar_matches=6 * formulas, matrix=6 * formulas,
                 blind_checks=12 * (tasks + formulas), confirmation=2 * formulas,
                 finite=216 * finite_formulas, extra_random=216 * finite_formulas)
    total = sum(calls.values())
    # A maximum of one infrastructure retry per original call and a global
    # five-percent retry allowance. No extra draw is permitted for generation.
    maximum = total + total // 20
    return dict(tasks=tasks, formulas=formulas, historical=historical, mutations=mutations,
                finite_formulas=finite_formulas, native=calls, requests=total,
                max_attempts=maximum, max_query_batches=7 * maximum,
                hours_at_0_1_and_0_5_s=[round(total * t / 3600, 2) for t in (0.1, 0.5)],
                hours_stress_1s=round(maximum / 3600, 2),
                receipt_MiB_at_10_and_32_KiB=[round(maximum * s / 1024, 1) for s in (10, 32)],
                local_generations=tasks, input_tokens_cap=3072 * tasks, output_tokens_cap=1024 * tasks,
                generation_minutes_at_20_and_120_s=[round(tasks * t / 60, 2) for t in (20, 120)],
                api_requests=0, api_usd_cap=0)


def precision(n, clusters, rho):
    # Planning scale only. This is not a confidence interval on clustered outcomes.
    z = 1.95996398454
    effective = n / (1 + (n / clusters - 1) * rho)
    return dict(tasks=n, families=clusters, assumed_icc=rho, effective_n=round(effective, 2),
                half_width_pp=round(50 * z / sqrt(effective + z * z), 2),
                zero_event_upper_percent=round(100 * (1 - 0.05 ** (1 / n)), 2) if not rho else None)


def toy():
    return dict(schema={"E": {"Entity": "string"}, "D": {"Date": "dateTime"},
                        "F": {"K": "int64", "Site": "string", "Day": "dateTime", "X": "int64"}},
                measure_table="F", keys={"F": "K"}, axioms=[IDLE, ADD],
                query_axioms=["grouping_invariance", "subtotal_consistency"],
                relationships=[dict(fromTable="F", fromColumn=key, toTable=dim, toColumn=field)
                               for key, dim, field in (("Site", "E", "Entity"), ("Day", "D", "Date"))])


def rehearsal():
    spec = toy()
    expr = 'CALCULATE(SUM(F[X]), F[X] > 17)'
    base = design.baseline(spec)
    aware, analysis = design.conditioned(spec, expr, base)
    pairs = design.matrix(spec, base)
    domain = finite.plan(spec)
    # Synthetic zeros exercise the scheduling interface, not a DAX result.
    observed = []
    for _, case in base:
        sides = ("a", "b", "union") if "union" in case else ("left", "right")
        cells = []
        for side in sides:
            visible = probe_schema.visible(spec, case["tables"], case[side])
            cells.append(dict(actual=0, error=False, visible_rows=visible["F"], visible_by_table=visible))
        observed.append(dict(cells=cells))
    visits = list(design.orders(spec, expr, base, observed))
    if (len(visits) != 80 or any(sorted(order) != list(range(72)) for _, _, order in visits)
            or len(pairs) != 6 or len(domain) != 216 or base == aware or not analysis["atoms"]):
        raise ValueError("Dry plan failed its invariants.")
    return dict(ordinary_slots=len(base), conditioned_slots=len(design.FIXED), matched_slots=len(pairs),
                policy_permutations=len(visits), finite_slots=len(domain))


def dry_run():
    return dict(mode="design only", sample_model_reads=0, native_calls=0, model_calls=0,
                verified_historical_faults=0, registered_sources=len(sources()),
                toy_rehearsal=rehearsal(),
                precision=[precision(n, k, rho) for n, k in ((10, 5), (20, 5), (30, 3), (40, 5), (50, 5))
                           for rho in (0, 0.10, 0.25)],
                plans=dict(small=budget(20, 0, 20, 0), target=budget(40, 0, 40, 0),
                           target_with_finite=budget(40, 0, 40, 15), ceiling=budget(40, 40, 40, 20)))


def check():
    expected = json.loads((HERE / "freeze.json").read_bytes())
    if expected != fingerprint(expected["evaluator_commit"]):
        raise ValueError("The registered code, protocol or budget changed. Use the locked revision.")
    if dry_run() != json.loads((HERE / "dry-run.json").read_bytes()):
        raise ValueError("Budget table disagrees with the registered inputs.")
    return expected


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_mutually_exclusive_group(required=True)
    modes.add_argument("--dry-run", action="store_true")
    modes.add_argument("--check", action="store_true")
    if cli.parse_args().dry_run:
        print(json.dumps(dry_run(), indent=2))
    else:
        lock = check()
        print("Verified local preregistration", lock["bundle_sha256"])
        print("Evaluator", lock["evaluator_commit"], "Protocol", lock["protocol_sha256"])
        print("Dry run only. No external models, native engine or model services were used.")
