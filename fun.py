"""網頁版的創意功能：吸菸換算、空氣之聲（把 AQI 變成音樂）、分享卡圖片。"""
import io
import wave

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import visualizer  # noqa: F401  （載入中文字型設定）

# Berkeley Earth 估算：一天吸入 PM2.5 平均 22 µg/m³ 的空氣，對健康的影響約等於抽 1 根菸
PM25_PER_CIGARETTE = 22


def cigarettes(pm25):
    """傳入每日 PM2.5 序列，回傳相當於抽了幾根菸。"""
    pm25 = pm25.dropna()
    return float(pm25.sum() / PM25_PER_CIGARETTE)


# 五聲音階（C 大調），空氣越差音越高、聲音越粗糙
_SCALE = [261.63, 293.66, 329.63, 392.00, 440.00, 523.25, 587.33, 659.25, 783.99, 880.00, 1046.5]


def sonify(values, note_sec=0.16, rate=22050):
    """把一串 AQI 變成 WAV 音檔（bytes）。"""
    t = np.linspace(0, note_sec, int(rate * note_sec), endpoint=False)
    env = np.minimum(1, t / 0.01) * np.exp(-t * 9)  # 起音快、慢慢衰減，像木琴
    notes = []
    for v in values:
        idx = int(np.clip(v / 200 * (len(_SCALE) - 1), 0, len(_SCALE) - 1))
        f = _SCALE[idx]
        tone = np.sin(2 * np.pi * f * t)
        if v > 100:  # 不健康時加入方波泛音，聽起來刺耳
            tone += 0.35 * np.sign(np.sin(2 * np.pi * f * 2 * t))
        elif v <= 50:  # 良好時加上柔和的八度音
            tone += 0.25 * np.sin(2 * np.pi * f * 2 * t)
        notes.append(tone * env)
    audio = np.concatenate(notes)
    audio = (audio / (np.abs(audio).max() or 1) * 0.8 * 32767).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(audio.tobytes())
    return buf.getvalue()


def share_card(site, date_str, aqi, level_en, level_zh, color, preds, cig_year):
    """產生可分享到社群的空品卡片（PNG bytes，1080x1350）。"""
    fig = plt.figure(figsize=(8, 10), dpi=135, facecolor="#07080b")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 8)
    ax.set_ylim(0, 10)
    ax.axis("off")
    for x in np.arange(0, 8, 0.5):
        ax.axvline(x, color="#11141b", lw=0.6)
    for y in np.arange(0, 10, 0.5):
        ax.axhline(y, color="#11141b", lw=0.6)
    ax.text(0.6, 9.2, "AIR/SCOPE", color="white", fontsize=26, fontweight="bold")
    ax.text(0.62, 8.85, "TAIWAN AIR QUALITY TERMINAL", color="#6b7280", fontsize=9, family="monospace")
    # 發光環形儀表
    theta = np.linspace(np.pi / 2, np.pi / 2 - 2 * np.pi * min(aqi / 300, 1), 200)
    cx, cy, r = 4, 6.0, 1.9
    ax.plot(cx + r * np.cos(np.linspace(0, 2 * np.pi, 300)), cy + r * np.sin(np.linspace(0, 2 * np.pi, 300)),
            color="#161922", lw=14, solid_capstyle="round")
    for lw, a in [(34, .08), (22, .18), (12, 1)]:
        ax.plot(cx + r * np.cos(theta), cy + r * np.sin(theta), color=color, lw=lw, alpha=a, solid_capstyle="round")
    ax.text(cx, cy + 0.1, f"{aqi:.0f}", color=color, fontsize=64, fontweight="bold", ha="center", va="center")
    ax.text(cx, cy - 0.95, "AQI", color="#6b7280", fontsize=11, ha="center", family="monospace")
    ax.text(4, 3.45, site, color="white", fontsize=34, fontweight="bold", ha="center")
    ax.text(4, 2.95, f"{level_en} / {level_zh}   ·   {date_str}", color=color, fontsize=12, ha="center")
    for i, (d, v) in enumerate(preds.items()):
        x = 1.6 + i * 2.4
        ax.text(x, 2.1, f"{d:%m.%d}", color="#6b7280", fontsize=10, ha="center", family="monospace")
        ax.text(x, 1.45, f"{v:.0f}", color="white", fontsize=24, fontweight="bold", ha="center")
    ax.text(4, 0.75, f"今年在這裡呼吸，相當於抽了 {cig_year:.0f} 根菸", color="#c6ff3d", fontsize=13, ha="center")
    ax.text(4, 0.3, "未來 3 天預測：隨機森林模型 · 資料來源：環境部", color="#3b404c", fontsize=8, ha="center")
    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=fig.get_facecolor())
    plt.close(fig)
    return buf.getvalue()
