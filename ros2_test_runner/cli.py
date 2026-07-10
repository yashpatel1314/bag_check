"""Command line interface for the ROS 2 node test runner.

Usage:
    ros2-test-runner spec.yaml                   # launch nodes, record, assert
    ros2-test-runner spec.yaml --bag DIR          # assert against an existing bag
    ros2-test-runner spec.yaml --upload URL       # also push bag+report to bag_check
"""

from __future__ import annotations

import argparse
import io
import json
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from bag_analyzer import analyze_bag, prepare_bag_dir
from ros2_test_runner.assertions import TestReport, evaluate_spec
from ros2_test_runner.report import print_report, write_json, write_junit
from ros2_test_runner.spec import SpecError, load_spec


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="ros2-test-runner",
        description="Run assertion specs against live ROS 2 nodes or recorded bags.",
    )
    parser.add_argument("spec", type=Path, help="YAML test spec")
    parser.add_argument(
        "--bag", type=Path, default=None,
        help="Skip launching/recording; evaluate assertions against this bag "
             "(directory, .zip, or .db3)",
    )
    parser.add_argument(
        "--output-dir", type=Path, default=None,
        help="Directory for logs, the recording, and reports "
             "(default: test_results/<spec name>_<timestamp>)",
    )
    parser.add_argument(
        "--upload", metavar="URL", default=None,
        help="bag_check server base URL; uploads the bag and test report",
    )
    args = parser.parse_args(argv)

    try:
        spec = load_spec(args.spec)
    except SpecError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in spec.name)
    output_dir = args.output_dir or Path("test_results") / f"{safe_name}_{stamp}"
    output_dir.mkdir(parents=True, exist_ok=True)

    try:
        if args.bag is not None:
            bagdir = prepare_bag_dir(args.bag, output_dir / "prepared")
            analysis = analyze_bag(bagdir)
            report = evaluate_spec(spec, analysis, bagdir)
        else:
            from ros2_test_runner.runner import run_test

            result = run_test(spec, output_dir)
            report, bagdir = result.report, result.bagdir
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print_report(report)
    write_json(report, output_dir / "report.json")
    write_junit(report, output_dir / "junit.xml")
    print(f"reports written to {output_dir}")

    if args.upload:
        try:
            _upload(args.upload.rstrip("/"), bagdir, report)
        except Exception as exc:
            print(f"warning: upload failed: {exc}", file=sys.stderr)

    return 0 if report.passed else 1


def _upload(base_url: str, bagdir: Path, report: TestReport) -> None:
    import httpx

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file in sorted(bagdir.rglob("*")):
            if file.is_file():
                zf.write(file, arcname=f"{bagdir.name}/{file.relative_to(bagdir)}")
    buf.seek(0)

    with httpx.Client(timeout=300.0) as client:
        resp = client.post(
            f"{base_url}/api/bags",
            files={"file": (f"{bagdir.name}.zip", buf, "application/zip")},
        )
        resp.raise_for_status()
        bag_id = resp.json()["id"]

        payload = {**report.to_dict(), "bag_id": bag_id}
        resp = client.post(f"{base_url}/api/test-reports", json=payload)
        resp.raise_for_status()
        print(f"uploaded bag {bag_id} and report {resp.json()['id']} to {base_url}")


if __name__ == "__main__":
    sys.exit(main())
