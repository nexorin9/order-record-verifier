"""报告生成模块 - 生成结构化矛盾报告"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

from .detector import Contradiction, ContradictionType, Severity, TemporalContradictionDetector

logger = logging.getLogger(__name__)


@dataclass
class ReportSummary:
    """报告摘要"""
    total_contradictions: int
    critical_count: int
    warning_count: int
    info_count: int
    by_type: Dict[str, int]
    by_department: Dict[str, int]
    by_patient: Dict[str, int]
    patients_with_contradictions: List[str]
    departments_with_contradictions: List[str]
    generated_at: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            "total_contradictions": self.total_contradictions,
            "critical_count": self.critical_count,
            "warning_count": self.warning_count,
            "info_count": self.info_count,
            "by_type": self.by_type,
            "by_department": self.by_department,
            "by_patient": self.by_patient,
            "patients_with_contradictions": self.patients_with_contradictions,
            "departments_with_contradictions": self.departments_with_contradictions,
            "generated_at": self.generated_at,
        }


@dataclass
class ContradictionDetail:
    """矛盾详情"""
    id: str
    type: str
    type_description: str
    severity: str
    severity_chinese: str
    patient_id: str
    event_time: str
    event_time_formatted: str
    description: str
    department: str
    doctor_id: Optional[str]
    details: Dict[str, Any]

    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            "id": self.id,
            "type": self.type,
            "type_description": self.type_description,
            "severity": self.severity,
            "severity_chinese": self.severity_chinese,
            "patient_id": self.patient_id,
            "event_time": self.event_time,
            "event_time_formatted": self.event_time_formatted,
            "description": self.description,
            "department": self.department,
            "doctor_id": self.doctor_id,
            "details": self.details,
        }


class ReportGenerator:
    """报告生成器

    功能：
    1. 生成摘要统计（矛盾总数、类型分布、科室分布、患者分布）
    2. 生成详细矛盾列表
    3. 导出为字典/JSON格式
    4. 输出报告摘要到终端
    """

    # 矛盾类型中文描述
    TYPE_DESCRIPTIONS = {
        ContradictionType.TIME_REVERSAL: "时序反转",
        ContradictionType.BACKFILL_TIME: "倒填时间",
        ContradictionType.RHYTHM_ANOMALY: "节奏异常",
        ContradictionType.SEMANTIC_CONFLICT: "语义矛盾",
    }

    # 严重度中文描述
    SEVERITY_CHINESE = {
        Severity.CRITICAL: "严重",
        Severity.WARNING: "警告",
        Severity.INFO: "提示",
    }

    def __init__(self, detector: TemporalContradictionDetector):
        """
        初始化报告生成器

        Args:
            detector: 时序矛盾检测器（已执行检测）
        """
        self._detector = detector
        self._contradictions: List[Contradiction] = []
        self._summary: Optional[ReportSummary] = None
        self._details: List[ContradictionDetail] = []

    def generate(self) -> "ReportGenerator":
        """
        生成报告

        Returns:
            self（支持链式调用）
        """
        logger.info("开始生成报告...")

        # 获取矛盾列表
        self._contradictions = self._detector.get_contradictions()

        # 生成摘要
        self._generate_summary()

        # 生成详情
        self._generate_details()

        logger.info(f"报告生成完成，共 {len(self._contradictions)} 个矛盾")
        return self

    def _generate_summary(self) -> None:
        """生成摘要统计"""
        stats = self._detector.get_statistics()

        # 计算各类计数
        by_severity = stats.get("by_severity", {})
        critical_count = by_severity.get("CRITICAL", 0)
        warning_count = by_severity.get("WARNING", 0)
        info_count = by_severity.get("INFO", 0)

        # 获取有矛盾的患者和科室列表
        patients_with_contradictions = list(stats.get("by_patient", {}).keys())
        departments_with_contradictions = list(stats.get("by_department", {}).keys())

        self._summary = ReportSummary(
            total_contradictions=stats.get("total", 0),
            critical_count=critical_count,
            warning_count=warning_count,
            info_count=info_count,
            by_type=stats.get("by_type", {}),
            by_department=stats.get("by_department", {}),
            by_patient=stats.get("by_patient", {}),
            patients_with_contradictions=patients_with_contradictions,
            departments_with_contradictions=departments_with_contradictions,
        )

    def _generate_details(self) -> None:
        """生成矛盾详情列表"""
        self._details = []

        for c in self._contradictions:
            # 获取类型描述
            type_desc = self.TYPE_DESCRIPTIONS.get(
                c.contradiction_type, c.contradiction_type.value
            )

            # 获取严重度中文描述
            severity_chinese = self.SEVERITY_CHINESE.get(c.severity, c.severity.value)

            # 格式化时间
            event_time_str = c.event_time.isoformat() if c.event_time else ""
            event_time_formatted = (
                c.event_time.strftime("%Y-%m-%d %H:%M:%S")
                if c.event_time
                else ""
            )

            # 获取科室
            department = c.details.get("department", "未知")

            # 获取医生ID
            doctor_id = c.details.get("doctor_id")

            detail = ContradictionDetail(
                id=c.contradiction_id,
                type=c.contradiction_type.value,
                type_description=type_desc,
                severity=c.severity.value,
                severity_chinese=severity_chinese,
                patient_id=c.patient_id,
                event_time=event_time_str,
                event_time_formatted=event_time_formatted,
                description=c.description,
                department=department,
                doctor_id=doctor_id,
                details=c.details,
            )
            self._details.append(detail)

    def get_summary(self) -> ReportSummary:
        """
        获取报告摘要

        Returns:
            报告摘要
        """
        if self._summary is None:
            self.generate()
        assert self._summary is not None
        return self._summary

    def get_details(self) -> List[ContradictionDetail]:
        """
        获取矛盾详情列表

        Returns:
            矛盾详情列表（按时间排序）
        """
        if not self._details:
            self.generate()
        # 按事件时间排序
        return sorted(self._details, key=lambda d: d.event_time)

    def to_dict(self) -> Dict[str, Any]:
        """
        导出报告为字典格式

        Returns:
            包含摘要和详情的字典
        """
        if self._summary is None:
            self.generate()
        assert self._summary is not None

        return {
            "summary": self._summary.to_dict(),
            "contradictions": [d.to_dict() for d in self._details],
        }

    def to_json(self, indent: int = 2) -> str:
        """
        导出报告为JSON格式

        Args:
            indent: JSON缩进空格数

        Returns:
            JSON字符串
        """
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)

    def to_csv_rows(self) -> List[Dict[str, Any]]:
        """
        导出矛盾详情为CSV兼容的字典列表

        Returns:
            矛盾详情字典列表（每行对应一个矛盾）
        """
        return [d.to_dict() for d in self._details]

    def print_summary(self) -> None:
        """
        打印报告摘要到终端
        """
        if self._summary is None:
            self.generate()
        assert self._summary is not None

        summary = self._summary

        print("\n" + "=" * 60)
        print("医嘱-病历时序矛盾检测报告")
        print("=" * 60)

        # 生成时间
        print(f"生成时间: {summary.generated_at}")
        print("-" * 60)

        # 总体统计
        print(f"矛盾总数: {summary.total_contradictions}")
        print(f"  - 严重 (CRITICAL): {summary.critical_count}")
        print(f"  - 警告 (WARNING): {summary.warning_count}")
        print(f"  - 提示 (INFO): {summary.info_count}")

        # 按类型分布
        print("-" * 60)
        print("按类型分布:")
        for type_key, count in summary.by_type.items():
            type_chinese = self.TYPE_DESCRIPTIONS.get(ContradictionType(type_key), type_key) if type_key in [t.value for t in ContradictionType] else type_key
            print(f"  - {type_chinese}({type_key}): {count}")

        # 按科室分布
        print("-" * 60)
        print("按科室分布:")
        if summary.by_department:
            for dept, count in sorted(summary.by_department.items(), key=lambda x: -x[1]):
                print(f"  - {dept}: {count}")
        else:
            print("  (无)")

        # 按患者分布
        print("-" * 60)
        print(f"涉及患者数: {len(summary.patients_with_contradictions)}")
        if summary.by_patient:
            for patient, count in sorted(summary.by_patient.items(), key=lambda x: -x[1])[:10]:
                print(f"  - {patient}: {count}")
            if len(summary.by_patient) > 10:
                print(f"  ... 还有 {len(summary.by_patient) - 10} 名患者")

        print("=" * 60)
        print()

    def print_full_report(self, max_details: int = 50) -> None:
        """
        打印完整报告摘要到终端

        Args:
            max_details: 最大显示详情数量
        """
        if self._summary is None:
            self.generate()

        # 打印摘要
        self.print_summary()

        # 打印详情
        if self._details:
            print("\n矛盾详情 (前 {} 条):".format(min(max_details, len(self._details))))
            print("-" * 80)

            for i, detail in enumerate(self._details[:max_details], 1):
                severity_marker = "🔴" if detail.severity == "CRITICAL" else "⚠️" if detail.severity == "WARNING" else "ℹ️"
                print(f"\n[{i}] {detail.id} {severity_marker} {detail.severity_chinese}")
                print(f"    患者: {detail.patient_id}")
                print(f"    类型: {detail.type_description}({detail.type})")
                print(f"    时间: {detail.event_time_formatted}")
                print(f"    科室: {detail.department}")
                print(f"    描述: {detail.description}")

            if len(self._details) > max_details:
                print(f"\n... 还有 {len(self._details) - max_details} 条矛盾未显示")

    def print_patients_with_contradictions(self) -> None:
        """打印有矛盾的患者列表及其矛盾数量"""
        if self._summary is None:
            self.generate()
        assert self._summary is not None

        print("\n有矛盾的患者列表:")
        print("-" * 40)
        for patient_id, count in sorted(
            self._summary.by_patient.items(), key=lambda x: -x[1]
        ):
            print(f"  {patient_id}: {count} 个矛盾")

    def to_markdown(self) -> str:
        """
        导出报告为Markdown格式

        Returns:
            Markdown格式字符串
        """
        if self._summary is None:
            self.generate()
        assert self._summary is not None

        summary = self._summary
        lines = []

        # 标题
        lines.append("# 医嘱-病历时序矛盾检测报告")
        lines.append("")
        lines.append(f"**生成时间**: {summary.generated_at}")
        lines.append("")

        # 总体统计
        lines.append("## 总体统计")
        lines.append("")
        lines.append(f"- **矛盾总数**: {summary.total_contradictions}")
        lines.append(f"  - 严重 (CRITICAL): {summary.critical_count}")
        lines.append(f"  - 警告 (WARNING): {summary.warning_count}")
        lines.append(f"  - 提示 (INFO): {summary.info_count}")
        lines.append("")

        # 按类型分布
        lines.append("## 按类型分布")
        lines.append("")
        if summary.by_type:
            lines.append("| 类型 | 数量 |")
            lines.append("|------|------|")
            for type_key, count in sorted(summary.by_type.items(), key=lambda x: -x[1]):
                if type_key in [t.value for t in ContradictionType]:
                    type_chinese = self.TYPE_DESCRIPTIONS.get(ContradictionType(type_key), type_key)
                else:
                    type_chinese = type_key
                lines.append(f"| {type_chinese} ({type_key}) | {count} |")
        else:
            lines.append("无")
        lines.append("")

        # 按科室分布
        lines.append("## 按科室分布")
        lines.append("")
        if summary.by_department:
            lines.append("| 科室 | 矛盾数 |")
            lines.append("|------|--------|")
            for dept, count in sorted(summary.by_department.items(), key=lambda x: -x[1]):
                lines.append(f"| {dept} | {count} |")
        else:
            lines.append("无")
        lines.append("")

        # 按患者分布
        lines.append("## 按患者分布")
        lines.append("")
        lines.append(f"**涉及患者数**: {len(summary.patients_with_contradictions)}")
        lines.append("")
        if summary.by_patient:
            lines.append("| 患者ID | 矛盾数 |")
            lines.append("|--------|--------|")
            for patient, count in sorted(summary.by_patient.items(), key=lambda x: -x[1])[:20]:
                lines.append(f"| {patient} | {count} |")
            if len(summary.by_patient) > 20:
                lines.append("| ... | ... |")
                lines.append(f"|*共 {len(summary.by_patient)} 名患者*| |")
        else:
            lines.append("无")
        lines.append("")

        # 矛盾详情列表
        if self._details:
            lines.append("## 矛盾详情列表")
            lines.append("")
            lines.append("| ID | 类型 | 严重度 | 患者 | 时间 | 科室 | 描述 |")
            lines.append("|----|------|--------|------|------|------|------|")
            for detail in self._details[:50]:
                # 处理描述中的特殊字符
                desc = detail.description.replace("|", "\\|").replace("\n", " ")
                lines.append(f"| {detail.id} | {detail.type_description} | {detail.severity_chinese} | {detail.patient_id} | {detail.event_time_formatted} | {detail.department} | {desc} |")
            if len(self._details) > 50:
                lines.append(f"|*... 还有 {len(self._details) - 50} 条矛盾未显示*| |")
        lines.append("")

        return "\n".join(lines)
