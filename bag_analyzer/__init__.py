"""Core library for parsing and analyzing rosbag2 recordings.

Pure Python (built on ``rosbags``) — no ROS 2 installation required.
"""

from bag_analyzer.analysis import AnalysisConfig, BagAnalysis, TopicAnalysis, analyze_bag
from bag_analyzer.anomalies import Anomaly
from bag_analyzer.bagio import BagInputError, open_bag, prepare_bag_dir
from bag_analyzer.stats import TopicStats

__all__ = [
    "AnalysisConfig",
    "Anomaly",
    "BagAnalysis",
    "BagInputError",
    "TopicAnalysis",
    "TopicStats",
    "analyze_bag",
    "open_bag",
    "prepare_bag_dir",
]
