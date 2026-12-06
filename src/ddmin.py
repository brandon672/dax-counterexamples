"""Deterministic delta debugging of an ordered set of row IDs.

The batch callback evaluates remaining rows, in the order supplied, and returns one
dictionary per candidate. Only a literal Boolean "matches" can preserve the failure.
Exceptions abort the search. Both strategies certify their final result by testing
each possible single deletion from that same final ledger.
"""

from copy import deepcopy
from math import isfinite
from time import perf_counter


def _partitions(rows, count):
    width, extra = divmod(len(rows), count)
    start = 0
    for i in range(count):
        end = start + width + (i < extra)
        yield start, end
        start = end


def reduce_rows(row_ids, evaluate, *, method="ddmin"):
    """Return the full search, evaluator receipts, single-deletion proof and timings."""
    if method not in ("ddmin", "linear"):
        raise ValueError("Unknown row reduction method.")
    initial = tuple(row_ids)
    if any(type(row) not in (int, str) for row in initial) or len(set(initial)) != len(initial):
        raise ValueError("Row IDs must be unique strings or integers.")
    started = perf_counter()
    cache = {}
    evaluations = []
    rounds = []
    batch_seconds = []
    current = initial

    def trial(phase, candidates, *, granularity=None):
        """Log the batch, evaluate fresh candidates, and choose the first matching subset."""
        fresh = list(dict.fromkeys(rows for rows in candidates if rows not in cache))
        if fresh:
            before = perf_counter()
            verdicts = list(evaluate([list(rows) for rows in fresh]))
            batch_seconds.append(perf_counter() - before)
            if len(verdicts) != len(fresh):
                raise ValueError("The evaluator must return one verdict per candidate.")
            for rows, verdict in zip(fresh, verdicts):
                if not isinstance(verdict, dict) or type(verdict.get("matches")) is not bool:
                    raise ValueError("A candidate verdict must include a Boolean 'matches'.")
                index = len(evaluations)
                cache[rows] = index
                evaluations.append({"id": index, "remaining": list(rows), "verdict": deepcopy(verdict)})
        fresh_set = set(fresh)
        attempts = []
        winner = None
        for rows in candidates:
            index = cache[rows]
            hit = evaluations[index]["verdict"]["matches"]
            attempts.append({"remaining": list(rows), "evaluation": index, "matches": hit,
                             "cached": rows not in fresh_set})
            fresh_set.discard(rows)
            if hit and winner is None:
                winner = rows
        rounds.append({"phase": phase, "current": list(current), "granularity": granularity,
                       "candidates": attempts, "accepted": cache[winner] if winner is not None else None})
        return winner

    if trial("initial", [initial]) is None:
        raise ValueError("The original ledger does not satisfy the failure predicate.")

    granularity = 2
    while True:
        if method == "ddmin" and len(current) >= 2:
            intervals = list(_partitions(current, granularity))
            # Try the parts themselves before testing deletions of whole parts.
            winner = trial("subset", [current[a:b] for a, b in intervals], granularity=granularity)
            if winner is not None:
                current = winner
                granularity = 2
                continue
            winner = trial("complement", [current[:a] + current[b:] for a, b in intervals],
                           granularity=granularity)
            if winner is not None:
                current = winner
                granularity = max(2, granularity - 1)
                continue
            if granularity < len(current):
                granularity = min(len(current), 2 * granularity)
                continue
        elif method == "linear":
            # Revisit rows which had to be kept before a later successful deletion.
            before = current
            for row in before:
                candidate = tuple(x for x in current if x != row)
                if trial("row", [candidate]) is not None:
                    current = candidate
            if before != current:
                continue

        deletions = [current[:i] + current[i + 1:] for i in range(len(current))]
        winner = trial("certify", deletions)
        if winner is None:
            break
        # Also handles a single remaining row when the empty ledger still fails.
        current = winner
        granularity = 2

    certificate = [{"removed": row, "remaining": attempt["remaining"], "evaluation": attempt["evaluation"],
                    "matches": attempt["matches"]}
                   for row, attempt in zip(current, rounds[-1]["candidates"])]
    logical = sum(len(turn["candidates"]) for turn in rounds)
    return {"method": method, "initial": list(initial), "minimal": list(current), "one_minimal": True,
            "rounds": rounds, "certificate": certificate, "evaluations": evaluations,
            "metrics": {"logical_requests": logical, "unique_evaluations": len(evaluations),
                        "cache_hits": logical - len(evaluations), "evaluator_batches": len(batch_seconds),
                        "batch_seconds": batch_seconds, "elapsed_seconds": perf_counter() - started}}


def replay_rows(record):
    """Reproduce each search decision and the proof using only the recorded verdicts."""
    try:
        archived = {tuple(item["remaining"]): item["verdict"] for item in record["evaluations"]}
        replay = reduce_rows(record["initial"], lambda batch: [archived[tuple(rows)] for rows in batch],
                             method=record["method"])
        expected_metrics = dict(record["metrics"])
        batch_times = expected_metrics.pop("batch_seconds")
        elapsed = expected_metrics.pop("elapsed_seconds")
        if (len(batch_times) != expected_metrics["evaluator_batches"]
                or any(type(t) not in (int, float) or not isfinite(t) or t < 0
                       for t in [elapsed, *batch_times])
                or sum(batch_times) > elapsed + 1e-8):
            raise ValueError("Invalid reduction timings.")
        replay_metrics = dict(replay.pop("metrics"))
        del replay_metrics["batch_seconds"], replay_metrics["elapsed_seconds"]
        if (replay_metrics != expected_metrics or
                replay != {key: value for key, value in record.items() if key != "metrics"}):
            raise ValueError("The archived reduction does not match its replay.")
    except (KeyError, TypeError, IndexError) as exc:
        raise ValueError("Incomplete reduction record.") from exc
    return True
