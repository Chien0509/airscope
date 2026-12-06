"""圖表輸出（matplotlib），圖檔存到 output/。"""
import platform

import matplotlib
matplotlib.use("Agg")  # 不需要視窗也能存圖
import matplotlib.pyplot as plt

from config import OUTPUT_DIR, AQI_LEVELS

# 中文字型：依作業系統挑常見字型，避免中文變成方框
_FONTS = {"Windows": ["Microsoft JhengHei"], "Darwin": ["PingFang TC", "Heiti TC"]}
plt.rcParams["font.sans-serif"] = _FONTS.get(platform.system(), []) + [
    "Noto Sans CJK TC", "WenQuanYi Zen Hei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


def _save(fig, name):
    OUTPUT_DIR.mkdir(exist_ok=True)
    path = OUTPUT_DIR / name
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def _level_bands(ax, ymax):
    """在背景畫出 AQI 等級色帶。"""
    lower = 0
    for upper, name, color, _ in AQI_LEVELS:
        if lower >= ymax:
            break
        ax.axhspan(lower, upper, color=color, alpha=0.12)
        lower = upper


def plot_trend(series, title, name="trend.png"):
    fig, ax = plt.subplots(figsize=(10, 4.5))
    ax.plot(series.index, series.values, marker="o", color="#3366cc")
    _level_bands(ax, max(series.max() * 1.2, 60))
    ax.set_ylim(0, max(series.max() * 1.2, 60))
    ax.set_title(title)
    ax.set_xlabel("月份")
    ax.set_ylabel("平均 AQI")
    ax.grid(alpha=0.3)
    return _save(fig, name)


def plot_ranking(rank_df, name="ranking.png"):
    fig, ax = plt.subplots(figsize=(8, 5))
    s = rank_df["平均AQI"].sort_values()
    ax.barh(s.index, s.values, color="#3366cc")
    for y, v in enumerate(s.values):
        ax.text(v + 0.5, y, f"{v:.1f}", va="center", fontsize=9)
    ax.set_title("測站平均 AQI 排名（越長越差）")
    ax.set_xlabel("平均 AQI")
    return _save(fig, name)


def plot_correlation(corr, name="correlation.png"):
    fig, ax = plt.subplots(figsize=(6, 5))
    im = ax.imshow(corr.values, cmap="RdBu_r", vmin=-1, vmax=1)
    ax.set_xticks(range(len(corr)), corr.columns, rotation=45)
    ax.set_yticks(range(len(corr)), corr.index)
    for i in range(len(corr)):
        for j in range(len(corr)):
            ax.text(j, i, f"{corr.values[i, j]:.2f}", ha="center", va="center", fontsize=8)
    fig.colorbar(im, ax=ax)
    ax.set_title("AQI 與污染物相關係數")
    return _save(fig, name)


def plot_prediction(history, preds, site, name="prediction.png"):
    fig, ax = plt.subplots(figsize=(10, 4.5))
    ax.plot(history.index, history.values, label="歷史 AQI", color="#3366cc")
    ax.plot(preds.index, preds.values, label="預測 AQI", color="#e8590c", marker="o", linestyle="--")
    ax.set_title(f"{site} 未來 AQI 預測")
    ax.set_ylabel("AQI")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, name)
