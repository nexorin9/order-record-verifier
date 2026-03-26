"""数据加载模块 - CSV数据导入和标准化"""
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd
from pandas.errors import EmptyDataError

logger = logging.getLogger(__name__)


class DataValidationError(Exception):
    """数据验证错误"""
    pass


class DataLoader:
    """CSV数据加载器，支持医嘱和病历数据的解析、字段映射、日期解析"""

    # 标准字段映射 - 从原始列名到标准列名
    # 格式: {标准列名: [可能的原始列名列表]}
    ORDER_COLUMN_MAPPING = {
        "patient_id": ["患者ID", "patient_id", "patientid", "patient_no"],
        "order_time": ["医嘱时间戳", "order_time", "order_timestamp", "order_date", "time", "timestamp"],
        "order_type": ["医嘱类型", "order_type", "type"],
        "doctor_id": ["医生ID", "doctor_id", "doctorid", "doctor"],
        "department": ["科室", "department", "dept"],
        "content": ["内容", "content", "order_content"],
    }

    RECORD_COLUMN_MAPPING = {
        "patient_id": ["患者ID", "patient_id", "patientid", "patient_no"],
        "record_time": ["病历时间戳", "record_time", "record_timestamp", "record_date", "time", "timestamp"],
        "record_type": ["文书类型", "record_type", "doc_type", "type"],
        "doctor_id": ["医生ID", "doctor_id", "doctorid", "doctor"],
        "department": ["科室", "department", "dept"],
        "summary": ["内容摘要", "summary", "content", "description"],
    }

    # 必填字段
    ORDER_REQUIRED_FIELDS = ["patient_id", "order_time", "order_type"]
    RECORD_REQUIRED_FIELDS = ["patient_id", "record_time", "record_type"]

    # 支持的日期格式
    DATE_FORMATS = [
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d %H",
        "%Y/%m/%d %H:%M:%S",
        "%Y/%m/%d %H:%M",
        "%Y/%m/%d",
        "%Y-%m-%d",
    ]

    def __init__(self, encoding: str = "utf-8"):
        """
        初始化数据加载器

        Args:
            encoding: CSV文件编码，默认utf-8
        """
        self.encoding = encoding
        self._orders_df: Optional[pd.DataFrame] = None
        self._records_df: Optional[pd.DataFrame] = None

    def load_orders(self, file_path: str) -> pd.DataFrame:
        """
        加载医嘱数据

        Args:
            file_path: 医嘱CSV文件路径

        Returns:
            标准化的医嘱DataFrame

        Raises:
            DataValidationError: 文件不存在或数据验证失败
            FileNotFoundError: 文件不存在
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"医嘱文件不存在: {file_path}")

        logger.info(f"正在加载医嘱数据: {file_path}")

        try:
            df = pd.read_csv(path, encoding=self.encoding)
        except EmptyDataError:
            raise DataValidationError(f"医嘱文件为空: {file_path}")
        except UnicodeDecodeError:
            # 尝试GBK编码
            try:
                df = pd.read_csv(path, encoding="gbk")
                logger.warning(f"文件 {file_path} 使用GBK编码读取")
            except EmptyDataError:
                raise DataValidationError(f"医嘱文件为空: {file_path}")

        if df.empty:
            raise DataValidationError(f"医嘱文件为空: {file_path}")

        # 字段标准化映射
        df = self._map_columns(df, self.ORDER_COLUMN_MAPPING, "orders")

        # 验证必填字段
        self._validate_required_fields(df, self.ORDER_REQUIRED_FIELDS, "orders")

        # 解析日期
        df = self._parse_dates(df, "order_time", "orders")

        # 排序
        df = df.sort_values(["patient_id", "order_time"]).reset_index(drop=True)

        self._orders_df = df
        logger.info(f"医嘱数据加载完成，共 {len(df)} 条记录")
        return df

    def load_records(self, file_path: str) -> pd.DataFrame:
        """
        加载病历数据

        Args:
            file_path: 病历CSV文件路径

        Returns:
            标准化的病历DataFrame

        Raises:
            DataValidationError: 文件不存在或数据验证失败
            FileNotFoundError: 文件不存在
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"病历文件不存在: {file_path}")

        logger.info(f"正在加载病历数据: {file_path}")

        try:
            df = pd.read_csv(path, encoding=self.encoding)
        except EmptyDataError:
            raise DataValidationError(f"病历文件为空: {file_path}")
        except UnicodeDecodeError:
            # 尝试GBK编码
            try:
                df = pd.read_csv(path, encoding="gbk")
                logger.warning(f"文件 {file_path} 使用GBK编码读取")
            except EmptyDataError:
                raise DataValidationError(f"病历文件为空: {file_path}")

        if df.empty:
            raise DataValidationError(f"病历文件为空: {file_path}")

        # 字段标准化映射
        df = self._map_columns(df, self.RECORD_COLUMN_MAPPING, "records")

        # 验证必填字段
        self._validate_required_fields(df, self.RECORD_REQUIRED_FIELDS, "records")

        # 解析日期
        df = self._parse_dates(df, "record_time", "records")

        # 排序
        df = df.sort_values(["patient_id", "record_time"]).reset_index(drop=True)

        self._records_df = df
        logger.info(f"病历数据加载完成，共 {len(df)} 条记录")
        return df

    def _map_columns(self, df: pd.DataFrame, mapping: dict, data_type: str) -> pd.DataFrame:
        """
        将原始列名映射为标准列名

        Args:
            df: 原始DataFrame
            mapping: 列名映射规则 {标准列名: [可能的原始列名]}
            data_type: 数据类型（orders/records）

        Returns:
            映射后的DataFrame
        """
        rename_dict = {}

        # 构建反向映射：原始列名 -> 标准列名
        for standard_name, possible_names in mapping.items():
            for orig_name in possible_names:
                for col in df.columns:
                    if col.strip().lower() == orig_name.strip().lower():
                        rename_dict[col] = standard_name
                        break

        # 检查是否有未映射的列
        unmapped = set(df.columns) - set(rename_dict.keys())
        if unmapped:
            logger.debug(f"{data_type} 未映射的列: {unmapped}，将被忽略")

        # 重命名列
        df = df.rename(columns=rename_dict)

        # 只保留标准列
        standard_cols = list(mapping.keys())
        existing_standard_cols = [col for col in standard_cols if col in df.columns]
        df = df[existing_standard_cols]

        return df

    def _validate_required_fields(self, df: pd.DataFrame, required: list, data_type: str) -> None:
        """
        验证必填字段是否存在且非空

        Args:
            df: DataFrame
            required: 必填字段列表
            data_type: 数据类型

        Raises:
            DataValidationError: 验证失败
        """
        missing_fields = []
        for field in required:
            if field not in df.columns:
                missing_fields.append(field)
            elif df[field].isna().all():
                missing_fields.append(f"{field}(全部为空)")

        if missing_fields:
            raise DataValidationError(
                f"{data_type} 数据验证失败，缺少必填字段: {', '.join(missing_fields)}"
            )

    def _parse_dates(self, df: pd.DataFrame, time_column: str, data_type: str) -> pd.DataFrame:
        """
        解析日期列

        Args:
            df: DataFrame
            time_column: 时间列名
            data_type: 数据类型

        Returns:
            解析后的DataFrame
        """
        if time_column not in df.columns:
            raise DataValidationError(f"{data_type} 数据缺少时间列: {time_column}")

        # 转换为字符串处理
        df[time_column] = df[time_column].astype(str)

        # 解析日期
        parsed_times: list = []  # type: ignore[assignment]
        invalid_rows = []

        for idx, time_str in enumerate(df[time_column]):
            time_str = str(time_str).strip()
            if not time_str or time_str.lower() == "nan":
                invalid_rows.append((idx, time_str))
                parsed_times.append(pd.NaT)
                continue

            parsed = None
            for fmt in self.DATE_FORMATS:
                try:
                    parsed = datetime.strptime(time_str, fmt)
                    break
                except ValueError:
                    continue

            if parsed is None:
                invalid_rows.append((idx, time_str))
                parsed_times.append(pd.NaT)
            else:
                parsed_times.append(parsed)

        df[time_column] = parsed_times

        # 记录无效日期
        if invalid_rows:
            logger.warning(
                f"{data_type} 数据中有 {len(invalid_rows)} 条无效日期，已跳过: "
                f"{invalid_rows[:5]}{'...' if len(invalid_rows) > 5 else ''}"
            )

        # 删除无效日期的行
        invalid_count = df[time_column].isna().sum()
        if invalid_count > 0:
            logger.warning(f"{data_type} 数据中删除 {invalid_count} 条无效日期记录")
            df = df.dropna(subset=[time_column])

        return df

    def get_orders(self) -> Optional[pd.DataFrame]:
        """获取已加载的医嘱数据"""
        return self._orders_df

    def get_records(self) -> Optional[pd.DataFrame]:
        """获取已加载的病历数据"""
        return self._records_df

    def get_patient_ids(self) -> set:
        """获取所有患者ID（合并医嘱和病历）"""
        patients: set = set()
        if self._orders_df is not None:
            patients.update(self._orders_df["patient_id"].unique())
        if self._records_df is not None:
            patients.update(self._records_df["patient_id"].unique())
        return patients

    def get_departments(self) -> set:
        """获取所有科室"""
        depts: set = set()
        if self._orders_df is not None and "department" in self._orders_df.columns:
            depts.update(self._orders_df["department"].dropna().unique())
        if self._records_df is not None and "department" in self._records_df.columns:
            depts.update(self._records_df["department"].dropna().unique())
        return depts
