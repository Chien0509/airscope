"""統計分析：各站排名、月份趨勢、污染物相關性、超標天數。"""
import pandas as pd

from config import POLLUTANTS, aqi_level


def site_ranking(df, top=10):
    """各測站平均 AQI 排名（由差到好）。"""
    return (df.groupby("site")["aqi"].agg(平均AQI="mean", 最高AQI="max", 天數="count")
              .round(1).sort_values("平均AQI", ascending=False).head(top))


def monthly_trend(df, site=None):
    """每月平均 AQI；指定 site 則只看該站。"""
    d = df if site is None else df[df["site"] == site]
    return d.set_index("date")["aqi"].resample("MS").mean().round(1)


def unhealthy_days(df, threshold=100):
    """各站 AQI > threshold（對敏感族群不健康以上）的天數與比例。"""
    g = df.groupby("site")["aqi"]
    out = pd.DataFrame({"超標天數": g.apply(lambda s: (s > threshold).sum()),
                        "總天數": g.count()})
    out["超標比例%"] = (out["超標天數"] / out["總天數"] * 100).round(1)
    return out.sort_values("超標天數", ascending=False)


def pollutant_correlation(df):
    """AQI 與各污染物的相關係數，找出主要影響因子。"""
    cols = ["aqi"] + [c for c in POLLUTANTS if c in df.columns]
    d = df[cols]
    d = d.loc[:, d.notna().sum() > 2]          # 幾乎沒資料的污染物不計算
    d = d.loc[:, d.std(numeric_only=True) > 0]  # 數值完全沒變化的欄位無法算相關係數
    return d.corr().round(2)


def level_distribution(df, site=None):
    """AQI 等級分布天數。"""
    d = df if site is None else df[df["site"] == site]
    return d["aqi"].apply(lambda v: aqi_level(v)[0]).value_counts()
