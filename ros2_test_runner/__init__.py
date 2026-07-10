"""Automated test runner for ROS 2 nodes.

Launches nodes, records a bag with ``ros2 bag record``, analyzes the
recording with :mod:`bag_analyzer`, and evaluates declarative assertions
from a YAML spec.
"""

from ros2_test_runner.spec import TestSpec, load_spec
from ros2_test_runner.assertions import evaluate_spec

__all__ = ["TestSpec", "load_spec", "evaluate_spec"]
