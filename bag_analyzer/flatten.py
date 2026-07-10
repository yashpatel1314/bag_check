"""Convert deserialized ROS messages into plain dicts and numeric leaf fields."""

from __future__ import annotations

from typing import Any, Iterator

import numpy as np

# Suffix used to expose the length of array fields as a plottable numeric leaf.
LENGTH_SUFFIX = ".length"

_MAX_INLINE_ARRAY = 32
_MAX_STRING = 256


def message_to_dict(msg: Any, max_array: int = _MAX_INLINE_ARRAY) -> Any:
    """JSON-safe representation of a deserialized message (for the inspector).

    Long arrays are truncated and annotated so huge payloads (images, clouds)
    stay cheap to ship to the browser.
    """
    if isinstance(msg, (bool, int, float, type(None))):
        return msg
    if isinstance(msg, str):
        if len(msg) > _MAX_STRING:
            return msg[:_MAX_STRING] + f"… (+{len(msg) - _MAX_STRING} chars)"
        return msg
    if isinstance(msg, bytes):
        return {"__bytes__": len(msg)}
    if isinstance(msg, np.generic):
        return _json_number(msg.item())
    if isinstance(msg, np.ndarray):
        if msg.size > max_array:
            head = [_json_number(v) for v in msg.ravel()[:max_array].tolist()]
            return {"__array__": True, "length": int(msg.size), "head": head}
        return [_json_number(v) if isinstance(v, (int, float)) else message_to_dict(v)
                for v in msg.tolist()]
    if isinstance(msg, (list, tuple)):
        if len(msg) > max_array:
            return {
                "__array__": True,
                "length": len(msg),
                "head": [message_to_dict(v, max_array) for v in msg[:max_array]],
            }
        return [message_to_dict(v, max_array) for v in msg]
    if hasattr(msg, "__dataclass_fields__"):
        return {
            name: message_to_dict(getattr(msg, name), max_array)
            for name in msg.__dataclass_fields__
            if name != "__msgtype__"
        }
    return repr(msg)


def _json_number(value: float | int) -> float | int | str:
    if isinstance(value, float) and (value != value or value in (float("inf"), float("-inf"))):
        return repr(value)  # 'nan' / 'inf' — JSON cannot carry these
    return value


def iter_numeric_leaves(msg: Any, prefix: str = "") -> Iterator[tuple[str, float]]:
    """Yield ``(dotted_path, value)`` for every scalar numeric leaf of *msg*.

    Array fields contribute a single ``<path>.length`` leaf instead of their
    elements, so wide arrays (laser scans, images) stay O(1).
    """
    if isinstance(msg, bool):
        yield prefix, float(msg)
        return
    if isinstance(msg, (int, float)):
        yield prefix, float(msg)
        return
    if isinstance(msg, np.generic):
        if np.issubdtype(msg.dtype, np.number) or np.issubdtype(msg.dtype, np.bool_):
            yield prefix, float(msg.item())
        return
    if isinstance(msg, (str, type(None))):
        return
    if isinstance(msg, (bytes, np.ndarray)):
        yield prefix + LENGTH_SUFFIX, float(len(msg))
        return
    if isinstance(msg, (list, tuple)):
        yield prefix + LENGTH_SUFFIX, float(len(msg))
        return
    if hasattr(msg, "__dataclass_fields__"):
        for name in msg.__dataclass_fields__:
            if name == "__msgtype__":
                continue
            child_prefix = f"{prefix}.{name}" if prefix else name
            yield from iter_numeric_leaves(getattr(msg, name), child_prefix)


def get_leaf(msg: Any, path: str) -> float | None:
    """Resolve one numeric leaf *path* (as produced by iter_numeric_leaves)."""
    if path.endswith(LENGTH_SUFFIX):
        target = _walk(msg, path[: -len(LENGTH_SUFFIX)])
        try:
            return float(len(target)) if target is not None else None
        except TypeError:
            return None
    value = _walk(msg, path)
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, np.generic):
        try:
            return float(value.item())
        except (TypeError, ValueError):
            return None
    return None


def _walk(msg: Any, path: str) -> Any:
    node = msg
    if not path:
        return node
    for part in path.split("."):
        if node is None:
            return None
        node = getattr(node, part, None)
    return node
