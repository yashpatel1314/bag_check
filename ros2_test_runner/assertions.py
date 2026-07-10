"""Evaluate spec assertions against a bag analysis."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path

from bag_analyzer import BagAnalysis
from bag_analyzer.access import extract_timeseries
from ros2_test_runner.spec import TestSpec, TopicAssertion


@dataclass
class CheckResult:
    topic: str
    check: str
    ok: bool
    message: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class TestReport:
    name: str
    passed: bool
    checks: list[CheckResult] = field(default_factory=list)
    bag_name: str | None = None
    duration_s: float | None = None
    message_count: int | None = None

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "passed": self.passed,
            "bag_name": self.bag_name,
            "duration_s": self.duration_s,
            "message_count": self.message_count,
            "checks": [c.to_dict() for c in self.checks],
        }


def evaluate_spec(spec: TestSpec, analysis: BagAnalysis, bagdir: Path) -> TestReport:
    checks: list[CheckResult] = []
    for assertion in spec.assertions:
        checks.extend(_evaluate_topic(assertion, analysis, bagdir))
    return TestReport(
        name=spec.name,
        passed=all(c.ok for c in checks),
        checks=checks,
        bag_name=analysis.name,
        duration_s=analysis.duration_s,
        message_count=analysis.message_count,
    )


def _evaluate_topic(a: TopicAssertion, analysis: BagAnalysis,
                    bagdir: Path) -> list[CheckResult]:
    topic = a.topic
    present = topic in analysis.topics and analysis.topics[topic].stats.count > 0

    def check(name: str, ok: bool, message: str) -> CheckResult:
        return CheckResult(topic=topic, check=name, ok=ok, message=message)

    if not present:
        result = check(
            "exists",
            not a.exists,
            f"topic has no recorded messages" if a.exists else "topic absent as expected",
        )
        return [result]
    if not a.exists:
        return [check("exists", False, "topic was recorded but expected to be absent")]

    results = [check("exists", True, "topic present")]
    stats = analysis.topics[topic].stats

    if a.min_count is not None:
        results.append(check(
            "min_count", stats.count >= a.min_count,
            f"count {stats.count} (min {a.min_count})",
        ))
    if a.max_count is not None:
        results.append(check(
            "max_count", stats.count <= a.max_count,
            f"count {stats.count} (max {a.max_count})",
        ))

    freq = stats.frequency_hz
    if a.min_frequency_hz is not None:
        ok = freq is not None and freq >= a.min_frequency_hz
        results.append(check(
            "min_frequency_hz", ok,
            f"frequency {_fmt(freq)} Hz (min {a.min_frequency_hz})",
        ))
    if a.max_frequency_hz is not None:
        ok = freq is not None and freq <= a.max_frequency_hz
        results.append(check(
            "max_frequency_hz", ok,
            f"frequency {_fmt(freq)} Hz (max {a.max_frequency_hz})",
        ))
    if a.max_gap_s is not None:
        ok = stats.max_gap_s is None or stats.max_gap_s <= a.max_gap_s
        results.append(check(
            "max_gap_s", ok,
            f"max gap {_fmt(stats.max_gap_s)} s (max {a.max_gap_s})",
        ))
    if a.max_jitter_s is not None:
        ok = stats.jitter_s is None or stats.jitter_s <= a.max_jitter_s
        results.append(check(
            "max_jitter_s", ok,
            f"jitter {_fmt(stats.jitter_s)} s (max {a.max_jitter_s})",
        ))

    if a.forbid_anomalies:
        forbidden = set(a.forbid_anomalies)
        hits = [x for x in analysis.anomalies
                if x.topic == topic and x.kind in forbidden]
        detail = "; ".join(f"{x.kind}: {x.description}" for x in hits[:5])
        results.append(check(
            "forbid_anomalies", not hits,
            f"{len(hits)} forbidden anomalies ({detail})" if hits
            else f"no {sorted(forbidden)} anomalies",
        ))

    known_fields = {f.path for f in analysis.topics[topic].fields}
    for fa in a.fields:
        field_known = fa.path in known_fields
        if fa.exists and not field_known:
            results.append(check(
                f"field:{fa.path}", False, "field not found in messages"))
            continue
        if not fa.exists:
            results.append(check(
                f"field:{fa.path}", not field_known,
                "field present but expected absent" if field_known else "field absent as expected",
            ))
            continue
        results.append(check(f"field:{fa.path}", True, "field present"))
        if fa.min is not None or fa.max is not None:
            series = extract_timeseries(bagdir, topic, fa.path, max_points=1_000_000)
            values = [v for v in series["v"] if v is not None]
            if not values:
                results.append(check(
                    f"field:{fa.path}:range", False, "no finite values to check"))
                continue
            lo, hi = min(values), max(values)
            ok = (fa.min is None or lo >= fa.min) and (fa.max is None or hi <= fa.max)
            results.append(check(
                f"field:{fa.path}:range", ok,
                f"observed [{lo:.6g}, {hi:.6g}] "
                f"(bounds [{_fmt(fa.min)}, {_fmt(fa.max)}])",
            ))

    return results


def _fmt(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.4g}"
