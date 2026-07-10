"""Per-topic timing and size statistics."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

NS = 1_000_000_000


@dataclass
class TopicStats:
    topic: str
    msgtype: str
    count: int
    start_time: int | None  # ns since epoch, receive time of first message
    end_time: int | None
    total_bytes: int
    avg_msg_size: float
    max_msg_size: int
    frequency_hz: float | None  # mean rate over the topic's active span
    period_mean_s: float | None
    period_median_s: float | None
    period_min_s: float | None
    period_max_s: float | None
    jitter_s: float | None  # stddev of inter-arrival times
    bandwidth_bps: float | None  # bytes per second over the active span
    max_gap_s: float | None

    def to_dict(self) -> dict:
        return asdict(self)


def compute_topic_stats(
    topic: str,
    msgtype: str,
    timestamps: np.ndarray,
    sizes: np.ndarray,
) -> TopicStats:
    """Compute stats from receive timestamps (ns) and serialized sizes (bytes)."""
    count = int(timestamps.size)
    if count == 0:
        return TopicStats(
            topic=topic, msgtype=msgtype, count=0,
            start_time=None, end_time=None,
            total_bytes=0, avg_msg_size=0.0, max_msg_size=0,
            frequency_hz=None, period_mean_s=None, period_median_s=None,
            period_min_s=None, period_max_s=None, jitter_s=None,
            bandwidth_bps=None, max_gap_s=None,
        )

    order = np.argsort(timestamps, kind="stable")
    ts = timestamps[order]
    total_bytes = int(sizes.sum())
    span_s = float(ts[-1] - ts[0]) / NS

    frequency = period_mean = period_median = None
    period_min = period_max = jitter = max_gap = bandwidth = None
    if count >= 2:
        diffs = np.diff(ts) / NS
        period_mean = float(diffs.mean())
        period_median = float(np.median(diffs))
        period_min = float(diffs.min())
        period_max = float(diffs.max())
        max_gap = period_max
        jitter = float(diffs.std())
        if span_s > 0:
            frequency = (count - 1) / span_s
            bandwidth = total_bytes / span_s

    return TopicStats(
        topic=topic,
        msgtype=msgtype,
        count=count,
        start_time=int(ts[0]),
        end_time=int(ts[-1]),
        total_bytes=total_bytes,
        avg_msg_size=float(sizes.mean()),
        max_msg_size=int(sizes.max()),
        frequency_hz=frequency,
        period_mean_s=period_mean,
        period_median_s=period_median,
        period_min_s=period_min,
        period_max_s=period_max,
        jitter_s=jitter,
        bandwidth_bps=bandwidth,
        max_gap_s=max_gap,
    )
