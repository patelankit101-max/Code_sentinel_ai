#!/usr/bin/env python3
"""
CodeSentinel AI - CLI entry point

Usage:
    python3 main.py <project_path> [--apply] [--out report.json]

    --apply   Write mechanically-safe fixes directly into the original
              project files (in addition to always writing a
              <project>_repaired/ copy). Without this flag, originals are
              never touched.
    --out     Path to write the JSON report (default: prints to stdout).
"""
import argparse
import json
import sys

from codesentinel.orchestrator import run_pipeline


def main():
    parser = argparse.ArgumentParser(description="CodeSentinel AI - autonomous code debugging pipeline")
    parser.add_argument("project_path", help="Path to the project folder to scan")
    parser.add_argument("--apply", action="store_true", help="Apply safe fixes in-place to the original files")
    parser.add_argument("--out", help="Write JSON report to this file instead of stdout")
    args = parser.parse_args()

    try:
        report = run_pipeline(args.project_path, write_in_place=args.apply)
    except FileNotFoundError as e:
        print(json.dumps({"status": "ERROR", "error": str(e)}, indent=2))
        sys.exit(1)

    text = json.dumps(report, indent=2, default=str)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"Report written to {args.out}")
        print(f"Status: {report['status']}  |  Health score: {report['health_score']}/100  "
              f"|  Issues: {report['issues_found']} found, {report['issues_fixed']} auto-fixed")
    else:
        print(text)


if __name__ == "__main__":
    main()
