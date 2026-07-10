"""Console, JSON, and JUnit XML output for test reports."""

from __future__ import annotations

import json
from pathlib import Path
from xml.etree import ElementTree as ET

from ros2_test_runner.assertions import TestReport


def print_report(report: TestReport) -> None:
    print(f"\n=== {report.name} ===")
    if report.bag_name:
        print(f"bag: {report.bag_name}  "
              f"duration: {report.duration_s:.2f} s  "
              f"messages: {report.message_count}")
    for check in report.checks:
        status = "PASS" if check.ok else "FAIL"
        print(f"  [{status}] {check.topic} {check.check}: {check.message}")
    failed = sum(1 for c in report.checks if not c.ok)
    verdict = "PASSED" if report.passed else f"FAILED ({failed} checks)"
    print(f"result: {verdict}")


def write_json(report: TestReport, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report.to_dict(), indent=2), encoding="utf-8")


def write_junit(report: TestReport, path: Path) -> None:
    failures = sum(1 for c in report.checks if not c.ok)
    suite = ET.Element(
        "testsuite",
        name=report.name,
        tests=str(len(report.checks)),
        failures=str(failures),
        errors="0",
    )
    for check in report.checks:
        case = ET.SubElement(
            suite, "testcase",
            classname=check.topic.strip("/").replace("/", ".") or "root",
            name=check.check,
        )
        if not check.ok:
            failure = ET.SubElement(case, "failure", message=check.message)
            failure.text = check.message
    path.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(suite).write(path, encoding="utf-8", xml_declaration=True)
