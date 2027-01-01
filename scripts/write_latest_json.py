#!/usr/bin/env python3
"""Write the GitHub release update manifest used by the PC and Android apps."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(1024 * 256)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", required=True)
    parser.add_argument("--windows", required=True, type=Path)
    parser.add_argument("--android", required=True, type=Path)
    parser.add_argument("--windows-url", required=True)
    parser.add_argument("--android-url", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    payload = {
        "version": args.version,
        "windows": {
            "url": args.windows_url,
            "sha256": sha256_file(args.windows),
            "size": args.windows.stat().st_size,
        },
        "android": {
            "url": args.android_url,
            "sha256": sha256_file(args.android),
            "size": args.android.stat().st_size,
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(args.output)


if __name__ == "__main__":
    main()
