"""Anomaly detection over per-topic message streams.

Detected kinds:
  - ``gap``              publishing dropout (inter-arrival ≫ median period)
  - ``out_of_order``     receive timestamp went backwards
  - ``frequency_shift``  sustained window rate far from the topic's overall rate
  - ``large_message``    message much larger than the topic's median size
  - ``stale_topic``      topic stopped publishing well before the bag ended
  - ``nan_value``        NaN/Inf found in a numeric field (emitted by analysis)
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np

from bag_analyzer.stats import NS

SEVERITIES = {"info": 0, "warning": 1, "error": 2}

_KIND_SEVERITY = {
    "gap": "warning",
    "out_of_order": "error",
    "frequency_shift": "warning",
    "large_message": "info",
    "stale_topic": "warning",
    "nan_value": "error",
}

_MAX_REPORTS_PER_KIND = 50


@dataclass
class Anomaly:
    topic: str
    kind: str
    severity: str
    start_time: int  # ns since epoch
    end_time: int | None
    description: str
    value: float | None = None
    expected: float | None = None
    field_path: str | None = field(default=None)

    def to_dict(self) -> dict:
        return asdict(self)


def make_anomaly(topic: str, kind: str, start: int, end: int | None,
                 description: str, value: float | None = None,
                 expected: float | None = None,
                 field_path: str | None = None) -> Anomaly:
    return Anomaly(
        topic=topic, kind=kind, severity=_KIND_SEVERITY.get(kind, "warning"),
        start_time=int(start), end_time=None if end is None else int(end),
        description=description, value=value, expected=expected,
        field_path=field_path,
    )


def detect_timing_anomalies(
    topic: str,
    timestamps: np.ndarray,
    sizes: np.ndarray,
    bag_end: int,
    *,
    gap_factor: float = 5.0,
    min_gap_s: float = 0.1,
    freq_window_s: float = 2.0,
    freq_deviation: float = 0.5,
    large_msg_factor: float = 3.0,
    stale_tail_factor: float = 5.0,
) -> list[Anomaly]:
    """Detect timing/size anomalies for one topic from raw receive timestamps."""
    anomalies: list[Anomaly] = []
    n = int(timestamps.size)
    if n == 0:
        return anomalies

    ts = timestamps  # keep recording order to catch out-of-order stamps
    diffs = np.diff(ts)

    # --- out-of-order timestamps -------------------------------------------
    backwards = np.nonzero(diffs < 0)[0]
    for i in backwards[:_MAX_REPORTS_PER_KIND]:
        anomalies.append(make_anomaly(
            topic, "out_of_order", ts[i + 1], None,
            f"Timestamp went backwards by {abs(int(diffs[i])) / NS:.6f} s",
            value=float(diffs[i]) / NS,
        ))
    if backwards.size > _MAX_REPORTS_PER_KIND:
        anomalies.append(make_anomaly(
            topic, "out_of_order", ts[-1], None,
            f"...and {backwards.size - _MAX_REPORTS_PER_KIND} more out-of-order timestamps",
        ))

    sorted_ts = np.sort(ts)
    sdiffs = np.diff(sorted_ts)
    positive = sdiffs[sdiffs > 0]
    median_period = float(np.median(positive)) / NS if positive.size else None

    # --- gaps ----------------------------------------------------------------
    gap_windows: list[tuple[int, int]] = []
    if median_period is not None and n >= 5:
        threshold_ns = max(gap_factor * median_period, min_gap_s) * NS
        gap_idx = np.nonzero(sdiffs > threshold_ns)[0]
        for i in gap_idx[:_MAX_REPORTS_PER_KIND]:
            start, end = int(sorted_ts[i]), int(sorted_ts[i + 1])
            gap_windows.append((start, end))
            anomalies.append(make_anomaly(
                topic, "gap", start, end,
                f"No messages for {(end - start) / NS:.3f} s "
                f"(median period {median_period:.4f} s)",
                value=(end - start) / NS, expected=median_period,
            ))
        if gap_idx.size > _MAX_REPORTS_PER_KIND:
            anomalies.append(make_anomaly(
                topic, "gap", int(sorted_ts[-1]), None,
                f"...and {gap_idx.size - _MAX_REPORTS_PER_KIND} more gaps",
            ))

    # --- sustained frequency shift ------------------------------------------
    span_s = float(sorted_ts[-1] - sorted_ts[0]) / NS
    if median_period is not None and span_s > 2 * freq_window_s and n >= 10:
        overall_rate = (n - 1) / span_s
        if overall_rate * freq_window_s >= 5:  # need meaningful expected counts
            nbins = int(span_s / freq_window_s)
            counts, edges = np.histogram(
                sorted_ts, bins=nbins, range=(int(sorted_ts[0]), int(sorted_ts[-1]))
            )
            window_s = (edges[1] - edges[0]) / NS
            rates = counts / window_s
            bad = np.abs(rates - overall_rate) > freq_deviation * overall_rate
            # Windows already explained by a detected gap are not re-reported.
            for w, flagged in enumerate(bad):
                if not flagged:
                    continue
                w_start, w_end = int(edges[w]), int(edges[w + 1])
                if any(g0 < w_end and g1 > w_start for g0, g1 in gap_windows):
                    bad[w] = False
            # Merge consecutive flagged windows into single anomalies.
            w = 0
            reported = 0
            while w < len(bad) and reported < _MAX_REPORTS_PER_KIND:
                if not bad[w]:
                    w += 1
                    continue
                w0 = w
                while w + 1 < len(bad) and bad[w + 1]:
                    w += 1
                seg_rate = float(rates[w0 : w + 1].mean())
                anomalies.append(make_anomaly(
                    topic, "frequency_shift", int(edges[w0]), int(edges[w + 1]),
                    f"Rate {seg_rate:.2f} Hz vs overall {overall_rate:.2f} Hz "
                    f"for {(edges[w + 1] - edges[w0]) / NS:.1f} s",
                    value=seg_rate, expected=overall_rate,
                ))
                reported += 1
                w += 1

    # --- unusually large messages ---------------------------------------------
    if n >= 5:
        median_size = float(np.median(sizes))
        big = np.nonzero((sizes > large_msg_factor * median_size) & (sizes - median_size > 1024))[0]
        for i in big[:_MAX_REPORTS_PER_KIND]:
            anomalies.append(make_anomaly(
                topic, "large_message", int(ts[i]), None,
                f"Message of {int(sizes[i])} B vs median {median_size:.0f} B",
                value=float(sizes[i]), expected=median_size,
            ))
        if big.size > _MAX_REPORTS_PER_KIND:
            anomalies.append(make_anomaly(
                topic, "large_message", int(ts[-1]), None,
                f"...and {big.size - _MAX_REPORTS_PER_KIND} more oversized messages",
            ))

    # --- topic went stale before bag end --------------------------------------
    if median_period is not None:
        tail_s = float(bag_end - sorted_ts[-1]) / NS
        stale_after = max(stale_tail_factor * median_period, 1.0)
        if tail_s > stale_after:
            anomalies.append(make_anomaly(
                topic, "stale_topic", int(sorted_ts[-1]), int(bag_end),
                f"Last message {tail_s:.2f} s before bag end "
                f"(median period {median_period:.4f} s)",
                value=tail_s, expected=median_period,
            ))

    return anomalies
