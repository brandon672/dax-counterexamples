"""Fixture-free equivalent of the benchmark's frozen daxlab.input_hash.

The cross-model freeze pins daxlab.py byte for byte. Importing it during
public repair would load task fixtures before the selection lock.
"""
import hashlib
import json


def input_hash(request):
    encoded = json.dumps(request, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()
