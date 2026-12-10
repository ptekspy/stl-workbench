"""Targeted PII checks for files outside .git, including embedded model metadata.

This is a backstop for the original-asset workflow, not a universal PII detector.
It does not infer whether arbitrary prose contains a person's name.
"""

import json
import os
import re
import struct
import zipfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = {
    "email address": re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.I),
    "personal filesystem path": re.compile(r"(?:[A-Z]:[\\/](?:Users|Documents and Settings)[\\/][^\\/\s]+|/(?:home|Users)/[^/\s]+)", re.I),
    "personal model metadata": re.compile(r"(?:\"(?:author|creator|artist|email|owner|username)\"\s*:\s*\"[^\"]+\"|<metadata[^>]+name=[\"'](?:author|creator|designer)[\"'][^>]*>\s*[^<\s])", re.I),
}


def payloads(path):
    data = path.read_bytes()
    label = path.relative_to(ROOT).as_posix()
    if path.suffix.lower() == ".png":
        # Compressed pixels are not text; scanning them creates accidental
        # email matches. Inspect textual chunks instead. Pixels need review.
        cursor = 8
        while cursor+12 <= len(data):
            length = struct.unpack_from(">I", data, cursor)[0]
            kind = data[cursor+4:cursor+8]
            content = data[cursor+8:cursor+8+length]
            if kind in {b"tEXt", b"iTXt", b"eXIf"}:
                yield label + " image metadata", content
            elif kind == b"zTXt":
                key, compressed = content.split(b"\0", 1)
                yield label + " image metadata", key + b" " + zlib.decompress(compressed[1:])
            cursor += length+12
    elif path.suffix.lower() == ".3mf":
        with zipfile.ZipFile(path) as package:
            if package.comment:
                yield path.name + " archive comment", package.comment
            for member in package.infolist():
                yield path.name + " member name", member.filename.encode()
                yield path.name + " member comment", member.comment
                yield path.name + " / " + member.filename, package.read(member)
    elif path.suffix.lower() == ".glb":
        length, kind = struct.unpack_from("<II", data, 12)
        if kind == 0x4E4F534A:
            yield path.name + " JSON", data[20:20+length]
    elif path.suffix.lower() == ".stl" and len(data) >= 84 and 84 + struct.unpack_from("<I", data, 80)[0]*50 == len(data):
        yield label + " binary STL header", data[:80]
    else:
        yield label, data


def check():
    issues = []
    count = 0
    account = os.environ.get("USERNAME") or os.environ.get("USER")
    account_pattern = re.compile(r"(?<![\w-])" + re.escape(account) + r"(?![\w-])", re.I) if account and len(account) >= 4 else None
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or ".git" in path.relative_to(ROOT).parts:
            continue
        count += 1
        for label, data in payloads(path):
            text = data.decode("utf-8", errors="ignore")
            for kind, pattern in PATTERNS.items():
                if pattern.search(text):
                    issues.append((label, kind))
            if account_pattern and account_pattern.search(text):
                issues.append((label, "current account identifier"))
    for path in (ROOT / "models" / "step").glob("*.step"):
        if not re.search(r"FILE_NAME\('workbench_fixture','[^']+',\(''\),\(''\),", path.read_text(encoding="ascii")):
            issues.append((path.name, "STEP author/organisation fields are not blank"))
    manifest = json.loads((ROOT / "models" / "manifest.json").read_text(encoding="utf-8"))
    for model in manifest["models"]:
        if model["license"] != "CC0-1.0" or model["source"] != "../tools/generate_models.py":
            issues.append((model["path"], "unexpected fixture provenance"))
    for label, kind in sorted(set(issues)):
        print(f"CHECK FAILED: {label}: {kind}")
    if issues:
        raise SystemExit(1)
    print(f"Privacy checks passed for {count} files outside .git, including model metadata and archive contents.")
    print("No personal names are supplied to the original geometry generator. Arbitrary future content still needs review.")


if __name__ == "__main__":
    check()
