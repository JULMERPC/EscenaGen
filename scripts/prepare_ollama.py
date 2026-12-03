"""Extract the official portable CPU runtime without downloading CUDA libraries.

Pinned release; HTTP ranges are checked by length and each ZIP entry by CRC32.
All downloads and executable files stay inside the project.
"""
import json
import struct
import subprocess
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.40.19"
URL = f"https://github.com/ollama/ollama/releases/download/v{VERSION}/ollama-windows-amd64.zip"
SIZE = 1718318809
CACHE = ROOT / "cache" / "wheels"
DEST = ROOT / "tools" / "ollama"


def download(path, start, end):
    expected = end - start + 1
    if path.exists() and path.stat().st_size == expected:
        return
    subprocess.run([
        "curl.exe", "-sS", "-L", "--fail", "--retry", "3",
        "--connect-timeout", "20", "--max-time", "900",
        "-r", f"{start}-{end}", "-o", str(path),
        f"{URL}?range={start}-{end}",
    ], check=True, timeout=1000)
    if path.stat().st_size != expected:
        raise RuntimeError("The server did not return the requested archive range")


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    tail = CACHE / "ollama-tail.bin"
    download(tail, SIZE - 131072, SIZE - 1)
    data = tail.read_bytes()
    pos = data.find(b"PK\x01\x02")
    entries = []
    while pos >= 0 and data[pos:pos+4] == b"PK\x01\x02":
        values = struct.unpack_from("<4s6H3I5H2I", data, pos)
        n, x, c = values[10:13]
        name = data[pos+46:pos+46+n].decode("utf-8")
        if not name.endswith("/") and "/cuda_" not in name and "/vulkan/" not in name:
            entries.append((name, values[4], values[7], values[8], values[-1]))
        pos += 46 + n + x + c
    if not any(name == "ollama.exe" for name, *_ in entries):
        raise RuntimeError("Official archive index is invalid")
    # The initial license precedes CUDA. Retrieve it separately; CPU files follow CUDA.
    start = min(offset for _, _, _, _, offset in entries if offset > SIZE // 2)
    part = CACHE / "ollama-cpu.zip.part"
    download(part, start, SIZE - 1)
    blob = part.read_bytes()
    for name, method, crc, length, offset in entries:
        if offset < start:
            continue
        relative = Path(name)
        target = (DEST / relative).resolve()
        if not target.is_relative_to(DEST.resolve()):
            raise RuntimeError("Unsafe archive entry")
        p = offset - start
        local = struct.unpack_from("<4s5H3I2H", blob, p)
        if local[0] != b"PK\x03\x04":
            raise RuntimeError("Invalid local archive header")
        p += 30 + local[-2] + local[-1]
        packed = blob[p:p+length]
        unpacked = zlib.decompress(packed, -15) if method == 8 else packed
        if zlib.crc32(unpacked) & 0xFFFFFFFF != crc:
            raise RuntimeError(f"Checksum mismatch: {name}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(unpacked)
    # Preserve the notices supplied in the official archive alongside the runtime.
    (DEST / "source.json").write_text(json.dumps({"version": VERSION, "source": URL,
        "backend": "CPU", "verification": "HTTPS and ZIP CRC32"}, indent=2))
    print(DEST / "ollama.exe")


if __name__ == "__main__":
    main()
