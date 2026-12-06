"""AQI 預測：用前幾天的 AQI 與星期、月份當特徵，訓練隨機森林迴歸模型。"""
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error

LAGS = 7  # 用過去 7 天預測隔天


def _features(series):
    X = pd.DataFrame({f"lag{i}": series.shift(i) for i in range(1, LAGS + 1)})
    X["month"] = series.index.month
    X["weekday"] = series.index.weekday
    return X


def train_and_forecast(df, site, days=3):
    """回傳 (歷史序列, 預測序列, 測試集 MAE, 基準 MAE)。"""
    s = (df[df["site"] == site].set_index("date")["aqi"]
           .asfreq("D").interpolate(limit_direction="both"))
    if len(s) < LAGS * 5:
        raise ValueError(f"{site} 資料天數太少（{len(s)} 天），無法訓練")

    X = _features(s)
    data = X.assign(y=s).dropna()
    split = int(len(data) * 0.8)  # 時間序列：前 80% 訓練、後 20% 測試，不能打亂
    train, test = data.iloc[:split], data.iloc[split:]

    model = RandomForestRegressor(n_estimators=200, random_state=42)
    model.fit(train.drop(columns="y"), train["y"])
    mae = mean_absolute_error(test["y"], model.predict(test.drop(columns="y")))
    baseline = mean_absolute_error(test["y"], test["lag1"])  # 基準：直接用昨天的值

    # 用全部資料重新訓練後，逐日往後預測
    model.fit(data.drop(columns="y"), data["y"])
    hist = s.copy()
    preds = {}
    for _ in range(days):
        nxt = hist.index[-1] + pd.Timedelta(days=1)
        ext = pd.concat([hist, pd.Series([np.nan], index=[nxt])])
        x = _features(ext).iloc[[-1]]
        val = float(model.predict(x)[0])
        preds[nxt] = val
        hist = pd.concat([hist, pd.Series([val], index=[nxt])])
    return s.iloc[-60:], pd.Series(preds).round(1), round(mae, 2), round(baseline, 2)
