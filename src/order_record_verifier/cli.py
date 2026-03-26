"""CLI入口模块 - 命令行接口"""
import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Optional

from .data_loader import DataLoader
from .detector import DepartmentConfig, TemporalContradictionDetector
from .report import ReportGenerator
from .timeline_builder import TimelineBuilder
from .visualizer import StatisticsChartGenerator, TimelineVisualizer

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


class CLI:
    """命令行接口"""

    def __init__(self):
        """初始化CLI"""
        self.parser = argparse.ArgumentParser(
            prog="order-record-verifier",
            description="医嘱-病历时序互换验证器 - 检测预开医嘱、倒填时间、事后补写等异常",
            formatter_class=argparse.RawDescriptionHelpFormatter,
            epilog="""
示例用法:
  # 基础用法
  python -m order_record_verifier --orders data/orders.csv --records data/records.csv

  # 指定输出目录
  python -m order_record_verifier --orders data/orders.csv --records data/records.csv --output output/

  # 指定科室配置
  python -m order_record_verifier --orders data/orders.csv --records data/records.csv --department-config dept_config.json

  # 禁用语义检测
  python -m order_record_verifier --orders data/orders.csv --records data/records.csv --no-semantic
            """,
        )

        self._add_arguments()
        self.args = None

    def _add_arguments(self) -> None:
        """添加命令行参数"""
        # 必需参数：CSV文件路径
        self.parser.add_argument(
            "--orders",
            type=str,
            required=True,
            help="医嘱CSV文件路径",
        )
        self.parser.add_argument(
            "--records",
            type=str,
            required=True,
            help="病历CSV文件路径",
        )

        # 可选参数
        self.parser.add_argument(
            "--output",
            type=str,
            default="./output",
            help="输出目录路径（默认: ./output）",
        )
        self.parser.add_argument(
            "--department-config",
            type=str,
            default=None,
            help="科室配置文件JSON路径（可选）",
        )
        self.parser.add_argument(
            "--no-semantic",
            action="store_true",
            help="禁用语义矛盾检测",
        )
        self.parser.add_argument(
            "--verbose",
            action="store_true",
            help="显示详细日志",
        )

        # 输出格式控制
        self.parser.add_argument(
            "--format",
            type=str,
            choices=["html", "json", "csv", "md", "all"],
            default="html",
            help="输出格式（默认: html），md=Markdown统计摘要",
        )
        self.parser.add_argument(
            "--quiet",
            action="store_true",
            help="静默模式，仅输出报告",
        )

    def parse_args(self, args=None) -> argparse.Namespace:
        """解析命令行参数"""
        self.args = self.parser.parse_args(args)
        return self.args

    def run(self) -> int:
        """
        执行主流程

        Returns:
            0 表示成功，非0表示失败
        """
        if self.args is None:
            self.parse_args()

        # 设置日志级别
        if self.args.verbose:
            logging.getLogger().setLevel(logging.DEBUG)
            logger.debug("已启用详细日志")

        try:
            # 1. 加载数据
            if not self.args.quiet:
                print("\n" + "=" * 60)
                print("医嘱-病历时序互换验证器")
                print("=" * 60)
                print()

            logger.info("步骤 1/5: 加载数据...")
            if not self.args.quiet:
                print("  [1/5] 加载医嘱和病历数据...")

            loader = DataLoader()
            orders_df = loader.load_orders(self.args.orders)
            records_df = loader.load_records(self.args.records)

            patient_count = len(loader.get_patient_ids())
            logger.info(f"加载完成：{len(orders_df)} 条医嘱，{len(records_df)} 条病历，{patient_count} 名患者")

            if not self.args.quiet:
                print(f"       ✓ 医嘱: {len(orders_df)} 条")
                print(f"       ✓ 病历: {len(records_df)} 条")
                print(f"       ✓ 患者: {patient_count} 名")
                print()

            # 2. 构建时间线
            logger.info("步骤 2/5: 构建时间线...")
            if not self.args.quiet:
                print("  [2/5] 构建患者时间线...")

            timeline_builder = TimelineBuilder()
            timeline_builder.load_data(orders_df, records_df)
            timeline_builder.build_timelines()

            timeline_stats = timeline_builder.get_statistics()
            logger.info(f"时间线构建完成：{timeline_stats['patient_count']} 个患者时间线")

            if not self.args.quiet:
                print("       ✓ 构建完成")
                print(f"       ✓ 涉及科室: {', '.join(timeline_stats['departments'][:5])}"
                      + (f" 等{timeline_stats['department_count']}个" if timeline_stats['department_count'] > 5 else ""))
                print()

            # 3. 加载科室配置
            department_config = self._load_department_config()

            # 4. 检测矛盾
            logger.info("步骤 3/5: 检测时序矛盾...")
            if not self.args.quiet:
                print("  [3/5] 检测时序矛盾...")

            detector = TemporalContradictionDetector(department_config=department_config)

            if self.args.no_semantic:
                contradictions = detector.detect(timeline_builder)
            else:
                contradictions = detector.detect_semantic(timeline_builder)

            logger.info(f"矛盾检测完成：发现 {len(contradictions)} 个矛盾")

            if not self.args.quiet:
                stats = detector.get_statistics()
                print("       ✓ 检测完成")
                print(f"       ✓ 矛盾总数: {stats['total']}")
                if stats["by_severity"]:
                    for severity, count in stats["by_severity"].items():
                        print(f"         - {severity}: {count}")
                print()

            # 5. 生成报告
            logger.info("步骤 4/5: 生成报告...")
            if not self.args.quiet:
                print("  [4/5] 生成报告...")

            output_dir = Path(self.args.output)
            output_dir.mkdir(parents=True, exist_ok=True)

            report_generator = ReportGenerator(detector)
            report_generator.generate()

            if self.args.format in ["html", "all"]:
                self._generate_html_reports(timeline_builder, contradictions, output_dir)

            if self.args.format in ["json", "all"]:
                self._save_json_report(report_generator, output_dir)

            if self.args.format in ["csv", "all"]:
                self._save_csv_report(report_generator, output_dir)

            if self.args.format in ["md", "all"]:
                self._save_markdown_report(report_generator, output_dir)

            logger.info(f"报告已保存到: {output_dir}")

            if not self.args.quiet:
                print(f"       ✓ 报告已保存到: {output_dir}")
                print()

            # 6. 打印摘要
            if not self.args.quiet:
                print("  [5/5] 生成摘要...")
                report_generator.print_summary()
            else:
                # 静默模式下只打印摘要统计
                summary = report_generator.get_summary()
                print(f"检测完成: {summary.total_contradictions} 个矛盾 "
                      f"(严重: {summary.critical_count}, 警告: {summary.warning_count})")

            logger.info("处理完成")
            return 0

        except FileNotFoundError as e:
            logger.error(f"文件未找到: {e}")
            print(f"\n错误: {e}", file=sys.stderr)
            return 1
        except ValueError as e:
            logger.error(f"数据验证错误: {e}")
            print(f"\n错误: {e}", file=sys.stderr)
            return 2
        except Exception as e:
            logger.exception(f"处理过程中发生错误: {e}")
            print(f"\n错误: {e}", file=sys.stderr)
            return 3

    def _load_department_config(self) -> Optional[dict]:
        """
        加载科室配置

        Returns:
            科室配置字典
        """
        if self.args.department_config is None:
            return None

        config_path = Path(self.args.department_config)
        if not config_path.exists():
            logger.warning(f"科室配置文件不存在: {config_path}，使用默认配置")
            return None

        try:
            with open(config_path, "r", encoding="utf-8") as f:
                config_data = json.load(f)

            # 转换为 DepartmentConfig 对象
            department_config = {}
            for dept_name, dept_data in config_data.items():
                if isinstance(dept_data, dict):
                    department_config[dept_name] = DepartmentConfig(
                        name=dept_name,
                        work_start_hour=dept_data.get("work_start_hour", 8),
                        work_end_hour=dept_data.get("work_end_hour", 18),
                        holidays=set(dept_data.get("holidays", [])),
                    )
                else:
                    # 简化格式：直接是工作时间
                    department_config[dept_name] = DepartmentConfig(name=dept_name)

            logger.info(f"已加载科室配置: {len(department_config)} 个科室")
            return department_config

        except json.JSONDecodeError as e:
            logger.warning(f"科室配置文件格式错误: {e}，使用默认配置")
            return None
        except Exception as e:
            logger.warning(f"加载科室配置失败: {e}，使用默认配置")
            return None

    def _generate_html_reports(
        self,
        timeline_builder: TimelineBuilder,
        contradictions: list,
        output_dir: Path,
    ) -> None:
        """生成HTML报告"""
        logger.info("生成HTML可视化报告...")

        # 生成时间线HTML
        timeline_path = output_dir / "timeline.html"
        visualizer = TimelineVisualizer(timeline_builder, contradictions)
        visualizer.generate_html(str(timeline_path))

        # 生成统计图表HTML
        stats_path = output_dir / "statistics.html"
        stats_generator = StatisticsChartGenerator(timeline_builder, contradictions)
        stats_generator.generate_html(str(stats_path))

        logger.info("HTML报告已生成: timeline.html, statistics.html")

    def _save_json_report(self, report_generator: ReportGenerator, output_dir: Path) -> None:
        """保存JSON格式报告"""
        json_path = output_dir / "contradictions.json"
        with open(json_path, "w", encoding="utf-8") as f:
            f.write(report_generator.to_json())
        logger.info(f"JSON报告已保存: {json_path}")

    def _save_csv_report(self, report_generator: ReportGenerator, output_dir: Path) -> None:
        """保存CSV格式报告"""
        csv_path = output_dir / "contradictions.csv"

        import csv
        details = report_generator.get_details()
        with open(csv_path, "w", encoding="utf-8", newline="") as f:
            if details:
                writer = csv.DictWriter(f, fieldnames=details[0].to_dict().keys())
                writer.writeheader()
                for detail in details:
                    writer.writerow(detail.to_dict())

        logger.info(f"CSV报告已保存: {csv_path}")

    def _save_markdown_report(self, report_generator: ReportGenerator, output_dir: Path) -> None:
        """保存Markdown格式统计摘要"""
        md_path = output_dir / "report_summary.md"
        with open(md_path, "w", encoding="utf-8") as f:
            f.write(report_generator.to_markdown())
        logger.info(f"Markdown摘要已保存: {md_path}")


def main() -> int:
    """主入口函数"""
    cli = CLI()
    return cli.run()


if __name__ == "__main__":
    sys.exit(main())