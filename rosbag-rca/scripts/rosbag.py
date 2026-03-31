"""Compatibility shim: wraps the standalone `rosbags` library to provide the
classic `rosbag.Bag` API used by the investigation scripts.

ROS1's `rosbag` package is not on PyPI and requires a full ROS apt install.
The `rosbags` library (pip install rosbags) provides a standalone reader but
with a different API.  This module bridges the gap so all existing scripts
work unchanged with ``import rosbag; bag = rosbag.Bag(path)``.

Place this file in the same directory as the scripts (rosbag-rca/scripts/)
so that ``import rosbag`` resolves here before hitting the system path.

Requires: pip install rosbags
"""
from __future__ import annotations

import pathlib
from collections import namedtuple
from typing import Iterable, Optional

from rosbags.rosbag1 import Reader
from rosbags.typesys import Stores, get_typestore

_typestore = get_typestore(Stores.ROS1_NOETIC)

# Mimic the named tuple returned by ROS1 rosbag.Bag.get_type_and_topic_info()
_TopicTuple = namedtuple("TopicTuple", ["msg_type", "message_count", "connections", "frequency"])


class _Time:
    """Minimal rospy.Time stand-in exposing .to_sec() and .secs/.nsecs."""

    __slots__ = ("_nsec",)

    def __init__(self, nsec: int):
        self._nsec = nsec

    def to_sec(self) -> float:
        return self._nsec / 1e9

    @property
    def secs(self) -> int:
        return int(self._nsec // 1_000_000_000)

    @property
    def nsecs(self) -> int:
        return int(self._nsec % 1_000_000_000)


class Bag:
    """Drop-in replacement for ``rosbag.Bag`` backed by ``rosbags.rosbag1.Reader``."""

    def __init__(self, path: str | pathlib.Path, mode: str = "r"):
        if mode != "r":
            raise NotImplementedError("Only read mode ('r') is supported by this shim")
        self._path = pathlib.Path(path)
        self._reader = Reader(self._path)
        self._reader.open()

    # -- context manager -----------------------------------------------------
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        self._reader.close()

    # -- time helpers --------------------------------------------------------
    def get_start_time(self) -> float:
        return self._reader.start_time / 1e9

    def get_end_time(self) -> float:
        return self._reader.end_time / 1e9

    # -- topic info ----------------------------------------------------------
    def get_type_and_topic_info(self, topic_filters=None):
        """Return ``(msg_types_dict, topics_dict)`` matching the ROS1 API.

        ``topics_dict[topic_name]`` has ``.msg_type`` and ``.message_count``.
        """
        msg_types: dict[str, str] = {}
        topics: dict[str, _TopicTuple] = {}

        for topic_name, info in self._reader.topics.items():
            if topic_filters and topic_name not in topic_filters:
                continue
            duration_sec = (self._reader.end_time - self._reader.start_time) / 1e9
            freq = info.msgcount / duration_sec if duration_sec > 0 else 0.0
            topics[topic_name] = _TopicTuple(
                msg_type=info.msgtype,
                message_count=info.msgcount,
                connections=len(info.connections),
                frequency=freq,
            )
            if info.msgtype:
                msg_types[info.msgtype] = ""  # ROS1 stores md5 here; not needed

        return msg_types, topics

    # -- message iteration ---------------------------------------------------
    def read_messages(
        self,
        topics: Optional[Iterable[str]] = None,
        start_time=None,
        end_time=None,
    ):
        """Yield ``(topic_name, deserialized_msg, time)`` like ROS1.

        Parameters
        ----------
        topics : list[str] | None
            Topic names to include.  ``None`` means all topics.
        start_time, end_time : ignored
            Accepted for API compatibility but not currently implemented.
        """
        # Build connection filter
        if topics is not None:
            topic_set = set(topics)
            connections = [
                c for c in self._reader.connections
                if c.topic in topic_set
            ]
        else:
            connections = ()

        for connection, timestamp_ns, rawdata in self._reader.messages(connections=connections):
            msg = _typestore.deserialize_ros1(rawdata, connection.msgtype)
            yield connection.topic, msg, _Time(timestamp_ns)
