"""Turn user-supplied bag inputs into readable rosbag2 directories.

Accepted inputs:
  - a rosbag2 directory (contains ``metadata.yaml``)
  - a ``.zip`` archive of a rosbag2 directory
  - a bare ``.db3``/``.sqlite3`` storage file (``metadata.yaml`` is
    synthesized from the SQLite ``topics``/``messages`` tables)
"""

from __future__ import annotations

import shutil
import sqlite3
import zipfile
from pathlib import Path

import yaml
from rosbags.highlevel import AnyReader


class BagInputError(Exception):
    """The supplied file/directory is not a usable rosbag2 input."""


def open_bag(bagdir: Path) -> AnyReader:
    """Create an AnyReader for a prepared rosbag2 directory (call .open() or use as ctx)."""
    return AnyReader([bagdir])


def prepare_bag_dir(source: Path, workdir: Path) -> Path:
    """Normalize *source* into a rosbag2 directory under *workdir* and return it.

    *workdir* must be a fresh directory owned by the caller; files may be
    copied or extracted into it.
    """
    source = Path(source)
    if source.is_dir():
        if not (source / "metadata.yaml").exists():
            db3s = sorted(source.glob("*.db3")) + sorted(source.glob("*.sqlite3"))
            if not db3s:
                raise BagInputError(
                    f"{source} is not a rosbag2 directory (no metadata.yaml found)"
                )
            _synthesize_sqlite_metadata(source, db3s)
        return source

    if not source.is_file():
        raise BagInputError(f"{source} does not exist")

    suffix = source.suffix.lower()
    if suffix == ".zip":
        return _prepare_from_zip(source, workdir)
    if suffix in (".db3", ".sqlite3"):
        bagdir = workdir / source.stem
        bagdir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, bagdir / source.name)
        _synthesize_sqlite_metadata(bagdir, [bagdir / source.name])
        return bagdir
    if suffix == ".mcap":
        raise BagInputError(
            "Bare .mcap files are not supported: zip the full bag directory "
            "(including metadata.yaml) and upload the archive instead."
        )
    raise BagInputError(f"Unsupported input type: {source.name}")


def _prepare_from_zip(archive: Path, workdir: Path) -> Path:
    dest = workdir / archive.stem
    dest.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(archive) as zf:
            total = sum(i.file_size for i in zf.infolist())
            if total > 20 * 1024**3:
                raise BagInputError("Archive expands to more than 20 GB, refusing")
            for info in zf.infolist():
                # Guard against path traversal.
                target = dest / info.filename
                if not target.resolve().is_relative_to(dest.resolve()):
                    raise BagInputError(f"Archive contains unsafe path: {info.filename}")
            zf.extractall(dest)
    except zipfile.BadZipFile as exc:
        raise BagInputError(f"Not a valid zip archive: {archive.name}") from exc

    metadatas = sorted(dest.rglob("metadata.yaml"))
    if metadatas:
        return metadatas[0].parent

    db3s = sorted(dest.rglob("*.db3")) + sorted(dest.rglob("*.sqlite3"))
    if db3s:
        bagdir = db3s[0].parent
        _synthesize_sqlite_metadata(bagdir, [p for p in db3s if p.parent == bagdir])
        return bagdir
    raise BagInputError("Archive contains neither metadata.yaml nor a .db3 storage file")


def _synthesize_sqlite_metadata(bagdir: Path, db3s: list[Path]) -> None:
    """Write a minimal metadata.yaml derived from sqlite3 storage files."""
    topics: dict[str, dict] = {}
    message_count = 0
    start_ns: int | None = None
    end_ns: int | None = None

    for db3 in db3s:
        try:
            con = sqlite3.connect(f"file:{db3.as_posix()}?mode=ro", uri=True)
        except sqlite3.Error as exc:
            raise BagInputError(f"Cannot open {db3.name} as SQLite: {exc}") from exc
        try:
            try:
                rows = con.execute(
                    "SELECT id, name, type, serialization_format FROM topics"
                ).fetchall()
            except sqlite3.Error as exc:
                raise BagInputError(
                    f"{db3.name} is not a rosbag2 sqlite3 storage file: {exc}"
                ) from exc
            id_to_name = {row[0]: row[1] for row in rows}
            for _tid, name, msgtype, fmt in rows:
                topics.setdefault(
                    name,
                    {
                        "topic_metadata": {
                            "name": name,
                            "type": msgtype,
                            "serialization_format": fmt or "cdr",
                            "offered_qos_profiles": "",
                        },
                        "message_count": 0,
                    },
                )
            for tid, count, tmin, tmax in con.execute(
                "SELECT topic_id, COUNT(*), MIN(timestamp), MAX(timestamp) "
                "FROM messages GROUP BY topic_id"
            ):
                name = id_to_name.get(tid)
                if name is None:
                    continue
                topics[name]["message_count"] += count
                message_count += count
                start_ns = tmin if start_ns is None else min(start_ns, tmin)
                end_ns = tmax if end_ns is None else max(end_ns, tmax)
        finally:
            con.close()

    if start_ns is None:
        start_ns, end_ns = 0, 0

    metadata = {
        "rosbag2_bagfile_information": {
            "version": 4,
            "storage_identifier": "sqlite3",
            "relative_file_paths": [p.name for p in db3s],
            "starting_time": {"nanoseconds_since_epoch": int(start_ns)},
            "duration": {"nanoseconds": int(end_ns - start_ns)},
            "message_count": int(message_count),
            "compression_format": "",
            "compression_mode": "",
            "topics_with_message_count": list(topics.values()),
        }
    }
    (bagdir / "metadata.yaml").write_text(
        yaml.safe_dump(metadata, sort_keys=False), encoding="utf-8"
    )
