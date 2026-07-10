"""Unit tests for the timing anomaly detectors on crafted timestamp arrays."""

from __future__ import annotations

import numpy as np

from bag_analyzer.anomalies import detect_timing_anomalies

NS = 1_000_000_000
BASE = 1_700_000_000 * NS


def _detect(ts, sizes=None, bag_end=None, **kwargs):
    ts = np.asarray(ts, dtype=np.int64)
    if sizes is None:
        sizes = np.full(ts.size, 100, dtype=np.int64)
    if bag_end is None:
        bag_end = int(ts.max()) if ts.size else 0
    return detect_timing_anomalies("/t", ts, np.asarray(sizes, dtype=np.int64), bag_end, **kwargs)


def test_out_of_order_detected():
    ts = [BASE, BASE + NS, BASE + 2 * NS, BASE + int(1.5 * NS), BASE + 3 * NS]
    kinds = {a.kind for a in _detect(ts)}
    assert "out_of_order" in kinds


def test_clean_stream_has_no_anomalies():
    ts = [BASE + i * NS // 10 for i in range(200)]
    assert _detect(ts) == []


def test_gap_detected_with_bounds():
    ts = [BASE + i * NS // 10 for i in range(50)]
    ts += [BASE + 5 * NS + 3 * NS + i * NS // 10 for i in range(50)]  # 3 s hole
    gaps = [a for a in _detect(ts) if a.kind == "gap"]
    assert len(gaps) == 1
    assert gaps[0].value > 2.9
    assert gaps[0].end_time - gaps[0].start_time == gaps[0].value * NS


def test_frequency_shift_detected():
    # 10 Hz for 20 s, then 30 Hz for 20 s: sustained shift, no gaps.
    ts = [BASE + i * NS // 10 for i in range(200)]
    last = ts[-1]
    ts += [last + (i + 1) * NS // 30 for i in range(600)]
    shifts = [a for a in _detect(ts) if a.kind == "frequency_shift"]
    assert shifts, "expected at least one frequency_shift anomaly"


def test_large_message_detected():
    ts = [BASE + i * NS // 10 for i in range(20)]
    sizes = [100] * 20
    sizes[7] = 50_000
    big = [a for a in _detect(ts, sizes=sizes) if a.kind == "large_message"]
    assert len(big) == 1
    assert big[0].value == 50_000


def test_stale_topic_detected():
    ts = [BASE + i * NS // 10 for i in range(50)]  # stops at t=4.9 s
    stale = [a for a in _detect(ts, bag_end=BASE + 20 * NS) if a.kind == "stale_topic"]
    assert len(stale) == 1
    assert stale[0].value > 14


def test_empty_topic_is_silent():
    assert _detect([]) == []
