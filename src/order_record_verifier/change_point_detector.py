"""变点检测模块 - 使用 ruptures 库检测医嘱/病历时间序列的变点，识别节奏突变"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import numpy as np
import ruptures as rpt

from .timeline_builder import EventType, PatientTimeline, TimelineBuilder, TimelineEvent

logger = logging.getLogger(__name__)


@dataclass
class ChangePoint:
    """变点"""
    index: int  # 变点在事件序列中的索引
    timestamp: datetime  # 变点时间
    event_type: EventType  # 事件类型
    patient_id: str  # 患者ID
    segment_before_mean: float  # 变点前段平均间隔（秒）
    segment_after_mean: float  # 变点后段平均间隔（秒）
    change_ratio: float  # 变化比例（后/前）

    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            "index": self.index,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "event_type": self.event_type.value,
            "patient_id": self.patient_id,
            "segment_before_mean": self.segment_before_mean,
            "segment_after_mean": self.segment_after_mean,
            "change_ratio": self.change_ratio,
        }


@dataclass
class ChangePointResult:
    """变点检测结果"""
    patient_id: str
    change_points: List[ChangePoint] = field(default_factory=list)
    intervals: List[float] = field(default_factory=list)  # 间隔序列（秒）
    event_times: List[datetime] = field(default_factory=list)  # 事件时间序列
    event_types: List[str] = field(default_factory=list)  # 事件类型序列
    algorithm: str = ""  # 使用的算法
    pen_value: float = 0.0  # 惩罚值

    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            "patient_id": self.patient_id,
            "change_points": [cp.to_dict() for cp in self.change_points],
            "intervals": self.intervals,
            "event_times": [t.isoformat() for t in self.event_times],
            "event_types": self.event_types,
            "algorithm": self.algorithm,
            "pen_value": self.pen_value,
        }

    def get_visualization_data(self) -> dict:
        """获取可视化数据"""
        return {
            "patient_id": self.patient_id,
            "intervals": self.intervals,
            "event_times": [t.isoformat() for t in self.event_times],
            "event_types": self.event_types,
            "change_point_indices": [cp.index for cp in self.change_points],
        }


class ChangePointDetector:
    """变点检测器

    使用 ruptures 库检测病历/医嘱时间序列中的变点，
    识别书写/执行节奏的突变（突击补写、节奏异常等）
    """

    def __init__(
        self,
        min_segment_length: int = 3,  # 最少事件数
        pen_value: Optional[float] = None,  # 惩罚值（自动计算为 None）
        algorithm: str = "rbf",  # 算法：rbf, linear, normal
    ):
        """
        初始化变点检测器

        Args:
            min_segment_length: 最小分段长度（事件数）
            pen_value: 惩罚值，默认自动计算
            algorithm: 变点检测算法（rbf, linear, normal）
        """
        self._min_segment_length = min_segment_length
        self._pen_value = pen_value
        self._algorithm = algorithm
        self._results: Dict[str, ChangePointResult] = {}

    def detect(
        self,
        timeline_builder: TimelineBuilder,
        target_event_type: Optional[EventType] = None,
    ) -> Dict[str, ChangePointResult]:
        """
        对所有患者时间线执行变点检测

        Args:
            timeline_builder: 时间线构建器（已构建完成）
            target_event_type: 目标事件类型，默认检测病历(RECORD)

        Returns:
            患者ID到变点检测结果的字典
        """
        self._results = {}
        patient_timelines = timeline_builder.get_all_timelines()

        logger.info(f"开始变点检测，共 {len(patient_timelines)} 个患者...")

        for patient_id, timeline in patient_timelines.items():
            result = self._detect_patient(patient_id, timeline, target_event_type)
            self._results[patient_id] = result

        logger.info(f"变点检测完成，发现变点的患者数：{self._get_patients_with_change_points()}")
        return self._results

    def _detect_patient(
        self,
        patient_id: str,
        timeline: PatientTimeline,
        target_event_type: Optional[EventType] = None,
    ) -> ChangePointResult:
        """
        检测单个患者的变点

        Args:
            patient_id: 患者ID
            timeline: 患者时间线
            target_event_type: 目标事件类型

        Returns:
            变点检测结果
        """
        # 筛选目标事件类型
        if target_event_type is None:
            # 默认检测病历
            target_event_type = EventType.RECORD

        events = [e for e in timeline.events if e.event_type == target_event_type]

        if len(events) < self._min_segment_length + 1:
            # 事件数太少，无法进行变点检测
            return ChangePointResult(
                patient_id=patient_id,
                algorithm=f"Pelt-{self._algorithm}",
            )

        # 构建时间间隔序列
        intervals, event_times, event_types = self._build_interval_sequence(events)

        if len(intervals) < self._min_segment_length:
            return ChangePointResult(
                patient_id=patient_id,
                algorithm=f"Pelt-{self._algorithm}",
            )

        # 执行变点检测
        change_point_indices = self._detect_change_points(np.array(intervals))

        # 解析变点
        change_points = self._parse_change_points(
            patient_id, events, intervals, change_point_indices
        )

        result = ChangePointResult(
            patient_id=patient_id,
            change_points=change_points,
            intervals=intervals,
            event_times=event_times,
            event_types=[et.value for et in event_types],
            algorithm=f"Pelt-{self._algorithm}",
            pen_value=self._pen_value or 0.0,
        )

        return result

    def _build_interval_sequence(
        self, events: List[TimelineEvent]
    ) -> Tuple[List[float], List[datetime], List[EventType]]:
        """
        从事件序列构建时间间隔序列

        Args:
            events: 排序后的事件列表

        Returns:
            (间隔序列(秒), 事件时间序列, 事件类型序列)
        """
        intervals = []
        event_times = []
        event_types = []

        for i in range(1, len(events)):
            # 时间间隔（秒）
            interval = (events[i].event_time - events[i - 1].event_time).total_seconds()
            intervals.append(interval)
            event_times.append(events[i].event_time)
            event_types.append(events[i].event_type)

        return intervals, event_times, event_types

    def _detect_change_points(self, signal: np.ndarray) -> List[int]:
        """
        使用 Pelt 算法检测变点

        Args:
            signal: 时间间隔序列

        Returns:
            变点索引列表
        """
        if len(signal) < self._min_segment_length + 1:
            return []

        # 对信号进行对数变换以处理高方差
        # 避免 log(0)，将0替换为1
        signal_safe = np.where(signal == 0, 1, signal)
        signal_log = np.log1p(signal_safe)  # log1p = log(1 + x)

        # 自动计算惩罚值（在对数域计算）
        pen = self._pen_value
        if pen is None:
            n = len(signal_log)
            # 在对数域使用MAD
            median_log = np.median(signal_log)
            mad_log = np.median(np.abs(signal_log - median_log))
            if mad_log > 0.01:  # 避免除以接近0的数
                pen = 1.482 * mad_log * np.log(n)
            else:
                # fallback：使用标准差
                pen = np.std(signal_log) * 0.5

        # 选择算法
        if self._algorithm == "rbf":
            model = "rbf"
        elif self._algorithm == "linear":
            model = "linear"
        elif self._algorithm == "normal":
            model = "normal"
        else:
            model = "rbf"

        # 使用 Pelt 算法（在对数域检测）
        algo = rpt.Pelt(model=model, min_size=self._min_segment_length).fit(signal_log)
        result = algo.predict(pen=pen)

        # 移除最后一个点（它代表整个序列结束）
        if result and result[-1] == len(signal):
            result = result[:-1]

        return result

    def _parse_change_points(
        self,
        patient_id: str,
        events: List[TimelineEvent],
        intervals: List[float],
        change_point_indices: List[int],
    ) -> List[ChangePoint]:
        """
        解析变点结果

        Args:
            patient_id: 患者ID
            events: 完整事件列表
            intervals: 间隔序列
            change_point_indices: 变点索引

        Returns:
            变点列表
        """
        change_points = []

        for cp_idx in change_point_indices:
            if cp_idx < 1 or cp_idx >= len(events):
                continue

            # 变点对应的事件
            event = events[cp_idx]

            # 计算变点前后的平均间隔
            before_start = max(0, cp_idx - self._min_segment_length)
            after_end = min(len(intervals), cp_idx + self._min_segment_length)

            before_intervals = intervals[before_start:cp_idx]
            after_intervals = intervals[cp_idx:after_end]

            mean_before = np.mean(before_intervals) if before_intervals else 0.0
            mean_after = np.mean(after_intervals) if after_intervals else 0.0

            # 计算变化比例
            change_ratio = mean_after / mean_before if mean_before > 0 else 0.0

            change_point = ChangePoint(
                index=cp_idx,
                timestamp=event.event_time,
                event_type=event.event_type,
                patient_id=patient_id,
                segment_before_mean=float(mean_before),
                segment_after_mean=float(mean_after),
                change_ratio=float(change_ratio),
            )
            change_points.append(change_point)

            logger.debug(
                f"患者 {patient_id} 变点 @ index={cp_idx}, "
                f"time={event.event_time}, ratio={change_ratio:.2f}"
            )

        return change_points

    def _get_patients_with_change_points(self) -> int:
        """获取有变点的患者数"""
        return sum(1 for r in self._results.values() if len(r.change_points) > 0)

    def get_result(self, patient_id: str) -> Optional[ChangePointResult]:
        """
        获取指定患者的变点检测结果

        Args:
            patient_id: 患者ID

        Returns:
            变点检测结果
        """
        return self._results.get(patient_id)

    def get_all_results(self) -> Dict[str, ChangePointResult]:
        """获取所有变点检测结果"""
        return self._results

    def get_all_change_points(self) -> List[ChangePoint]:
        """获取所有变点"""
        all_cps = []
        for result in self._results.values():
            all_cps.extend(result.change_points)
        return all_cps

    def get_statistics(self) -> dict:
        """获取变点统计信息"""
        total_patients = len(self._results)
        patients_with_cp = self._get_patients_with_change_points()
        total_change_points = sum(len(r.change_points) for r in self._results.values())

        # 按变化方向统计
        sudden_increase = 0  # 节奏突然加快（间隔变小）
        sudden_decrease = 0  # 节奏突然变慢（间隔变大）

        for result in self._results.values():
            for cp in result.change_points:
                if cp.change_ratio < 0.5:  # 间隔突然变小，书写加速
                    sudden_increase += 1
                elif cp.change_ratio > 2.0:  # 间隔突然变大，书写暂停后恢复
                    sudden_decrease += 1

        return {
            "total_patients": total_patients,
            "patients_with_change_points": patients_with_cp,
            "total_change_points": total_change_points,
            "sudden_acceleration": sudden_increase,  # 突击补写嫌疑
            "sudden_deceleration": sudden_decrease,  # 节奏暂停后恢复
            "algorithm": f"Pelt-{self._algorithm}",
        }

    def get_rhythm_anomaly_candidates(
        self,
        change_ratio_threshold: float = 0.3,  # 变化比例阈值
    ) -> List[ChangePoint]:
        """
        获取节奏异常候选（用于标识突击补写）

        Args:
            change_ratio_threshold: 变化比例阈值（小于此值视为突击补写）

        Returns:
            可能的突击补写变点列表
        """
        candidates = []
        for result in self._results.values():
            for cp in result.change_points:
                if cp.change_ratio < change_ratio_threshold:
                    candidates.append(cp)

        return candidates

    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            "results": {pid: r.to_dict() for pid, r in self._results.items()},
            "statistics": self.get_statistics(),
        }