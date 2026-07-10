"""Shared fixtures: a synthetic rosbag2 with known stats and injected anomalies."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest
from rosbags.rosbag2 import Writer
from rosbags.typesys import Stores, get_typestore

NS = 1_000_000_000
BASE = 1_700_000_000 * NS

# Ground truth for assertions, kept next to the generator.
SENSOR_TOPIC = "/sensor/temp"      # 10 Hz Float64, 2 s gap, one NaN
CMD_TOPIC = "/cmd_vel"             # 20 Hz Twist, stops at t=5 s (stale)
CHATTER_TOPIC = "/chatter"         # 1 Hz String
ARRAY_TOPIC = "/diag/values"       # 2 Hz Float64MultiArray, varying length

SENSOR_GAP_START_I = 50            # indices 50..69 skipped -> 2 s hole
SENSOR_GAP_END_I = 70
SENSOR_NAN_I = 30
BAG_DURATION_S = 10.0


@pytest.fixture(scope="session")
def typestore():
    return get_typestore(Stores.LATEST)


@pytest.fixture(scope="session")
def synthetic_bag(tmp_path_factory, typestore) -> Path:
    bagdir = tmp_path_factory.mktemp("bags") / "synthetic"
    write_synthetic_bag(bagdir, typestore)
    return bagdir


def write_synthetic_bag(bagdir: Path, typestore) -> Path:
    Float64 = typestore.types["std_msgs/msg/Float64"]
    String = typestore.types["std_msgs/msg/String"]
    Twist = typestore.types["geometry_msgs/msg/Twist"]
    Vector3 = typestore.types["geometry_msgs/msg/Vector3"]
    MultiArray = typestore.types["std_msgs/msg/Float64MultiArray"]
    Layout = typestore.types["std_msgs/msg/MultiArrayLayout"]

    with Writer(bagdir, version=8) as writer:
        sensor = writer.add_connection(SENSOR_TOPIC, Float64.__msgtype__, typestore=typestore)
        cmd = writer.add_connection(CMD_TOPIC, Twist.__msgtype__, typestore=typestore)
        chatter = writer.add_connection(CHATTER_TOPIC, String.__msgtype__, typestore=typestore)
        diag = writer.add_connection(ARRAY_TOPIC, MultiArray.__msgtype__, typestore=typestore)

        # /sensor/temp: 10 Hz over 10 s with a 2 s dropout and one NaN sample.
        for i in range(100):
            if SENSOR_GAP_START_I <= i < SENSOR_GAP_END_I:
                continue
            value = math.nan if i == SENSOR_NAN_I else math.sin(i / 10.0) * 20 + 25
            msg = Float64(data=value)
            writer.write(sensor, BASE + i * NS // 10,
                         typestore.serialize_cdr(msg, Float64.__msgtype__))

        # /cmd_vel: 20 Hz but only for the first 5 s -> stale for the second half.
        for i in range(100):
            msg = Twist(
                linear=Vector3(x=1.0 + i * 0.01, y=0.0, z=0.0),
                angular=Vector3(x=0.0, y=0.0, z=0.1),
            )
            writer.write(cmd, BASE + i * NS // 20,
                         typestore.serialize_cdr(msg, Twist.__msgtype__))

        # /chatter: 1 Hz strings.
        for i in range(10):
            msg = String(data=f"hello world {i}")
            writer.write(chatter, BASE + i * NS,
                         typestore.serialize_cdr(msg, String.__msgtype__))

        # /diag/values: 2 Hz, array length grows so `data.length` is plottable.
        for i in range(20):
            msg = MultiArray(
                layout=Layout(dim=[], data_offset=0),
                data=np.linspace(0.0, 1.0, num=3 + i, dtype=np.float64),
            )
            writer.write(diag, BASE + i * NS // 2,
                         typestore.serialize_cdr(msg, MultiArray.__msgtype__))

    return bagdir
