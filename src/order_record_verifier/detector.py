"""时序矛盾检测引擎 - 检测医嘱与病历之间的时序矛盾"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Set


from .timeline_builder import EventType, PatientTimeline, TimelineBuilder
from .semantic_detector import SemanticContradictionDetector, SEMANTIC_RULES

logger = logging.getLogger(__name__)


class ContradictionType(Enum):
    """矛盾类型枚举"""
    # 时序反转
    TIME_REVERSAL = "TIME_REVERSAL"  # 医嘱时间在出院记录之后
    # 倒填时间
    BACKFILL_TIME = "BACKFILL_TIME"  # 医嘱/病历时间在科室关闭时间外
    # 文书节奏异常
    RHYTHM_ANOMALY = "RHYTHM_ANOMALY"  # 病历书写节奏异常（突击补写）
    # 语义矛盾
    SEMANTIC_CONFLICT = "SEMANTIC_CONFLICT"  # 医嘱内容与病历描述冲突


class Severity(Enum):
    """严重度等级"""
    CRITICAL = "CRITICAL"  # 严重（必须关注）
    WARNING = "WARNING"  # 警告（需要审查）
    INFO = "INFO"  # 提示（供参考）


@dataclass
class Contradiction:
    """时序矛盾"""
    contradiction_id: str
    contradiction_type: ContradictionType
    severity: Severity
    patient_id: str
    event_time: datetime
    description: str
    details: Dict
    related_events: List[str] = field(default_factory=list)  # 相关事件ID列表

    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            "contradiction_id": self.contradiction_id,
            "contradiction_type": self.contradiction_type.value,
            "severity": self.severity.value,
            "patient_id": self.patient_id,
            "event_time": self.event_time.isoformat() if self.event_time else None,
            "description": self.description,
            "details": self.details,
            "related_events": self.related_events,
        }


@dataclass
class DepartmentConfig:
    """科室配置"""
    name: str
    work_start_hour: int = 8  # 工作开始时间（小时）
    work_end_hour: int = 18  # 工作结束时间（小时）
    # 特殊日期（假期等）格式：YYYY-MM-DD
    holidays: Set[str] = field(default_factory=set)

    def is_within_work_hours(self, dt: datetime) -> bool:
        """判断时间是否在工作时间范围内"""
        # 检查是否是假期
        date_str = dt.strftime("%Y-%m-%d")
        if date_str in self.holidays:
            return False

        # 检查是否在工作时间
        hour = dt.hour
        return self.work_start_hour <= hour < self.work_end_hour


# 默认科室配置
DEFAULT_DEPARTMENT_CONFIG = {
    "心内科": DepartmentConfig("心内科"),
    "神经内科": DepartmentConfig("神经内科"),
    "消化内科": DepartmentConfig("消化内科"),
    "呼吸内科": DepartmentConfig("呼吸内科"),
    "内分泌科": DepartmentConfig("内分泌科"),
    "肾内科": DepartmentConfig("肾内科"),
    "血液科": DepartmentConfig("血液科"),
    "肿瘤科": DepartmentConfig("肿瘤科"),
    "骨科": DepartmentConfig("骨科"),
    "普外科": DepartmentConfig("普外科"),
}


class TemporalContradictionDetector:
    """时序矛盾检测器

    检测规则：
    1. 时序反转检测：医嘱时间 > 病历中出院记录时间
    2. 倒填时间检测：医嘱/病历时间在科室关闭时间外（默认8:00-18:00）
    3. 文书节奏异常检测：单患者病历书写时间间隔 < 科室平均间隔的1/5
    """

    def __init__(
        self,
        department_config: Optional[Dict[str, DepartmentConfig]] = None,
        rhythm_threshold_factor: float = 0.2,  # 节奏异常阈值因子
    ):
        """
        初始化时序矛盾检测器

        Args:
            department_config: 科室配置字典，默认使用 DEFAULT_DEPARTMENT_CONFIG
            rhythm_threshold_factor: 节奏异常阈值因子，默认0.2（即科室平均间隔的1/5）
        """
        self._department_config = department_config or DEFAULT_DEPARTMENT_CONFIG.copy()
        self._rhythm_threshold_factor = rhythm_threshold_factor
        self._contradictions: List[Contradiction] = []
        self._contradiction_counter = 0

    def detect(
        self, timeline_builder: TimelineBuilder
    ) -> List[Contradiction]:
        """
        执行所有矛盾检测

        Args:
            timeline_builder: 时间线构建器（已构建完成）

        Returns:
            检测到的矛盾列表
        """
        self._contradictions = []
        self._contradiction_counter = 0

        logger.info("开始时序矛盾检测...")

        # 获取所有患者时间线
        patient_timelines = timeline_builder.get_all_timelines()

        # 检测每种矛盾类型
        self._detect_time_reversal(patient_timelines)
        self._detect_backfill_time(patient_timelines)
        self._detect_rhythm_anomaly(patient_timelines)

        logger.info(f"矛盾检测完成，共发现 {len(self._contradictions)} 个矛盾")
        return self._contradictions

    def detect_semantic(
        self,
        timeline_builder: TimelineBuilder,
        include_semantic: bool = True,
    ) -> List[Contradiction]:
        """
        执行语义矛盾检测（可选）

        Args:
            timeline_builder: 时间线构建器（已构建完成）
            include_semantic: 是否包含语义矛盾检测，默认True

        Returns:
            检测到的矛盾列表（包含时序矛盾 + 语义矛盾）
        """
        # 先执行基础时序矛盾检测
        if not self._contradictions:
            self.detect(timeline_builder)

        if include_semantic:
            logger.info("开始语义矛盾检测...")

            # 创建语义矛盾检测器
            semantic_detector = SemanticContradictionDetector(rules=SEMANTIC_RULES)

            # 检测语义矛盾
            semantic_contradictions = semantic_detector.detect(
                timeline_builder, existing_contradictions=self._contradictions
            )

            # 将语义矛盾添加到列表
            for sem_c in semantic_contradictions:
                self._contradiction_counter += 1
                # 重新编号以主检测器的计数器为准
                sem_c.contradiction_id = f"CNTR-{self._contradiction_counter:04d}"
                self._contradictions.append(sem_c)

            logger.info(f"语义矛盾检测完成，新增 {len(semantic_contradictions)} 个矛盾")

        return self._contradictions

    def _detect_time_reversal(
        self, patient_timelines: Dict[str, PatientTimeline]
    ) -> None:
        """检测时序反转：医嘱时间在出院记录之后"""
        logger.debug("检测时序反转...")

        for patient_id, timeline in patient_timelines.items():
            # 查找出院记录时间
            discharge_time = None
            for event in timeline.events:
                if (
                    event.event_type == EventType.RECORD
                    and event.event_subtype == "出院记录"
                ):
                    discharge_time = event.event_time
                    break

            if discharge_time is None:
                continue

            # 检查是否有医嘱时间在出院记录之后
            for event in timeline.events:
                if event.event_type == EventType.ORDER and event.event_time > discharge_time:
                    self._add_contradiction(
                        contradiction_type=ContradictionType.TIME_REVERSAL,
                        severity=Severity.CRITICAL,
                        patient_id=patient_id,
                        event_time=event.event_time,
                        description=(
                            f"医嘱时间（{event.event_time.strftime('%Y-%m-%d %H:%M:%S')}）"
                            f"晚于出院记录时间（{discharge_time.strftime('%Y-%m-%d %H:%M:%S')}）"
                        ),
                        details={
                            "order_time": event.event_time.isoformat(),
                            "order_content": event.content,
                            "discharge_time": discharge_time.isoformat(),
                            "order_type": event.event_subtype,
                            "department": event.department,
                            "doctor_id": event.doctor_id,
                        },
                        related_events=[f"{patient_id}_{event.event_time.timestamp()}"],
                    )

    def _detect_backfill_time(
        self, patient_timelines: Dict[str, PatientTimeline]
    ) -> None:
        """检测倒填时间：事件时间在科室关闭时间外"""
        logger.debug("检测倒填时间...")

        for patient_id, timeline in patient_timelines.items():
            for event in timeline.events:
                dept_name = event.department
                if not dept_name:
                    continue

                # 获取科室配置
                dept_config = self._department_config.get(dept_name)
                if dept_config is None:
                    # 如果没有配置，使用默认配置
                    dept_config = DepartmentConfig(dept_name)

                # 检查是否在工作时间外
                if not dept_config.is_within_work_hours(event.event_time):
                    self._add_contradiction(
                        contradiction_type=ContradictionType.BACKFILL_TIME,
                        severity=Severity.WARNING,
                        patient_id=patient_id,
                        event_time=event.event_time,
                        description=(
                            f"{event.event_type.value}时间（{event.event_time.strftime('%Y-%m-%d %H:%M:%S')}）"
                            f"在科室（{dept_name}）非工作时间"
                        ),
                        details={
                            "event_time": event.event_time.isoformat(),
                            "department": dept_name,
                            "work_start_hour": dept_config.work_start_hour,
                            "work_end_hour": dept_config.work_end_hour,
                            "event_type": event.event_type.value,
                            "event_subtype": event.event_subtype,
                            "content": event.content,
                            "doctor_id": event.doctor_id,
                        },
                        related_events=[f"{patient_id}_{event.event_time.timestamp()}"],
                    )

    def _detect_rhythm_anomaly(
        self, patient_timelines: Dict[str, PatientTimeline]
    ) -> None:
        """检测文书节奏异常：单患者病历书写时间间隔异常小"""
        logger.debug("检测文书节奏异常...")

        # 计算全院各科室的平均病历书写间隔（排除入院记录到首次病程记录）
        dept_intervals = self._calculate_department_intervals(patient_timelines)

        if not dept_intervals:
            logger.warning("无法计算科室平均间隔，跳过节奏异常检测")
            return

        # 计算阈值 = 科室平均间隔 * threshold_factor
        dept_thresholds = {
            dept: interval * self._rhythm_threshold_factor
            for dept, interval in dept_intervals.items()
        }

        logger.debug(f"科室书写间隔阈值（秒）: {dept_thresholds}")

        # 检测每个患者的节奏异常
        for patient_id, timeline in patient_timelines.items():
            # 按时间排序的事件（已经是排序的）
            record_events = [
                e for e in timeline.events
                if e.event_type == EventType.RECORD
            ]

            if len(record_events) < 2:
                continue

            # 检查连续病历事件的时间间隔
            for i in range(1, len(record_events)):
                prev_event = record_events[i - 1]
                curr_event = record_events[i]

                # 排除"入院记录"到"首次病程记录"的短间隔
                # 这是正常临床工作流程，不应标记为异常
                if (prev_event.event_subtype == "入院记录"
                        and curr_event.event_subtype == "首次病程记录"):
                    continue

                # 计算时间间隔（秒）
                interval_seconds = (curr_event.event_time - prev_event.event_time).total_seconds()

                # 获取科室阈值
                dept = curr_event.department
                threshold = dept_thresholds.get(dept, 300)  # 默认5分钟阈值

                if interval_seconds < threshold:
                    self._add_contradiction(
                        contradiction_type=ContradictionType.RHYTHM_ANOMALY,
                        severity=Severity.WARNING,
                        patient_id=patient_id,
                        event_time=curr_event.event_time,
                        description=(
                            f"病历书写节奏异常："
                            f"本次病历（{curr_event.event_time.strftime('%Y-%m-%d %H:%M:%S')}）"
                            f"与前次病历（{prev_event.event_time.strftime('%Y-%m-%d %H:%M:%S')}）"
                            f"仅间隔 {interval_seconds:.0f} 秒，"
                            f"低于科室（{dept}）平均间隔的1/5（{threshold:.0f}秒）"
                        ),
                        details={
                            "curr_event_time": curr_event.event_time.isoformat(),
                            "prev_event_time": prev_event.event_time.isoformat(),
                            "interval_seconds": interval_seconds,
                            "department": dept,
                            "department_avg_interval": dept_intervals.get(dept, 0),
                            "threshold_seconds": threshold,
                            "curr_event_type": curr_event.event_subtype,
                            "curr_content": curr_event.content,
                            "doctor_id": curr_event.doctor_id,
                        },
                        related_events=[
                            f"{patient_id}_{prev_event.event_time.timestamp()}",
                            f"{patient_id}_{curr_event.event_time.timestamp()}",
                        ],
                    )

    def _calculate_department_intervals(
        self, patient_timelines: Dict[str, PatientTimeline]
    ) -> Dict[str, float]:
        """计算各科室的平均病历书写间隔（秒）

        排除"入院记录"到"首次病程记录"的短间隔，因为这是正常临床工作流程
        """
        dept_intervals: Dict[str, List[float]] = {}

        for patient_id, timeline in patient_timelines.items():
            # 获取该患者的病历事件
            record_events = [
                e for e in timeline.events
                if e.event_type == EventType.RECORD
            ]

            if len(record_events) < 2:
                continue

            # 按时间排序
            record_events.sort(key=lambda e: e.event_time)

            # 计算连续事件间隔
            for i in range(1, len(record_events)):
                prev_event = record_events[i - 1]
                curr_event = record_events[i]

                # 排除"入院记录"到"首次病程记录"的短间隔（正常临床流程）
                if (prev_event.event_subtype == "入院记录"
                        and curr_event.event_subtype == "首次病程记录"):
                    continue

                dept = curr_event.department
                if not dept:
                    continue

                interval = (
                    curr_event.event_time - prev_event.event_time
                ).total_seconds()

                # 排除明显异常的间隔（如跨天）
                if 0 < interval < 86400:  # 小于24小时
                    if dept not in dept_intervals:
                        dept_intervals[dept] = []
                    dept_intervals[dept].append(interval)

        # 计算各科室平均间隔
        result = {}
        for dept, intervals in dept_intervals.items():
            if intervals:
                result[dept] = sum(intervals) / len(intervals)

        return result

    def _add_contradiction(
        self,
        contradiction_type: ContradictionType,
        severity: Severity,
        patient_id: str,
        event_time: datetime,
        description: str,
        details: Dict,
        related_events: List[str],
    ) -> None:
        """添加矛盾"""
        self._contradiction_counter += 1
        contradiction = Contradiction(
            contradiction_id=f"CNTR-{self._contradiction_counter:04d}",
            contradiction_type=contradiction_type,
            severity=severity,
            patient_id=patient_id,
            event_time=event_time,
            description=description,
            details=details,
            related_events=related_events,
        )
        self._contradictions.append(contradiction)
        logger.debug(f"检测到矛盾: {contradiction.contradiction_id} - {description}")

    def get_contradictions(
        self,
        severity: Optional[Severity] = None,
        contradiction_type: Optional[ContradictionType] = None,
        patient_id: Optional[str] = None,
    ) -> List[Contradiction]:
        """
        获取矛盾列表（可按条件过滤）

        Args:
            severity: 严重度过滤
            contradiction_type: 矛盾类型过滤
            patient_id: 患者ID过滤

        Returns:
            过滤后的矛盾列表
        """
        result = self._contradictions

        if severity is not None:
            result = [c for c in result if c.severity == severity]

        if contradiction_type is not None:
            result = [c for c in result if c.contradiction_type == contradiction_type]

        if patient_id is not None:
            result = [c for c in result if c.patient_id == patient_id]

        return result

    def get_statistics(self) -> Dict:
        """获取矛盾统计信息"""
        if not self._contradictions:
            return {
                "total": 0,
                "by_severity": {},
                "by_type": {},
                "by_patient": {},
                "by_department": {},
            }

        stats: Dict[str, Any] = {
            "total": len(self._contradictions),
            "by_severity": {},
            "by_type": {},
            "by_patient": {},
            "by_department": {},
        }

        for c in self._contradictions:
            # by_severity
            severity_key = c.severity.value
            stats["by_severity"][severity_key] = (
                stats["by_severity"].get(severity_key, 0) + 1
            )

            # by_type
            type_key = c.contradiction_type.value
            stats["by_type"][type_key] = stats["by_type"].get(type_key, 0) + 1

            # by_patient
            stats["by_patient"][c.patient_id] = (
                stats["by_patient"].get(c.patient_id, 0) + 1
            )

            # by_department
            dept = c.details.get("department", "未知")
            stats["by_department"][dept] = stats["by_department"].get(dept, 0) + 1

        return stats

    def to_dict_list(self) -> List[Dict]:
        """将矛盾列表转换为字典列表"""
        return [c.to_dict() for c in self._contradictions]