"""Tests for the core analyzer against the synthetic bag."""

from __future__ import annotations

import shutil
import zipfile

import pytest

from bag_analyzer import BagInputError, analyze_bag, prepare_bag_dir
from tests.conftest import (
    ARRAY_TOPIC,
    CHATTER_TOPIC,
    CMD_TOPIC,
    NS,
    SENSOR_TOPIC,
)


@pytest.fixture(scope="module")
def analysis(synthetic_bag):
    return analyze_bag(synthetic_bag)


def test_topics_and_counts(analysis):
    assert set(analysis.topics) == {SENSOR_TOPIC, CMD_TOPIC, CHATTER_TOPIC, ARRAY_TOPIC}
    assert analysis.topics[SENSOR_TOPIC].stats.count == 80  # 100 - 20 dropped
    assert analysis.topics[CMD_TOPIC].stats.count == 100
    assert analysis.topics[CHATTER_TOPIC].stats.count == 10
    assert analysis.message_count == 80 + 100 + 10 + 20


def test_frequency_and_jitter(analysis):
    cmd = analysis.topics[CMD_TOPIC].stats
    assert cmd.frequency_hz == pytest.approx(20.0, rel=0.02)
    assert cmd.jitter_s == pytest.approx(0.0, abs=1e-6)
    assert cmd.period_median_s == pytest.approx(0.05, rel=0.01)

    sensor = analysis.topics[SENSOR_TOPIC].stats
    assert sensor.period_median_s == pytest.approx(0.1, rel=0.01)
    assert sensor.max_gap_s == pytest.approx(2.1, rel=0.05)


def test_bag_span(analysis):
    assert analysis.duration_s == pytest.approx(9.9, rel=0.01)
    assert analysis.start_time is not None and analysis.end_time is not None


def test_gap_anomaly(analysis):
    gaps = [a for a in analysis.anomalies if a.kind == "gap" and a.topic == SENSOR_TOPIC]
    assert len(gaps) == 1
    assert gaps[0].value == pytest.approx(2.1, rel=0.05)
    assert gaps[0].severity == "warning"


def test_nan_anomaly(analysis):
    nans = [a for a in analysis.anomalies if a.kind == "nan_value"]
    assert len(nans) == 1
    assert nans[0].topic == SENSOR_TOPIC
    assert nans[0].field_path == "data"
    assert nans[0].value == 1


def test_stale_topic_anomaly(analysis):
    stale = [a for a in analysis.anomalies if a.kind == "stale_topic"]
    assert CMD_TOPIC in {a.topic for a in stale}


def test_field_catalog(analysis):
    sensor_fields = {f.path for f in analysis.topics[SENSOR_TOPIC].fields}
    assert sensor_fields == {"data"}
    cmd_fields = {f.path for f in analysis.topics[CMD_TOPIC].fields}
    assert "linear.x" in cmd_fields and "angular.z" in cmd_fields
    array_fields = {f.path: f.kind for f in analysis.topics[ARRAY_TOPIC].fields}
    assert array_fields.get("data.length") == "array_length"


def test_prepare_from_zip(synthetic_bag, tmp_path):
    archive = tmp_path / "bag.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        for file in synthetic_bag.iterdir():
            zf.write(file, arcname=f"synthetic/{file.name}")
    bagdir = prepare_bag_dir(archive, tmp_path / "work")
    assert (bagdir / "metadata.yaml").exists()
    assert analyze_bag(bagdir).message_count == 210


def test_prepare_from_bare_db3(synthetic_bag, tmp_path):
    db3 = next(synthetic_bag.glob("*.db3"))
    bare = tmp_path / "bare.db3"
    shutil.copy2(db3, bare)
    bagdir = prepare_bag_dir(bare, tmp_path / "work")
    assert (bagdir / "metadata.yaml").exists()
    analysis = analyze_bag(bagdir)
    assert analysis.message_count == 210
    assert analysis.topics[SENSOR_TOPIC].stats.count == 80


def test_prepare_rejects_garbage(tmp_path):
    junk = tmp_path / "junk.txt"
    junk.write_text("not a bag")
    with pytest.raises(BagInputError):
        prepare_bag_dir(junk, tmp_path / "work")
