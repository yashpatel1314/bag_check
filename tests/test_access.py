"""Tests for message paging and time-series extraction."""

from __future__ import annotations

import pytest

from bag_analyzer.access import extract_timeseries, list_messages
from tests.conftest import ARRAY_TOPIC, CHATTER_TOPIC, CMD_TOPIC, NS, SENSOR_TOPIC


def test_list_messages_paging(synthetic_bag):
    page1 = list_messages(synthetic_bag, CHATTER_TOPIC, limit=4)
    assert len(page1["messages"]) == 4
    assert page1["has_more"] is True
    assert page1["messages"][0]["data"]["data"] == "hello world 0"

    page3 = list_messages(synthetic_bag, CHATTER_TOPIC, offset=8, limit=4)
    assert len(page3["messages"]) == 2
    assert page3["has_more"] is False


def test_list_messages_time_filter(synthetic_bag):
    all_msgs = list_messages(synthetic_bag, CHATTER_TOPIC, limit=100)
    t0 = all_msgs["messages"][5]["t"]
    filtered = list_messages(synthetic_bag, CHATTER_TOPIC, start=t0, limit=100)
    assert len(filtered["messages"]) == 5


def test_list_messages_unknown_topic(synthetic_bag):
    with pytest.raises(KeyError):
        list_messages(synthetic_bag, "/nope")


def test_timeseries_values(synthetic_bag):
    series = extract_timeseries(synthetic_bag, CMD_TOPIC, "linear.x")
    assert series["total_samples"] == 100
    assert len(series["t"]) == 100
    assert series["v"][0] == pytest.approx(1.0)
    assert series["v"][-1] == pytest.approx(1.99)
    assert series["t"] == sorted(series["t"])


def test_timeseries_nan_becomes_null(synthetic_bag):
    series = extract_timeseries(synthetic_bag, SENSOR_TOPIC, "data")
    assert None in series["v"]


def test_timeseries_array_length(synthetic_bag):
    series = extract_timeseries(synthetic_bag, ARRAY_TOPIC, "data.length")
    assert series["v"][0] == 3
    assert series["v"][-1] == 22


def test_timeseries_downsampling_preserves_extremes(synthetic_bag):
    full = extract_timeseries(synthetic_bag, CMD_TOPIC, "linear.x")
    down = extract_timeseries(synthetic_bag, CMD_TOPIC, "linear.x", max_points=20)
    assert len(down["v"]) <= 20
    assert min(down["v"]) == min(full["v"])
    assert max(down["v"]) == max(full["v"])


def test_timeseries_time_window(synthetic_bag):
    full = extract_timeseries(synthetic_bag, CMD_TOPIC, "linear.x")
    mid = full["t"][50]
    windowed = extract_timeseries(synthetic_bag, CMD_TOPIC, "linear.x", start=mid)
    assert windowed["total_samples"] == 50
