"""Evaluate all trained model artifacts."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
META = ROOT / "ml" / "models" / "metadata.json"


def main():
    if not META.exists():
        print("No metadata found. Run training scripts first.")
        return
    print(META.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
