"""Canonical request identity shared by the native worker and offline studies.

Keep this module independent of task definitions and ledger fixtures.
"""
import hashlib
import json


def input_hash(request):
    encoded = json.dumps(request, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()
