#!/usr/bin/env python3
"""LogPulse-AI entry point (stage 1: ingestion + intelligence on OpenStack Nova logs).

Usage:
    python main.py                                   # uses data/raw/OpenStack_2k.log
    python main.py --log data/raw/OpenStack_2k.log --window 1min
"""
import argparse
import json
from pathlib import Path

from ingestion.parser import parse_file
from ingestion.validator import render_quality, validate
from intelligence.exploration import explore
from intelligence.features import instance_features, window_features

ROOT = Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", default=str(ROOT / "data/raw/OpenStack_2k.log"))
    ap.add_argument("--window", default="1min")
    ap.add_argument("--processed", default=str(ROOT / "data/processed"))
    ap.add_argument("--results", default=str(ROOT / "data/results"))
    a = ap.parse_args()
    processed, results = Path(a.processed), Path(a.results)
    processed.mkdir(parents=True, exist_ok=True)
    results.mkdir(parents=True, exist_ok=True)

    # 1. ingestion: parse + normalize
    df = parse_file(Path(a.log)).sort_values(["timestamp", "line_no"]).reset_index(drop=True)
    df.to_csv(processed / "parsed_logs.csv", index=False)
    (df.groupby(["template_id", "template"]).size().reset_index(name="count")
       .sort_values("count", ascending=False).to_csv(processed / "templates.csv", index=False))

    # 2. intelligence: exploration + features
    report = explore(df)
    (results / "exploration_report.txt").write_text(report)
    print(report)
    wf = window_features(df, a.window)
    wf.to_csv(processed / "features_window.csv", index=False)
    inst = instance_features(df)
    inst.to_csv(processed / "features_instance.csv", index=False)
    print(f"\nWindow features: {wf.shape}   Instance features: {inst.shape}")

    # 3. data quality validation
    q = validate(df, inst)
    (results / "quality_report.json").write_text(json.dumps(q, indent=2, default=str))
    txt = render_quality(q)
    (results / "quality_report.txt").write_text(txt)
    print("\n" + txt)


if __name__ == "__main__":
    main()
