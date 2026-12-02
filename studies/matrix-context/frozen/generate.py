"""Rebuild the four prospectively fixed task-07 inputs without running a candidate."""
import argparse
from datetime import date, timedelta
from pathlib import Path
from random import Random
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
sys.path.insert(0, str(HERE.parents[2] / "src"))

from daxlab import input_hash
from ledger import json_text
from ledger_model import lock, make_case, template
from matrix import archived_candidate
from pilot import new_directory, write_json


SEED = 20261202
BASELINE = "c5651b753d1a89ed456286da5cc7a56595be0b2e"
ENGINE_VERSION = "17.0.83.18"

# (store, day offset, units of revenue, units of cost). Each row's two amounts
# share a seeded multiplier so its prescribed sign or zero survives generation.
DESIGNS = {
    "weights": {
        "title": "不等收入的三个营业日",
        "purpose": "同店三天有保本、盈利和亏损；盈利日的收入超过其余两天之和。",
        "start": "2024-03-06", "months": ["2024-03"],
        "sales": [("槐街", 0, 2, 2), ("槐街", 0, 4, 4), ("槐街", 4, 70, 28),
                  ("槐街", 11, 8, 10)],
    },
    "zero-cost": {
        "title": "零收入仍有成本的门店",
        "purpose": "一家门店两天均有费用而无收入；另一家包含保本日和同日两笔盈利销售。",
        "start": "2024-06-09", "months": ["2024-06"],
        "sales": [("仓前", 0, 0, 9), ("仓前", 3, 0, 4), ("沿河", 0, 10, 10),
                  ("沿河", 2, 28, 14), ("沿河", 2, 14, 7)],
    },
    "cross-store": {
        "title": "跨月经营的三家门店",
        "purpose": "三店共享一个营业日，并在月界两侧部分重合；不同店的毛利率有正有负。",
        "start": "2024-10-28", "months": ["2024-10", "2024-11"],
        "sales": [("西仓", 0, 24, 18), ("青石", 0, 12, 15), ("书街", 0, 30, 30),
                  ("西仓", 6, 75, 30), ("青石", 6, 15, 4), ("书街", 10, 18, 9),
                  ("书街", 10, 22, 11)],
    },
    "sparse": {
        "title": "中间整月没有交易的门店日历",
        "purpose": "两家出现过的门店分布在二月和四月，整个三月没有交易；无交易店日只登记覆盖范围。",
        "start": "2025-02-02", "months": ["2025-02", "2025-03", "2025-04"],
        "sales": [("湾口", 0, 15, 15), ("桥头", 5, 10, 13), ("湾口", 62, 48, 12)],
    },
}


def documents():
    result = {}
    ledgers = []
    for index, (name, design) in enumerate(DESIGNS.items(), 1):
        local_seed = SEED + index
        rng = Random(local_seed)
        start = date.fromisoformat(design["start"]) + timedelta(days=int(rng.random() * 3))
        draft = template("07")
        draft["title"] = design["title"]
        draft["author"] = {"name": "程序生成的合成账本", "origin": "tool", "seen": "yes", "share": True}
        draft["scopes"] = [
            {"id": month, "month": month, "store": None,
             "expect": {"kind": "unanswered", "value": None, "reason": ""}}
            for month in design["months"]
        ]
        rows = draft["tables"]["Sales"]
        for line, (store, offset, revenue, cost) in enumerate(design["sales"], 1):
            multiplier = 2 + int(rng.random() * 7)
            rows.append({"LineID": 1000 * index + line, "SaleDate": (start + timedelta(days=offset)).isoformat(),
                         "Store": store, "Revenue": revenue * multiplier, "Cost": cost * multiplier})
        envelope = lock(draft)
        relative = f"inputs/{name}.json"
        result[relative] = envelope
        case = make_case(draft)
        days = len(case["tables"]["D"])
        stores = len({row["Store"] for row in rows})
        occupied = len({(row["Store"], row["SaleDate"]) for row in rows})
        domain = {"transactions": len(rows), "stores": stores, "calendar_days": days,
                  "occupied_store_days": occupied, "no_transaction_store_days": stores * days - occupied,
                  "expected_cells": occupied + stores + 1}
        ledgers.append({"id": name, "title": design["title"], "purpose": design["purpose"],
                        "seed": local_seed, "input": relative, "input_sha256": input_hash(envelope),
                        "lock_sha256": envelope["history"][-1]["digest"],
                        "sales_sha256": input_hash(rows), "domain": domain})
    models = {}
    for model in ("qwen", "phi"):
        source = archived_candidate(model)
        models[model] = {key: source[key] for key in ("source", "raw_sha256", "expression_sha256")}
    result["protocol.json"] = {
        "format": "dax-matrix-frozen/1", "task": "07", "baseline_commit": BASELINE,
        "engine_version": ENGINE_VERSION, "seed": SEED,
        "generation": "按表中次序用主种子加 1 至 4 分别初始化 random.Random。首个 random() 平移起始日 0 至 2 天；"
                      "依次用余下的 random() 为每行收入和成本取同一整数倍数 2 至 8。门店、日期间隔及金额模板固定。",
        "hashing": "input_sha256 和 sales_sha256 使用 daxlab.input_hash 对 JSON 规范化后计算 SHA-256。"
                   "lock_sha256 为 ledger_model.lock 封装的最新修订摘要。公式的两个摘要分别取原文和实际执行表达式。",
        "axes": ["fact", "dimension"], "views": ["scalar", "matrix"], "models": models, "ledgers": ledgers,
        "domain_rule": "逐本计入有交易的门店日、每个已出现在交易中的门店小计和一格总计。"
                       "不在交易中出现的门店没有维表记录。已有门店在日期表内的无交易日单列为覆盖排除。",
    }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    operation = parser.add_mutually_exclusive_group(required=True)
    operation.add_argument("--out", type=Path, help="Write protocol.json and inputs/ in a new directory.")
    operation.add_argument("--check", action="store_true", help="Rebuild and compare the committed inputs.")
    args = parser.parse_args()
    files = documents()
    if args.check:
        for name, data in files.items():
            if (HERE / name).read_text(encoding="utf-8") != json_text(data):
                raise ValueError(f"Generated content differs from the frozen file {name}")
        print("Verified four locked ledgers and protocol.json.")
    else:
        with new_directory(args.out) as stage:
            (stage / "inputs").mkdir()
            for name, data in files.items():
                write_json(stage / name, data)


if __name__ == "__main__":
    main()
