"""Native discovery dispatch for a single sealed task. There is no answer-sheet argument."""
import intake
import design
import finite
import context_external
import shape_native
import probe_schema
from request_identity import input_hash


def plan(spec, include_finite):
    base = design.baseline(spec)
    pairs = design.matrix(spec, base)
    extra = finite.plan(spec) if include_finite else []
    fresh = [case for seed in (1730, 1731, 1732) for _, case in probe_schema.pool(spec, seed)] if extra else []
    return dict(base=base, pairs=pairs, finite=extra, extra_random=fresh)


def prepare(spec, schedule, expression, arm_bit):
    """Yield slot and input together so order, failure and charge can be reconstructed."""
    if arm_bit not in (0, 1):
        raise ValueError("Use the prespecified task hash bit.")
    base = schedule["base"]
    try:
        conditioned, _ = design.conditioned(spec, expression, base)
    except ValueError:
        conditioned = None

    def emit(first, second, slot):
        return (first, second) if (slot + arm_bit) % 2 == 0 else (second, first)

    for slot, i in enumerate(design.FIXED):
        a = (f"ordinary/{i}", base[i][1])
        b = (f"conditioned/{i}", conditioned[i][1] if conditioned else None)
        yield from emit(a, b, slot)
    for i, (a, b) in enumerate(schedule["pairs"]):
        yield from emit((f"control/{i}", a), (f"matrix/{i}", b), i)
    for i, (_, case) in enumerate(base):
        if i not in design.FIXED:
            yield f"ordinary/{i}", case
    for i, (a, b) in enumerate(zip(schedule["finite"], schedule["extra_random"], strict=True)):
        yield from emit((f"finite/{i}", a), (f"extra_random/{i}", b), i)


def observe_slot(spec, expression, case, evaluate):
    if case is None:
        return {"state": "conditioned_pool_unavailable"}
    method = shape_native.observe if "groups" in case else context_external.observe
    return method(spec, probe_schema.contract(spec), expression, case, evaluate)


def discovery(journal, locked, descriptor):
    """Only opaque, pre-cleared versions. The journal retains raw results separately."""
    if (locked.get("status") != "released_for_discovery" or
            locked.get("registration") != intake.REGISTRATION or not locked.get("review_lock") or
            not locked.get("census_lock") or not locked.get("catalog_lock")):
        raise ValueError("Incomplete intake and review locks.")
    if set(descriptor) != {"id", "schema", "expression", "arm_bit", "finite", "schedule_hash"}:
        raise ValueError("Unexpected discovery field.")
    key = descriptor["id"]
    if locked["targets"].get(key) != input_hash(descriptor):
        raise ValueError("Unregistered proposal or projection.")
    spec, expr = descriptor["schema"], descriptor["expression"]
    schedule = plan(spec, descriptor["finite"])
    if input_hash(schedule) != descriptor["schedule_hash"]:
        raise ValueError("The source-independent schedule changed.")
    for slot, case in prepare(spec, schedule, expr, descriptor["arm_bit"]):
        def evaluate(request):
            if request.get("reference") is not None or request.get("protocol") != 5:
                raise ValueError("Only candidate-only requests are allowed in discovery.")
            receipt = journal.native(key + "/" + slot, request)
            if receipt["result"]["version"] != intake.VERSION:
                raise ValueError("Native version changed.")
            return receipt
        yield slot, observe_slot(spec, expr, case, evaluate)
