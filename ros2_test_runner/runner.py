"""Launch ROS 2 nodes, record a bag, and analyze the recording.

The runner shells out to the ``ros2`` CLI, so it must run in an environment
where ROS 2 is sourced. Analysis of the recorded bag is pure Python and works
even when ``ros2 bag record`` was stopped ungracefully (a missing
``metadata.yaml`` is synthesized from the SQLite storage file).
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from bag_analyzer import BagAnalysis, analyze_bag, prepare_bag_dir
from ros2_test_runner.assertions import TestReport, evaluate_spec
from ros2_test_runner.spec import NodeSpec, TestSpec

_IS_WINDOWS = sys.platform == "win32"


class RunnerError(Exception):
    """Node launch or bag recording failed."""


@dataclass
class RunResult:
    report: TestReport
    bagdir: Path
    analysis: BagAnalysis
    node_logs: dict[str, str] = field(default_factory=dict)


def run_test(spec: TestSpec, output_dir: Path) -> RunResult:
    """Execute one spec: launch nodes, record, analyze, evaluate."""
    output_dir.mkdir(parents=True, exist_ok=True)
    bagdir = output_dir / "bag"
    if bagdir.exists():
        raise RunnerError(f"{bagdir} already exists; use a fresh output directory")

    nodes: list[tuple[NodeSpec, subprocess.Popen, object]] = []
    recorder: subprocess.Popen | None = None
    log_handles: list = []
    try:
        for node in spec.nodes:
            logfile = output_dir / f"{node.name}.log"
            handle = open(logfile, "w", encoding="utf-8")
            log_handles.append(handle)
            proc = _spawn(node.cmd, env={**os.environ, **node.env},
                          stdout=handle, stderr=subprocess.STDOUT)
            nodes.append((node, proc, logfile))

        time.sleep(spec.settle_seconds)

        for node, proc, logfile in nodes:
            if proc.poll() is not None:
                raise RunnerError(
                    f"Node '{node.name}' exited with code {proc.returncode} "
                    f"before recording started (see {logfile})"
                )

        record_cmd = ["ros2", "bag", "record", "-o", str(bagdir)]
        record_cmd += spec.record.topics if spec.record.topics else ["-a"]
        record_log = open(output_dir / "record.log", "w", encoding="utf-8")
        log_handles.append(record_log)
        recorder = _spawn(record_cmd, env=dict(os.environ),
                          stdout=record_log, stderr=subprocess.STDOUT)

        time.sleep(spec.record.duration_seconds)
        if recorder.poll() is not None:
            raise RunnerError(
                f"'ros2 bag record' exited early with code {recorder.returncode} "
                f"(see {output_dir / 'record.log'})"
            )
    finally:
        if recorder is not None:
            _stop(recorder, graceful_wait=10.0)
        for _node, proc, _logfile in nodes:
            _stop(proc, graceful_wait=5.0)
        for handle in log_handles:
            handle.close()

    if not bagdir.exists():
        raise RunnerError(f"Recording produced no bag at {bagdir}")

    prepared = prepare_bag_dir(bagdir, output_dir / "prepared")
    analysis = analyze_bag(prepared)
    report = evaluate_spec(spec, analysis, prepared)

    logs = {}
    for node, _proc, logfile in nodes:
        try:
            logs[node.name] = Path(logfile).read_text(encoding="utf-8", errors="replace")
        except OSError:
            pass
    return RunResult(report=report, bagdir=prepared, analysis=analysis, node_logs=logs)


def _spawn(cmd: list[str], env: dict, stdout, stderr) -> subprocess.Popen:
    kwargs: dict = {"env": env, "stdout": stdout, "stderr": stderr}
    if _IS_WINDOWS:
        # New process group so CTRL_BREAK_EVENT can be delivered per process.
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    try:
        return subprocess.Popen(cmd, **kwargs)
    except FileNotFoundError as exc:
        raise RunnerError(
            f"Cannot launch {cmd[0]!r}: not found. Is the ROS 2 environment sourced?"
        ) from exc


def _stop(proc: subprocess.Popen, graceful_wait: float) -> None:
    """Ask nicely first — ros2 bag record finalizes metadata.yaml on SIGINT."""
    if proc.poll() is not None:
        return
    try:
        if _IS_WINDOWS:
            proc.send_signal(signal.CTRL_BREAK_EVENT)
        else:
            os.killpg(os.getpgid(proc.pid), signal.SIGINT)
        proc.wait(timeout=graceful_wait)
    except (subprocess.TimeoutExpired, ProcessLookupError, OSError):
        proc.kill()
        try:
            proc.wait(timeout=5.0)
        except subprocess.TimeoutExpired:
            pass
