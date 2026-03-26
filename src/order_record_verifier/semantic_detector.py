"""跨系统语义矛盾检测模块 - 检测医嘱内容与病历描述的语义矛盾"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

from .timeline_builder import EventType, PatientTimeline, TimelineBuilder, TimelineEvent

logger = logging.getLogger(__name__)


class SemanticPattern(Enum):
    """语义矛盾模式枚举"""
    # 出院相关
    DISCHARGE_ORDER_CONFLICT = "DISCHARGE_ORDER_CONFLICT"  # 医嘱"出院"但病历"继续住院"
    DISCHARGE_ORDER_AFTER_DEATH = "DISCHARGE_ORDER_AFTER_DEATH"  # 死亡记录后仍有出院医嘱
    DISCHARGE_ORDER_WHILE_HOSPITALIZED = "DISCHARGE_ORDER_WHILE_HOSPITALIZED"  # 住院期间开"出院医嘱"

    # 入院相关
    ADMISSION_ORDER_AFTER_DISCHARGE = "ADMISSION_ORDER_AFTER_DISCHARGE"  # 出院记录后仍有入院医嘱

    # 手术相关
    SURGERY_ORDER_VS_CONSERVATIVE = "SURGERY_ORDER_VS_CONSERVATIVE"  # 手术医嘱 vs 保守治疗描述
    CONSERVATIVE_ORDER_VS_SURGERY = "CONSERVATIVE_ORDER_VS_SURGERY"  # 保守治疗医嘱 vs 手术描述

    # 治疗相关
    CONTRAINDICATION_CONFLICT = "CONTRAINDICATION_CONFLICT"  # 配伍禁忌/重复用药
    TRANSFER_ORDER_VS_STAY = "TRANSFER_ORDER_VS_STAY"  # 转科医嘱 vs 仍在本科室

    # 死亡相关
    DEATH_RECORD_VS_ACTIVE_TREATMENT = "DEATH_RECORD_VS_ACTIVE_TREATMENT"  # 死亡记录后仍有积极治疗


@dataclass
class SemanticContext:
    """语义矛盾上下文"""
    patient_id: str
    pattern: SemanticPattern
    order_event: TimelineEvent
    record_event: TimelineEvent
    order_keywords: List[str]
    record_keywords: List[str]
    description: str


class SemanticRule:
    """语义矛盾规则定义"""

    def __init__(
        self,
        pattern: SemanticPattern,
        order_keywords: List[str],
        record_keywords: List[str],
        record_subtypes: Optional[List[str]] = None,
        severity: str = "WARNING",
        description_template: Optional[str] = None,
    ):
        """
        初始化语义矛盾规则

        Args:
            pattern: 矛盾模式
            order_keywords: 医嘱关键词列表（满足任一即匹配）
            record_keywords: 病历关键词列表（满足任一即匹配）
            record_subtypes: 病历文书类型过滤（可选）
            severity: 严重度
            description_template: 描述模板
        """
        self.pattern = pattern
        self.order_keywords = [k.lower() for k in order_keywords]
        self.record_keywords = [k.lower() for k in record_keywords]
        self.record_subtypes = record_subtypes or []
        self.severity = severity
        self.description_template = description_template or "{order_content} vs {record_content}"

    def match_order(self, content: str) -> List[str]:
        """检测医嘱内容是否匹配关键词"""
        content_lower = content.lower()
        matched = []
        for keyword in self.order_keywords:
            if keyword in content_lower:
                matched.append(keyword)
        return matched

    def match_record(self, content: str, record_type: str = "") -> List[str]:
        """检测病历内容是否匹配关键词"""
        content_lower = content.lower()
        matched = []
        for keyword in self.record_keywords:
            if keyword in content_lower:
                matched.append(keyword)
        # 检查文书类型
        if self.record_subtypes and record_type not in self.record_subtypes:
            return []
        return matched


# 预定义语义矛盾规则
SEMANTIC_RULES: List[SemanticRule] = [
    # 规则1：医嘱"出院"但病历"继续住院治疗"
    SemanticRule(
        pattern=SemanticPattern.DISCHARGE_ORDER_CONFLICT,
        order_keywords=["出院医嘱", "出院带药", "予以出院", "准予出院", "同意出院"],
        record_keywords=["继续住院", "继续治疗", "暂缓出院", "不同意出院", "要求留院", "住院治疗"],
        record_subtypes=["病程记录", "日常病程记录", "首次病程记录"],
        severity="WARNING",
        description_template="医嘱开具「{order_kw}」，但病历记载「{record_kw}」",
    ),

    # 规则2：死亡记录后仍有出院医嘱（异常：死亡患者不应有出院医嘱）
    SemanticRule(
        pattern=SemanticPattern.DISCHARGE_ORDER_AFTER_DEATH,
        order_keywords=["出院医嘱", "出院带药"],
        record_keywords=["死亡", "已故", "抢救无效"],
        record_subtypes=["死亡记录", "死亡病例讨论记录"],
        severity="CRITICAL",
        description_template="患者已记录死亡，病历出现「{record_kw}」，但医嘱仍开具「{order_kw}」",
    ),

    # 规则3：死亡记录后仍有积极治疗
    SemanticRule(
        pattern=SemanticPattern.DEATH_RECORD_VS_ACTIVE_TREATMENT,
        order_keywords=["手术", "急诊手术", "择期手术", "放疗", "化疗", "输血", "透析", "积极治疗"],
        record_keywords=["死亡", "已故", "抢救无效", "心跳停止", "呼吸停止"],
        record_subtypes=["死亡记录", "死亡病例讨论记录"],
        severity="CRITICAL",
        description_template="患者已记录死亡（「{record_kw}」），但医嘱仍有积极治疗「{order_kw}」",
    ),

    # 规则4：出院后入院（短期内重复入院）
    SemanticRule(
        pattern=SemanticPattern.ADMISSION_ORDER_AFTER_DISCHARGE,
        order_keywords=["入院", "新入院", "收入院"],
        record_keywords=["出院", "好转出院", "治愈出院", "自动出院", "转院"],
        record_subtypes=["出院记录"],
        severity="INFO",
        description_template="患者出院记录显示「{record_kw}」，但医嘱有「{order_kw}」（注意短期内再入院）",
    ),

    # 规则5：手术医嘱 vs 病历描述保守治疗
    SemanticRule(
        pattern=SemanticPattern.SURGERY_ORDER_VS_CONSERVATIVE,
        order_keywords=["手术", "外科手术", "腔镜手术", "微创手术", "开放手术", "择期手术", "急诊手术"],
        record_keywords=["保守治疗", "药物治疗", "口服药物", "继续观察", "无需手术", "暂不手术"],
        record_subtypes=["病程记录", "日常病程记录", "首次病程记录", "会诊记录"],
        severity="WARNING",
        description_template="医嘱有「{order_kw}」，但病历记载「{record_kw}」",
    ),

    # 规则6：保守治疗医嘱 vs 病历描述有手术
    SemanticRule(
        pattern=SemanticPattern.CONSERVATIVE_ORDER_VS_SURGERY,
        order_keywords=["保守治疗", "药物治疗", "继续观察", "口服药物", "静脉输液"],
        record_keywords=["手术", "外科手术", "腔镜手术", "微创手术", "手术顺利", "手术切除", "手术中"],
        record_subtypes=["病程记录", "手术记录", "麻醉记录", "术后病程记录"],
        severity="WARNING",
        description_template="医嘱为「{order_kw}」，但病历记载已行「{record_kw}」",
    ),

    # 规则7：转科医嘱 vs 实际未转科（持续在本科室诊疗）
    SemanticRule(
        pattern=SemanticPattern.TRANSFER_ORDER_VS_STAY,
        order_keywords=["转科", "转入", "转出", "转往"],
        record_keywords=["继续本科室治疗", "留在本科", "继续住院", "本科治疗"],
        record_subtypes=["病程记录", "日常病程记录", "交班记录", "接班记录"],
        severity="WARNING",
        description_template="医嘱有「{order_kw}」，但病历记载「{record_kw}」",
    ),
]


class SemanticContradictionDetector:
    """跨系统语义矛盾检测器

    检测规则：
    1. 医嘱内容与病历描述的关键词冲突（出院vs继续住院、手术vs保守治疗等）
    2. 死亡记录后的异常医嘱（出院、积极治疗）
    3. 短期再入院检测
    """

    def __init__(
        self,
        rules: Optional[List[SemanticRule]] = None,
        custom_patterns: Optional[Dict[str, Dict]] = None,
    ):
        """
        初始化语义矛盾检测器

        Args:
            rules: 自定义规则列表，默认使用 SEMANTIC_RULES
            custom_patterns: 自定义模式字典（用于扩展）
        """
        self._rules = rules or SEMANTIC_RULES.copy()
        self._custom_patterns = custom_patterns or {}
        self._contradictions: List = []  # List[Contradiction] - 避免循环导入
        self._contradiction_counter = 0

        # 注册自定义模式
        for name, config in self._custom_patterns.items():
            logger.debug(f"注册自定义语义模式: {name}")

    def detect(
        self,
        timeline_builder: TimelineBuilder,
        existing_contradictions: Optional[List] = None,
    ) -> List:
        """
        执行语义矛盾检测

        Args:
            timeline_builder: 时间线构建器（已构建完成）
            existing_contradictions: 已有时序矛盾列表（用于排除已检测的时序反转）

        Returns:
            检测到的语义矛盾列表
        """

        self._contradictions = []
        self._contradiction_counter = 0

        logger.info("开始语义矛盾检测...")

        # 获取所有患者时间线
        patient_timelines = timeline_builder.get_all_timelines()

        # 按患者检测语义矛盾
        for patient_id, timeline in patient_timelines.items():
            self._detect_patient_semantic_conflicts(
                patient_id, timeline, existing_contradictions
            )

        logger.info(f"语义矛盾检测完成，共发现 {len(self._contradictions)} 个矛盾")
        return self._contradictions

    def _detect_patient_semantic_conflicts(
        self,
        patient_id: str,
        timeline: PatientTimeline,
        existing_contradictions: Optional[List] = None,
    ):
        """检测单个患者的语义矛盾"""
        from .detector import ContradictionType, Severity

        # 分离医嘱和病历事件
        order_events = [e for e in timeline.events if e.event_type == EventType.ORDER]
        record_events = [e for e in timeline.events if e.event_type == EventType.RECORD]

        # 对每个规则进行匹配
        for rule in self._rules:
            matched_pairs = self._match_rule_events(rule, order_events, record_events)

            for order_event, record_event, order_kws, record_kws in matched_pairs:
                # 构造描述
                order_kw_str = "/".join(order_kws)
                record_kw_str = "/".join(record_kws)
                description = rule.description_template.format(
                    order_kw=order_kw_str,
                    record_kw=record_kw_str,
                    order_content=order_event.content[:50],
                    record_content=record_event.content[:50],
                )

                # 获取严重度
                severity = Severity.WARNING
                if rule.severity == "CRITICAL":
                    severity = Severity.CRITICAL
                elif rule.severity == "INFO":
                    severity = Severity.INFO

                self._add_contradiction(
                    contradiction_type=ContradictionType.SEMANTIC_CONFLICT,
                    severity=severity,
                    patient_id=patient_id,
                    event_time=order_event.event_time,
                    description=description,
                    details={
                        "pattern": rule.pattern.value,
                        "order_time": order_event.event_time.isoformat(),
                        "order_content": order_event.content,
                        "order_type": order_event.event_subtype,
                        "order_keywords": order_kws,
                        "record_time": record_event.event_time.isoformat(),
                        "record_content": record_event.content,
                        "record_type": record_event.event_subtype,
                        "record_keywords": record_kws,
                        "department": order_event.department,
                        "doctor_id": order_event.doctor_id,
                    },
                    related_events=[
                        f"{patient_id}_{order_event.event_time.timestamp()}",
                        f"{patient_id}_{record_event.event_time.timestamp()}",
                    ],
                )

    def _match_rule_events(
        self,
        rule: SemanticRule,
        order_events: List[TimelineEvent],
        record_events: List[TimelineEvent],
    ) -> List[Tuple[TimelineEvent, TimelineEvent, List[str], List[str]]]:
        """
        匹配符合规则的事件对

        Returns:
            List of (order_event, record_event, matched_order_kws, matched_record_kws)
        """
        results = []

        for order_event in order_events:
            order_kws = rule.match_order(order_event.content)
            if not order_kws:
                continue

            # 查找匹配的病历事件
            for record_event in record_events:
                record_kws = rule.match_record(
                    record_event.content, record_event.event_subtype
                )
                if not record_kws:
                    continue

                # 检查时间顺序（医嘱应在病历之后或相近时间）
                # 允许医嘱在病历后一定时间内（24小时内的补开医嘱视为合理）
                time_diff = (order_event.event_time - record_event.event_time).total_seconds()

                # 语义矛盾检测：主要关注内容冲突，时间上允许一定范围
                # 但死亡相关规则需要严格时间顺序（死亡后不应有积极治疗/出院医嘱）
                if rule.pattern == SemanticPattern.DEATH_RECORD_VS_ACTIVE_TREATMENT:
                    # 死亡后有积极治疗（时间差应 > 0，即医嘱在死亡记录之后）
                    if time_diff > 0:
                        results.append((order_event, record_event, order_kws, record_kws))
                elif rule.pattern == SemanticPattern.DISCHARGE_ORDER_AFTER_DEATH:
                    # 死亡后有出院医嘱（时间差应 > 0，即医嘱在死亡记录之后）
                    if time_diff > 0:
                        results.append((order_event, record_event, order_kws, record_kws))
                else:
                    # 其他规则：时间差在24小时内视为有效匹配（补开医嘱场景）
                    if -86400 <= time_diff <= 86400:
                        results.append((order_event, record_event, order_kws, record_kws))

        return results

    def _add_contradiction(
        self,
        contradiction_type,
        severity,
        patient_id: str,
        event_time: datetime,
        description: str,
        details: Dict,
        related_events: List[str],
    ) -> None:
        """添加语义矛盾"""
        from .detector import Contradiction

        self._contradiction_counter += 1
        contradiction = Contradiction(
            contradiction_id=f"SEM-{self._contradiction_counter:04d}",
            contradiction_type=contradiction_type,
            severity=severity,
            patient_id=patient_id,
            event_time=event_time,
            description=description,
            details=details,
            related_events=related_events,
        )
        self._contradictions.append(contradiction)
        logger.debug(f"检测到语义矛盾: {contradiction.contradiction_id} - {description}")

    def add_custom_rule(self, rule: SemanticRule) -> None:
        """添加自定义规则"""
        self._rules.append(rule)
        logger.info(f"添加自定义语义规则: {rule.pattern.value}")

    def get_contradictions(
        self,
        pattern: Optional[SemanticPattern] = None,
        patient_id: Optional[str] = None,
    ) -> List:
        """获取语义矛盾列表（可按条件过滤）"""

        result = self._contradictions

        if pattern is not None:
            result = [
                c
                for c in result
                if c.details.get("pattern") == pattern.value
            ]

        if patient_id is not None:
            result = [c for c in result if c.patient_id == patient_id]

        return result

    def get_statistics(self) -> Dict:
        """获取语义矛盾统计信息"""
        if not self._contradictions:
            return {
                "total": 0,
                "by_pattern": {},
                "by_severity": {},
            }

        stats: Dict[str, Any] = {
            "total": len(self._contradictions),
            "by_pattern": {},
            "by_severity": {},
        }

        for c in self._contradictions:
            # by_pattern
            pattern_key = c.details.get("pattern", "UNKNOWN")
            stats["by_pattern"][pattern_key] = (
                stats["by_pattern"].get(pattern_key, 0) + 1
            )

            # by_severity
            severity_key = c.severity.value
            stats["by_severity"][severity_key] = (
                stats["by_severity"].get(severity_key, 0) + 1
            )

        return stats


# 注意：不在此处导入 detector 模块以避免循环依赖
# Contradiction, ContradictionType, Severity 在使用时通过参数传入或局部导入
