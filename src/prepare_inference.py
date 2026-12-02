"""Fetch publicly released, content-pinned inference assets into an external directory."""

import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import shutil
import time
from urllib.request import Request, urlopen
import zipfile

from lab_paths import ROOT, SOURCE_DIR


MANIFEST = json.loads((SOURCE_DIR / "inference_manifest.json").read_text(encoding="utf-8"))


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def runtime_root(arg):
    raw = arg or os.environ.get("DAXLAB_LLM_HOME")
    if not raw:
        raise ValueError("Specify --runtime-dir or set DAXLAB_LLM_HOME to an external directory")
    root = Path(raw).expanduser().resolve()
    if root.is_relative_to(ROOT):
        raise ValueError("Use a directory outside the repository for model weights and binaries")
    return root


def range_response(url, start, end):
    # Request unique signed URLs for each range, avoiding a stale intermediary redirect.
    query = f"?part={start}-{end}&request={time.time_ns()}"
    req = Request(url + query, headers={"Range": f"bytes={start}-{end}",
                                        "User-Agent": "DAXLab-reproducer/1.0"})
    return urlopen(req, timeout=85)


def read_part(url, path, start, end):
    size = end - start + 1
    if path.exists() and path.stat().st_size == size:
        return
    for attempt in range(5):
        try:
            with range_response(url, start, end) as response:
                header = response.headers.get("Content-Range", "")
                if response.status != 206 or not header.startswith(f"bytes {start}-{end}/"):
                    raise OSError(f"Server did not confirm requested range {start}-{end}: {header}")
                with path.with_suffix(".partial").open("wb") as target:
                    shutil.copyfileobj(response, target, 1024 * 1024)
            if path.with_suffix(".partial").stat().st_size != size:
                raise OSError("Incomplete download")
            path.with_suffix(".partial").replace(path)
            return
        except OSError:
            if attempt == 4:
                raise
            time.sleep(1 + attempt)


def download(root, name, url, expected_hash, size, workers):
    destination = root / name
    if destination.is_file() and file_hash(destination) == expected_hash:
        return destination
    parts = root / "download-parts" / expected_hash
    parts.mkdir(parents=True, exist_ok=True)
    stride = 16 * 1024 * 1024
    starts = list(range(0, size, stride))
    print(f"Downloading {name}: {size:,} bytes", flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        work = [pool.submit(read_part, url, parts / str(start), start, min(size - 1, start + stride - 1))
                for start in starts]
        for completed, task in enumerate(concurrent.futures.as_completed(work), 1):
            task.result()
            if completed % 16 == 0 or completed == len(starts):
                print(f"{name}: {completed}/{len(starts)} parts", flush=True)
    assembled = destination.with_name(destination.name + ".assembling")
    with assembled.open("wb") as out:
        for start in starts:
            with (parts / str(start)).open("rb") as source:
                shutil.copyfileobj(source, out, 1024 * 1024)
    if file_hash(assembled) != expected_hash:
        raise OSError(f"SHA-256 mismatch: {name}; inspect or clear {parts} before retrying.")
    assembled.replace(destination)
    for start in starts:
        (parts / str(start)).unlink()
    print(f"Verified {name}", flush=True)
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime-dir")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--asset", choices=["runtime", *MANIFEST["models"]], action="append")
    args = parser.parse_args()
    if not 1 <= args.workers <= 16:
        parser.error("--workers must be between 1 and 16")
    root = runtime_root(args.runtime_dir)
    root.mkdir(parents=True, exist_ok=True)
    for asset in args.asset or ["runtime", *MANIFEST["models"]]:
        if asset == "runtime":
            info = MANIFEST["runtime"]
            path = download(root, info["archive"], info["url"], info["sha256"], info["bytes"], args.workers)
            with zipfile.ZipFile(path) as archive:
                archive.extractall(root / info["tag"])
        else:
            spec = MANIFEST["models"][asset]
            url = f'https://huggingface.co/{spec["repo"]}/resolve/{spec["revision"]}/{spec["filename"]}'
            download(root, spec["filename"], url, spec["sha256"], spec["bytes"], args.workers)


if __name__ == "__main__":
    main()
