# Order-Record Timeline Reversal Verifier

Order-Record Timeline Reversal Verifier - Validates the reversal between order timelines and medical record timelines, detecting anomalies such as pre-dated orders, backdated entries, and post-hoc documentation, outputting timeline contradiction reports and HTML visualizations.

## Project Overview

This tool detects timeline contradictions between orders in the Hospital Information System (HIS) and Electronic Medical Records (EMR), helping IT, medical affairs, and medical insurance departments identify:

- **Timeline Reversal**: Order time is after the discharge time in medical records
- **Backdated Entries**: Orders created outside department working hours
- **Rhythm Anomalies**: Mass documentation of records in a short period
- **Semantic Conflicts**: Inconsistencies between order content and record descriptions

## Tech Stack

- **Python CLI**: Command-line entry point with argparse parameter parsing
- **Data Analysis**: pandas data processing
- **Change Point Detection**: ruptures library for rhythm anomaly detection
- **Visualization**: ECharts for interactive HTML timeline generation
- **Template Engine**: Jinja2 for HTML template generation

## Input Data

This tool accepts two CSV files as input:

### Order Data (orders.csv)

| Field | Type | Description |
|------|------|------|
| patient_id | string | Patient ID |
| order_time | datetime | Order timestamp |
| order_type | string | Order type (medication, examination, lab, etc.) |
| doctor_id | string | Doctor ID |
| department | string | Department |
| content | string | Order content |

### Record Data (records.csv)

| Field | Type | Description |
|------|------|------|
| patient_id | string | Patient ID |
| record_time | datetime | Record timestamp |
| record_type | string | Document type (admission record, progress note, discharge summary, etc.) |
| doctor_id | string | Doctor ID |
| department | string | Department |
| content | string | Content summary |

## Usage

### Install Dependencies

```bash
pip install -r requirements.txt
```

### Run Detection

```bash
# Run with sample data
python -m order_record_verifier --orders data/orders.csv --records data/records.csv

# Specify output directory
python -m order_record_verifier --orders data/orders.csv --records data/records.csv --output ./output

# Specify department config
python -m order_record_verifier --orders data/orders.csv --records data/records.csv --department-config config/departments.json
```

### Parameter Reference

| Parameter | Description | Default |
|------|------|--------|
| --orders | Path to orders CSV file | Required |
| --records | Path to records CSV file | Required |
| --output | Output directory | ./output |
| --department-config | Department config JSON path | Built-in default |
| --format | Output format (html/json/csv/md/all) | html |
| --no-semantic | Disable semantic contradiction detection | False |
| --verbose | Show detailed logs | False |
| --quiet | Silent mode, output only statistics summary | False |

### Detailed Usage Examples

```bash
# Basic usage
python -m order_record_verifier --orders data/orders.csv --records data/records.csv

# Specify output directory
python -m order_record_verifier --orders data/orders.csv --records data/records.csv --output ./output

# Specify department config (for backfill time detection)
python -m order_record_verifier --orders data/orders.csv --records data/records.csv --department-config data/department_config.json

# Disable semantic detection (timeline rules only)
python -m order_record_verifier --orders data/orders.csv --records data/records.csv --no-semantic

# Show detailed logs
python -m order_record_verifier --orders data/orders.csv --records data/records.csv --verbose

# Export all formats (HTML + JSON + CSV + Markdown)
python -m order_record_verifier --orders data/orders.csv --records data/records.csv --format all

# Export JSON only
python -m order_record_verifier --orders data/orders.csv --records data/records.csv --format json

# Silent mode (output only statistics summary to terminal)
python -m order_record_verifier --orders data/orders.csv --records data/records.csv --quiet
```

**Expected Output Example**:

```
============================================================
Order-Record Timeline Reversal Verifier
============================================================

  [1/5] Loading order and record data...
       ✓ Orders: 74
       ✓ Records: 87
       ✓ Patients: 15

  [2/5] Building patient timelines...
       ✓ Build complete
       ✓ Departments involved: Cardiology, Nephrology, Neurology, Gastroenterology, Endocrinology, etc. (10 total)

  [3/5] Detecting timeline contradictions...
       ✓ Detection complete
       ✓ Total contradictions: 30
         - CRITICAL: 2
         - WARNING: 28

  [4/5] Generating reports...
       ✓ Reports saved to: output

  [5/5] Generating summary...
============================================================
Contradiction Detection Summary
============================================================
Total contradictions: 30
  CRITICAL: 2
  WARNING: 28

By type:
  Timeline Reversal: 2
  Backfill Time: 1
  Rhythm Anomaly: 27

By department (Top 5):
  Nephrology: 12
  Cardiology: 3
  Neurology: 3
  Gastroenterology: 3
  Endocrinology: 2

By patient (Top 5):
  P006: 12
  P001: 5
  P002: 5
  P003: 4
  P008: 2
============================================================
```

## Output Reports

After execution, the following files are generated in the output directory:

| File | Description |
|------|------|
| timeline.html | Interactive timeline visualization report (ECharts), supports patient filtering, event type filtering, contradiction highlighting, and contradiction detail popups |
| statistics.html | Contradiction statistics chart report, including type distribution pie chart, department distribution bar chart, and timeline trend chart |
| contradictions.json | Contradiction details (JSON format), includes summary statistics and detailed information for all contradictions |
| contradictions.csv | Contradiction details (CSV format), easy to import into Excel or other tools for analysis |
| report_summary.md | Markdown format statistical summary report |

### HTML Report Features

**timeline.html**:
- One tab per patient, click to switch views
- Blue dots represent order events, green dots represent record events
- Red markers indicate critical contradictions (CRITICAL), orange markers indicate warning contradictions (WARNING)
- Click on contradiction markers to view contradiction detail popups, including:
  - Basic contradiction info (ID, type, severity, patient, department)
  - Detailed contradiction description
  - Related timeline segments (5 events before and after the contradiction point)
- Supports filtering by patient, event type, severity, and date range

**statistics.html**:
- Contradiction type distribution pie chart (Timeline Reversal, Backfill Time, Rhythm Anomaly, Semantic Conflict)
- Department contradiction count bar chart (sorted by count descending)
- Timeline contradiction trend chart (daily contradiction count by date)

## Project Structure

```
order-record-verifier/
├── src/order_record_verifier/   # Source code
│   ├── __init__.py
│   ├── __main__.py
│   ├── data_loader.py           # Data loading
│   ├── timeline_builder.py     # Timeline building
│   ├── detector.py              # Contradiction detection engine
│   ├── change_point_detector.py # Change point detection
│   ├── report.py                # Report generation
│   ├── visualizer.py            # Visualization
│   └── cli.py                   # CLI entry point
├── data/                        # Sample data
├── tests/                      # Test code
├── requirements.txt
├── README.md
└── buymeacoffee.png
```

## Technical Architecture

### Processing Flow

```
┌─────────────────────────────────────────────────────────────┐
│                        CLI Entry (cli.py)                     │
│                    argparse parameter parsing + orchestration │
└──────────────────────────────┬──────────────────────────────┘
                               │
                    ┌──────────▼──────────┐
                    │   Data Loading (data_loader.py)  │
                    │   load_orders()                │
                    │   load_records()               │
                    └──────────┬──────────┘
                               │
                    ┌──────────▼──────────┐
                    │ Timeline Building (timeline_builder.py) │
                    │   TimelineBuilder              │
                    │   build_timelines()            │
                    └──────────┬──────────┘
                               │
          ┌────────────────────┼────────────────────┐
          │                    │                    │
┌─────────▼─────────┐ ┌────────▼────────┐ ┌────────▼────────┐
│ Timeline Contradiction │ │ Change Point    │ │ Semantic Contradiction │
│ Detection           │ │ Detection        │ │ Detection          │
│ (detector.py)       │ │(change_point_   │ │(detector.py)       │
│                     │ │ detector.py)     │ │ detect_semantic()  │
│- Timeline reversal  │ │                  │ │                   │
│- Backfill time     │ │ ruptures.Pelt    │ │ Keyword rule match │
│- Rhythm anomaly    │ │ Rhythm change    │ │                   │
└─────────┬─────────┘ └────────┬────────┘ └────────┬────────┘
          │                     │                    │
          └─────────────────────┼────────────────────┘
                                │
                    ┌───────────▼───────────┐
                    │   Report Generation (report.py)  │
                    │   ReportGenerator       │
                    │   to_json() / to_csv()  │
                    │   to_markdown()         │
                    └───────────┬────────────┘
                                │
                    ┌───────────▼───────────────┐
                    │  Visualization (visualizer.py)    │
                    │  TimelineVisualizer        │
                    │  StatisticsChartGenerator  │
                    │  generate_timeline_html() │
                    │  generate_statistics_html()│
                    └───────────────────────────┘
```

### Module Description

| Module | File | Responsibility |
|------|------|------|
| **CLI Entry** | `cli.py` | Parameter parsing, process orchestration, file output |
| **Data Loading** | `data_loader.py` | CSV parsing, field mapping, date parsing, data validation |
| **Timeline Building** | `timeline_builder.py` | Aggregate events by patient, sort by time, mark event types |
| **Timeline Detection** | `detector.py` | Timeline reversal, backfill time, rhythm anomaly, semantic conflict detection |
| **Change Point Detection** | `change_point_detector.py` | ruptures change point algorithm, rhythm change identification |
| **Report Generation** | `report.py` | Summary statistics, contradiction list, JSON/CSV/MD export |
| **Visualization** | `visualizer.py` | ECharts timeline charts, statistical charts, HTML reports |

### Data Flow

1. **Input**: Orders CSV + Records CSV (optional department config JSON)
2. **Loading**: DataLoader parses and standardizes fields
3. **Aggregation**: TimelineBuilder builds timelines by patient ID
4. **Detection**: Detector runs timeline detection + change point detection + semantic detection in parallel
5. **Output**: ReportGenerator generates structured reports → Visualizer generates HTML

### Detection Rules Detail

| Rule | Type | Detection Logic | Severity |
|------|------|----------|--------|
| **Timeline Reversal** | TIME_REVERSAL | Order time > Discharge record time in medical records | CRITICAL |
| **Backfill Time** | BACKFILL_TIME | Event time is after department closing (18:00) or before opening (08:00) | WARNING |
| **Rhythm Anomaly** | RHYTHM_ANOMALY | Medical record writing interval < 1/5 of department average interval (excluding admission record → first progress note) | WARNING |
| **Semantic Conflict** | SEMANTIC_CONFLICT | Order type conflicts with medical record description (e.g., "discharge" vs. "continue hospitalization") | INFO |

## Detection Rules

### Timeline Reversal (CRITICAL)
Order time > Discharge time in medical records

### Backfill Time (WARNING)
Order time is outside department working hours (default 18:00-08:00 as non-working hours)

### Rhythm Anomaly (WARNING)
Single patient medical record writing interval < 1/5 of department average interval

### Semantic Conflict (INFO)
Obvious conflict between order type and medical record description

## FAQ

### Q: What columns are required in the input CSV files?

**Required fields**: patient_id, order_time/record_time (timestamp).

Other fields (doctor_id, department, content, etc.) are optional. Missing fields will be filled with empty strings or "Unknown", and warnings will be output in the logs.

### Q: What timestamp formats are supported?

Supports the following ISO formats:
- `YYYY-MM-DD HH:MM:SS`
- `YYYY-MM-DD HH:MM`
- `YYYY-MM-DD`

If the timestamp format cannot be parsed, that row of data will be skipped and a warning log will be output.

### Q: How to configure department working hours?

Use the `--department-config` parameter to specify a JSON configuration file in the following format:

```json
{
  "Cardiology": { "open": "08:00", "close": "18:00" },
  "Emergency": { "24h": true }
}
```

Unconfigured departments use default hours (08:00-18:00).

### Q: Why does rhythm anomaly detection exclude the interval between "Admission Record" and "First Progress Note"?

The interval between admission records and first progress notes is usually short (within 30 minutes is normal), which is allowed by clinical work norms. Therefore, rhythm anomaly detection excludes this special case and only performs rhythm anomaly detection on subsequent progress notes to avoid false positives.

### Q: How to handle large patient data (1000+)?

This tool uses pandas in-memory processing. The complete detection process for 1000 patients (~12000 records) completes within 3 seconds without special optimization. If the data volume is larger (10万+), batch processing or streaming support can be considered.

### Q: Semantic contradiction detection doesn't rely on LLM. How to extend new rules?

You can add custom rules via the `SemanticContradictionDetector.add_custom_rule()` method. For example:

```python
detector = TemporalContradictionDetector(config)
detector.add_custom_rule(
    name="Custom Rule",
    order_keywords=["discharge medication"],
    record_keywords=["continue hospitalization"],
    severity=ContradictionSeverity.WARNING
)
```

### Q: Timeline in HTML report doesn't display?

Check if you are using the latest version of a modern browser (Chrome, Firefox, Edge, Safari). ECharts needs to load CDN resources. Please ensure your network connection is normal.

### Q: How to tune the penalty parameter for change point detection?

The log-domain Pelt algorithm is used in `change_point_detector.py`. A larger penalty value results in fewer detected change points. If rhythm anomalies are missed, you can appropriately lower the penalty (default 0.1); if false positives are too many, you can increase the penalty.
