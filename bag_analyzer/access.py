"""On-demand access to bag contents: message paging and time-series extraction."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from bag_analyzer.bagio import open_bag
from bag_analyzer.flatten import get_leaf, message_to_dict


def list_messages(
    bagdir: Path,
    topic: str,
    *,
    start: int | None = None,
    end: int | None = None,
    offset: int = 0,
    limit: int = 50,
) -> dict[str, Any]:
    """Page through deserialized messages of one topic (times in ns)."""
    messages: list[dict[str, Any]] = []
    skipped = 0
    with open_bag(bagdir) as reader:
        conns = [c for c in reader.connections if c.topic == topic]
        if not conns:
            raise KeyError(topic)
        for conn, ts, raw in reader.messages(connections=conns, start=start, stop=end):
            if skipped < offset:
                skipped += 1
                continue
            if len(messages) >= limit:
                return {"topic": topic, "offset": offset, "messages": messages,
                        "has_more": True}
            try:
                data = message_to_dict(reader.deserialize(raw, conn.msgtype))
            except Exception as exc:
                data = {"__error__": f"cannot deserialize: {exc}"}
            messages.append({"t": int(ts), "size": len(raw), "data": data})
    return {"topic": topic, "offset": offset, "messages": messages, "has_more": False}


def extract_timeseries(
    bagdir: Path,
    topic: str,
    field: str,
    *,
    start: int | None = None,
    end: int | None = None,
    max_points: int = 2000,
) -> dict[str, Any]:
    """Extract ``(t, value)`` samples for one numeric field of one topic.

    When there are more samples than *max_points*, buckets are reduced to
    their min/max points so spikes and dropouts stay visible after
    downsampling.
    """
    times: list[int] = []
    values: list[float] = []
    with open_bag(bagdir) as reader:
        conns = [c for c in reader.connections if c.topic == topic]
        if not conns:
            raise KeyError(topic)
        for conn, ts, raw in reader.messages(connections=conns, start=start, stop=end):
            try:
                msg = reader.deserialize(raw, conn.msgtype)
            except Exception:
                continue
            value = get_leaf(msg, field)
            if value is not None:
                times.append(int(ts))
                values.append(value)

    total = len(times)
    if total > max_points:
        times, values = _downsample_minmax(
            np.asarray(times, dtype=np.int64),
            np.asarray(values, dtype=np.float64),
            max_points,
        )
    return {
        "topic": topic,
        "field": field,
        "total_samples": total,
        "t": times,
        "v": [None if v != v else v for v in values],  # NaN -> null for JSON
    }


def _downsample_minmax(
    times: np.ndarray, values: np.ndarray, max_points: int
) -> tuple[list[int], list[float]]:
    nbuckets = max(max_points // 2, 1)
    edges = np.linspace(0, times.size, nbuckets + 1).astype(np.int64)
    out_t: list[int] = []
    out_v: list[float] = []
    for b in range(nbuckets):
        lo, hi = int(edges[b]), int(edges[b + 1])
        if hi <= lo:
            continue
        chunk_v = values[lo:hi]
        chunk_t = times[lo:hi]
        finite = np.isfinite(chunk_v)
        if not finite.any():
            out_t.append(int(chunk_t[0]))
            out_v.append(float("nan"))
            continue
        imin = int(np.nanargmin(np.where(finite, chunk_v, np.inf)))
        imax = int(np.nanargmax(np.where(finite, chunk_v, -np.inf)))
        for i in sorted({imin, imax}):
            out_t.append(int(chunk_t[i]))
            out_v.append(float(chunk_v[i]))
    return out_t, out_v
