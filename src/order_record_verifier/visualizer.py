"""HTML可视化模块 - 使用ECharts生成可交互的时间线可视化图表"""
from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional, Set

from jinja2 import Template

from .detector import Contradiction, ContradictionType, Severity, TemporalContradictionDetector
from .timeline_builder import EventType, PatientTimeline, TimelineBuilder

logger = logging.getLogger(__name__)


class TimelineVisualizer:
    """时间线可视化器

    使用ECharts生成可交互的HTML时间线可视化图表。

    功能：
    1. 生成患者级联时间线HTML图表
    2. 医嘱事件和病历事件分类展示（不同颜色标记）
    3. 矛盾点高亮标记（红色警告图标）
    4. 时间线缩放和筛选功能
    """

    # 事件类型颜色配置
    EVENT_COLORS = {
        EventType.ORDER: "#5470c6",  # 蓝色 - 医嘱
        EventType.RECORD: "#95cc75",  # 绿色 - 病历
    }

    # 严重度颜色配置
    SEVERITY_COLORS = {
        Severity.CRITICAL: "#ff4d4f",  # 红色
        Severity.WARNING: "#ff7a45",  # 橙色
        Severity.INFO: "#1890ff",  # 蓝色
    }

    # 矛盾类型中文描述
    CONTRADICTION_TYPE_NAMES = {
        ContradictionType.TIME_REVERSAL: "时序反转",
        ContradictionType.BACKFILL_TIME: "倒填时间",
        ContradictionType.RHYTHM_ANOMALY: "节奏异常",
        ContradictionType.SEMANTIC_CONFLICT: "语义矛盾",
    }

    # HTML模板
    HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>医嘱-病历时序矛盾时间线</title>
    <script src="https://cdn.jsdelivr.net/npm/echarts@5.4.3/dist/echarts.min.js"></script>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
            background: #f5f5f5;
            padding: 20px;
        }
        .header {
            background: white;
            padding: 20px 30px;
            border-radius: 8px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            margin-bottom: 20px;
        }
        .header h1 {
            color: #333;
            font-size: 24px;
            margin-bottom: 10px;
        }
        .header .summary {
            display: flex;
            gap: 30px;
            flex-wrap: wrap;
        }
        .header .summary-item {
            display: flex;
            align-items: center;
            gap: 8px;
        }
        .header .summary-label {
            color: #666;
            font-size: 14px;
        }
        .header .summary-value {
            color: #333;
            font-size: 18px;
            font-weight: bold;
        }
        .header .critical { color: #ff4d4f; }
        .header .warning { color: #ff7a45; }
        .controls {
            background: white;
            padding: 15px 30px;
            border-radius: 8px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            margin-bottom: 20px;
            display: flex;
            gap: 20px;
            flex-wrap: wrap;
            align-items: center;
        }
        .control-group {
            display: flex;
            align-items: center;
            gap: 8px;
        }
        .control-group label {
            color: #666;
            font-size: 14px;
        }
        .control-group select, .control-group input {
            padding: 6px 12px;
            border: 1px solid #d9d9d9;
            border-radius: 4px;
            font-size: 14px;
        }
        .control-group select:focus, .control-group input:focus {
            border-color: #1890ff;
            outline: none;
        }
        .chart-container {
            background: white;
            border-radius: 8px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            padding: 20px;
            margin-bottom: 20px;
        }
        .chart-title {
            color: #333;
            font-size: 16px;
            font-weight: bold;
            margin-bottom: 15px;
            padding-bottom: 10px;
            border-bottom: 1px solid #e8e8e8;
        }
        #timeline-chart {
            width: 100%;
            height: 500px;
        }
        .legend {
            display: flex;
            gap: 20px;
            margin-top: 10px;
            justify-content: center;
        }
        .legend-item {
            display: flex;
            align-items: center;
            gap: 6px;
            font-size: 13px;
            color: #666;
        }
        .legend-dot {
            width: 12px;
            height: 12px;
            border-radius: 50%;
        }
        .legend-dot.order { background: #5470c6; }
        .legend-dot.record { background: #95cc75; }
        .legend-dot.critical { background: #ff4d4f; }
        .legend-dot.warning { background: #ff7a45; }
        .patient-tabs {
            background: white;
            padding: 15px 30px;
            border-radius: 8px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            margin-bottom: 20px;
            display: flex;
            gap: 10px;
            flex-wrap: wrap;
            max-height: 150px;
            overflow-y: auto;
        }
        .patient-tab {
            padding: 6px 14px;
            border: 1px solid #d9d9d9;
            border-radius: 4px;
            font-size: 13px;
            cursor: pointer;
            background: white;
            color: #666;
            transition: all 0.2s;
        }
        .patient-tab:hover {
            border-color: #1890ff;
            color: #1890ff;
        }
        .patient-tab.active {
            background: #1890ff;
            border-color: #1890ff;
            color: white;
        }
        .patient-tab.has-critical {
            border-color: #ff4d4f;
            color: #ff4d4f;
        }
        .patient-tab.has-critical.active {
            background: #ff4d4f;
            color: white;
        }
        .contradiction-list {
            background: white;
            border-radius: 8px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            padding: 20px 30px;
        }
        .contradiction-item {
            padding: 12px 15px;
            border: 1px solid #e8e8e8;
            border-radius: 6px;
            margin-bottom: 10px;
            cursor: pointer;
            transition: all 0.2s;
        }
        .contradiction-item:hover {
            border-color: #1890ff;
            box-shadow: 0 2px 8px rgba(24,144,255,0.2);
        }
        .contradiction-item.critical {
            border-left: 3px solid #ff4d4f;
        }
        .contradiction-item.warning {
            border-left: 3px solid #ff7a45;
        }
        .contradiction-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 6px;
        }
        .contradiction-id {
            font-weight: bold;
            color: #333;
        }
        .contradiction-severity {
            padding: 2px 8px;
            border-radius: 3px;
            font-size: 12px;
        }
        .contradiction-severity.critical {
            background: #fff1f0;
            color: #ff4d4f;
        }
        .contradiction-severity.warning {
            background: #fff7e6;
            color: #fa8c16;
        }
        .contradiction-type {
            color: #666;
            font-size: 13px;
            margin-bottom: 4px;
        }
        .contradiction-desc {
            color: #333;
            font-size: 14px;
        }
        .empty-state {
            text-align: center;
            padding: 60px 20px;
            color: #999;
        }
        .empty-state .icon {
            font-size: 48px;
            margin-bottom: 15px;
        }
        /* 矛盾详情弹窗样式 */
        .modal-overlay {
            display: none;
            position: fixed;
            top: 0;
            left: 0;
            width: 100%;
            height: 100%;
            background: rgba(0, 0, 0, 0.5);
            z-index: 1000;
            justify-content: center;
            align-items: center;
        }
        .modal-overlay.active {
            display: flex;
        }
        .modal-content {
            background: white;
            border-radius: 12px;
            max-width: 900px;
            width: 90%;
            max-height: 85vh;
            overflow-y: auto;
            box-shadow: 0 4px 24px rgba(0, 0, 0, 0.2);
        }
        .modal-header {
            padding: 20px 25px;
            border-bottom: 1px solid #e8e8e8;
            display: flex;
            justify-content: space-between;
            align-items: center;
            position: sticky;
            top: 0;
            background: white;
            z-index: 1;
        }
        .modal-header h2 {
            font-size: 18px;
            color: #333;
            margin: 0;
        }
        .modal-close {
            width: 32px;
            height: 32px;
            border: none;
            background: #f5f5f5;
            border-radius: 50%;
            cursor: pointer;
            font-size: 18px;
            display: flex;
            align-items: center;
            justify-content: center;
            color: #666;
        }
        .modal-close:hover {
            background: #e8e8e8;
            color: #333;
        }
        .modal-body {
            padding: 25px;
        }
        .detail-section {
            margin-bottom: 25px;
        }
        .detail-section:last-child {
            margin-bottom: 0;
        }
        .detail-section-title {
            font-size: 14px;
            font-weight: bold;
            color: #333;
            margin-bottom: 12px;
            padding-bottom: 8px;
            border-bottom: 2px solid #1890ff;
            display: inline-block;
        }
        .detail-grid {
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(250px, 1fr));
            gap: 12px;
        }
        .detail-item {
            display: flex;
            flex-direction: column;
            gap: 4px;
        }
        .detail-label {
            font-size: 12px;
            color: #999;
        }
        .detail-value {
            font-size: 14px;
            color: #333;
            word-break: break-all;
        }
        .detail-value.critical {
            color: #ff4d4f;
        }
        .detail-value.warning {
            color: #ff7a45;
        }
        .timeline-fragment {
            background: #fafafa;
            border-radius: 8px;
            padding: 15px;
            border: 1px solid #e8e8e8;
        }
        .timeline-event {
            display: flex;
            align-items: flex-start;
            padding: 8px 0;
            border-bottom: 1px dashed #e8e8e8;
        }
        .timeline-event:last-child {
            border-bottom: none;
        }
        .timeline-event.highlight {
            background: #fff7e6;
            margin: 0 -15px;
            padding: 8px 15px;
            border-radius: 4px;
        }
        .timeline-event.highlight.critical {
            background: #fff1f0;
        }
        .timeline-time {
            min-width: 140px;
            font-size: 13px;
            color: #666;
        }
        .timeline-type {
            min-width: 60px;
            padding: 2px 8px;
            border-radius: 3px;
            font-size: 11px;
            text-align: center;
        }
        .timeline-type.order {
            background: #e6f4ff;
            color: #1890ff;
        }
        .timeline-type.record {
            background: #f6ffed;
            color: #52c41a;
        }
        .timeline-event-content {
            flex: 1;
            font-size: 13px;
            color: #333;
        }
        .contradiction-search {
            background: white;
            padding: 15px 30px;
            border-radius: 8px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            margin-bottom: 20px;
        }
        .search-input {
            width: 100%;
            padding: 8px 12px;
            border: 1px solid #d9d9d9;
            border-radius: 4px;
            font-size: 14px;
        }
        .search-input:focus {
            border-color: #1890ff;
            outline: none;
        }
        .filter-tags {
            display: flex;
            gap: 10px;
            margin-top: 12px;
            flex-wrap: wrap;
        }
        .filter-tag {
            padding: 4px 12px;
            border-radius: 16px;
            font-size: 12px;
            cursor: pointer;
            border: 1px solid #d9d9d9;
            background: white;
            color: #666;
            transition: all 0.2s;
        }
        .filter-tag:hover {
            border-color: #1890ff;
            color: #1890ff;
        }
        .filter-tag.active {
            background: #1890ff;
            border-color: #1890ff;
            color: white;
        }
        .filter-tag.critical.active {
            background: #ff4d4f;
            border-color: #ff4d4f;
        }
        .filter-tag.warning.active {
            background: #ff7a45;
            border-color: #ff7a45;
        }
    </style>
</head>
<body>
    <div class="header">
        <h1>医嘱-病历时序矛盾时间线</h1>
        <div class="summary">
            <div class="summary-item">
                <span class="summary-label">患者数:</span>
                <span class="summary-value">{{ patient_count }}</span>
            </div>
            <div class="summary-item">
                <span class="summary-label">总事件:</span>
                <span class="summary-value">{{ total_events }}</span>
            </div>
            <div class="summary-item">
                <span class="summary-label">矛盾总数:</span>
                <span class="summary-value">{{ total_contradictions }}</span>
            </div>
            <div class="summary-item">
                <span class="summary-label summary-value critical">{{ critical_count }} 严重</span>
            </div>
            <div class="summary-item">
                <span class="summary-label summary-value warning">{{ warning_count }} 警告</span>
            </div>
        </div>
    </div>

    <div class="controls">
        <div class="control-group">
            <label>患者筛选:</label>
            <select id="patient-filter">
                <option value="">全部患者</option>
                {% for patient in patients %}
                <option value="{{ patient }}">{{ patient }}</option>
                {% endfor %}
            </select>
        </div>
        <div class="control-group">
            <label>事件类型:</label>
            <select id="event-type-filter">
                <option value="">全部</option>
                <option value="ORDER">仅医嘱</option>
                <option value="RECORD">仅病历</option>
            </select>
        </div>
        <div class="control-group">
            <label>严重度:</label>
            <select id="severity-filter">
                <option value="">全部</option>
                <option value="CRITICAL">严重</option>
                <option value="WARNING">警告</option>
            </select>
        </div>
        <div class="control-group">
            <label>时间范围:</label>
            <input type="date" id="date-start" value="{{ date_range.start }}">
            <span>至</span>
            <input type="date" id="date-end" value="{{ date_range.end }}">
        </div>
    </div>

    {% if patient_timelines_with_contradictions %}
    <div class="patient-tabs" id="patient-tabs">
        {% for patient_id, has_critical in patients_with_critical.items() %}
        <button class="patient-tab {% if has_critical %}has-critical{% endif %}"
                data-patient="{{ patient_id }}"
                onclick="selectPatient('{{ patient_id }}')">
            {{ patient_id }}
            {% if patient_contradiction_counts.get(patient_id, 0) > 0 %}
            ({{ patient_contradiction_counts[patient_id] }})
            {% endif %}
        </button>
        {% endfor %}
    </div>
    {% endif %}

    <div class="chart-container">
        <div class="chart-title" id="chart-title">患者时间线</div>
        <div id="timeline-chart"></div>
        <div class="legend">
            <div class="legend-item"><div class="legend-dot order"></div>医嘱事件</div>
            <div class="legend-item"><div class="legend-dot record"></div>病历事件</div>
            <div class="legend-item"><div class="legend-dot critical"></div>严重矛盾</div>
            <div class="legend-item"><div class="legend-dot warning"></div>警告矛盾</div>
        </div>
    </div>

    {% if contradictions %}
    <div class="contradiction-search">
        <input type="text" class="search-input" id="contradiction-search" placeholder="搜索矛盾 ID、患者ID、描述内容...">
        <div class="filter-tags">
            <span class="filter-tag active" data-filter-type="all">全部</span>
            <span class="filter-tag critical" data-filter-severity="CRITICAL">严重</span>
            <span class="filter-tag warning" data-filter-severity="WARNING">警告</span>
            <span class="filter-tag" data-filter-type="TIME_REVERSAL">时序反转</span>
            <span class="filter-tag" data-filter-type="BACKFILL_TIME">倒填时间</span>
            <span class="filter-tag" data-filter-type="RHYTHM_ANOMALY">节奏异常</span>
        </div>
    </div>

    <div class="contradiction-list">
        <div class="chart-title">矛盾详情 (<span id="contradiction-count">{{ total_contradictions }}</span> 条)</div>
        <div id="contradiction-items">
        {% for c in contradictions %}
        <div class="contradiction-item {{ c.severity.lower() }}"
             data-patient="{{ c.patient_id }}"
             data-severity="{{ c.severity }}"
             data-type="{{ c.type }}"
             data-id="{{ c.id }}"
             data-search="{{ c.id }} {{ c.patient_id }} {{ c.description }}"
             onclick="showContradictionDetail('{{ c.id }}')">
            <div class="contradiction-header">
                <span class="contradiction-id">{{ c.id }}</span>
                <span class="contradiction-severity {{ c.severity.lower() }}">{{ c.severity_chinese }}</span>
            </div>
            <div class="contradiction-type">{{ c.type_description }} - {{ c.patient_id }}</div>
            <div class="contradiction-desc">{{ c.description }}</div>
        </div>
        {% endfor %}
        </div>
    </div>
    {% else %}
    <div class="chart-container">
        <div class="empty-state">
            <div class="icon">✓</div>
            <div>未检测到时序矛盾</div>
        </div>
    </div>
    {% endif %}

    <!-- 矛盾详情弹窗 -->
    <div class="modal-overlay" id="modal-overlay" onclick="closeModal(event)">
        <div class="modal-content" onclick="event.stopPropagation()">
            <div class="modal-header">
                <h2 id="modal-title">矛盾详情</h2>
                <button class="modal-close" onclick="closeModal()">×</button>
            </div>
            <div class="modal-body" id="modal-body">
                <!-- 动态填充 -->
            </div>
        </div>
    </div>

    <script>
        const chart = echarts.init(document.getElementById('timeline-chart'));
        let allData = {{ chart_data | safe }};
        let currentFilter = {
            patient: '',
            eventType: '',
            severity: '',
            dateStart: '',
            dateEnd: ''
        };

        function getFilteredData() {
            return allData.filter(item => {
                if (currentFilter.patient && item.patient_id !== currentFilter.patient) return false;
                if (currentFilter.eventType && item.event_type !== currentFilter.eventType) return false;
                if (currentFilter.severity && item.severity !== currentFilter.severity) return false;
                if (currentFilter.dateStart && item.time < currentFilter.dateStart) return false;
                if (currentFilter.dateEnd && item.time > currentFilter.dateEnd + 'T23:59:59') return false;
                return true;
            });
        }

        function renderChart(data) {
            // Group by patient
            const patientGroups = {};
            data.forEach(item => {
                if (!patientGroups[item.patient_id]) {
                    patientGroups[item.patient_id] = [];
                }
                patientGroups[item.patient_id].push(item);
            });

            const categories = Object.keys(patientGroups);
            const seriesData = categories.map(patientId => {
                const events = patientGroups[patientId].map(item => ({
                    time: item.time,
                    value: item.y,
                    item: item
                }));

                return {
                    name: patientId,
                    type: 'scatter',
                    data: events,
                    symbolSize: function(data) {
                        return data[2].is_contradiction ? 18 : 10;
                    },
                    itemStyle: {
                        color: function(params) {
                            const item = params.data[2];
                            if (item.is_contradiction) {
                                return item.severity === 'CRITICAL' ? '#ff4d4f' : '#ff7a45';
                            }
                            return item.event_type === 'ORDER' ? '#5470c6' : '#95cc75';
                        },
                        shadowBlur: function(params) {
                            return params.data[2].is_contradiction ? 10 : 0;
                        },
                        shadowColor: function(params) {
                            return params.data[2].is_contradiction ? 'rgba(255,0,0,0.5)' : 'transparent';
                        }
                    },
                    label: {
                        show: true,
                        position: 'right',
                        formatter: function(params) {
                            const item = params.data[2];
                            if (item.is_contradiction) {
                                return '⚠️ ' + item.event_subtype;
                            }
                            return item.event_subtype.length > 8
                                ? item.event_subtype.substring(0, 8) + '...'
                                : item.event_subtype;
                        },
                        fontSize: 10,
                        color: '#666'
                    }
                };
            });

            const option = {
                tooltip: {
                    trigger: 'item',
                    formatter: function(params) {
                        const item = params.data[2];
                        let html = '<div style="font-weight:bold;margin-bottom:5px;">' + item.patient_id + '</div>';
                        html += '<div>类型: ' + (item.event_type === 'ORDER' ? '医嘱' : '病历') + '</div>';
                        html += '<div>时间: ' + item.time_str + '</div>';
                        html += '<div>项目: ' + item.event_subtype + '</div>';
                        html += '<div>科室: ' + item.department + '</div>';
                        if (item.content) {
                            html += '<div>内容: ' + item.content.substring(0, 50) + (item.content.length > 50 ? '...' : '') + '</div>';
                        }
                        if (item.is_contradiction) {
                            html += '<div style="color:' + (item.severity === 'CRITICAL' ? '#ff4d4f' : '#ff7a45') + ';margin-top:5px;">⚠️ ' + item.contradiction_desc + '</div>';
                        }
                        return html;
                    }
                },
                legend: {
                    show: false
                },
                grid: {
                    left: '3%',
                    right: '15%',
                    bottom: '3%',
                    top: '10%',
                    containLabel: true
                },
                xAxis: {
                    type: 'time',
                    axisLabel: {
                        formatter: function(value) {
                            const date = new Date(value);
                            return echarts.format.formatTime('MM-dd HH:mm', date);
                        },
                        rotate: 45
                    }
                },
                yAxis: {
                    type: 'category',
                    data: categories,
                    axisLabel: {
                        interval: 0
                    },
                    splitLine: {
                        show: true,
                        lineStyle: {
                            type: 'dashed',
                            color: '#e8e8e8'
                        }
                    }
                },
                dataZoom: [
                    {
                        type: 'inside',
                        xAxisIndex: 0,
                        filterMode: 'none'
                    },
                    {
                        type: 'slider',
                        xAxisIndex: 0,
                        filterMode: 'none'
                    }
                ],
                series: seriesData
            };

            chart.setOption(option, true);
        }

        function selectPatient(patientId) {
            document.querySelectorAll('.patient-tab').forEach(tab => {
                tab.classList.remove('active');
                if (tab.dataset.patient === patientId) {
                    tab.classList.add('active');
                }
            });
            currentFilter.patient = patientId;
            document.getElementById('patient-filter').value = patientId;
            renderChart(getFilteredData());
        }

        function highlightEvent(patientId, eventTime) {
            selectPatient(patientId);
        }

        // Event listeners for filters
        document.getElementById('patient-filter').addEventListener('change', function(e) {
            currentFilter.patient = e.target.value;
            if (e.target.value) {
                selectPatient(e.target.value);
            } else {
                document.querySelectorAll('.patient-tab').forEach(tab => tab.classList.remove('active'));
                renderChart(getFilteredData());
            }
        });

        document.getElementById('event-type-filter').addEventListener('change', function(e) {
            currentFilter.eventType = e.target.value;
            renderChart(getFilteredData());
        });

        document.getElementById('severity-filter').addEventListener('change', function(e) {
            currentFilter.severity = e.target.value;
            renderChart(getFilteredData());
        });

        document.getElementById('date-start').addEventListener('change', function(e) {
            currentFilter.dateStart = e.target.value;
            renderChart(getFilteredData());
        });

        document.getElementById('date-end').addEventListener('change', function(e) {
            currentFilter.dateEnd = e.target.value;
            renderChart(getFilteredData());
        });

        // Initial render
        renderChart(getFilteredData());

        // Resize handler
        window.addEventListener('resize', function() {
            chart.resize();
        });

        // 矛盾搜索功能
        const searchInput = document.getElementById('contradiction-search');
        if (searchInput) {
            searchInput.addEventListener('input', function(e) {
                const searchText = e.target.value.toLowerCase();
                const items = document.querySelectorAll('.contradiction-item');
                let visibleCount = 0;
                items.forEach(item => {
                    const searchStr = item.dataset.search.toLowerCase();
                    if (searchStr.includes(searchText)) {
                        item.style.display = 'block';
                        visibleCount++;
                    } else {
                        item.style.display = 'none';
                    }
                });
                document.getElementById('contradiction-count').textContent = visibleCount;
            });
        }

        // 筛选标签功能
        let activeSeverityFilter = '';
        let activeTypeFilter = '';

        document.querySelectorAll('.filter-tag').forEach(tag => {
            tag.addEventListener('click', function() {
                const severity = this.dataset.filterSeverity;
                const type = this.dataset.filterType;

                if (severity) {
                    if (activeSeverityFilter === severity) {
                        activeSeverityFilter = '';
                        this.classList.remove('active');
                    } else {
                        document.querySelectorAll('.filter-tag[data-filter-severity]').forEach(t => t.classList.remove('active'));
                        activeSeverityFilter = severity;
                        this.classList.add('active');
                    }
                }

                if (type && type !== 'all') {
                    if (activeTypeFilter === type) {
                        activeTypeFilter = '';
                        this.classList.remove('active');
                    } else {
                        document.querySelectorAll('.filter-tag[data-filter-type]:not([data-filter-severity])').forEach(t => t.classList.remove('active'));
                        activeTypeFilter = type;
                        this.classList.add('active');
                    }
                }

                if (type === 'all') {
                    activeSeverityFilter = '';
                    activeTypeFilter = '';
                    document.querySelectorAll('.filter-tag').forEach(t => {
                        if (t.dataset.filterType === 'all') {
                            t.classList.add('active');
                        } else {
                            t.classList.remove('active');
                        }
                    });
                }

                applyFilters();
            });
        });

        function applyFilters() {
            const items = document.querySelectorAll('.contradiction-item');
            let visibleCount = 0;
            items.forEach(item => {
                let show = true;

                if (activeSeverityFilter && item.dataset.severity !== activeSeverityFilter) {
                    show = false;
                }

                if (activeTypeFilter && item.dataset.type !== activeTypeFilter) {
                    show = false;
                }

                if (show) {
                    item.style.display = 'block';
                    visibleCount++;
                } else {
                    item.style.display = 'none';
                }
            });
            document.getElementById('contradiction-count').textContent = visibleCount;
        }

        // 矛盾详情弹窗
        const contradictionsData = {{ contradictions_json | safe }};
        const patientTimelinesData = {{ patient_timelines_json | safe }};

        function showContradictionDetail(contradictionId) {
            const c = contradictionsData.find(x => x.id === contradictionId);
            if (!c) return;

            // 查找相关时间线片段
            const timeline = patientTimelinesData[c.patient_id] || { events: [] };
            const events = timeline.events || [];

            // 找到矛盾事件及其上下文（前后各5个事件）
            const contradictionTime = c.event_time;
            let contrIdx = -1;
            for (let i = 0; i < events.length; i++) {
                if (events[i].time === contradictionTime) {
                    contrIdx = i;
                    break;
                }
            }

            const startIdx = Math.max(0, contrIdx - 5);
            const endIdx = Math.min(events.length, contrIdx + 6);
            const fragmentEvents = events.slice(startIdx, endIdx);

            // 构建弹窗内容
            let html = `
                <div class="detail-section">
                    <div class="detail-section-title">基本信息</div>
                    <div class="detail-grid">
                        <div class="detail-item">
                            <span class="detail-label">矛盾编号</span>
                            <span class="detail-value">${c.id}</span>
                        </div>
                        <div class="detail-item">
                            <span class="detail-label">矛盾类型</span>
                            <span class="detail-value">${c.type_description}</span>
                        </div>
                        <div class="detail-item">
                            <span class="detail-label">严重度</span>
                            <span class="detail-value ${c.severity === 'CRITICAL' ? 'critical' : 'warning'}">${c.severity_chinese}</span>
                        </div>
                        <div class="detail-item">
                            <span class="detail-label">患者ID</span>
                            <span class="detail-value">${c.patient_id}</span>
                        </div>
                        <div class="detail-item">
                            <span class="detail-label">发生时间</span>
                            <span class="detail-value">${c.event_time_formatted}</span>
                        </div>
                    </div>
                </div>

                <div class="detail-section">
                    <div class="detail-section-title">矛盾描述</div>
                    <div class="detail-value" style="padding:10px;background:#fafafa;border-radius:6px;">${c.description}</div>
                </div>

                <div class="detail-section">
                    <div class="detail-section-title">详细信息</div>
                    <div class="detail-grid">
            `;

            // 添加 details 中的所有字段
            const details = c.details || {};
            for (const [key, value] of Object.entries(details)) {
                if (value !== null && value !== undefined && value !== '') {
                    const label = key.replace(/_/g, ' ');
                    html += `
                        <div class="detail-item">
                            <span class="detail-label">${label}</span>
                            <span class="detail-value">${String(value)}</span>
                        </div>
                    `;
                }
            }

            html += `
                    </div>
                </div>

                <div class="detail-section">
                    <div class="detail-section-title">相关时间线片段（${fragmentEvents.length} 个事件）</div>
                    <div class="timeline-fragment">
            `;

            fragmentEvents.forEach((evt, idx) => {
                const isHighlight = evt.time === contradictionTime;
                const isContradiction = c.severity === 'CRITICAL' ? isHighlight : isHighlight;
                const typeClass = evt.event_type === 'ORDER' ? 'order' : 'record';
                const typeName = evt.event_type === 'ORDER' ? '医嘱' : '病历';

                html += `
                    <div class="timeline-event ${isHighlight ? 'highlight' : ''} ${isContradiction ? 'critical' : ''}">
                        <span class="timeline-time">${evt.time_str}</span>
                        <span class="timeline-type ${typeClass}">${typeName}</span>
                        <span class="timeline-event-content">
                            ${evt.event_subtype}
                            ${evt.content ? '- ' + evt.content.substring(0, 30) + (evt.content.length > 30 ? '...' : '') : ''}
                            ${evt.doctor_id ? '(' + evt.doctor_id + ')' : ''}
                        </span>
                    </div>
                `;
            });

            html += `
                    </div>
                </div>
            `;

            document.getElementById('modal-title').textContent = `矛盾详情 - ${c.id}`;
            document.getElementById('modal-body').innerHTML = html;
            document.getElementById('modal-overlay').classList.add('active');

            // 高亮对应患者的时间线图表
            selectPatient(c.patient_id);
        }

        function closeModal(event) {
            if (event && event.target !== event.currentTarget) return;
            document.getElementById('modal-overlay').classList.remove('active');
        }

        // ESC 键关闭弹窗
        document.addEventListener('keydown', function(e) {
            if (e.key === 'Escape') {
                closeModal();
            }
        });
    </script>
</body>
</html>"""

    def __init__(
        self,
        timeline_builder: TimelineBuilder,
        contradictions: Optional[List[Contradiction]] = None,
    ):
        """
        初始化可视化器

        Args:
            timeline_builder: 时间线构建器（已构建完成）
            contradictions: 矛盾列表（可选）
        """
        self._timeline_builder = timeline_builder
        self._contradictions = contradictions or []
        self._patient_timelines: Dict[str, PatientTimeline] = {}

    def set_contradictions(self, contradictions: List[Contradiction]) -> None:
        """设置矛盾列表"""
        self._contradictions = contradictions

    def generate_html(self, output_path: Optional[str] = None) -> str:
        """
        生成HTML可视化

        Args:
            output_path: 输出文件路径（可选）

        Returns:
            HTML字符串
        """
        # 获取所有患者时间线
        self._patient_timelines = self._timeline_builder.get_all_timelines()

        # 构建图表数据
        chart_data = self._build_chart_data()

        # 构建矛盾详情数据
        contradiction_details = self._build_contradiction_details()

        # 准备模板数据
        all_patients = sorted(self._patient_timelines.keys())

        # 获取日期范围
        date_range = self._get_date_range()

        # 统计信息
        stats = self._get_statistics()

        # 有严重矛盾的患者
        patients_with_critical = self._get_patients_with_critical()

        # 每个患者的矛盾数量
        patient_contradiction_counts = self._get_patient_contradiction_counts()

        # 渲染模板
        template = Template(self.HTML_TEMPLATE)
        html = template.render(
            patient_count=stats["patient_count"],
            total_events=stats["total_events"],
            total_contradictions=len(self._contradictions),
            critical_count=stats["critical_count"],
            warning_count=stats["warning_count"],
            patients=all_patients,
            date_range=date_range,
            chart_data=chart_data,
            contradictions=contradiction_details,
            contradictions_json=json.dumps(contradiction_details, ensure_ascii=False),
            patient_timelines_json=json.dumps(self._build_patient_timelines_for_modal(), ensure_ascii=False),
            patients_with_critical=patients_with_critical,
            patient_contradiction_counts=patient_contradiction_counts,
            patient_timelines_with_contradictions=bool(patients_with_critical),
        )

        # 输出到文件
        if output_path:
            with open(output_path, "w", encoding="utf-8") as f:
                f.write(html)
            logger.info(f"HTML可视化已保存到: {output_path}")

        return html

    def _build_chart_data(self) -> str:
        """构建ECharts图表数据"""
        data_points = []

        # 创建矛盾事件集合（用于快速查找）
        contradiction_events: Set[str] = set()
        contradiction_info: Dict[str, Dict] = {}

        for c in self._contradictions:
            # 构建事件标识
            event_key = f"{c.patient_id}_{c.event_time.isoformat()}"
            contradiction_events.add(event_key)
            contradiction_info[event_key] = {
                "id": c.contradiction_id,
                "severity": c.severity.value,
                "description": c.description,
                "type": c.contradiction_type.value,
            }

        # 遍历所有患者时间线
        for patient_id, timeline in self._patient_timelines.items():
            # 为每个事件创建数据点
            for idx, event in enumerate(timeline.events):
                # 构建事件标识
                event_key = f"{event.patient_id}_{event.event_time.isoformat()}"

                # 检查是否是矛盾事件
                is_contradiction = event_key in contradiction_events
                severity = None
                contradiction_desc = None

                if is_contradiction:
                    info = contradiction_info[event_key]
                    severity = info["severity"]
                    contradiction_desc = info["description"]

                # 创建数据点
                data_point = {
                    "patient_id": patient_id,
                    "time": event.event_time.isoformat(),
                    "time_str": event.event_time.strftime("%Y-%m-%d %H:%M:%S"),
                    "y": idx,  # Y轴位置（在同一患者内排序）
                    "event_type": event.event_type.value,
                    "event_subtype": event.event_subtype,
                    "department": event.department,
                    "doctor_id": event.doctor_id,
                    "content": event.content,
                    "is_contradiction": is_contradiction,
                    "severity": severity,
                    "contradiction_desc": contradiction_desc,
                }
                data_points.append(data_point)

        return json.dumps(data_points, ensure_ascii=False)

    def _build_contradiction_details(self) -> List[Dict]:
        """构建矛盾详情数据"""
        details = []

        type_names = {
            ContradictionType.TIME_REVERSAL: "时序反转",
            ContradictionType.BACKFILL_TIME: "倒填时间",
            ContradictionType.RHYTHM_ANOMALY: "节奏异常",
            ContradictionType.SEMANTIC_CONFLICT: "语义矛盾",
        }

        severity_names = {
            Severity.CRITICAL: "严重",
            Severity.WARNING: "警告",
            Severity.INFO: "提示",
        }

        for c in self._contradictions:
            details.append({
                "id": c.contradiction_id,
                "type": c.contradiction_type.value,
                "type_description": type_names.get(c.contradiction_type, c.contradiction_type.value),
                "severity": c.severity.value,
                "severity_chinese": severity_names.get(c.severity, c.severity.value),
                "patient_id": c.patient_id,
                "event_time": c.event_time.isoformat(),
                "event_time_formatted": c.event_time.strftime("%Y-%m-%d %H:%M:%S"),
                "description": c.description,
                "department": c.details.get("department", "未知"),
                "details": c.details,
            })

        return details

    def _build_patient_timelines_for_modal(self) -> Dict[str, Dict]:
        """构建用于弹窗的的患者时间线数据"""
        result = {}
        for patient_id, timeline in self._patient_timelines.items():
            events = []
            for event in timeline.events:
                events.append({
                    "time": event.event_time.isoformat(),
                    "time_str": event.event_time.strftime("%Y-%m-%d %H:%M:%S"),
                    "event_type": event.event_type.value,
                    "event_subtype": event.event_subtype,
                    "content": event.content,
                    "doctor_id": event.doctor_id,
                    "department": event.department,
                })
            result[patient_id] = {"events": events}
        return result

    def _get_date_range(self) -> Dict[str, str]:
        """获取日期范围"""
        all_times = []

        for timeline in self._patient_timelines.values():
            for event in timeline.events:
                all_times.append(event.event_time)

        if all_times:
            min_time = min(all_times)
            max_time = max(all_times)
            return {
                "start": min_time.strftime("%Y-%m-%d"),
                "end": max_time.strftime("%Y-%m-%d"),
            }

        today = datetime.now().strftime("%Y-%m-%d")
        return {"start": today, "end": today}

    def _get_statistics(self) -> Dict[str, Any]:
        """获取统计信息"""
        total_events = sum(
            len(timeline.events) for timeline in self._patient_timelines.values()
        )

        critical_count = sum(
            1 for c in self._contradictions if c.severity == Severity.CRITICAL
        )
        warning_count = sum(
            1 for c in self._contradictions if c.severity == Severity.WARNING
        )

        return {
            "patient_count": len(self._patient_timelines),
            "total_events": total_events,
            "critical_count": critical_count,
            "warning_count": warning_count,
        }

    def _get_patients_with_critical(self) -> Dict[str, bool]:
        """获取有严重矛盾的患者"""
        result = {}
        for c in self._contradictions:
            if c.severity == Severity.CRITICAL:
                result[c.patient_id] = True
        return result

    def _get_patient_contradiction_counts(self) -> Dict[str, int]:
        """获取每个患者的矛盾数量"""
        counts: Dict[str, int] = {}
        for c in self._contradictions:
            counts[c.patient_id] = counts.get(c.patient_id, 0) + 1
        return counts


class StatisticsChartGenerator:
    """统计图表生成器

    使用ECharts生成矛盾统计图表：
    1. 矛盾类型分布饼图
    2. 科室矛盾数量柱状图
    3. 时序矛盾趋势图（按日期统计）
    """

    # 严重度颜色配置
    SEVERITY_COLORS = {
        Severity.CRITICAL: "#ff4d4f",  # 红色
        Severity.WARNING: "#ff7a45",  # 橙色
        Severity.INFO: "#1890ff",  # 蓝色
    }

    # 矛盾类型颜色
    TYPE_COLORS = {
        ContradictionType.TIME_REVERSAL: "#ff4d4f",
        ContradictionType.BACKFILL_TIME: "#ff7a45",
        ContradictionType.RHYTHM_ANOMALY: "#faad14",
        ContradictionType.SEMANTIC_CONFLICT: "#9254de",
    }

    # 矛盾类型中文描述
    CONTRADICTION_TYPE_NAMES = {
        ContradictionType.TIME_REVERSAL: "时序反转",
        ContradictionType.BACKFILL_TIME: "倒填时间",
        ContradictionType.RHYTHM_ANOMALY: "节奏异常",
        ContradictionType.SEMANTIC_CONFLICT: "语义矛盾",
    }

    HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>医嘱-病历时序矛盾统计报告</title>
    <script src="https://cdn.jsdelivr.net/npm/echarts@5.4.3/dist/echarts.min.js"></script>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
            background: #f5f5f5;
            padding: 20px;
        }
        .header {
            background: white;
            padding: 20px 30px;
            border-radius: 8px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            margin-bottom: 20px;
        }
        .header h1 {
            color: #333;
            font-size: 24px;
            margin-bottom: 10px;
        }
        .header .summary {
            display: flex;
            gap: 30px;
            flex-wrap: wrap;
        }
        .header .summary-item {
            display: flex;
            align-items: center;
            gap: 8px;
        }
        .header .summary-label {
            color: #666;
            font-size: 14px;
        }
        .header .summary-value {
            color: #333;
            font-size: 18px;
            font-weight: bold;
        }
        .header .critical { color: #ff4d4f; }
        .header .warning { color: #ff7a45; }
        .charts-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(500px, 1fr));
            gap: 20px;
            margin-bottom: 20px;
        }
        .chart-container {
            background: white;
            border-radius: 8px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            padding: 20px;
        }
        .chart-title {
            color: #333;
            font-size: 16px;
            font-weight: bold;
            margin-bottom: 15px;
            padding-bottom: 10px;
            border-bottom: 1px solid #e8e8e8;
        }
        .chart {
            width: 100%;
            height: 350px;
        }
        .trend-chart-container {
            grid-column: 1 / -1;
        }
        .trend-chart {
            width: 100%;
            height: 300px;
        }
        .empty-state {
            text-align: center;
            padding: 60px 20px;
            color: #999;
        }
        .empty-state .icon {
            font-size: 48px;
            margin-bottom: 15px;
        }
        .back-link {
            display: inline-block;
            padding: 10px 20px;
            background: #1890ff;
            color: white;
            text-decoration: none;
            border-radius: 4px;
            margin-bottom: 20px;
        }
        .back-link:hover {
            background: #40a9ff;
        }
    </style>
</head>
<body>
    <a href="timeline.html" class="back-link">← 返回时间线</a>

    <div class="header">
        <h1>医嘱-病历时序矛盾统计报告</h1>
        <div class="summary">
            <div class="summary-item">
                <span class="summary-label">患者数:</span>
                <span class="summary-value">{{ patient_count }}</span>
            </div>
            <div class="summary-item">
                <span class="summary-label">总事件:</span>
                <span class="summary-value">{{ total_events }}</span>
            </div>
            <div class="summary-item">
                <span class="summary-label">矛盾总数:</span>
                <span class="summary-value">{{ total_contradictions }}</span>
            </div>
            <div class="summary-item">
                <span class="summary-label summary-value critical">{{ critical_count }} 严重</span>
            </div>
            <div class="summary-item">
                <span class="summary-label summary-value warning">{{ warning_count }} 警告</span>
            </div>
        </div>
    </div>

    {% if total_contradictions > 0 %}
    <div class="charts-grid">
        <div class="chart-container">
            <div class="chart-title">矛盾类型分布</div>
            <div id="type-chart" class="chart"></div>
        </div>

        <div class="chart-container">
            <div class="chart-title">各科室矛盾数量</div>
            <div id="department-chart" class="chart"></div>
        </div>

        <div class="chart-container trend-chart-container">
            <div class="chart-title">时序矛盾趋势（按日期）</div>
            <div id="trend-chart" class="trend-chart"></div>
        </div>
    </div>
    {% else %}
    <div class="chart-container">
        <div class="empty-state">
            <div class="icon">✓</div>
            <div>未检测到时序矛盾</div>
        </div>
    </div>
    {% endif %}

    <script>
        // 矛盾类型分布饼图
        const typeChart = echarts.init(document.getElementById('type-chart'));
        typeChart.setOption({
            tooltip: {
                trigger: 'item',
                formatter: '{b}: {c} ({d}%)'
            },
            legend: {
                orient: 'vertical',
                left: 'left',
                top: 'middle'
            },
            series: [{
                type: 'pie',
                radius: ['40%', '70%'],
                avoidLabelOverlap: false,
                itemStyle: {
                    borderRadius: 10,
                    borderColor: '#fff',
                    borderWidth: 2
                },
                label: {
                    show: true,
                    formatter: '{b}: {c}'
                },
                data: {{ type_distribution | safe }}
            }]
        });

        // 科室矛盾数量柱状图
        const deptChart = echarts.init(document.getElementById('department-chart'));
        deptChart.setOption({
            tooltip: {
                trigger: 'axis',
                axisPointer: {
                    type: 'shadow'
                }
            },
            grid: {
                left: '3%',
                right: '4%',
                bottom: '3%',
                top: '3%',
                containLabel: true
            },
            xAxis: {
                type: 'value'
            },
            yAxis: {
                type: 'category',
                data: {{ department_names | safe }},
                axisLabel: {
                    interval: 0,
                    fontSize: 11
                }
            },
            series: [{
                type: 'bar',
                data: {{ department_counts | safe }},
                itemStyle: {
                    color: function(params) {
                        const colors = ['#5470c6', '#91cc75', '#fac858', '#ee6666', '#73c0de',
                                        '#3ba272', '#fc8452', '#9a60b4', '#ea7ccc', '#5470c6'];
                        return colors[params.dataIndex % colors.length];
                    },
                    borderRadius: [0, 4, 4, 0]
                },
                label: {
                    show: true,
                    position: 'right'
                }
            }]
        });

        // 时序矛盾趋势图
        const trendChart = echarts.init(document.getElementById('trend-chart'));
        trendChart.setOption({
            tooltip: {
                trigger: 'axis',
                formatter: function(params) {
                    let result = params[0].name + '<br/>';
                    params.forEach(function(item) {
                        result += item.marker + ' ' + item.seriesName + ': ' + item.value + '<br/>';
                    });
                    return result;
                }
            },
            legend: {
                data: ['矛盾数量', '严重', '警告'],
                top: 0
            },
            grid: {
                left: '3%',
                right: '4%',
                bottom: '3%',
                top: '40px',
                containLabel: true
            },
            xAxis: {
                type: 'category',
                data: {{ trend_dates | safe }},
                axisLabel: {
                    interval: 0,
                    rotate: 45
                }
            },
            yAxis: {
                type: 'value',
                name: '矛盾数量',
                minInterval: 1
            },
            series: [
                {
                    name: '矛盾数量',
                    type: 'line',
                    data: {{ trend_totals | safe }},
                    smooth: true,
                    lineStyle: {
                        width: 3
                    },
                    areaStyle: {
                        color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
                            { offset: 0, color: 'rgba(24, 144, 255, 0.3)' },
                            { offset: 1, color: 'rgba(24, 144, 255, 0.05)' }
                        ])
                    }
                },
                {
                    name: '严重',
                    type: 'bar',
                    stack: 'severity',
                    data: {{ trend_critical | safe }},
                    itemStyle: {
                        color: '#ff4d4f'
                    }
                },
                {
                    name: '警告',
                    type: 'bar',
                    stack: 'severity',
                    data: {{ trend_warning | safe }},
                    itemStyle: {
                        color: '#ff7a45'
                    }
                }
            ]
        });

        // 响应式
        window.addEventListener('resize', function() {
            typeChart.resize();
            deptChart.resize();
            trendChart.resize();
        });
    </script>
</body>
</html>"""

    def __init__(
        self,
        timeline_builder: TimelineBuilder,
        contradictions: Optional[List[Contradiction]] = None,
    ):
        """
        初始化统计图表生成器

        Args:
            timeline_builder: 时间线构建器（已构建完成）
            contradictions: 矛盾列表（可选）
        """
        self._timeline_builder = timeline_builder
        self._contradictions = contradictions or []

    def set_contradictions(self, contradictions: List[Contradiction]) -> None:
        """设置矛盾列表"""
        self._contradictions = contradictions

    def generate_html(self, output_path: Optional[str] = None) -> str:
        """
        生成统计图表HTML

        Args:
            output_path: 输出文件路径（可选）

        Returns:
            HTML字符串
        """
        # 获取统计数据
        stats = self._get_statistics()

        # 渲染模板
        template = Template(self.HTML_TEMPLATE)
        html = template.render(
            patient_count=stats["patient_count"],
            total_events=stats["total_events"],
            total_contradictions=len(self._contradictions),
            critical_count=stats["critical_count"],
            warning_count=stats["warning_count"],
            type_distribution=stats["type_distribution_json"],
            department_names=stats["department_names_json"],
            department_counts=stats["department_counts_json"],
            trend_dates=stats["trend_dates_json"],
            trend_totals=stats["trend_totals_json"],
            trend_critical=stats["trend_critical_json"],
            trend_warning=stats["trend_warning_json"],
        )

        # 输出到文件
        if output_path:
            with open(output_path, "w", encoding="utf-8") as f:
                f.write(html)
            logger.info(f"统计图表HTML已保存到: {output_path}")

        return html

    def _get_statistics(self) -> Dict[str, Any]:
        """获取统计数据"""
        # 获取时间线统计
        timelines = self._timeline_builder.get_all_timelines()
        total_events = sum(len(timeline.events) for timeline in timelines.values())

        # 矛盾统计
        critical_count = sum(1 for c in self._contradictions if c.severity == Severity.CRITICAL)
        warning_count = sum(1 for c in self._contradictions if c.severity == Severity.WARNING)

        # 矛盾类型分布
        type_counts: Dict[str, int] = {}
        for c in self._contradictions:
            type_name = self.CONTRADICTION_TYPE_NAMES.get(c.contradiction_type, c.contradiction_type.value)
            type_counts[type_name] = type_counts.get(type_name, 0) + 1

        type_distribution = [
            {"name": name, "value": count, "itemStyle": {"color": self._get_type_color(t)}}
            for name, count in type_counts.items()
            for t in ContradictionType
            if self.CONTRADICTION_TYPE_NAMES.get(t) == name
        ]
        # Rebuild properly
        type_distribution = []
        for t in ContradictionType:
            name = self.CONTRADICTION_TYPE_NAMES.get(t, t.value)
            count = type_counts.get(name, 0)
            if count > 0:
                type_distribution.append({
                    "name": name,
                    "value": count,
                    "itemStyle": {"color": self.TYPE_COLORS.get(t, "#999")}
                })

        # 科室分布
        dept_counts: Dict[str, int] = {}
        for c in self._contradictions:
            dept = c.details.get("department", "未知")
            dept_counts[dept] = dept_counts.get(dept, 0) + 1

        # 按数量排序
        sorted_depts = sorted(dept_counts.items(), key=lambda x: x[1], reverse=True)
        department_names = [d[0] for d in sorted_depts]
        department_counts = [d[1] for d in sorted_depts]

        # 按日期趋势
        date_counts: Dict[str, Dict[str, int]] = {}
        for c in self._contradictions:
            date_key = c.event_time.strftime("%Y-%m-%d")
            if date_key not in date_counts:
                date_counts[date_key] = {"total": 0, "critical": 0, "warning": 0}
            date_counts[date_key]["total"] += 1
            if c.severity == Severity.CRITICAL:
                date_counts[date_key]["critical"] += 1
            elif c.severity == Severity.WARNING:
                date_counts[date_key]["warning"] += 1

        # 按日期排序
        sorted_dates = sorted(date_counts.keys())
        trend_totals = [date_counts[d]["total"] for d in sorted_dates]
        trend_critical = [date_counts[d]["critical"] for d in sorted_dates]
        trend_warning = [date_counts[d]["warning"] for d in sorted_dates]

        return {
            "patient_count": len(timelines),
            "total_events": total_events,
            "critical_count": critical_count,
            "warning_count": warning_count,
            "type_distribution_json": json.dumps(type_distribution, ensure_ascii=False),
            "department_names_json": json.dumps(department_names, ensure_ascii=False),
            "department_counts_json": json.dumps(department_counts, ensure_ascii=False),
            "trend_dates_json": json.dumps(sorted_dates, ensure_ascii=False),
            "trend_totals_json": json.dumps(trend_totals, ensure_ascii=False),
            "trend_critical_json": json.dumps(trend_critical, ensure_ascii=False),
            "trend_warning_json": json.dumps(trend_warning, ensure_ascii=False),
        }

    def _get_type_color(self, contr_type: ContradictionType) -> str:
        """获取矛盾类型对应的颜色"""
        return self.TYPE_COLORS.get(contr_type, "#999")


def generate_timeline_html(
    orders_path: str,
    records_path: str,
    output_path: str,
    include_semantic: bool = True,
) -> str:
    """
    生成时间线HTML的便捷函数

    Args:
        orders_path: 医嘱CSV文件路径
        records_path: 病历CSV文件路径
        output_path: 输出HTML文件路径
        include_semantic: 是否包含语义矛盾检测

    Returns:
        HTML字符串
    """
    # 延迟导入避免循环依赖
    from .data_loader import DataLoader

    # 加载数据
    loader = DataLoader()
    orders_df = loader.load_orders(orders_path)
    records_df = loader.load_records(records_path)

    # 构建时间线
    timeline_builder = TimelineBuilder()
    timeline_builder.load_data(orders_df, records_df)
    timeline_builder.build_timelines()

    # 检测矛盾
    detector = TemporalContradictionDetector()
    if include_semantic:
        contradictions = detector.detect_semantic(timeline_builder)
    else:
        contradictions = detector.detect(timeline_builder)

    # 生成HTML
    visualizer = TimelineVisualizer(timeline_builder, contradictions)
    return visualizer.generate_html(output_path)


def generate_statistics_html(
    orders_path: str,
    records_path: str,
    output_path: str,
    include_semantic: bool = True,
) -> str:
    """
    生成统计图表HTML的便捷函数

    Args:
        orders_path: 医嘱CSV文件路径
        records_path: 病历CSV文件路径
        output_path: 输出HTML文件路径
        include_semantic: 是否包含语义矛盾检测

    Returns:
        HTML字符串
    """
    # 延迟导入避免循环依赖
    from .data_loader import DataLoader

    # 加载数据
    loader = DataLoader()
    orders_df = loader.load_orders(orders_path)
    records_df = loader.load_records(records_path)

    # 构建时间线
    timeline_builder = TimelineBuilder()
    timeline_builder.load_data(orders_df, records_df)
    timeline_builder.build_timelines()

    # 检测矛盾
    detector = TemporalContradictionDetector()
    if include_semantic:
        contradictions = detector.detect_semantic(timeline_builder)
    else:
        contradictions = detector.detect(timeline_builder)

    # 生成统计图表HTML
    stat_generator = StatisticsChartGenerator(timeline_builder, contradictions)
    return stat_generator.generate_html(output_path)
