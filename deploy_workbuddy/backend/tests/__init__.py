"""tests 包引导：把 backend 目录加入 sys.path，便于 discover/直跑导入模块。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
