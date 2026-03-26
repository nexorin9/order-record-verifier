# 医嘱-病历时序互换验证器

Order-Record Timeline Reversal Verifier - 将医嘱时间线和病历时间线互换验证，检测预开医嘱、倒填时间、事后补写等异常，输出时序矛盾报告和 HTML 可视化时间线。

## 项目简介

本工具用于检测医院信息系统（HIS）中医嘱与电子病历（EMR）之间的时间序列矛盾，帮助信息科、医务科、医保办等科室发现：

- **时序反转**：医嘱时间在病历出院时间之后
- **倒填时间**：在科室非工作时间开医嘱
- **节奏异常**：短时间内突击补写大量病历
- **语义矛盾**：医嘱内容与病历描述不一致

## 技术栈

- **Python CLI**：命令行入口，argparse 参数解析
- **数据分析**：pandas 数据处理
- **变点检测**：ruptures 库检测节奏突变
- **可视化**：ECharts 生成交互式 HTML 时间线
- **模板引擎**：Jinja2 HTML 模板生成

## 输入数据

本工具接受两个 CSV 文件作为输入：

### 医嘱数据 (orders.csv)

| 字段 | 类型 | 说明 |
|------|------|------|
| patient_id | string | 患者ID |
| order_time | datetime | 医嘱时间戳 |
| order_type | string | 医嘱类型（药、检查、检验等） |
| doctor_id | string | 医生ID |
| department | string | 科室 |
| content | string | 医嘱内容 |

### 病历数据 (records.csv)

| 字段 | 类型 | 说明 |
|------|------|------|
| patient_id | string | 患者ID |
| record_time | datetime | 病历时间戳 |
| record_type | string | 文书类型（入院记录、病程记录、出院记录等） |
| doctor_id | string | 医生ID |
| department | string | 科室 |
| content | string | 内容摘要 |

## 使用方法

### 安装依赖

```bash
pip install -r requirements.txt
```

### 运行检测

```bash
# 使用示例数据运行
python -m order_record_verifier --orders data/orders.csv --records data/records.csv

# 指定输出目录
python -m order_record_verifier --orders data/orders.csv --records data/records.csv --output ./output

# 指定科室配置
python -m order_record_verifier --orders data/orders.csv --records data/records.csv --department-config config/departments.json
```

### 参数说明

| 参数 | 说明 | 默认值 |
|------|------|--------|
| --orders | 医嘱 CSV 文件路径 | 必填 |
| --records | 病历 CSV 文件路径 | 必填 |
| --output | 输出目录 | ./output |
| --department-config | 科室配置 JSON 路径 | 内置默认配置 |
| --format | 输出格式 (html/json/csv/md/all) | html |
| --no-semantic | 禁用语义矛盾检测 | False |
| --verbose | 显示详细日志 | False |
| --quiet | 静默模式，仅输出统计摘要 | False |

### 详细使用示例

```bash
# 基础用法
python -m order_record_verifier --orders data/orders.csv --records data/records.csv

# 指定输出目录
python -m order_record_verifier --orders data/orders.csv --records data/records.csv --output ./output

# 指定科室配置（用于检测倒填时间）
python -m order_record_verifier --orders data/orders.csv --records data/records.csv --department-config data/department_config.json

# 禁用语义检测（仅使用时序规则）
python -m order_record_verifier --orders data/orders.csv --records data/records.csv --no-semantic

# 显示详细日志
python -m order_record_verifier --orders data/orders.csv --records data/records.csv --verbose

# 导出所有格式（HTML + JSON + CSV + Markdown）
python -m order_record_verifier --orders data/orders.csv --records data/records.csv --format all

# 仅导出 JSON
python -m order_record_verifier --orders data/orders.csv --records data/records.csv --format json

# 静默模式（仅输出统计摘要到终端）
python -m order_record_verifier --orders data/orders.csv --records data/records.csv --quiet
```

**预期输出示例**：

```
============================================================
医嘱-病历时序互换验证器
============================================================

  [1/5] 加载医嘱和病历数据...
       ✓ 医嘱: 74 条
       ✓ 病历: 87 条
       ✓ 患者: 15 名

  [2/5] 构建患者时间线...
       ✓ 构建完成
       ✓ 涉及科室: 心内科, 肾内科, 神经内科, 消化内科, 内分泌科 等10个

  [3/5] 检测时序矛盾...
       ✓ 检测完成
       ✓ 矛盾总数: 30
         - CRITICAL: 2
         - WARNING: 28

  [4/5] 生成报告...
       ✓ 报告已保存到: output

  [5/5] 生成摘要...
============================================================
矛盾检测摘要
============================================================
总矛盾数: 30
  严重（CRITICAL）: 2
  警告（WARNING）: 28

按类型分布:
  时序反转: 2
  倒填时间: 1
  节奏异常: 27

按科室分布（Top 5）:
  肾内科: 12
  心内科: 3
  神经内科: 3
  消化内科: 3
  内分泌科: 2

按患者分布（Top 5）:
  P006: 12
  P001: 5
  P002: 5
  P003: 4
  P008: 2
============================================================
```

## 输出报告

运行完成后，在输出目录生成以下文件：

| 文件 | 说明 |
|------|------|
| timeline.html | 交互式时间线可视化报告（ECharts），支持患者筛选、事件类型筛选、矛盾高亮、矛盾详情弹窗 |
| statistics.html | 矛盾统计图表报告，包含类型分布饼图、科室分布柱状图、时序趋势图 |
| contradictions.json | 矛盾详情（JSON 格式），包含摘要统计和所有矛盾的详细信息 |
| contradictions.csv | 矛盾详情（CSV 格式），方便导入 Excel 或其他工具分析 |
| report_summary.md | Markdown 格式的统计摘要报告 |

### HTML 报告功能说明

**timeline.html**：
- 每个患者一个标签页，点击切换查看
- 蓝色圆点表示医嘱事件，绿色圆点表示病历事件
- 红色标记表示严重矛盾（CRITICAL），橙色标记表示警告矛盾（WARNING）
- 点击矛盾标记可查看矛盾详情弹窗，包含：
  - 矛盾基本信息（ID、类型、严重度、患者、科室）
  - 矛盾详细描述
  - 相关时间线片段（矛盾点前后各 5 个事件）
- 支持筛选：按患者、事件类型、严重度、日期范围

**statistics.html**：
- 矛盾类型分布饼图（时序反转、倒填时间、节奏异常、语义矛盾）
- 科室矛盾数量柱状图（按数量降序）
- 时序矛盾趋势图（按日期统计每日矛盾数量）

## 项目结构

```
order-record-verifier/
├── src/order_record_verifier/   # 源代码
│   ├── __init__.py
│   ├── __main__.py
│   ├── data_loader.py           # 数据加载
│   ├── timeline_builder.py     # 时间线构建
│   ├── detector.py              # 矛盾检测引擎
│   ├── change_point_detector.py # 变点检测
│   ├── report.py                # 报告生成
│   ├── visualizer.py            # 可视化
│   └── cli.py                   # CLI 入口
├── data/                        # 示例数据
├── tests/                      # 测试代码
├── requirements.txt
├── README.md
└── buymeacoffee.png
```

## 技术架构

### 处理流程

```
┌─────────────────────────────────────────────────────────────┐
│                        CLI 入口 (cli.py)                      │
│                    argparse 参数解析 + 流程编排                   │
└──────────────────────────────┬──────────────────────────────┘
                               │
                    ┌──────────▼──────────┐
                    │   数据加载 (data_loader.py)  │
                    │   load_orders()                │
                    │   load_records()               │
                    └──────────┬──────────┘
                               │
                    ┌──────────▼──────────┐
                    │ 时间线构建 (timeline_builder.py) │
                    │   TimelineBuilder              │
                    │   build_timelines()            │
                    └──────────┬──────────┘
                               │
          ┌────────────────────┼────────────────────┐
          │                    │                    │
┌─────────▼─────────┐ ┌────────▼────────┐ ┌────────▼────────┐
│ 时序矛盾检测       │ │ 变点检测        │ │ 语义矛盾检测      │
│ (detector.py)     │ │(change_point_   │ │(detector.py)     │
│                   │ │ detector.py)     │ │ detect_semantic()│
│- 时序反转规则     │ │                 │ │                 │
│- 倒填时间规则     │ │ ruptures.Pelt   │ │ 关键词规则匹配    │
│- 节奏异常规则     │ │ 节奏突变检测    │ │                 │
└─────────┬─────────┘ └────────┬────────┘ └────────┬────────┘
          │                     │                    │
          └─────────────────────┼────────────────────┘
                                │
                    ┌───────────▼───────────┐
                    │   报告生成 (report.py)  │
                    │   ReportGenerator       │
                    │   to_json() / to_csv()  │
                    │   to_markdown()         │
                    └───────────┬────────────┘
                                │
                    ┌───────────▼───────────────┐
                    │  可视化 (visualizer.py)    │
                    │  TimelineVisualizer        │
                    │  StatisticsChartGenerator  │
                    │  generate_timeline_html() │
                    │  generate_statistics_html()│
                    └───────────────────────────┘
```

### 模块说明

| 模块 | 文件 | 职责 |
|------|------|------|
| **CLI 入口** | `cli.py` | 参数解析、流程编排、文件输出 |
| **数据加载** | `data_loader.py` | CSV 解析、字段映射、日期解析、数据验证 |
| **时间线构建** | `timeline_builder.py` | 按患者聚合事件、时间排序、事件类型标记 |
| **时序检测** | `detector.py` | 时序反转、倒填时间、节奏异常、语义矛盾检测 |
| **变点检测** | `change_point_detector.py` | ruptures 变点算法、节奏突变识别 |
| **报告生成** | `report.py` | 摘要统计、矛盾列表、JSON/CSV/MD 导出 |
| **可视化** | `visualizer.py` | ECharts 时间线图、统计图表、HTML 报告 |

### 数据流

1. **输入**：医嘱 CSV + 病历 CSV（可选科室配置 JSON）
2. **加载**：DataLoader 解析并标准化字段
3. **聚合**：TimelineBuilder 按患者 ID 构建时间线
4. **检测**：Detector 并行运行时序检测 + 变点检测 + 语义检测
5. **输出**：ReportGenerator 生成结构化报告 → Visualizer 生成 HTML

### 检测规则详解

| 规则 | 类型 | 检测逻辑 | 严重度 |
|------|------|----------|--------|
| **时序反转** | TIME_REVERSAL | 医嘱时间 > 病历出院记录时间 | CRITICAL |
| **倒填时间** | BACKFILL_TIME | 事件时间在科室下班后（18:00 后）或上班前（08:00 前） | WARNING |
| **节奏异常** | RHYTHM_ANOMALY | 病历书写间隔 < 科室平均间隔的 1/5（排除入院记录→首次病程） | WARNING |
| **语义矛盾** | SEMANTIC_CONFLICT | 医嘱与病历关键词冲突（如"出院"vs"继续住院"） | INFO |

## 检测规则

### 时序反转 (CRITICAL)
医嘱时间 > 病历中的出院时间

### 倒填时间 (WARNING)
医嘱时间在科室下班时间之外（默认 18:00-08:00 为非工作时间）

### 节奏异常 (WARNING)
单患者病历书写时间间隔 < 科室平均间隔的 1/5

### 语义矛盾 (INFO)
医嘱类型与病历描述存在明显冲突

## 常见问题 FAQ

### Q: 输入 CSV 文件有哪些列是必填的？

**必填字段**：patient_id、order_time/record_time（时间戳）。

其余字段（doctor_id、department、content 等）均为可选，缺失时会以空字符串或"未知"填充，并在日志中输出警告。

### Q: 时间戳支持哪些格式？

支持以下 ISO 格式：
- `YYYY-MM-DD HH:MM:SS`
- `YYYY-MM-DD HH:MM`
- `YYYY-MM-DD`

若时间戳格式无法解析，该行数据会被跳过并输出警告日志。

### Q: 如何配置科室的上下班时间？

通过 `--department-config` 参数指定 JSON 配置文件，格式如下：

```json
{
  "心内科": { "open": "08:00", "close": "18:00" },
  "急诊科": { "24h": true }
}
```

未配置的科室使用默认时间（08:00-18:00）。

### Q: 节奏异常检测为什么会排除"入院记录"到"首次病程记录"的间隔？

入院记录和首次病程记录之间的间隔通常较短（30 分钟内属于正常），这是临床工作规范允许的。因此节奏异常检测排除这一特殊场景，只对后续的病程记录进行节奏异常检测，避免假阳性。

### Q: 如何处理大量患者数据（1000+）？

本工具使用 pandas 内存处理，1000 名患者（~12000 条记录）的完整检测流程在 3 秒内完成，无需特殊优化。若数据量更大（如 10 万+），可考虑分批处理或添加流式处理支持。

### Q: 语义矛盾检测不依赖 LLM，如何扩展新规则？

可通过 `SemanticContradictionDetector.add_custom_rule()` 方法添加自定义规则。例如：

```python
detector = TemporalContradictionDetector(config)
detector.add_custom_rule(
    name="自定义规则",
    order_keywords=["出院带药"],
    record_keywords=["继续住院"],
    severity=ContradictionSeverity.WARNING
)
```

### Q: HTML 报告中的时间线无法显示？

检查是否使用了最新版本的现代浏览器（Chrome、Firefox、Edge、Safari）。ECharts 需要加载 CDN 资源，请确保网络连接正常。

### Q: 变点检测的 penalty 参数如何调优？

`change_point_detector.py` 中使用对数域 Pelt 算法，penalty 值越大检测到的变点越少。如果节奏异常漏报，可适当降低 penalty（默认 0.1）；如果假阳性过多，可增加 penalty。

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
