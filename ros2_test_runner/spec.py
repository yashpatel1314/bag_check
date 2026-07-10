"""YAML test specification for ROS 2 node tests.

Example spec:

.. code-block:: yaml

    name: talker smoke test
    nodes:
      - name: talker
        cmd: ros2 run demo_nodes_cpp talker
    settle_seconds: 2.0
    record:
      topics: [/chatter]        # omit or leave empty to record all topics
      duration_seconds: 10.0
    assertions:
      - topic: /chatter
        min_count: 8
        min_frequency_hz: 0.9
        max_frequency_hz: 1.1
        max_gap_s: 2.0
        forbid_anomalies: [gap, out_of_order, nan_value]
        fields:
          - path: data
            exists: true
"""

from __future__ import annotations

import shlex
from dataclasses import dataclass, field
from pathlib import Path

import yaml


class SpecError(Exception):
    """The test spec file is invalid."""


@dataclass
class NodeSpec:
    name: str
    cmd: list[str]
    env: dict[str, str] = field(default_factory=dict)


@dataclass
class RecordSpec:
    topics: list[str] = field(default_factory=list)  # empty -> record all (-a)
    duration_seconds: float = 10.0


@dataclass
class FieldAssertion:
    path: str
    exists: bool = True
    min: float | None = None
    max: float | None = None


@dataclass
class TopicAssertion:
    topic: str
    exists: bool = True
    min_count: int | None = None
    max_count: int | None = None
    min_frequency_hz: float | None = None
    max_frequency_hz: float | None = None
    max_gap_s: float | None = None
    max_jitter_s: float | None = None
    forbid_anomalies: list[str] = field(default_factory=list)
    fields: list[FieldAssertion] = field(default_factory=list)


@dataclass
class TestSpec:
    name: str
    nodes: list[NodeSpec]
    record: RecordSpec
    assertions: list[TopicAssertion]
    settle_seconds: float = 2.0


def load_spec(path: Path | str) -> TestSpec:
    path = Path(path)
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise SpecError(f"Cannot read spec {path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise SpecError(f"Spec {path} must be a YAML mapping")
    return parse_spec(raw)


def parse_spec(raw: dict) -> TestSpec:
    name = raw.get("name")
    if not name:
        raise SpecError("Spec needs a 'name'")

    nodes = []
    for i, node in enumerate(raw.get("nodes", [])):
        cmd = node.get("cmd")
        if not cmd:
            raise SpecError(f"nodes[{i}] needs a 'cmd'")
        if isinstance(cmd, str):
            cmd = shlex.split(cmd)
        nodes.append(NodeSpec(
            name=node.get("name", f"node{i}"),
            cmd=[str(c) for c in cmd],
            env={str(k): str(v) for k, v in (node.get("env") or {}).items()},
        ))

    record_raw = raw.get("record") or {}
    record = RecordSpec(
        topics=[str(t) for t in (record_raw.get("topics") or [])],
        duration_seconds=float(record_raw.get("duration_seconds", 10.0)),
    )

    assertions = []
    for i, a in enumerate(raw.get("assertions", [])):
        topic = a.get("topic")
        if not topic:
            raise SpecError(f"assertions[{i}] needs a 'topic'")
        fields = [
            FieldAssertion(
                path=str(f["path"]),
                exists=bool(f.get("exists", True)),
                min=None if f.get("min") is None else float(f["min"]),
                max=None if f.get("max") is None else float(f["max"]),
            )
            for f in (a.get("fields") or [])
            if f.get("path")
        ]
        assertions.append(TopicAssertion(
            topic=str(topic),
            exists=bool(a.get("exists", True)),
            min_count=_opt_int(a, "min_count"),
            max_count=_opt_int(a, "max_count"),
            min_frequency_hz=_opt_float(a, "min_frequency_hz"),
            max_frequency_hz=_opt_float(a, "max_frequency_hz"),
            max_gap_s=_opt_float(a, "max_gap_s"),
            max_jitter_s=_opt_float(a, "max_jitter_s"),
            forbid_anomalies=[str(k) for k in (a.get("forbid_anomalies") or [])],
            fields=fields,
        ))
    if not assertions:
        raise SpecError("Spec needs at least one assertion")

    return TestSpec(
        name=str(name),
        nodes=nodes,
        record=record,
        assertions=assertions,
        settle_seconds=float(raw.get("settle_seconds", 2.0)),
    )


def _opt_int(d: dict, key: str) -> int | None:
    return None if d.get(key) is None else int(d[key])


def _opt_float(d: dict, key: str) -> float | None:
    return None if d.get(key) is None else float(d[key])
