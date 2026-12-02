"""Select consented pilot submissions from the organizer's private intake register."""
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import re

from ledger_model import loads, validate_lock


HEADER = (
    "参与者代号", "题号", "首次收到时间及所在时区", "首次提交根摘要", "主分析使用的锁定版本摘要",
    "填写来源", "独立作答自报", "填写前样例接触", "两题揭示前确认", "录入方式",
    "研究使用同意", "许可公开原账本", "最终展示内容确认", "入组类别或原因", "后续修订摘要",
)
ORIGINS = {
    "external": "external", "外部": "external", "外部填写者": "external",
    "project": "project", "项目": "project", "项目成员": "project", "项目自编": "project",
    "tool": "tool", "工具": "tool", "工具生成": "tool",
    "unspecified": "unspecified", "未说明": "unspecified", "未知": "unspecified", "": "unspecified",
}
ENTRY_MODES = {
    "本人填写": "direct", "direct": "direct", "本人核对代录": "confirmed_transcription",
    "confirmed_transcription": "confirmed_transcription",
}
HASH = re.compile(r"[0-9a-f]{64}")


def _choice(value, column):
    word = value.casefold()
    if column == "填写前样例接触":
        if word in ("已看过", "看过", "已接触"):
            return True
        if word in ("未看过", "没看过", "未接触"):
            return False
    if word in ("是", "yes"):
        return True
    if word in ("否", "no"):
        return False
    if word in ("", "未知", "不确定", "不明", "unknown"):
        return None
    raise ValueError(f"Unknown value {value!r} for {column!r}. Use yes, no or unknown.")


def _digest(value):
    if not HASH.fullmatch(value):
        raise ValueError("A revision digest must contain 64 lowercase hexadecimal characters.")
    return value


def _row(fields, number):
    participant = fields["参与者代号"]
    task = fields["题号"]
    if not participant or any(ord(char) < 32 for char in participant):
        raise ValueError("Enter a participant code on one line.")
    if task not in ("05", "07"):
        raise ValueError("Choose task 05 or 07.")
    try:
        received = datetime.fromisoformat(fields["首次收到时间及所在时区"].replace("Z", "+00:00"))
        if received.tzinfo is None:
            raise ValueError
        received = received.astimezone(timezone.utc).isoformat()
    except (ValueError, OverflowError) as error:
        raise ValueError("The receipt time must include an ISO date, time and UTC offset, for example 2026-12-01T09:00:00+08:00.") from error
    raw_origin = fields["填写来源"].casefold()
    if raw_origin not in ORIGINS:
        raise ValueError("Set the ledger origin to external, project, tool or unspecified.")
    consent = _choice(fields["研究使用同意"], "研究使用同意")
    root, pinned = fields["首次提交根摘要"], fields["主分析使用的锁定版本摘要"]
    if consent is True:
        _digest(root)
        _digest(pinned)
    later = fields["后续修订摘要"]
    return {
        "row_number": number, "participant": participant, "task": task, "received_utc": received,
        "root_digest": root, "digest": pinned, "origin": ORIGINS[raw_origin],
        "independent": _choice(fields["独立作答自报"], "独立作答自报"),
        "seen": _choice(fields["填写前样例接触"], "填写前样例接触"),
        "before_reveal": _choice(fields["两题揭示前确认"], "两题揭示前确认"),
        "entry_mode": fields["录入方式"], "research_consent": consent,
        "public_ledger": _choice(fields["许可公开原账本"], "许可公开原账本") is True,
        "display_confirmed": _choice(fields["最终展示内容确认"], "最终展示内容确认") is True,
        "organizer_note": fields["入组类别或原因"],
        "registered_later_digests": [_digest(token) for token in re.split(r"[,，;；、\s]+", later) if token],
        "later_digests": [], "group": "excluded", "reason": "",
    }


def _read_rows(csv_path):
    rows = []
    with csv_path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        try:
            if tuple(reader.fieldnames or ()) != HEADER:
                raise ValueError("The intake register header must contain the 15 INTAKE.csv column names in their original order.")
            for fields in reader:
                if None in fields or None in fields.values():
                    raise ValueError("The field count in an intake row differs from its header.")
                rows.append(_row({k: v.strip() for k, v in fields.items()}, reader.line_num))
        except csv.Error as error:
            raise ValueError(f"Malformed intake CSV: {error}") from error
        except ValueError as error:
            raise ValueError(f"Intake row {reader.line_num}: {error}") from error
    return rows


def _read_frozen(row, locks_dir, snapshots):
    """Merge compatible registered histories. A shorter root file may precede the freeze."""
    pinned, root = row["digest"], row["root_digest"]
    longest = []
    chain = None
    for digest in dict.fromkeys((pinned, root, *row["registered_later_digests"])):
        file = locks_dir / f"{digest}.json"
        if not file.is_file():
            continue
        if file.resolve().parent != locks_dir.resolve():
            raise ValueError("The ledger file must be inside the specified directory.")
        envelope = loads(file.read_text(encoding="utf-8-sig"))
        validate_lock(envelope)
        history = envelope["history"]
        ids = [entry["digest"] for entry in history]
        if ids[0] != root or digest not in ids or history[0]["draft"]["task"] != row["task"]:
            raise ValueError("The ledger's root digest, filename digest or task ID differs from the intake register.")
        common = min(len(longest), len(ids))
        if longest[:common] != ids[:common]:
            raise ValueError("Two ledger files for this intake row have conflicting revision histories.")
        if len(ids) > len(longest):
            longest, chain = ids, envelope
        if snapshots is not None:
            snapshots[file.name] = envelope
    if pinned not in longest:
        raise ValueError("No ledger contains the selected revision. Check the JSON files named after the root and frozen digests.")
    cutoff = longest.index(pinned) + 1
    row["later_digests"] = longest[cutoff:]
    if any(digest not in row["later_digests"] for digest in row["registered_later_digests"]):
        raise ValueError("A registered later revision is absent from the history following the frozen revision.")
    return {"format": chain["format"], "history": chain["history"][:cutoff]}


def _directive(row, group):
    return re.match(rf"^{group}(?:$|[：:])", row["organizer_note"]) is not None


def _classify(row, envelope):
    authors = [revision["draft"]["author"] for revision in envelope["history"]]
    author = authors[-1]
    row["ledger_origin"] = author["origin"]
    row["ledger_seen"] = author["seen"]
    row["ledger_share"] = author["share"]
    if row["origin"] in ("project", "tool") or any(a["origin"] in ("project", "tool") for a in authors):
        return "internal", "登记或冻结账本历史标为项目自编或工具生成，列入工程对照。"
    problems = []
    if row["origin"] != "external" or author["origin"] != "external":
        problems.append("外部来源未获登记与账本共同确认")
    if row["independent"] is not True:
        problems.append("未确认独立作答")
    if row["seen"] is not False or author["seen"] != "no" or any(a["seen"] == "yes" for a in authors):
        problems.append("填写前看过样例或既往接触未获确认")
    if row["before_reveal"] is not True:
        problems.append("两题揭示前确认不足")
    if row["entry_mode"] not in ENTRY_MODES:
        problems.append("未确认本人填写或本人核对代录")
    if _directive(row, "补充"):
        problems.append(row["organizer_note"])
    if problems:
        return "supplement", "；".join(problems) + "。"
    return "main", "独立外部作者，两题均在揭示前确认。"


def load_intake(csv_path: Path, locks_dir: Path, *, snapshot_dir: Path | None = None):
    """Return a private, deterministic audit plan and each selected lock's frozen prefix.

    An optional existing empty snapshot directory receives only the registered files
    read for consented, selected submissions, including their validated later history.
    """
    rows = _read_rows(Path(csv_path))
    snapshots = {} if snapshot_dir is not None else None
    if snapshot_dir is not None and (not snapshot_dir.is_dir() or any(snapshot_dir.iterdir())):
        raise ValueError("Use an empty directory for lock snapshots.")
    first_pair, first_root = {}, {}
    authors = {}
    selected = {}
    # A recorded refusal also protects the same submission under a different code.
    refusals = [r for r in rows if r["research_consent"] is False]
    refused_pairs = {(r["participant"], r["task"]) for r in refusals}
    refused_roots = {r["root_digest"] for r in refusals if r["root_digest"]}
    for row in sorted(rows, key=lambda r: (r["received_utc"], r["row_number"])):
        pair = (row["participant"], row["task"])
        root = row["root_digest"]
        earlier = first_pair.get(pair) or first_root.get(root)
        first_pair.setdefault(pair, row)
        if root:
            first_root.setdefault(root, row)
        if row["research_consent"] is not True or pair in refused_pairs or root in refused_roots:
            row["reason"] = "研究使用未获同意、同意不明或同一交件已有拒绝记录。"
        elif earlier is not None:
            row["group"] = "duplicate"
            row["first_row"] = earlier["row_number"]
            row["reason"] = f"同一人同一题或相同根摘要已在第 {earlier['row_number']} 行登记。"
        elif _directive(row, "排除"):
            row["reason"] = row["organizer_note"]
        else:
            try:
                envelope = _read_frozen(row, Path(locks_dir), snapshots)
            except (ValueError, OSError) as error:
                raise ValueError(f"Intake row {row['row_number']}: {error}") from error
            row["group"], row["reason"] = _classify(row, envelope)
            selected[pair] = row
            authors.setdefault(pair[0], {})[pair[1]] = envelope
    main = set()
    for (person, task), row in selected.items():
        if row["group"] != "main":
            continue
        mate = selected.get((person, "07" if task == "05" else "05"))
        if mate and mate["group"] == "main":
            main.add(person)
        else:
            row.update(group="supplement", reason="未收齐该作者两道符合主组条件的冻结账本。")
    if len(main) > 3:
        raise ValueError("More than three participants qualify for the main group. Check the intake order and mark the extra participants as supplemental or excluded using the register directives.")
    if snapshots is not None:
        for name, envelope in snapshots.items():
            (snapshot_dir / name).write_text(json.dumps(envelope, ensure_ascii=False, indent=2) + "\n",
                                             encoding="utf-8", newline="\n")
    return {"rows": rows}, authors
