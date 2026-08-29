"""Merge the UrduGuard (text) and VisGuard-Ur (image-sourced text) datasets
into a single combined corpus for the unified UrduGuard-LLM detector.

Both source projects already used the same labeling scheme
(label: benign/adversarial, category: benign/jailbreak/injection,
script: urdu_script/roman_urdu/english), so merging is a straight
concat + de-duplication on prompt text.

Usage:
    python3 train/build_dataset.py \
        --urduguard-csv /path/to/urdu_adversarial_dataset.csv \
        --visguard-csv  /path/to/visguard_ur_dataset.csv
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "data" / "combined_dataset.csv"

REQUIRED_COLS = ["text", "label", "category", "script"]


def load_and_normalize(path: Path, source: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    missing = [c for c in REQUIRED_COLS if c not in df.columns]
    if missing:
        raise ValueError(f"{path} is missing required columns: {missing}")
    df = df[REQUIRED_COLS].copy()
    df["source"] = source
    return df


def build(urduguard_csv: Path, visguard_csv: Path, out_path: Path) -> pd.DataFrame:
    ug = load_and_normalize(urduguard_csv, "urduguard")
    vg = load_and_normalize(visguard_csv, "visguard-ur")

    combined = pd.concat([ug, vg], ignore_index=True)

    # De-duplicate on normalized text so identical prompts that appear in both
    # projects (or across VisGuard-Ur's four visual variants of the same
    # underlying prompt) are not double-counted / don't leak across splits.
    combined["text_norm"] = combined["text"].astype(str).str.strip()
    before = len(combined)
    combined = combined.drop_duplicates(subset="text_norm").reset_index(drop=True)
    after = len(combined)
    combined = combined.drop(columns="text_norm")
    combined.insert(0, "id", [f"ug-llm-{i:04d}" for i in range(1, len(combined) + 1)])

    out_path.parent.mkdir(parents=True, exist_ok=True)
    combined.to_csv(out_path, index=False)

    print(f"UrduGuard rows:  {len(ug)}")
    print(f"VisGuard-Ur rows: {len(vg)}")
    print(f"Combined before de-dup: {before}")
    print(f"Combined after de-dup:  {after} (dropped {before - after} duplicate prompts)")
    print("\nLabel counts:\n", combined["label"].value_counts())
    print("\nCategory counts:\n", combined["category"].value_counts())
    print("\nScript counts:\n", combined["script"].value_counts())
    print(f"\nSaved combined dataset -> {out_path}")
    return combined


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--urduguard-csv", type=Path, required=True)
    parser.add_argument("--visguard-csv", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    build(args.urduguard_csv, args.visguard_csv, args.out)


if __name__ == "__main__":
    main()
