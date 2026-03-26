"""边界情况测试脚本"""
import sys
import os
import logging

# 设置路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

logging.basicConfig(level=logging.WARNING)
logger = logging.getLogger(__name__)

from order_record_verifier.data_loader import DataLoader, DataValidationError
from order_record_verifier.timeline_builder import TimelineBuilder


def test_missing_timestamp():
    """测试缺失时间戳的处理"""
    print('=== Test 1: Missing Timestamp Handling ===')
    try:
        loader = DataLoader()
        df = loader.load_orders('data/orders_missing_timestamp.csv')
        # Data has 5 rows: 4 with valid timestamps, 1 with missing timestamp (empty string)
        # Expected: 4 orders loaded (1 skipped)
        print(f'Loaded {len(df)} orders (expected: 4, 1 row with missing timestamp should be skipped)')
        print(f'Patient IDs: {list(df["patient_id"].unique())}')
        if len(df) == 4:
            print('PASS: Missing timestamp rows skipped with warning')
            return True
        else:
            print(f'FAIL: Expected 4 rows, got {len(df)}')
            return False
    except Exception as e:
        print(f'FAIL: {e}')
        import traceback
        traceback.print_exc()
        return False


def test_invalid_date_format():
    """测试无效日期格式的处理"""
    print('\n=== Test 2: Invalid Date Format Handling ===')
    try:
        loader = DataLoader()
        df = loader.load_orders('data/orders_invalid_date.csv')
        # Data has 5 rows: 3 with valid timestamps, 2 with invalid dates
        # Expected: 3 orders loaded (2 skipped)
        print(f'Loaded {len(df)} orders (expected: 3, 2 rows with invalid dates should be skipped)')
        print(f'Patient IDs: {list(df["patient_id"].unique())}')
        if len(df) == 3:
            print('PASS: Invalid date rows skipped with warning')
            return True
        else:
            print(f'FAIL: Expected 3 rows, got {len(df)}')
            return False
    except Exception as e:
        print(f'FAIL: {e}')
        import traceback
        traceback.print_exc()
        return False


def test_empty_file():
    """测试空文件的处理"""
    print('\n=== Test 3: Empty File Handling ===')
    try:
        loader = DataLoader()
        df = loader.load_orders('data/orders_empty.csv')
        print(f'FAIL: Should have raised error for empty file, but got {len(df)} rows')
        return False
    except DataValidationError as e:
        print(f'PASS: Empty file raises DataValidationError: {e}')
        return True
    except Exception as e:
        print(f'FAIL: Wrong exception type: {type(e).__name__}: {e}')
        return False


def test_duplicate_patient_id():
    """测试重复患者ID的处理"""
    print('\n=== Test 4: Duplicate Patient ID Handling ===')
    try:
        loader = DataLoader()
        orders_df = loader.load_orders('data/orders_duplicate_patients.csv')
        records_df = loader.load_records('data/records_duplicate_patients.csv')
        print(f'Loaded {len(orders_df)} orders, {len(records_df)} records')
        print(f'Unique patients in orders: {orders_df["patient_id"].nunique()}')

        builder = TimelineBuilder()
        builder.load_data(orders_df, records_df)
        timelines = builder.build_timelines()
        print(f'Built {len(timelines)} patient timelines (expected: 2)')

        # Check P001 timeline has correct events
        # P001 has 5 orders + 5 records = 10 events
        p001 = builder.get_timeline('P001')
        if p001:
            print(f'P001 timeline: {len(p001.events)} events ({p001.order_count} orders, {p001.record_count} records)')
            if len(p001.events) == 10:
                print('PASS: Duplicate patient IDs correctly aggregated')
                return True
            else:
                print(f'FAIL: P001 expected 10 events, got {len(p001.events)}')
                return False
        else:
            print('FAIL: P001 timeline not found')
            return False
    except Exception as e:
        print(f'FAIL: {e}')
        import traceback
        traceback.print_exc()
        return False


def test_records_missing_timestamp():
    """测试病历数据缺失时间戳的处理"""
    print('\n=== Test 5: Records Missing Timestamp Handling ===')
    try:
        loader = DataLoader()
        df = loader.load_records('data/records_missing_timestamp.csv')
        # Data has 5 rows: 4 with valid timestamps, 1 with missing timestamp
        # Expected: 4 records loaded (1 skipped)
        print(f'Loaded {len(df)} records (expected: 4, 1 row with missing timestamp should be skipped)')
        print(f'Patient IDs: {list(df["patient_id"].unique())}')
        if len(df) == 4:
            print('PASS: Records with missing timestamp skipped with warning')
            return True
        else:
            print(f'FAIL: Expected 4 rows, got {len(df)}')
            return False
    except Exception as e:
        print(f'FAIL: {e}')
        import traceback
        traceback.print_exc()
        return False


def test_records_invalid_date():
    """测试病历数据无效日期格式的处理"""
    print('\n=== Test 6: Records Invalid Date Format Handling ===')
    try:
        loader = DataLoader()
        df = loader.load_records('data/records_invalid_date.csv')
        # Data has 4 rows: 3 with valid timestamps, 1 with invalid date
        # Expected: 3 records loaded (1 skipped)
        print(f'Loaded {len(df)} records (expected: 3, 1 row with invalid date should be skipped)')
        print(f'Patient IDs: {list(df["patient_id"].unique())}')
        if len(df) == 3:
            print('PASS: Records with invalid date skipped with warning')
            return True
        else:
            print(f'FAIL: Expected 3 rows, got {len(df)}')
            return False
    except Exception as e:
        print(f'FAIL: {e}')
        import traceback
        traceback.print_exc()
        return False


def main():
    results = []
    results.append(('Missing Timestamp (Orders)', test_missing_timestamp()))
    results.append(('Invalid Date Format (Orders)', test_invalid_date_format()))
    results.append(('Empty File', test_empty_file()))
    results.append(('Duplicate Patient ID', test_duplicate_patient_id()))
    results.append(('Missing Timestamp (Records)', test_records_missing_timestamp()))
    results.append(('Invalid Date Format (Records)', test_records_invalid_date()))

    print('\n' + '=' * 60)
    print('SUMMARY')
    print('=' * 60)
    for name, passed in results:
        status = 'PASS' if passed else 'FAIL'
        print(f'  {status}: {name}')

    all_passed = all(passed for _, passed in results)
    print()
    if all_passed:
        print('All edge case tests PASSED!')
    else:
        print('Some tests FAILED!')

    return 0 if all_passed else 1


if __name__ == '__main__':
    sys.exit(main())
