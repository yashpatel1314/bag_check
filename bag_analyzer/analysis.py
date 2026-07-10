"""Single-pass bag analysis: stats, field catalog, and anomaly detection."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from bag_analyzer.anomalies import Anomaly, detect_timing_anomalies, make_anomaly
from bag_analyzer.bagio import open_bag
from bag_analyzer.flatten import iter_numeric_leaves
from bag_analyzer.stats import NS, TopicStats, compute_topic_stats


@dataclass
class AnalysisConfig:
    """Tunable thresholds for anomaly detection."""

    gap_factor: float = 5.0        # gap = inter-arrival > gap_factor * median period
    min_gap_s: float = 0.1
    freq_window_s: float = 2.0
    freq_deviation: float = 0.5    # flag windows deviating ±50% from overall rate
    large_msg_factor: float = 3.0
    stale_tail_factor: float = 5.0
    check_values: bool = True      # deserialize and scan numeric fields for NaN/Inf
    max_fields_per_topic: int = 300


@dataclass
class FieldInfo:
    path: str
    kind: str  # 'numeric' | 'array_length'

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class TopicAnalysis:
    stats: TopicStats
    fields: list[FieldInfo] = field(default_factory=list)
    deserialize_error: str | None = None

    def to_dict(self) -> dict:
        return {
            "stats": self.stats.to_dict(),
            "fields": [f.to_dict() for f in self.fields],
            "deserialize_error": self.deserialize_error,
        }


@dataclass
class BagAnalysis:
    name: str
    start_time: int | None  # ns since epoch
    end_time: int | None
    duration_s: float
    message_count: int
    total_bytes: int
    topics: dict[str, TopicAnalysis]
    anomalies: list[Anomaly]

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "duration_s": self.duration_s,
            "message_count": self.message_count,
            "total_bytes": self.total_bytes,
            "topics": {t: a.to_dict() for t, a in self.topics.items()},
            "anomalies": [a.to_dict() for a in self.anomalies],
        }


def analyze_bag(bagdir: Path, config: AnalysisConfig | None = None) -> BagAnalysis:
    """Read every message once and produce the full analysis for the bag."""
    config = config or AnalysisConfig()

    timestamps: dict[str, list[int]] = {}
    sizes: dict[str, list[int]] = {}
    msgtypes: dict[str, str] = {}
    fields: dict[str, dict[str, str]] = {}          # topic -> path -> kind
    deser_errors: dict[str, str] = {}
    # (topic, path) -> [count, first_ts, last_ts] for NaN/Inf occurrences
    nan_hits: dict[tuple[str, str], list[int]] = {}

    with open_bag(bagdir) as reader:
        for conn in reader.connections:
            msgtypes.setdefault(conn.topic, conn.msgtype)
            timestamps.setdefault(conn.topic, [])
            sizes.setdefault(conn.topic, [])

        for conn, ts, raw in reader.messages():
            topic = conn.topic
            timestamps[topic].append(ts)
            sizes[topic].append(len(raw))

            if not config.check_values or topic in deser_errors:
                continue
            try:
                msg = reader.deserialize(raw, conn.msgtype)
            except Exception as exc:  # unknown/custom type without definition
                deser_errors[topic] = f"{type(exc).__name__}: {exc}"
                continue

            catalog = fields.setdefault(topic, {})
            for path, value in iter_numeric_leaves(msg):
                if path not in catalog and len(catalog) < config.max_fields_per_topic:
                    catalog[path] = (
                        "array_length" if path.endswith(".length") else "numeric"
                    )
                if value != value or value in (float("inf"), float("-inf")):
                    hit = nan_hits.setdefault((topic, path), [0, ts, ts])
                    hit[0] += 1
                    hit[2] = ts

    topic_analyses: dict[str, TopicAnalysis] = {}
    anomalies: list[Anomaly] = []
    bag_start: int | None = None
    bag_end: int | None = None
    message_count = 0
    total_bytes = 0

    for topic, ts_list in timestamps.items():
        ts_arr = np.asarray(ts_list, dtype=np.int64)
        if ts_arr.size:
            first, last = int(ts_arr.min()), int(ts_arr.max())
            bag_start = first if bag_start is None else min(bag_start, first)
            bag_end = last if bag_end is None else max(bag_end, last)

    for topic, ts_list in timestamps.items():
        ts_arr = np.asarray(ts_list, dtype=np.int64)
        size_arr = np.asarray(sizes[topic], dtype=np.int64)
        stats = compute_topic_stats(topic, msgtypes.get(topic, ""), ts_arr, size_arr)
        message_count += stats.count
        total_bytes += stats.total_bytes

        if ts_arr.size and bag_end is not None:
            anomalies.extend(detect_timing_anomalies(
                topic, ts_arr, size_arr, bag_end,
                gap_factor=config.gap_factor,
                min_gap_s=config.min_gap_s,
                freq_window_s=config.freq_window_s,
                freq_deviation=config.freq_deviation,
                large_msg_factor=config.large_msg_factor,
                stale_tail_factor=config.stale_tail_factor,
            ))

        topic_analyses[topic] = TopicAnalysis(
            stats=stats,
            fields=[FieldInfo(path=p, kind=k) for p, k in sorted(fields.get(topic, {}).items())],
            deserialize_error=deser_errors.get(topic),
        )

    for (topic, path), (count, first_ts, last_ts) in sorted(nan_hits.items()):
        anomalies.append(make_anomaly(
            topic, "nan_value", first_ts, last_ts if last_ts != first_ts else None,
            f"{count} NaN/Inf value(s) in field '{path}'",
            value=float(count), field_path=path,
        ))

    anomalies.sort(key=lambda a: a.start_time)
    duration_s = 0.0
    if bag_start is not None and bag_end is not None:
        duration_s = (bag_end - bag_start) / NS

    return BagAnalysis(
        name=Path(bagdir).name,
        start_time=bag_start,
        end_time=bag_end,
        duration_s=duration_s,
        message_count=message_count,
        total_bytes=total_bytes,
        topics=topic_analyses,
        anomalies=anomalies,
    )
