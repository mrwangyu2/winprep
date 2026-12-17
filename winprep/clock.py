"""时间格式化。"""

from datetime import datetime


def now_hms() -> str:
    return datetime.now().strftime("%H:%M:%S")
