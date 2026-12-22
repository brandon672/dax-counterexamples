"""Public projection of the four executable Qwen drafts, separate from the main panel.

Each entry binds the original generation and synthetic proof hashes. Its grouped
screen receipt comes from Tabular. The synthetic outputs were also re-evaluated
against the frozen initial and 1-minimal projections before sealing this file.
"""
from types import SimpleNamespace

import cegis_repair as protocol


PIN = "eb02747ecacde80b9bf9a3ae5c0f3ef53498a4e72180a2e3cb069c2a9fd6ce86"
TASKS = ("02", "03", "07", "09")


def _target(tid, tables, view):
    """Project only these four public business definitions onto synthetic views."""
    entities, days = view["entities"], view["dates"]
    if tid == "02":
        return sum(r["Amount"] for r in tables["Payments"]
                   if r["Entity"] in entities and r["ReceiptDate"] in days)
    if tid == "03":
        return len({r["CustomerID"] for r in tables["Sales"] if r["Entity"] in entities
                    and r["SaleDate"] in days and r["Status"] == "Paid" and r["CustomerID"] is not None})
    if tid == "07":
        previous = {r["Buyer"] for r in tables["Sales"] if r["SaleDate"] < min(days)}
        return len(previous & {r["Buyer"] for r in tables["Sales"]
                               if r["Store"] in entities and r["SaleDate"] in days})
    if tid == "09":
        end = max(days)
        return len({r["OrderID"] for r in tables["Orders"] if r["Store"] in entities
                    and r["Opened"] <= end and (r["Delivered"] is None or end < r["Delivered"])})
    raise ValueError("Unsupported public Qwen task.")


def jobs():
    """Read the public input projections without constructing benchmark tasks."""
    public = protocol.pinned(protocol.HERE / "cegis-screens.json", protocol.SCREEN_PIN)
    requests = protocol.pinned(protocol.HERE.parent / "repair/requests.json", protocol.REQUEST_PIN)["jobs"]
    data = protocol.pinned(protocol.HERE / "cegis-qwen.json", PIN)
    result = {}
    for tid in TASKS:
        entry = data[tid]
        task = public["tasks"][tid]
        source = next(v["request"] for k, v in requests.items() if k.endswith(f"/{tid}/A"))
        prompt = source["input"].split("\n\nRevise your previous expression once.")[0]
        if protocol.digest(prompt) != entry["prompt_sha256"]:
            raise ValueError("Qwen prompt does not match the shared business specification.")
        grid = task["screen"]
        coords, targets = protocol._screen(task, dict(selected_entities=grid["entities"],
                                                      selected_dates=grid["dates"], errors=[]))
        for (entity, day), target in zip(coords, targets.values(), strict=True):
            view = dict(entities=[entity] if entity else grid["entities"], dates=[day] if day else grid["dates"])
            if _target(tid, grid["tables"], view) != target:
                raise ValueError("Public target conflicts with the screening grid.")
        job = dict(task=task, prompt=prompt, original=entry["expression"], coords=coords,
                   model=protocol.LOCAL, cases={}, targets=targets)
        screen = SimpleNamespace(evaluate=lambda _, receipt=entry["screen"]: receipt)
        actual = protocol._public_values(job, job["original"], screen)
        sources = ("pool", "bounded") if tid in ("03", "07") else ("pool",)
        for source in sources:
            for form in ("initial", "case"):
                item = entry["witnesses"][source][form]
                name, case = f"{source}.{form}", item["context"]
                job["cases"][name] = case
                for side, value in zip(protocol.sides(case), item["actual"], strict=True):
                    key = f"{name}.{side}"
                    tables = case.get("right_tables", case["tables"]) if side == "right" else case["tables"]
                    targets[key] = _target(tid, tables, case[side])
                    actual[key] = value
        job["initial"] = actual
        result[f"qwen-coder-7b/{tid}"] = job
    return result
