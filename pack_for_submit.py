"""一鍵打包繳交檔：python pack_for_submit.py

1. 把自動抓到的近一年資料（data/moenv_history.csv）
   整理成每日平均的 data/offline_daily.csv（約 1～3 MB），讓沒有 API 金鑰的人也能執行
2. 把整個專案打包成上一層資料夾的 AIRSCOPE_繳交版.zip
   ※ 自動排除 api_key.txt（你的私人金鑰）、大型原始資料、暫存檔
"""
import zipfile
from pathlib import Path

import pandas as pd

from config import BASE_DIR, OFFLINE_CSV
from fetcher import HISTORY_CSV

EXCLUDE_NAMES = {"api_key.txt", "secrets.toml", "moenv_history.csv", "moenv_history.tmp", "moenv_state.json",
                 "update_log.txt"}
EXCLUDE_DIRS = {"__pycache__", ".git", ".venv", "venv"}


def build_offline():
    if not HISTORY_CSV.exists():
        print("找不到 data/moenv_history.csv：請先設定 API 金鑰並開過一次網頁（或執行 python fetcher.py）")
        return False
    raw = pd.read_csv(HISTORY_CSV, encoding="utf-8-sig", low_memory=False)
    raw["date"] = pd.to_datetime(raw["datacreationdate"].astype(str), errors="coerce", format="mixed").dt.normalize()
    num = ["aqi", "so2", "co", "o3", "pm10", "pm2.5", "no2", "longitude", "latitude"]
    for c in num:
        if c in raw.columns:
            raw[c] = pd.to_numeric(raw[c], errors="coerce")
    keys = ["date", "sitename"] + (["county"] if "county" in raw.columns else [])
    daily = raw.dropna(subset=["date"]).groupby(keys, as_index=False)[[c for c in num if c in raw.columns]].mean().round({c: 2 for c in num})
    daily.to_csv(OFFLINE_CSV, index=False, encoding="utf-8-sig")
    print(f"離線資料：{len(daily):,} 筆，{daily['sitename'].nunique()} 個測站，"
          f"{daily['date'].min():%Y-%m-%d} ~ {daily['date'].max():%Y-%m-%d}，{OFFLINE_CSV.stat().st_size / 1e6:.1f} MB")
    return True


def make_zip():
    out = BASE_DIR.parent / "AIRSCOPE_繳交版.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in BASE_DIR.rglob("*"):
            rel = p.relative_to(BASE_DIR)
            if p.is_dir() or p.name in EXCLUDE_NAMES or p.name.startswith("_upload_") \
                    or any(part in EXCLUDE_DIRS for part in rel.parts):
                continue
            z.write(p, Path(BASE_DIR.name) / rel)
    print(f"已打包：{out}（{out.stat().st_size / 1e6:.1f} MB）")
    print("已排除：api_key.txt（你的金鑰）、moenv_history.csv（大型原始資料）")


if __name__ == "__main__":
    build_offline()
    make_zip()
