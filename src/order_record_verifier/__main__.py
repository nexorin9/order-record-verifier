"""
医嘱-病历时序互换验证器 - 模块直接运行入口

支持 python -m order_record_verifier 直接运行
"""
from .cli import main

if __name__ == "__main__":
    exit(main())
