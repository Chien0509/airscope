"""產生「模擬」範例資料（僅供沒有網路或尚未下載真實資料時測試程式用）。
正式報告請改用環境部開放資料：https://data.gov.tw/dataset/151824
"""
import numpy as np
import pandas as pd

from config import SAMPLE_CSV
from locator import FALLBACK_COORDS

SITES = {  # 測站: (縣市, 基準AQI)
    "中山": ("臺北市", 50), "板橋": ("新北市", 55), "桃園": ("桃園市", 60),
    "西屯": ("臺中市", 70), "斗六": ("雲林縣", 85), "嘉義": ("嘉義市", 80),
    "安南": ("臺南市", 78), "左營": ("高雄市", 82), "屏東": ("屏東縣", 75),
    "花蓮": ("花蓮縣", 35), "宜蘭": ("宜蘭縣", 38), "新竹": ("新竹市", 52),
}


def main():
    rng = np.random.default_rng(42)
    dates = pd.date_range("2024-01-01", "2025-12-31", freq="D")
    season = 1 + 0.45 * np.cos((dates.dayofyear.to_numpy() - 15) / 365 * 2 * np.pi)  # 冬春高、夏季低
    rows = []
    for site, (county, base) in SITES.items():
        noise = np.zeros(len(dates))
        for i in range(1, len(dates)):  # AR(1) 讓相鄰日相關，比較像真實資料
            noise[i] = 0.7 * noise[i - 1] + rng.normal(0, 12)
        aqi = np.clip(base * season + noise, 10, 300).round()
        pm25 = (aqi * 0.33 + rng.normal(0, 3, len(dates))).clip(1).round(1)
        pm10 = (pm25 * 1.8 + rng.normal(0, 6, len(dates))).clip(3).round(1)
        o3 = (45 - season * 10 + rng.normal(0, 8, len(dates))).clip(5).round(1)
        no2 = (base * 0.2 * season + rng.normal(0, 3, len(dates))).clip(1).round(1)
        for d, a, p, p10, o, n in zip(dates, aqi, pm25, pm10, o3, no2):
            lat, lon = FALLBACK_COORDS[site]
            rows.append([site, county, int(a), p, p10, o, n, d.strftime("%Y-%m-%d"), lon, lat])
    df = pd.DataFrame(rows, columns=["sitename", "county", "aqi", "pm2.5", "pm10", "o3", "no2", "datacreationdate", "longitude", "latitude"])
    # 故意放一些缺值與異常值，示範資料清理
    df[["aqi", "pm2.5"]] = df[["aqi", "pm2.5"]].astype(object)
    idx = rng.choice(len(df), 300, replace=False)
    df.loc[idx[:150], "aqi"] = "-"
    df.loc[idx[150:], "pm2.5"] = "ND"
    SAMPLE_CSV.parent.mkdir(exist_ok=True)
    df.to_csv(SAMPLE_CSV, index=False, encoding="utf-8-sig")
    print(f"已產生 {len(df)} 筆模擬資料：{SAMPLE_CSV}")


if __name__ == "__main__":
    main()
