"""空氣品質 AQI 分析與預測程式 —— 主程式（文字選單）。

執行：python main.py            （使用 data/ 資料夾內的 CSV）
     python main.py 檔案.csv    （指定資料檔）
"""
import sys
from pathlib import Path

import pandas as pd

import analyzer
import fetcher
import visualizer
from config import DATA_DIR, SAMPLE_CSV, aqi_level
from data_loader import clean, load_csv
from predictor import train_and_forecast

pd.set_option("display.unicode.east_asian_width", True)


def pick_data_file():
    if len(sys.argv) > 1:
        return Path(sys.argv[1])
    key = fetcher.get_api_key()
    if key:
        try:
            print("正在從環境部下載資料（第一次會下載近一年，約數分鐘）…")
            for m in fetcher.update(key, progress=lambda d, t: print(f"\r  {d}/{t} 天", end="", flush=True)):
                print(" ", m)
        except fetcher.FetchError as e:
            print(f"自動更新失敗（{e}），改用電腦裡的資料")
    if fetcher.HISTORY_CSV.exists():
        return fetcher.HISTORY_CSV
    real = [p for p in sorted(DATA_DIR.glob("*.csv")) if p != SAMPLE_CSV]
    if real:
        return real[0]
    if not SAMPLE_CSV.exists():
        import make_sample_data
        make_sample_data.main()
    print("※ 找不到真實資料，改用模擬範例資料 sample_aqi.csv")
    return SAMPLE_CSV


def choose_site(df):
    sites = sorted(df["site"].unique())
    print("可選測站：", "、".join(sites))
    while True:
        s = input("請輸入測站名稱：").strip()
        if s in sites:
            return s
        print("查無此測站，請重新輸入。")


def show_site_status(df, site):
    last = df[df["site"] == site].sort_values("date").iloc[-1]
    name, _, advice = aqi_level(last["aqi"])
    print(f"\n【{site}】{last['date']:%Y-%m-%d} 平均 AQI = {last['aqi']:.0f}（{name}）")
    print(f"建議：{advice}")
    print(analyzer.level_distribution(df, site).to_string())


def main():
    path = pick_data_file()
    print(f"讀取資料：{path}")
    df, report = clean(load_csv(path))
    print("\n=== 資料清理報告 ===")
    for k, v in report.items():
        print(f"{k}：{v}")

    menu = """
========== AQI 分析與預測 ==========
1. 查詢測站最新空氣品質與等級分布
2. 測站平均 AQI 排名（輸出長條圖）
3. 月平均 AQI 趨勢（輸出折線圖）
4. 超標天數統計（AQI > 100）
5. 污染物相關性分析（輸出熱力圖）
6. 預測測站未來 3 天 AQI（隨機森林）
0. 離開
==================================="""
    while True:
        print(menu)
        c = input("請選擇功能：").strip()
        try:
            if c == "1":
                show_site_status(df, choose_site(df))
            elif c == "2":
                rank = analyzer.site_ranking(df)
                print(rank.to_string())
                print("圖檔：", visualizer.plot_ranking(rank))
            elif c == "3":
                s = input("輸入測站（直接 Enter 看全部平均）：").strip() or None
                trend = analyzer.monthly_trend(df, s)
                print(trend.to_string())
                print("圖檔：", visualizer.plot_trend(trend, f"{s or '全部測站'} 月平均 AQI 趨勢"))
            elif c == "4":
                print(analyzer.unhealthy_days(df).to_string())
            elif c == "5":
                corr = analyzer.pollutant_correlation(df)
                print(corr.to_string())
                print("圖檔：", visualizer.plot_correlation(corr))
            elif c == "6":
                site = choose_site(df)
                hist, preds, mae, base = train_and_forecast(df, site)
                print(f"模型測試誤差 MAE = {mae}（基準：用昨天值預測 MAE = {base}）")
                for d, v in preds.items():
                    print(f"{d:%Y-%m-%d}：預測 AQI {v:.0f}（{aqi_level(v)[0]}）")
                print("圖檔：", visualizer.plot_prediction(hist, preds, site))
            elif c == "0":
                print("再見！")
                break
            else:
                print("請輸入 0~6。")
        except ValueError as e:
            print("錯誤：", e)


if __name__ == "__main__":
    main()
