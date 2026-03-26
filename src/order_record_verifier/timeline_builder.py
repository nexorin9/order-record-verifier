"""时间线构建模块 - 将医嘱和病历数据合并，构建患者级联时间线"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple

import pandas as pd

if TYPE_CHECKING:
    from data_loader import DataLoader

logger = logging.getLogger(__name__)


class EventType(Enum):
    """事件类型枚举"""
    ORDER = "ORDER"
    RECORD = "RECORD"


@dataclass
class TimelineEvent:
    """时间线事件"""
    patient_id: str
    event_time: datetime
    event_type: EventType
    event_subtype: str  # 医嘱类型或文书类型
    doctor_id: str
    department: str
    content: str
    source_data: str  # "orders" or "records"

    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            "patient_id": self.patient_id,
            "event_time": self.event_time,
            "event_type": self.event_type.value,
            "event_subtype": self.event_subtype,
            "doctor_id": self.doctor_id,
            "department": self.department,
            "content": self.content,
            "source_data": self.source_data,
        }


@dataclass
class PatientTimeline:
    """患者级联时间线"""
    patient_id: str
    events: List[TimelineEvent]
    departments: List[str]  # 涉及的科室列表
    order_count: int  # 医嘱数量
    record_count: int  # 病历数量
    time_range: Tuple[datetime, datetime]  # 时间范围

    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            "patient_id": self.patient_id,
            "events": [e.to_dict() for e in self.events],
            "departments": self.departments,
            "order_count": self.order_count,
            "record_count": self.record_count,
            "time_range": (
                self.time_range[0].isoformat() if self.time_range[0] else None,
                self.time_range[1].isoformat() if self.time_range[1] else None,
            ),
        }


class TimelineBuilder:
    """时间线构建器，将医嘱和病历数据合并构建患者级联时间线"""

    def __init__(self):
        """初始化时间线构建器"""
        self._orders_df: Optional[pd.DataFrame] = None
        self._records_df: Optional[pd.DataFrame] = None
        self._patient_timelines: Dict[str, PatientTimeline] = {}

    def load_data(
        self, orders_df: pd.DataFrame, records_df: pd.DataFrame
    ) -> None:
        """
        加载医嘱和病历数据

        Args:
            orders_df: 标准化医嘱DataFrame
            records_df: 标准化病历DataFrame
        """
        self._orders_df = orders_df.copy()
        self._records_df = records_df.copy()
        logger.info(
            f"加载数据：{len(orders_df)} 条医嘱，{len(records_df)} 条病历"
        )

    def build_timelines(self) -> Dict[str, PatientTimeline]:
        """
        构建所有患者的时间线

        Returns:
            患者ID到时间线的字典
        """
        if self._orders_df is None or self._records_df is None:
            raise ValueError("请先调用 load_data 加载数据")
        assert self._orders_df is not None
        assert self._records_df is not None

        # 转换医嘱为事件列表
        order_events = self._convert_orders_to_events()

        # 转换病历为事件列表
        record_events = self._convert_records_to_events()

        # 合并所有事件
        all_events = order_events + record_events

        # 按患者聚合
        patient_events: Dict[str, List[TimelineEvent]] = {}
        for event in all_events:
            if event.patient_id not in patient_events:
                patient_events[event.patient_id] = []
            patient_events[event.patient_id].append(event)

        # 构建时间线
        self._patient_timelines = {}
        for patient_id, events in patient_events.items():
            # 按时间排序
            events.sort(key=lambda e: e.event_time)

            # 提取科室
            departments = list(set(e.department for e in events if e.department))

            # 统计数量
            order_count = sum(1 for e in events if e.event_type == EventType.ORDER)
            record_count = sum(1 for e in events if e.event_type == EventType.RECORD)

            # 时间范围
            time_range: Tuple[datetime, datetime] = (
                events[0].event_time,
                events[-1].event_time,
            )

            self._patient_timelines[patient_id] = PatientTimeline(
                patient_id=patient_id,
                events=events,
                departments=departments,
                order_count=order_count,
                record_count=record_count,
                time_range=time_range,
            )

        logger.info(f"构建完成：{len(self._patient_timelines)} 个患者时间线")
        return self._patient_timelines

    def _convert_orders_to_events(self) -> List[TimelineEvent]:
        """
        将医嘱DataFrame转换为事件列表

        Returns:
            医嘱事件列表
        """
        assert self._orders_df is not None
        events = []
        for _, row in self._orders_df.iterrows():
            event = TimelineEvent(
                patient_id=str(row.get("patient_id", "")),
                event_time=row["order_time"],
                event_type=EventType.ORDER,
                event_subtype=str(row.get("order_type", "")),
                doctor_id=str(row.get("doctor_id", "")),
                department=str(row.get("department", "")),
                content=str(row.get("content", "")),
                source_data="orders",
            )
            events.append(event)
        return events

    def _convert_records_to_events(self) -> List[TimelineEvent]:
        """
        将病历DataFrame转换为事件列表

        Returns:
            病历事件列表
        """
        assert self._records_df is not None
        events = []
        for _, row in self._records_df.iterrows():
            event = TimelineEvent(
                patient_id=str(row.get("patient_id", "")),
                event_time=row["record_time"],
                event_type=EventType.RECORD,
                event_subtype=str(row.get("record_type", "")),
                doctor_id=str(row.get("doctor_id", "")),
                department=str(row.get("department", "")),
                content=str(row.get("summary", "")),
                source_data="records",
            )
            events.append(event)
        return events

    def get_timeline(self, patient_id: str) -> Optional[PatientTimeline]:
        """
        获取指定患者的时间线

        Args:
            patient_id: 患者ID

        Returns:
            患者时间线，不存在则返回None
        """
        return self._patient_timelines.get(patient_id)

    def get_all_timelines(self) -> Dict[str, PatientTimeline]:
        """
        获取所有患者时间线

        Returns:
            所有患者时间线的字典
        """
        return self._patient_timelines

    def get_timelines_by_department(
        self, department: str
    ) -> Dict[str, PatientTimeline]:
        """
        按科室筛选时间线

        Args:
            department: 科室名称

        Returns:
            该科室涉及的患者时间线字典
        """
        result = {}
        for patient_id, timeline in self._patient_timelines.items():
            if department in timeline.departments:
                result[patient_id] = timeline
        return result

    def get_unified_timeline(self) -> List[TimelineEvent]:
        """
        获取统一的时间线（所有患者所有事件，按时间排序）

        Returns:
            所有事件列表
        """
        all_events = []
        for timeline in self._patient_timelines.values():
            all_events.extend(timeline.events)

        # 按时间和患者排序
        all_events.sort(key=lambda e: (e.event_time, e.patient_id))
        return all_events

    def get_statistics(self) -> dict:
        """
        获取时间线统计信息

        Returns:
            统计信息字典
        """
        total_events = sum(
            len(t.events) for t in self._patient_timelines.values()
        )
        total_orders = sum(t.order_count for t in self._patient_timelines.values())
        total_records = sum(t.record_count for t in self._patient_timelines.values())
        all_departments = set()
        for t in self._patient_timelines.values():
            all_departments.update(t.departments)

        return {
            "patient_count": len(self._patient_timelines),
            "total_events": total_events,
            "total_orders": total_orders,
            "total_records": total_records,
            "department_count": len(all_departments),
            "departments": sorted(list(all_departments)),
        }


def build_timeline_from_csv(
    orders_path: str, records_path: str
) -> "Tuple[DataLoader, TimelineBuilder, Dict[str, PatientTimeline]]":
    """
    从CSV文件构建时间线的便捷函数

    Args:
        orders_path: 医嘱CSV文件路径
        records_path: 病历CSV文件路径

    Returns:
        (数据加载器, 时间线构建器, 患者时间线字典)
    """
    # 延迟导入避免循环依赖
    from data_loader import DataLoader

    # 加载数据
    loader = DataLoader()
    orders_df = loader.load_orders(orders_path)
    records_df = loader.load_records(records_path)

    # 构建时间线
    builder = TimelineBuilder()
    builder.load_data(orders_df, records_df)
    timelines = builder.build_timelines()

    return loader, builder, timelines