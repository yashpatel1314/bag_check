"""Tests for the ROS 2 test runner: spec parsing, assertions, CLI (no ROS needed)."""

from __future__ import annotations

import json
from xml.etree import ElementTree as ET

import pytest
import yaml

from bag_analyzer import analyze_bag
from ros2_test_runner.assertions import evaluate_spec
from ros2_test_runner.cli import main as cli_main
from ros2_test_runner.spec import SpecError, parse_spec
from tests.conftest import CMD_TOPIC, SENSOR_TOPIC

PASSING_SPEC = {
    "name": "cmd_vel healthy",
    "nodes": [{"name": "driver", "cmd": "ros2 run fake driver"}],
    "record": {"topics": [CMD_TOPIC], "duration_seconds": 5},
    "assertions": [
        {
            "topic": CMD_TOPIC,
            "min_count": 90,
            "min_frequency_hz": 19,
            "max_frequency_hz": 21,
            "max_gap_s": 0.1,
            "max_jitter_s": 0.001,
            "fields": [
                {"path": "linear.x", "min": 0.5, "max": 2.5},
                {"path": "angular.z"},
            ],
        },
        {"topic": "/not/recorded", "exists": False},
    ],
}

FAILING_SPEC = {
    "name": "sensor must be clean",
    "assertions": [
        {
            "topic": SENSOR_TOPIC,
            "min_count": 100,
            "forbid_anomalies": ["gap", "nan_value"],
            "fields": [{"path": "data", "min": -100, "max": 100}],
        },
        {"topic": "/missing/topic", "min_count": 1},
    ],
}


@pytest.fixture(scope="module")
def analysis(synthetic_bag):
    return analyze_bag(synthetic_bag)


def test_spec_parsing_roundtrip():
    spec = parse_spec(PASSING_SPEC)
    assert spec.name == "cmd_vel healthy"
    assert spec.nodes[0].cmd == ["ros2", "run", "fake", "driver"]
    assert spec.record.topics == [CMD_TOPIC]
    assert spec.assertions[0].fields[0].min == 0.5
    assert spec.assertions[1].exists is False


@pytest.mark.parametrize("broken", [
    {},                                            # no name
    {"name": "x"},                                 # no assertions
    {"name": "x", "assertions": [{"min_count": 1}]},  # assertion without topic
    {"name": "x", "nodes": [{"name": "n"}],
     "assertions": [{"topic": "/t"}]},             # node without cmd
])
def test_spec_validation_errors(broken):
    with pytest.raises(SpecError):
        parse_spec(broken)


def test_passing_spec(analysis, synthetic_bag):
    report = evaluate_spec(parse_spec(PASSING_SPEC), analysis, synthetic_bag)
    failed = [c for c in report.checks if not c.ok]
    assert report.passed, f"unexpected failures: {[c.message for c in failed]}"


def test_failing_spec_pinpoints_checks(analysis, synthetic_bag):
    report = evaluate_spec(parse_spec(FAILING_SPEC), analysis, synthetic_bag)
    assert not report.passed
    by_check = {(c.topic, c.check): c.ok for c in report.checks}
    assert by_check[(SENSOR_TOPIC, "min_count")] is False       # 80 < 100
    assert by_check[(SENSOR_TOPIC, "forbid_anomalies")] is False
    assert by_check[("/missing/topic", "exists")] is False
    # Field range check passes: NaN samples are excluded from range evaluation.
    assert by_check[(SENSOR_TOPIC, "field:data:range")] is True


def test_cli_against_existing_bag(analysis, synthetic_bag, tmp_path, capsys):
    spec_file = tmp_path / "spec.yaml"
    spec_file.write_text(yaml.safe_dump(PASSING_SPEC), encoding="utf-8")
    out_dir = tmp_path / "results"

    exit_code = cli_main([str(spec_file), "--bag", str(synthetic_bag),
                          "--output-dir", str(out_dir)])
    assert exit_code == 0
    assert "PASSED" in capsys.readouterr().out

    report = json.loads((out_dir / "report.json").read_text(encoding="utf-8"))
    assert report["passed"] is True

    junit = ET.parse(out_dir / "junit.xml").getroot()
    assert junit.get("failures") == "0"
    assert int(junit.get("tests")) == len(report["checks"])


def test_cli_failing_spec_exit_code(synthetic_bag, tmp_path, capsys):
    spec_file = tmp_path / "spec.yaml"
    spec_file.write_text(yaml.safe_dump(FAILING_SPEC), encoding="utf-8")
    out_dir = tmp_path / "results"

    exit_code = cli_main([str(spec_file), "--bag", str(synthetic_bag),
                          "--output-dir", str(out_dir)])
    assert exit_code == 1
    assert "FAILED" in capsys.readouterr().out

    junit = ET.parse(out_dir / "junit.xml").getroot()
    assert int(junit.get("failures")) >= 2


def test_cli_bad_spec(tmp_path):
    spec_file = tmp_path / "spec.yaml"
    spec_file.write_text("name: only-a-name", encoding="utf-8")
    assert cli_main([str(spec_file), "--bag", "irrelevant"]) == 2
