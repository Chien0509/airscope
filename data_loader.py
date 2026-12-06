"""資料讀取與清理：讀 CSV（環境部開放資料或範例資料），統一欄位、處理缺值與異常值。"""
import pandas as pd

from config import COLUMN_MAP, POLLUTANTS


def load_csv(path):
    """讀取 CSV，自動嘗試 utf-8-sig / big5 編碼（政府開放資料常見兩種）。"""
    for enc in ("utf-8-sig", "big5", "cp950"):
        try:
            return pd.read_csv(path, encoding=enc, low_memory=False)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"無法辨識檔案編碼：{path}")


def clean(df):
    """資料清理流程，回傳 (乾淨資料, 清理報告 dict)。"""
    report = {"原始筆數": len(df)}

    # 1. 統一欄位名稱
    df = df.rename(columns=lambda c: COLUMN_MAP.get(str(c).strip().lower(), str(c).strip().lower()))
    # 不同原始欄位可能對應到同一個名稱（例如 publishtime 和 datacreationdate 都是日期），
    # 重複的欄位只保留第一個，否則 df["date"] 會變成 DataFrame 而出錯
    dup = df.columns[df.columns.duplicated()].unique().tolist()
    if dup:
        report["重複欄位（保留第一個）"] = "、".join(dup)
    df = df.loc[:, ~df.columns.duplicated()]

    needed = {"site", "aqi", "date"}
    missing = needed - set(df.columns)
    if missing:
        raise ValueError(f"資料缺少必要欄位：{missing}，請確認下載的是 AQI 資料集")

    keep = [c for c in ["date", "county", "site", "aqi", *POLLUTANTS, "lat", "lon"] if c in df.columns]
    df = df[keep].copy()

    # 2. 型別轉換：開放資料的無效值常寫成 "-"、"ND"、"x" 等，轉成 NaN
    df["date"] = pd.to_datetime(df["date"].astype(str), errors="coerce", format="mixed").dt.normalize()
    for col in ["aqi", *POLLUTANTS, "lat", "lon"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    # 3. 移除日期或 AQI 缺值、不合理範圍（AQI 0~500）
    before = len(df)
    df = df.dropna(subset=["date", "aqi"])
    df = df[(df["aqi"] >= 0) & (df["aqi"] <= 500)]
    report["移除缺值/異常筆數"] = before - len(df)

    # 4. 小時資料彙整成「每站每日」平均，方便後續分析
    group_cols = ["date", "site"] + (["county"] if "county" in df.columns else [])
    df = df.groupby(group_cols, as_index=False).mean(numeric_only=True)

    # 5. 污染物缺值用同站前後值補
    df = df.sort_values(["site", "date"])
    for col in POLLUTANTS:
        if col in df.columns:
            df[col] = df.groupby("site")[col].transform(lambda s: s.interpolate(limit_direction="both"))

    report["清理後筆數"] = len(df)
    report["測站數"] = df["site"].nunique()
    report["日期範圍"] = f"{df['date'].min():%Y-%m-%d} ~ {df['date'].max():%Y-%m-%d}"
    return df.reset_index(drop=True), report
