"""Resumable parallel download of the configured official Qwen model.

Useful on connections where Ollama's built-in transfer stalls. The manifest is
published only after verifying every layer against its official SHA-256 digest.
"""
import hashlib
import os
import json
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://registry.ollama.ai/v2/library/qwen2.5"
TAG = "3b-instruct-q4_K_M"
PRIMARY_CACHE = ROOT / "cache" / "wheels" / "qwen-parts"
CACHE = Path(os.environ.get("RECAP_QWEN_CACHE", str(PRIMARY_CACHE)))
BLOBS = ROOT / "models" / "ollama" / "blobs"


def curl(url, path, bounds=None):
    command = ["curl.exe", "-sS", "-L", "--fail", "--retry", "4",
               "--connect-timeout", "20", "--max-time", "90", "--speed-limit", "1024", "--speed-time", "20", "-o", str(path)]
    if bounds:
        start, end = bounds
        command += ["-r", f"{start}-{end}"]
        url += f"?part={start}-{end}&attempt={time.time_ns()}"
    subprocess.run([*command, url], check=True, timeout=500)


def digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    BLOBS.mkdir(parents=True, exist_ok=True)
    manifest_file = CACHE / "manifest.json"
    curl(f"{BASE}/manifests/{TAG}", manifest_file)
    manifest = json.loads(manifest_file.read_text())
    for layer in [manifest["config"], *manifest["layers"]]:
        sha = layer["digest"].split(":")[1]
        destination = BLOBS / f"sha256-{sha}"
        if destination.exists() and digest(destination) == sha:
            continue
        url = f"{BASE}/blobs/{layer['digest']}"
        size = layer["size"]
        temporary = destination.with_suffix(f".download-{os.getpid()}")
        if size < 1024 * 1024:
            curl(url, temporary)
        else:
            chunk_size = 1024 * 1024
            ranges = [(s, min(s + chunk_size, size) - 1) for s in range(0, size, chunk_size)]
            def part(bounds):
                start, end = bounds
                path = CACHE / f"{sha}-{start}.part"
                primary = PRIMARY_CACHE / path.name
                if primary != path and primary.exists() and primary.stat().st_size == end - start + 1:
                    return primary
                if not path.exists() or path.stat().st_size != end - start + 1:
                    curl(url, path, bounds)
                if path.stat().st_size != end - start + 1:
                    raise RuntimeError("Incorrect range size")
                return path
            workers = max(1, min(64, int(os.environ.get("RECAP_DOWNLOAD_WORKERS", "12"))))
            part_paths = {}
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = {pool.submit(part, bounds): bounds[0] for bounds in ranges}
                for index, future in enumerate(as_completed(futures), 1):
                    part_paths[futures[future]] = future.result()
                    print(f"Model chunks: {index}/{len(ranges)}", flush=True)
            with temporary.open("wb") as output:
                for start, _ in ranges:
                    with part_paths[start].open("rb") as handle:
                        shutil.copyfileobj(handle, output)
        if digest(temporary) != sha:
            raise RuntimeError(f"SHA-256 mismatch: {layer['digest']}")
        temporary.replace(destination)
    target = ROOT / "models/ollama/manifests/registry.ollama.ai/library/qwen2.5" / TAG
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(manifest_file, target)
    print(f"Verified model ready: qwen2.5:{TAG}", flush=True)


if __name__ == "__main__":
    main()
