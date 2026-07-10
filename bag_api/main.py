"""FastAPI app exposing the rosbag2 analyzer over HTTP."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from bag_analyzer import BagInputError
from bag_analyzer.access import extract_timeseries, list_messages
from bag_api.store import BagStore, summarize

_REPO_ROOT = Path(__file__).resolve().parents[1]


def create_app(data_dir: Path | None = None) -> FastAPI:
    data_dir = Path(data_dir or os.environ.get("BAG_CHECK_DATA", _REPO_ROOT / "data"))
    store = BagStore(data_dir)

    app = FastAPI(title="bag_check", description="rosbag2 analyzer", version="0.1.0")
    app.state.store = store
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def _record(bag_id: str) -> dict[str, Any]:
        try:
            return store.get(bag_id)
        except KeyError:
            raise HTTPException(404, f"Unknown bag id: {bag_id}") from None

    # -- bags -----------------------------------------------------------------

    @app.post("/api/bags", status_code=201)
    async def upload_bag(file: UploadFile) -> dict:
        try:
            record = store.add_bag(file.filename or "upload.bin", file.file)
        except BagInputError as exc:
            raise HTTPException(422, str(exc)) from exc
        return {"id": record["id"], **summarize(record)}

    @app.get("/api/bags")
    def get_bags() -> list[dict]:
        return store.list_bags()

    @app.get("/api/bags/{bag_id}")
    def get_bag(bag_id: str) -> dict:
        record = _record(bag_id)
        return {"id": record["id"], "name": record["name"],
                "uploaded_at": record["uploaded_at"], **record["analysis"]}

    @app.delete("/api/bags/{bag_id}", status_code=204)
    def delete_bag(bag_id: str) -> None:
        _record(bag_id)
        store.delete(bag_id)

    @app.get("/api/bags/{bag_id}/topics")
    def get_topics(bag_id: str) -> dict:
        return _record(bag_id)["analysis"]["topics"]

    @app.get("/api/bags/{bag_id}/anomalies")
    def get_anomalies(
        bag_id: str,
        topic: str | None = None,
        kind: str | None = None,
        severity: str | None = None,
        start: int | None = None,
        end: int | None = None,
    ) -> list[dict]:
        anomalies = _record(bag_id)["analysis"]["anomalies"]
        if topic:
            anomalies = [a for a in anomalies if a["topic"] == topic]
        if kind:
            kinds = set(kind.split(","))
            anomalies = [a for a in anomalies if a["kind"] in kinds]
        if severity:
            severities = set(severity.split(","))
            anomalies = [a for a in anomalies if a["severity"] in severities]
        if start is not None:
            anomalies = [a for a in anomalies
                         if (a["end_time"] or a["start_time"]) >= start]
        if end is not None:
            anomalies = [a for a in anomalies if a["start_time"] <= end]
        return anomalies

    @app.get("/api/bags/{bag_id}/fields")
    def get_fields(bag_id: str, topic: str) -> list[dict]:
        topics = _record(bag_id)["analysis"]["topics"]
        if topic not in topics:
            raise HTTPException(404, f"Unknown topic: {topic}")
        return topics[topic]["fields"]

    @app.get("/api/bags/{bag_id}/timeseries")
    def get_timeseries(
        bag_id: str,
        topic: str,
        field: str,
        start: int | None = None,
        end: int | None = None,
        max_points: int = Query(default=2000, ge=2, le=50_000),
    ) -> dict:
        _record(bag_id)
        try:
            return extract_timeseries(
                store.bagdir(bag_id), topic, field,
                start=start, end=end, max_points=max_points,
            )
        except KeyError:
            raise HTTPException(404, f"Unknown topic: {topic}") from None

    @app.get("/api/bags/{bag_id}/messages")
    def get_messages(
        bag_id: str,
        topic: str,
        start: int | None = None,
        end: int | None = None,
        offset: int = Query(default=0, ge=0),
        limit: int = Query(default=25, ge=1, le=500),
    ) -> dict:
        _record(bag_id)
        try:
            return list_messages(
                store.bagdir(bag_id), topic,
                start=start, end=end, offset=offset, limit=limit,
            )
        except KeyError:
            raise HTTPException(404, f"Unknown topic: {topic}") from None

    # -- test reports -----------------------------------------------------------

    @app.post("/api/test-reports", status_code=201)
    def add_report(report: dict) -> dict:
        return store.add_report(report)

    @app.get("/api/test-reports")
    def get_reports() -> list[dict]:
        return store.list_reports()

    @app.get("/api/test-reports/{report_id}")
    def get_report(report_id: str) -> dict:
        try:
            return store.get_report(report_id)
        except KeyError:
            raise HTTPException(404, f"Unknown report id: {report_id}") from None

    # Serve the built frontend when available (single-command deployment).
    dist = _REPO_ROOT / "frontend" / "dist"
    if dist.exists():
        app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")

    return app


app = create_app()


def run() -> None:
    import uvicorn

    uvicorn.run(
        "bag_api.main:app",
        host=os.environ.get("BAG_CHECK_HOST", "127.0.0.1"),
        port=int(os.environ.get("BAG_CHECK_PORT", "8000")),
    )


if __name__ == "__main__":
    run()
