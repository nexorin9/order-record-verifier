"""大数据量性能测试脚本 - 测试1000+患者数据处理性能"""
import csv
import os
import random
import sys
import time
import tracemalloc
from datetime import datetime, timedelta
from pathlib import Path

# 添加src目录到路径
sys.path.insert(0, str(Path(__file__).parent / "src"))

from order_record_verifier.data_loader import DataLoader
from order_record_verifier.detector import TemporalContradictionDetector
from order_record_verifier.timeline_builder import TimelineBuilder
from order_record_verifier.visualizer import TimelineVisualizer, StatisticsChartGenerator


# 科室列表
DEPARTMENTS = ["心内科", "神经内科", "消化内科", "呼吸内科", "内分泌科",
               "肾内科", "血液科", "肿瘤科", "骨科", "普外科"]

# 医生列表
DOCTORS = [f"DR{i:03d}" for i in range(1, 51)]

# 医嘱类型
ORDER_TYPES = ["长期", "临时", "出院"]

# 医嘱内容
ORDER_CONTENTS = [
    "阿司匹林肠溶片 100mg qd",
    "酒石酸美托洛尔片 25mg bid",
    "甲钴胺片 0.5mg tid",
    "银杏叶片 40mg tid",
    "奥美拉唑肠溶胶囊 20mg qd",
    "头孢克肟分散片 0.1g bid",
    "氨溴索口服溶液 10ml tid",
    "二甲双胍片 0.5g bid",
    "缬沙坦胶囊 80mg qd",
    "阿托伐他汀钙片 20mg qn",
    "急查血常规",
    "急查生化全套",
    "心电图检查",
    "胸部CT平扫",
    "腹部B超检查",
]

# 病历类型
RECORD_TYPES = ["入院记录", "首次病程记录", "日常病程记录", "病程记录", "出院记录"]

# 病历摘要
RECORD_SUMMARIES = [
    "患者因胸闷心悸入院",
    "患者老年女性，急性起病",
    "辅检回报心肌酶正常",
    "患者症状好转，继续观察",
    "患者好转出院，门诊随访",
    "患者诉头晕头痛，查体神清语利",
    "头部CT未见明显异常",
    "血常规回报大致正常",
    "生化指标基本正常",
    "患者一般状况可，予以出院",
]


def generate_large_scale_data(num_patients: int, output_dir: str) -> tuple:
    """生成大规模测试数据

    Args:
        num_patients: 患者数量
        output_dir: 输出目录

    Returns:
        (orders_file, records_file)
    """
    orders_file = os.path.join(output_dir, f"orders_large_{num_patients}.csv")
    records_file = os.path.join(output_dir, f"records_large_{num_patients}.csv")

    print(f"  生成 {num_patients} 名患者数据...")

    # 生成医嘱数据
    with open(orders_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["患者ID", "医嘱时间戳", "医嘱类型", "医生ID", "科室", "内容"])

        for i in range(1, num_patients + 1):
            patient_id = f"LP{i:04d}"
            dept = random.choice(DEPARTMENTS)
            doctor = random.choice(DOCTORS)
            base_date = datetime(2026, 3, 1) + timedelta(days=random.randint(0, 25))

            # 每患者3-10条医嘱
            num_orders = random.randint(3, 10)
            for j in range(num_orders):
                order_time = base_date + timedelta(hours=j * random.randint(2, 8),
                                                   minutes=random.randint(0, 59))
                order_type = random.choice(ORDER_TYPES)
                content = random.choice(ORDER_CONTENTS)
                writer.writerow([patient_id, order_time.strftime("%Y-%m-%d %H:%M:%S"),
                                 order_type, doctor, dept, content])

    # 生成病历数据
    with open(records_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["患者ID", "病历时间戳", "文书类型", "医生ID", "科室", "内容摘要"])

        for i in range(1, num_patients + 1):
            patient_id = f"LP{i:04d}"
            dept = random.choice(DEPARTMENTS)
            doctor = random.choice(DOCTORS)
            base_date = datetime(2026, 3, 1) + timedelta(days=random.randint(0, 25))

            # 每患者3-8条病历
            num_records = random.randint(3, 8)
            for j in range(num_records):
                record_time = base_date + timedelta(hours=j * random.randint(2, 8),
                                                    minutes=random.randint(0, 59))
                record_type = RECORD_TYPES[min(j, len(RECORD_TYPES) - 1)]
                summary = random.choice(RECORD_SUMMARIES)
                writer.writerow([patient_id, record_time.strftime("%Y-%m-%d %H:%M:%S"),
                                 record_type, doctor, dept, summary])

    print(f"  医嘱数据: {orders_file}")
    print(f"  病历数据: {records_file}")

    # 统计记录数
    with open(orders_file, "r", encoding="utf-8") as f:
        orders_count = sum(1 for _ in f) - 1  # 减去header
    with open(records_file, "r", encoding="utf-8") as f:
        records_count = sum(1 for _ in f) - 1  # 减去header

    print(f"  生成完成: {orders_count} 条医嘱, {records_count} 条病历")

    return orders_file, records_file, orders_count, records_count


def run_performance_test(orders_file: str, records_file: str, output_dir: str) -> dict:
    """运行性能测试

    Args:
        orders_file: 医嘱文件路径
        records_file: 病历文件路径
        output_dir: 输出目录

    Returns:
        性能统计字典
    """
    print("\n" + "=" * 60)
    print("开始性能测试...")
    print("=" * 60)

    # 开始内存追踪
    tracemalloc.start()

    results = {}

    # 1. 数据加载阶段
    print("\n[阶段 1/4] 数据加载...")
    start_time = time.time()

    loader = DataLoader()
    orders_df = loader.load_orders(orders_file)
    records_df = loader.load_records(records_file)

    load_time = time.time() - start_time
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    print(f"  加载时间: {load_time:.2f} 秒")
    print(f"  内存: 当前 {current / 1024 / 1024:.2f} MB, 峰值 {peak / 1024 / 1024:.2f} MB")

    results["load_time"] = load_time
    results["orders_count"] = len(orders_df)
    results["records_count"] = len(records_df)

    # 2. 时间线构建阶段
    print("\n[阶段 2/4] 时间线构建...")
    tracemalloc.start()
    start_time = time.time()

    timeline_builder = TimelineBuilder()
    timeline_builder.load_data(orders_df, records_df)
    timelines = timeline_builder.build_timelines()

    build_time = time.time() - start_time
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    timeline_stats = timeline_builder.get_statistics()
    print(f"  构建时间: {build_time:.2f} 秒")
    print(f"  患者数量: {timeline_stats['patient_count']}")
    print(f"  内存: 当前 {current / 1024 / 1024:.2f} MB, 峰值 {peak / 1024 / 1024:.2f} MB")

    results["build_time"] = build_time
    results["patient_count"] = timeline_stats["patient_count"]

    # 3. 矛盾检测阶段
    print("\n[阶段 3/4] 矛盾检测...")
    tracemalloc.start()
    start_time = time.time()

    detector = TemporalContradictionDetector()
    contradictions = detector.detect(timeline_builder)

    detect_time = time.time() - start_time
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    print(f"  检测时间: {detect_time:.2f} 秒")
    print(f"  矛盾数量: {len(contradictions)}")
    print(f"  内存: 当前 {current / 1024 / 1024:.2f} MB, 峰值 {peak / 1024 / 1024:.2f} MB")

    results["detect_time"] = detect_time
    results["contradiction_count"] = len(contradictions)

    # 4. HTML报告生成阶段（不生成，只测量时间）
    print("\n[阶段 4/4] HTML报告生成...")
    tracemalloc.start()
    start_time = time.time()

    # 只生成可视化数据，不写文件
    visualizer = TimelineVisualizer(timeline_builder, contradictions)
    stats_generator = StatisticsChartGenerator(timeline_builder, contradictions)

    generate_time = time.time() - start_time
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    print(f"  生成时间: {generate_time:.2f} 秒")
    print(f"  内存: 当前 {current / 1024 / 1024:.2f} MB, 峰值 {peak / 1024 / 1024:.2f} MB")

    results["generate_time"] = generate_time

    # 总时间
    total_time = load_time + build_time + detect_time + generate_time
    print("\n" + "=" * 60)
    print(f"总处理时间: {total_time:.2f} 秒")
    print("=" * 60)

    results["total_time"] = total_time

    # 判断是否满足性能要求
    if total_time < 30:
        print(f"✓ 性能测试通过 (< 30秒)")
        results["passed"] = True
    else:
        print(f"✗ 性能测试未通过 (>= 30秒)")
        results["passed"] = False

    return results


def main():
    """主函数"""
    print("=" * 60)
    print("医嘱-病历时序互换验证器 - 大数据量性能测试")
    print("=" * 60)

    # 使用项目data目录
    project_dir = Path(__file__).parent
    data_dir = project_dir / "data"
    data_dir.mkdir(exist_ok=True)

    # 生成1000患者数据
    num_patients = 1000
    print(f"\n>>> 步骤1: 生成 {num_patients} 名患者的大规模测试数据")
    orders_file, records_file, orders_count, records_count = generate_large_scale_data(
        num_patients, str(data_dir)
    )

    # 运行性能测试
    print(f"\n>>> 步骤2: 运行性能测试")
    results = run_performance_test(orders_file, records_file, str(data_dir / "output_large"))

    # 打印汇总
    print("\n" + "=" * 60)
    print("性能测试汇总")
    print("=" * 60)
    print(f"  患者数量: {results['patient_count']}")
    print(f"  医嘱数量: {results['orders_count']}")
    print(f"  病历数量: {results['records_count']}")
    print(f"  矛盾数量: {results['contradiction_count']}")
    print(f"  数据加载: {results['load_time']:.2f} 秒")
    print(f"  时间线构建: {results['build_time']:.2f} 秒")
    print(f"  矛盾检测: {results['detect_time']:.2f} 秒")
    print(f"  HTML生成: {results['generate_time']:.2f} 秒")
    print(f"  总时间: {results['total_time']:.2f} 秒")
    print(f"  测试结果: {'✓ 通过' if results['passed'] else '✗ 未通过'}")

    # 清理测试数据
    print(f"\n>>> 步骤3: 清理测试数据")
    try:
        os.remove(orders_file)
        os.remove(records_file)
        print("  测试数据已清理")
    except Exception as e:
        print(f"  清理失败: {e}")

    return 0 if results["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())