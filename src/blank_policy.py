"""Eligibility for a narrowly scoped DAX empty-result repair on the frozen contracts."""
import re

from experiment import equal


DEVELOPMENT = frozenset({"base", "dev", "probe"})
ZERO_CLAUSE = re.compile(r"(?:^|[。，；,;\n])\s*空集显示\s*0\s*(?=[。；;\n]|$)")
BLANK_CLAUSE = re.compile(r"返回\s*`?BLANK\s*\(\s*\)\s*`?", re.IGNORECASE)


def classify_policy(prompt):
    """Recognize the explicit display clauses in the published Chinese task contracts."""
    zero = bool(ZERO_CLAUSE.search(prompt))
    blank = bool(BLANK_CLAUSE.search(prompt))
    if zero and not blank:
        return "explicit_zero"
    if blank and not zero:
        return "preserve_blank"
    return "unspecified"


def make_patch(expression):
    if not isinstance(expression, str) or not expression.strip():
        raise ValueError("A nonempty DAX expression is required.")
    # Closing on a new line keeps a trailing DAX line comment inside the expression.
    return "COALESCE((\n" + expression + "\n), 0)"


REASONS = {
    "policy_unspecified": "公开题面没有唯一明确的空集显示约定，需要业务方决定。",
    "preserve_blank": "公开题面要求在指定情形下返回 BLANK，保留原表达式。",
    "execution_error": "开发检查中有执行或提取错误，先处理公式本身的错误。",
    "mixed_failure": "开发检查还存在其他数值差异，只调整空白显示无法解释这些差异。",
    "no_blank_mismatch": "开发检查中没有发现期望为 0、实得为 BLANK 的差异。",
    "no_nonzero_control": "缺少至少一个应为非零且已算对的开发检查。",
    "eligible": "开发检查中所有差异均为应得 0、实得 BLANK，并且存在已算对的非零对照。",
}


def development_evidence(task, checks):
    """Evaluate the frozen development criteria without consulting the task wording."""
    grid = {(c["id"], s["id"], c["split"]) for c in task["cases"] if c["split"] in DEVELOPMENT for s in c["scopes"]}
    inventory = [(c["case"], c["scope"], c["split"]) for c in checks]
    if not grid or len(inventory) != len(grid) or set(inventory) != grid:
        raise ValueError("Expected each development cell exactly once, without held-out or challenge data.")
    for cell in checks:
        if cell["state"] not in {"pass", "mismatch", "error"}:
            raise ValueError("Unknown observation state.")
        if cell["state"] != "error" and (cell["state"] == "pass") != equal(cell["expected"], cell["actual"]):
            raise ValueError("Observation state conflicts with its values.")
    failures = [c for c in checks if c["state"] == "mismatch"]
    blanks = [c for c in failures if type(c["expected"]) in (int, float) and c["expected"] == 0 and c["actual"] is None]
    nonzero = sum(c["state"] == "pass" and type(c["expected"]) in (int, float) and c["expected"] != 0
                  for c in checks)
    if any(c["state"] == "error" for c in checks):
        reason = "execution_error"
    elif len(failures) != len(blanks):
        reason = "mixed_failure"
    elif not blanks:
        reason = "no_blank_mismatch"
    elif not nonzero:
        reason = "no_nonzero_control"
    else:
        reason = "eligible"
    return {"reason_code": reason, "evidence_count": len(blanks), "nonzero_controls": nonzero}


def apply_contract(prompt, evidence):
    policy = classify_policy(prompt)
    reasons = {"unspecified": "policy_unspecified", "preserve_blank": "preserve_blank"}
    reason = reasons.get(policy, evidence["reason_code"])
    return {"policy": policy, "status": "suggest" if reason == "eligible" else "abstain",
            "reason_code": reason, "reason": REASONS[reason], "evidence_count": evidence["evidence_count"],
            "nonzero_controls": evidence["nonzero_controls"]}


def decide(task, checks):
    """Decide using the task wording and all and only the declared development cells."""
    return apply_contract(task["prompt"], development_evidence(task, checks))


def suggestion_message(report):
    """English explanation of a recorded empty-result repair decision."""
    if report["status"] == "verified":
        return "The revised measure passed all checks on the original, transfer, and challenge ledgers. Every changed value went from BLANK to the required 0."
    if report["status"] == "withheld":
        return "The revised measure failed the verification criteria. See the verification counts below."
    reasons = {
        "policy_unspecified": "The task leaves the empty-result display unspecified. A reporting decision is required.",
        "preserve_blank": "This task requires BLANK in the specified cases.",
        "execution_error": "The development checks found an execution or extraction error. Fix the measure before testing a display change.",
        "mixed_failure": "Other numeric mismatches remain in the development checks.",
        "no_blank_mismatch": "No development check returned BLANK where the task requires 0.",
        "no_nonzero_control": "The development checks contain no correctly computed nonzero control.",
    }
    return reasons.get(report.get("decision", {}).get("reason_code"), "No repair qualified on the development checks.")
