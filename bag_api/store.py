"""On-disk store for uploaded bags, their analyses, and test reports.

Layout under the data root:
    bags/<id>/upload/<original filename>   raw upload as received
    bags/<id>/bag/...                      prepared rosbag2 directory
    bags/<id>/record.json                  metadata + full analysis
    reports/<id>.json                      test-runner reports
"""

from __future__ import annotations

import json
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, BinaryIO

from bag_analyzer import AnalysisConfig, analyze_bag, prepare_bag_dir

_COPY_CHUNK = 4 * 1024 * 1024


class BagStore:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self.bags_dir = self.root / "bags"
        self.reports_dir = self.root / "reports"
        self.bags_dir.mkdir(parents=True, exist_ok=True)
        self.reports_dir.mkdir(parents=True, exist_ok=True)
        self._records: dict[str, dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        for record_file in self.bags_dir.glob("*/record.json"):
            try:
                record = json.loads(record_file.read_text(encoding="utf-8"))
                self._records[record["id"]] = record
            except (json.JSONDecodeError, KeyError):
                continue

    # -- bags ---------------------------------------------------------------

    def add_bag(self, filename: str, stream: BinaryIO,
                config: AnalysisConfig | None = None) -> dict[str, Any]:
        bag_id = uuid.uuid4().hex[:12]
        base = self.bags_dir / bag_id
        upload_dir = base / "upload"
        upload_dir.mkdir(parents=True)
        upload_path = upload_dir / (Path(filename).name or "upload.bin")
        size = 0
        with open(upload_path, "wb") as out:
            while chunk := stream.read(_COPY_CHUNK):
                out.write(chunk)
                size += len(chunk)

        try:
            bagdir = prepare_bag_dir(upload_path, base / "bag")
            analysis = analyze_bag(bagdir, config)
        except Exception:
            shutil.rmtree(base, ignore_errors=True)
            raise

        record = {
            "id": bag_id,
            "name": Path(filename).name,
            "uploaded_at": datetime.now(timezone.utc).isoformat(),
            "upload_bytes": size,
            "bagdir": str(bagdir),
            "analysis": analysis.to_dict(),
        }
        (base / "record.json").write_text(
            json.dumps(record), encoding="utf-8"
        )
        self._records[bag_id] = record
        return record

    def list_bags(self) -> list[dict[str, Any]]:
        return [summarize(r) for r in sorted(
            self._records.values(), key=lambda r: r["uploaded_at"], reverse=True
        )]

    def get(self, bag_id: str) -> dict[str, Any]:
        return self._records[bag_id]

    def bagdir(self, bag_id: str) -> Path:
        return Path(self._records[bag_id]["bagdir"])

    def delete(self, bag_id: str) -> None:
        self._records.pop(bag_id)
        shutil.rmtree(self.bags_dir / bag_id, ignore_errors=True)

    # -- test reports ---------------------------------------------------------

    def add_report(self, report: dict[str, Any]) -> dict[str, Any]:
        report_id = uuid.uuid4().hex[:12]
        stored = {
            "id": report_id,
            "received_at": datetime.now(timezone.utc).isoformat(),
            **report,
        }
        (self.reports_dir / f"{report_id}.json").write_text(
            json.dumps(stored), encoding="utf-8"
        )
        return stored

    def list_reports(self) -> list[dict[str, Any]]:
        reports = []
        for f in self.reports_dir.glob("*.json"):
            try:
                reports.append(json.loads(f.read_text(encoding="utf-8")))
            except json.JSONDecodeError:
                continue
        reports.sort(key=lambda r: r.get("received_at", ""), reverse=True)
        return reports

    def get_report(self, report_id: str) -> dict[str, Any]:
        f = self.reports_dir / f"{report_id}.json"
        if not f.exists():
            raise KeyError(report_id)
        return json.loads(f.read_text(encoding="utf-8"))


def summarize(record: dict[str, Any]) -> dict[str, Any]:
    analysis = record["analysis"]
    return {
        "id": record["id"],
        "name": record["name"],
        "uploaded_at": record["uploaded_at"],
        "upload_bytes": record["upload_bytes"],
        "start_time": analysis["start_time"],
        "end_time": analysis["end_time"],
        "duration_s": analysis["duration_s"],
        "message_count": analysis["message_count"],
        "total_bytes": analysis["total_bytes"],
        "topic_count": len(analysis["topics"]),
        "anomaly_count": len(analysis["anomalies"]),
    }
