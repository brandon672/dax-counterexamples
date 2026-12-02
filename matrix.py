"""Compare a margin measure in grouped and scalar contexts on a locked ledger."""
import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

from benchdata.catalog import public_specs
from daxlab import input_hash, run_engine
from experiment import ARTIFACTS, checked_generations, expression, public_jobs
from ledger import read_file
from matrix_queries import build_request
from matrix_score import evaluate, render_markdown
from matrix_view import render
from pilot import new_directory, write_json


FORMAT = "dax-matrix-archive/1"
MODELS = {"qwen": "initial-qwen-coder-7b-07", "phi": "initial-phi4-mini-07"}
AXES = ("fact", "dimension")
SOURCES = ("lock", "candidate", "request", "native")


def candidate_input(raw, source):
    measure = expression(raw)
    if not measure:
        raise ValueError("请提供一条可提取的 DAX 度量值表达式。")
    return {"source": source, "raw": raw, "raw_sha256": sha256(raw.encode("utf-8")).hexdigest(),
            "expression": measure, "expression_sha256": sha256(measure.encode("utf-8")).hexdigest()}


def archived_candidate(model):
    records = checked_generations(read_file(ARTIFACTS / "generations.json"), public_jobs(public_specs()))
    record = next(g for g in records if g["id"] == MODELS[model])
    return candidate_input(record["raw"], record["id"])


def build(envelope, candidate, axes, output, *, prior=None):
    request = build_request(envelope, candidate["expression"], axes)
    with new_directory(output) as stage:
        if prior is None:
            native = run_engine(request)
        else:
            if request != prior["request"]:
                raise ValueError("当前账本、公式和查询生成器无法重建归档请求。")
            native = prior["native"]
        review = evaluate(request, native)
        review["source"] = candidate["source"]
        review["expression_sha256"] = candidate["expression_sha256"]
        documents = {"lock": envelope, "candidate": candidate, "request": request, "native": native}
        manifest = {"format": FORMAT, "axes": axes,
                    "sha256": {name: input_hash(value) for name, value in documents.items()}}
        for name, value in {**documents, "manifest": manifest, "evaluation": review}.items():
            write_json(stage / f"{name}.json", value)
        (stage / "report.md").write_text(render_markdown(review), encoding="utf-8", newline="\n")
        (stage / "report.html").write_text(render(review, envelope, candidate), encoding="utf-8", newline="\n")
    return review


def replay(archive, output):
    manifest = read_file(archive / "manifest.json")
    if not isinstance(manifest, dict) or manifest.get("format") != FORMAT:
        raise ValueError("无法识别矩阵复核归档。")
    axes = manifest.get("axes")
    if axes not in ([AXES[0]], [AXES[1]], list(AXES)):
        raise ValueError("归档的日期轴清单无效。")
    docs = {name: read_file(archive / f"{name}.json") for name in SOURCES}
    if manifest.get("sha256") != {name: input_hash(doc) for name, doc in docs.items()}:
        raise ValueError("账本、公式、查询或原生记录与归档清单摘要不一致。")
    candidate = docs["candidate"]
    if not isinstance(candidate, dict) or not isinstance(candidate.get("raw"), str):
        raise ValueError("归档缺少有效的候选公式。")
    source = candidate.get("source")
    if source == "user":
        rebuilt = candidate_input(candidate["raw"], source)
    else:
        model = next((k for k, ident in MODELS.items() if ident == source), None)
        if model is None:
            raise ValueError("归档的模型初稿来源无法识别。")
        rebuilt = archived_candidate(model)
    if rebuilt != candidate or not isinstance(docs["native"], dict):
        raise ValueError("归档的模型初稿、表达式或原生记录无效。")
    return build(docs["lock"], rebuilt, axes, output, prior=docs)


def main(argv=None):
    parser = argparse.ArgumentParser(description="在自己的账本上比较矩阵和单格中的毛利率公式")
    subs = parser.add_subparsers(dest="command", required=True)
    live = subs.add_parser("run", help="执行两种查询并保存可回放的本地归档")
    live.add_argument("lock", type=Path, help="第 07 题锁定 JSON")
    choice = live.add_mutually_exclusive_group(required=True)
    choice.add_argument("--formula", type=Path, help="UTF-8 编码的 DAX 度量值文件")
    choice.add_argument("--model", choices=MODELS, help="使用已有的第 07 题模型初稿")
    live.add_argument("--axis", choices=(*AXES, "both"), default="both",
                      help="fact 销售日期，dimension 日期表，both 同时比较（默认）")
    offline = subs.add_parser("replay", help="仅使用归档和 Python 重建报告")
    offline.add_argument("archive", type=Path)
    for cmd in (live, offline):
        cmd.add_argument("--out", type=Path, required=True, help="新的输出目录")
    args = parser.parse_args(argv)
    if args.command == "run":
        candidate = (candidate_input(args.formula.read_bytes().decode("utf-8-sig"), "user")
                     if args.formula is not None else archived_candidate(args.model))
        axes = list(AXES) if args.axis == "both" else [args.axis]
        review = build(read_file(args.lock), candidate, axes, args.out)
    else:
        review = replay(args.archive, args.out)
    for axis, views in review["axes"].items():
        for view in ("matrix", "scalar"):
            counts = views[view]["summary"]
            result = f"通过 {counts['passed']} / {counts['scored']}" if counts["scored"] else "无可评分格"
            print(f"{axis} {view} {result}，应有坐标 {counts['expected_cells']}")
    print((args.out / "report.html").resolve())
    print((args.out / "report.md").resolve())


if __name__ == "__main__":
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except (ValueError, KeyError, OSError, RecursionError, subprocess.SubprocessError) as exc:
        print(f"矩阵复核失败：{exc}", file=sys.stderr)
        sys.exit(2)
