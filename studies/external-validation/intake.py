"""EXT-1 curator boundary. Parse only the pinned schema in memory, never refresh a model."""
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha1, sha256
import json
from pathlib import Path
import re
import sys
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, build_opener

import registration as reg
import model_fidelity
import pbi_import as pbi
from request_identity import input_hash

REGISTRATION = "2c9b2e936f198be67a3d0aeb2f97e07cf78a50dcdf0de8e1ae34e5bef85236cc"
VERSION = "17.0.83.18"


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def check():
    lock = reg.check()
    if lock["bundle_sha256"] != REGISTRATION or sys.version_info[:3] != (3, 14, 7):
        raise ValueError("Registration or interpreter mismatch.")
    return lock


def next_source(records):
    """An unresolved or pending family occupies its place. Never top up based on low yield."""
    rows = reg.sources()
    if len(records) > len(rows):
        raise ValueError("Unexpected source count.")
    available = 5
    for source, record in zip(rows, records):
        if not available or source["id"] != record["id"]:
            raise ValueError("Source outside the preregistered queue.")
        if record["disposition"] not in {"empty", "no_projection", "disqualified"}:
            available -= 1
    return rows[len(records)] if available and len(records) < len(rows) else None


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def read_pinned(source, filename):
    if source not in reg.sources() or filename not in ("LICENSE", source["path"]):
        raise ValueError("Not a registered public path.")
    url = f"https://raw.githubusercontent.com/{source['repo']}/{source['revision']}/{quote(filename)}"
    with build_opener(NoRedirect).open(url, timeout=45) as stream:
        data = stream.read(64 * 1024 * 1024 + 1)
    if not data or len(data) > 64 * 1024 * 1024 or data.startswith(b"version https://git-lfs"):
        raise ValueError("Missing, oversized or unresolved source. Quarantine.")
    return data


def blob(data):
    return sha1(b"blob %d\0" % len(data) + data).hexdigest()


def reason(issue):
    # Messages can contain names or portions of unsupported expressions.
    code = issue.partition(":")[0]
    if "Need a shared fact" in issue:
        return "no_shared_axes"
    if "Ambiguous axes" in issue:
        return "ambiguous_axes"
    return code if re.fullmatch("[a-z_]{1,50}", code) else "other_projection_limit"


def skeleton(doc):
    """Give tables and columns local ordinals. No partition, expression or record is retained."""
    lookup, tables = {}, []
    for i, table in enumerate(doc["tables"]):
        cols = table.get("columns", [])
        lookup[table["name"].casefold()] = i, {c["name"].casefold(): j for j, c in enumerate(cols)}
        kind = ("automatic" if table["name"].casefold().startswith(pbi._AUTO_DATE) else
                "calculation_group" if "calculationGroup" in table else
                "calculated" if pbi._calculated(table) else "physical")
        types = [pbi._kind(c) for c in cols]
        tables.append(dict(kind=kind, columns=[v if v in pbi._TYPES or v in ("boolean", "binary") else
                                              "other" for v in types],
                           calculated_columns=sum("expression" in c or c.get("type") == "calculated"
                                                  for c in cols),
                           measures=len(table.get("measures", []))))
    links = []
    for link in doc.get("relationships", []):
        def endpoint(side):
            i, cols = lookup.get(link.get(side + "Table", "").casefold(), (None, {}))
            return [i, cols.get(link.get(side + "Column", "").casefold())]
        links.append(dict(start=endpoint("from"), end=endpoint("to"),
                          active=link.get("isActive", True) is True,
                          many_to_one=pbi._many_to_one(link),
                          both=link.get("crossFilteringBehavior") == "bothDirections"))
    return dict(tables=tables, relationships=links)


def profile(data, source):
    """Frozen target projections only. A generic schema never qualifies a measure."""
    row = dict(id=source["id"], bytes=len(data), sha256=sha256(data).hexdigest(), blob=blob(data),
               disposition="pending", schema=None, total=None, scanned=None, projected=None,
               extracted=None, reasons={}, measures=[])
    if len(data) > pbi.MAX_MODEL_BYTES:
        return dict(row, disposition="disqualified", limit="file_size")
    try:
        doc, _ = pbi._read(data, source["path"], catalog_only=True)
    except ValueError:
        return dict(row, disposition="unreadable", limit="metadata_reader")
    row["total"] = sum(len(t.get("measures", [])) for t in doc["tables"])
    row["schema"] = skeleton(doc)
    graph = model_fidelity.import_model(data, source["path"])
    counts = graph["fidelity"]
    if counts["total"] != row["total"]:
        raise ValueError("Census mismatch.")
    row.update(extracted=counts["extracted"], scanned=counts["parsed"],
               projected=counts["reconstructable"])
    homes = {t["name"]: i for i, t in enumerate(doc["tables"])}
    reasons = Counter()
    for i, node in enumerate(graph["measures"]):
        codes = sorted({reason(s) for s in node["issues"]})
        reasons.update(codes)
        supported = node["schema"] is not None
        if bool(codes) == supported:
            raise ValueError("Missing or inconsistent eligibility reasons.")
        row["measures"].append(dict(id=f"{source['id']}-{i+1:04d}", home=homes[node["table"]],
                                    scanned=node["parsed"], dependencies=len(node["dependencies"]),
                                    direct=len(node["direct"]), issues=codes, projected=supported))
    row["reasons"] = dict(sorted(reasons.items()))
    if row["total"] == 0:
        row["disposition"] = "empty"
    elif row["projected"] == 0:
        row["disposition"] = "no_projection"
    return row


def verify_chain(records, start):
    prior = start
    for i, item in enumerate(records):
        source = next_source(records[:i])
        if (not source or source["id"] != item["id"] or item["previous"] != prior
                or item["source"] != source or item["registration"] != REGISTRATION
                or item["digest"] != input_hash({k: v for k, v in item.items() if k != "digest"})):
            raise ValueError("Unexpected or modified intake record.")
        prior = item["digest"]
    return prior


def collect_one(folder, start, clearance, *, read=read_pinned):
    """Curator approves a revision after reviewing its path-specific terms and provenance."""
    check()
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    prior = [json.loads(p.read_bytes()) for p in sorted(folder.glob("S??.json"))]
    previous = verify_chain(prior, start)
    source = next_source(prior)
    if not source or clearance["id"] != source["id"] or clearance["revision"] != source["revision"]:
        raise ValueError("Wrong source for this step.")
    if not clearance.get("scope") or clearance["license_blob"] != source["license_blob"]:
        raise ValueError("Record the license and directory review.")
    license_data = read(source, "LICENSE")
    if blob(license_data) != source["license_blob"]:
        raise ValueError("License hash mismatch.")
    data = read(source, source["path"])
    if clearance.get("model_blob") and blob(data) != clearance["model_blob"]:
        raise ValueError("Model hash mismatch.")
    result = dict(profile(data, source), source=source, previous=previous, registration=REGISTRATION,
                  clearance=clearance, acquired=now(), license_sha256=sha256(license_data).hexdigest())
    result["digest"] = input_hash(result)
    target = folder / (source["id"] + ".json")
    with target.open("x", encoding="utf8", newline="\n") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
        f.write("\n")
    return result
