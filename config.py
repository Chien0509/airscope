"""全域設定：路徑、AQI 等級、欄位對照表。"""
import os
import time
from pathlib import Path

# 雲端主機是 UTC 時區，統一改成台灣時間（Windows 沒有 tzset，直接用系統時間）
if hasattr(time, "tzset"):
    os.environ["TZ"] = "Asia/Taipei"
    time.tzset()

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"
SAMPLE_CSV = DATA_DIR / "sample_aqi.csv"
OFFLINE_CSV = DATA_DIR / "offline_daily.csv"  # 繳交用的離線資料（近一年每日平均，由 pack_for_submit.py 產生）

# 環境部 AQI 等級（上限值, 名稱, 顏色, 建議）
AQI_LEVELS = [
    (50, "良好", "#00e400", "正常戶外活動"),
    (100, "普通", "#ffff00", "極特殊敏感族群建議注意"),
    (150, "對敏感族群不健康", "#ff7e00", "敏感族群減少戶外活動"),
    (200, "對所有族群不健康", "#ff0000", "所有人減少戶外活動、外出戴口罩"),
    (300, "非常不健康", "#8f3f97", "避免戶外活動"),
    (500, "危害", "#7e0023", "留在室內、關閉門窗"),
]

# 開放資料原始欄位 -> 程式內部統一欄位（不同年度/API 欄位名稱略有差異）
COLUMN_MAP = {
    "sitename": "site", "測站名稱": "site", "站名": "site",
    "county": "county", "縣市": "county",
    "aqi": "aqi", "空氣品質指標": "aqi",
    "pm2.5": "pm25", "pm25": "pm25",
    "pm10": "pm10", "o3": "o3", "no2": "no2", "co": "co", "so2": "so2",
    "datacreationdate": "date", "publishtime": "date",
    "monitordate": "date", "日期": "date", "date": "date",
    "latitude": "lat", "longitude": "lon", "緯度": "lat", "經度": "lon",
}

POLLUTANTS = ["pm25", "pm10", "o3", "no2", "co", "so2"]


def aqi_level(value):
    """回傳 AQI 對應的 (等級名稱, 顏色, 建議)。"""
    for upper, name, color, advice in AQI_LEVELS:
        if value <= upper:
            return name, color, advice
    return AQI_LEVELS[-1][1:]
