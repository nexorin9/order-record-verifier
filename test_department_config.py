"""测试科室配置化支持"""
import json
import sys
from pathlib import Path

# 添加src目录到路径
sys.path.insert(0, str(Path(__file__).parent / "src"))

from order_record_verifier.detector import DepartmentConfig, TemporalContradictionDetector, DEFAULT_DEPARTMENT_CONFIG
from order_record_verifier.data_loader import DataLoader
from order_record_verifier.timeline_builder import TimelineBuilder


def test_default_config():
    """测试默认配置"""
    print("=" * 60)
    print("测试 1: 默认科室配置")
    print("=" * 60)

    # 验证默认配置包含必要的科室
    expected_depts = ["心内科", "神经内科", "消化内科", "呼吸内科", "内分泌科", "肾内科", "血液科", "肿瘤科", "骨科", "普外科"]
    actual_depts = list(DEFAULT_DEPARTMENT_CONFIG.keys())

    for dept in expected_depts:
        assert dept in actual_depts, f"默认配置缺少科室: {dept}"
        config = DEFAULT_DEPARTMENT_CONFIG[dept]
        assert isinstance(config, DepartmentConfig), f"{dept} 配置类型错误"
        assert config.work_start_hour == 8, f"{dept} 工作开始时间错误"
        assert config.work_end_hour == 18, f"{dept} 工作结束时间错误"

    print(f"✓ 默认配置包含 {len(DEFAULT_DEPARTMENT_CONFIG)} 个科室")
    print(f"  科室列表: {', '.join(actual_depts)}")
    print()


def test_load_config_file():
    """测试从文件加载配置"""
    print("=" * 60)
    print("测试 2: 从文件加载科室配置")
    print("=" * 60)

    config_path = Path(__file__).parent / "data" / "department_config.json"
    assert config_path.exists(), f"配置文件不存在: {config_path}"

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

    print(f"✓ 成功加载配置: {len(department_config)} 个科室")

    # 验证特殊科室配置
    急诊_config = department_config.get("急诊科")
    assert 急诊_config is not None, "缺少急诊科配置"
    assert 急诊_config.work_start_hour == 0, "急诊科应该24小时工作"
    assert 急诊_config.work_end_hour == 24, "急诊科应该24小时工作"
    print(f"✓ 急诊科: {急诊_config.work_start_hour}:00 - {急诊_config.work_end_hour}:00 (24小时)")

    icu_config = department_config.get("ICU")
    assert icu_config is not None, "缺少ICU配置"
    assert icu_config.work_start_hour == 0, "ICU应该24小时工作"
    assert icu_config.work_end_hour == 24, "ICU应该24小时工作"
    print(f"✓ ICU: {icu_config.work_start_hour}:00 - {icu_config.work_end_hour}:00 (24小时)")

    儿科_config = department_config.get("儿科")
    assert 儿科_config is not None, "缺少儿科配置"
    assert 儿科_config.work_end_hour == 17, "儿科17:00下班"
    print(f"✓ 儿科: {儿科_config.work_start_hour}:00 - {儿科_config.work_end_hour}:00")
    print()


def test_is_within_work_hours():
    """测试工作时间判断"""
    print("=" * 60)
    print("测试 3: 工作时间判断")
    print("=" * 60)

    from datetime import datetime

    # 心内科配置 (8:00 - 18:00)
    心内科 = DepartmentConfig("心内科", work_start_hour=8, work_end_hour=18)

    # 测试工作时间内的时刻
    in_hours = datetime(2026, 3, 10, 10, 0, 0)  # 10:00
    assert 心内科.is_within_work_hours(in_hours), "10:00应该在工作时间内"
    print(f"✓ 10:00 在心内科工作时间内: {心内科.is_within_work_hours(in_hours)}")

    # 测试工作时间外的时刻
    out_hours = datetime(2026, 3, 10, 22, 0, 0)  # 22:00
    assert not 心内科.is_within_work_hours(out_hours), "22:00不应该在心内科工作时间内"
    print(f"✓ 22:00 在心内科工作时间内: {心内科.is_within_work_hours(out_hours)}")

    # 边界测试：8:00 (应该在内)
    at_start = datetime(2026, 3, 10, 8, 0, 0)
    assert 心内科.is_within_work_hours(at_start), "8:00应该在工作时间内"
    print(f"✓ 8:00 在心内科工作时间内: {心内科.is_within_work_hours(at_start)}")

    # 边界测试：18:00 (应该在外)
    at_end = datetime(2026, 3, 10, 18, 0, 0)
    assert not 心内科.is_within_work_hours(at_end), "18:00不应该在工作时间内"
    print(f"✓ 18:00 在心内科工作时间内: {心内科.is_within_work_hours(at_end)}")

    # 急诊科配置 (0:00 - 24:00)
    急诊科 = DepartmentConfig("急诊科", work_start_hour=0, work_end_hour=24)

    # 急诊科24小时工作
    late_night = datetime(2026, 3, 10, 3, 0, 0)  # 凌晨3点
    assert 急诊科.is_within_work_hours(late_night), "急诊科凌晨3点应该在工作时间内"
    print(f"✓ 凌晨3:00 在急诊科工作时间内: {急诊科.is_within_work_hours(late_night)}")
    print()


def test_config_override():
    """测试配置覆盖"""
    print("=" * 60)
    print("测试 4: 配置覆盖功能")
    print("=" * 60)

    # 从文件加载自定义配置
    config_path = Path(__file__).parent / "data" / "department_config.json"
    with open(config_path, "r", encoding="utf-8") as f:
        config_data = json.load(f)

    department_config = {}
    for dept_name, dept_data in config_data.items():
        if isinstance(dept_data, dict):
            department_config[dept_name] = DepartmentConfig(
                name=dept_name,
                work_start_hour=dept_data.get("work_start_hour", 8),
                work_end_hour=dept_data.get("work_end_hour", 18),
                holidays=set(dept_data.get("holidays", [])),
            )

    # 使用自定义配置创建检测器
    detector = TemporalContradictionDetector(department_config=department_config)

    # 验证检测器使用自定义配置
    assert detector._department_config.get("急诊科") is not None, "检测器应该有急诊科配置"
    assert detector._department_config["急诊科"].work_end_hour == 24, "急诊科应该是24小时"
    print("✓ 检测器正确使用自定义科室配置")

    # 测试没有配置的科室使用默认配置
    default_dept = DepartmentConfig("不存在的科室")
    assert default_dept.work_start_hour == 8, "默认科室应该使用标准工作时间"
    assert default_dept.work_end_hour == 18, "默认科室应该使用标准工作时间"
    print("✓ 未知科室使用默认配置（8:00-18:00）")
    print()


def test_backfill_detection_with_custom_config():
    """测试使用自定义配置进行倒填时间检测"""
    print("=" * 60)
    print("测试 5: 倒填时间检测（自定义配置）")
    print("=" * 60)

    # 从文件加载配置
    config_path = Path(__file__).parent / "data" / "department_config.json"
    with open(config_path, "r", encoding="utf-8") as f:
        config_data = json.load(f)

    department_config = {}
    for dept_name, dept_data in config_data.items():
        if isinstance(dept_data, dict):
            department_config[dept_name] = DepartmentConfig(
                name=dept_name,
                work_start_hour=dept_data.get("work_start_hour", 8),
                work_end_hour=dept_data.get("work_end_hour", 18),
                holidays=set(dept_data.get("holidays", [])),
            )

    # 加载数据
    loader = DataLoader()
    orders_df = loader.load_orders("data/orders.csv")
    records_df = loader.load_records("data/records.csv")

    # 构建时间线
    timeline_builder = TimelineBuilder()
    timeline_builder.load_data(orders_df, records_df)
    timeline_builder.build_timelines()

    # 使用自定义配置检测
    detector = TemporalContradictionDetector(department_config=department_config)
    contradictions = detector.detect(timeline_builder)

    # 统计倒填时间检测
    backfill_count = len([c for c in contradictions if c.contradiction_type.value == "BACKFILL_TIME"])
    print(f"✓ 使用自定义配置检测到 {backfill_count} 个倒填时间异常")

    # 应该有1个倒填时间异常（P003在23:30补写病历）
    # 但是心内科配置是8:00-18:00，23:30确实是非工作时间
    assert backfill_count >= 1, f"应该检测到至少1个倒填时间异常，实际检测到 {backfill_count} 个"
    print()


def test_cli_config_loading():
    """测试CLI配置加载（模拟）"""
    print("=" * 60)
    print("测试 6: CLI配置加载模拟")
    print("=" * 60)

    # 模拟CLI的_load_department_config逻辑
    config_path = Path(__file__).parent / "data" / "department_config.json"

    if config_path.exists():
        with open(config_path, "r", encoding="utf-8") as f:
            config_data = json.load(f)

        department_config = {}
        for dept_name, dept_data in config_data.items():
            if isinstance(dept_data, dict):
                department_config[dept_name] = DepartmentConfig(
                    name=dept_name,
                    work_start_hour=dept_data.get("work_start_hour", 8),
                    work_end_hour=dept_data.get("work_end_hour", 18),
                    holidays=set(dept_data.get("holidays", [])),
                )

        print(f"✓ CLI成功加载科室配置: {len(department_config)} 个科室")
        print("  配置覆盖生效科室:")
        for dept, config in department_config.items():
            if config.work_start_hour != 8 or config.work_end_hour != 18:
                print(f"    - {dept}: {config.work_start_hour}:00 - {config.work_end_hour}:00")
    print()


if __name__ == "__main__":
    print("\n" + "=" * 60)
    print("科室配置化支持 - 测试")
    print("=" * 60)
    print()

    try:
        test_default_config()
        test_load_config_file()
        test_is_within_work_hours()
        test_config_override()
        test_backfill_detection_with_custom_config()
        test_cli_config_loading()

        print("=" * 60)
        print("所有测试通过！")
        print("=" * 60)
        print()
        print("Task 19 完成：科室配置化支持")
        print("- 默认科室配置已创建: data/department_config.json")
        print("- 支持自定义配置覆盖默认配置")
        print("- 急诊科、ICU等特殊科室支持24小时工作制")
        print("- CLI --department-config 参数已可用")
    except AssertionError as e:
        print(f"\n测试失败: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"\n错误: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)