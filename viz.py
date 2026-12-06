"""視覺實驗室：3D 全台地圖、空污擴散動畫、空氣粒子模擬、空污年輪。"""
import json
import os

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import pydeck as pdk
import streamlit as st

import locator

TW_CENTER = (23.75, 120.95)


def _rgb(hex_color, alpha=220):
    h = hex_color.lstrip("#")
    return [int(h[i:i + 2], 16) for i in (0, 2, 4)] + [alpha]


def _with_coords(d, df):
    """補上每個測站的經緯度；沒有座標的測站剔除。"""
    coords = locator.station_coords(df)
    d = d[d["site"].isin(coords)].copy()
    d["lat"] = d["site"].map(lambda s: coords[s][0])
    d["lon"] = d["site"].map(lambda s: coords[s][1])
    return d


def latest_by_station(df, live):
    d = df.sort_values("date").groupby("site").tail(1)[["site", "aqi", "date"]].copy()
    if live is not None and "sitename" in live.columns:  # 有即時資料就用這一小時的數值
        lv = live.assign(aqi_live=pd.to_numeric(live["aqi"], errors="coerce")).set_index("sitename")["aqi_live"]
        d["aqi"] = d["site"].map(lv).fillna(d["aqi"])
    return _with_coords(d, df)


def map3d(df, live, site, NEON, aqi_level):
    d = latest_by_station(df, live)
    if d.empty:
        st.info("資料裡沒有測站座標，無法畫地圖。")
        return
    d["color"] = d["aqi"].apply(lambda v: _rgb(NEON[aqi_level(v)[0]]))
    d["level"] = d["aqi"].apply(lambda v: aqi_level(v)[0])
    d["aqi_txt"] = d["aqi"].round(0).astype(int).astype(str)
    c1, c2 = st.columns([1, 1])
    scale = c1.slider("柱子高度倍率", 100, 800, 350, step=50)
    pitch = c2.slider("視角傾斜", 0, 70, 52)
    sel = d[d["site"] == site]
    layers = [
        pdk.Layer("ColumnLayer", d, get_position=["lon", "lat"], get_elevation="aqi", elevation_scale=scale,
                  radius=3200, get_fill_color="color", pickable=True, auto_highlight=True, extruded=True),
        pdk.Layer("ScatterplotLayer", sel, get_position=["lon", "lat"], get_radius=9000, filled=False, stroked=True,
                  get_line_color=[198, 255, 61, 255], line_width_min_pixels=3),
    ]
    view = pdk.ViewState(latitude=TW_CENTER[0], longitude=TW_CENTER[1], zoom=6.5, pitch=pitch, bearing=-18)
    st.pydeck_chart(pdk.Deck(layers=layers, initial_view_state=view, map_provider="carto", map_style="dark",
                             tooltip={"html": "<b>{site}</b><br/>AQI {aqi_txt}・{level}",
                                      "style": {"background": "#0f1117", "color": "#e8eaf0", "border": "1px solid #c6ff3d"}}),
                    height=620)
    st.markdown('<div class="hint">柱子越高、顏色越紅代表空氣越差；螢光圈是你選的測站。'
                '滑鼠拖曳平移、滾輪縮放、按住右鍵（或 Ctrl＋拖曳）可以旋轉 3D 視角。</div>', unsafe_allow_html=True)


def spread_animation(df, NEON, days=60):
    d = df[df["date"] >= df["date"].max() - pd.Timedelta(days=days - 1)][["site", "date", "aqi"]]
    d = _with_coords(d, df)
    if d.empty or d["date"].nunique() < 2:
        st.info("需要至少 2 天、且有測站座標的資料才能播放動畫。")
        return
    d = d.sort_values("date")
    d["day"] = d["date"].dt.strftime("%Y-%m-%d")
    d["size"] = d["aqi"].clip(lower=5)
    scale = [[0, NEON["良好"]], [50 / 150, NEON["良好"]], [51 / 150, NEON["普通"]], [100 / 150, NEON["普通"]],
             [101 / 150, NEON["對敏感族群不健康"]], [1, NEON["對所有族群不健康"]]]
    fig = px.scatter_map(d, lat="lat", lon="lon", size="size", color="aqi", animation_frame="day",
                         hover_name="site", hover_data={"aqi": ":.0f", "lat": False, "lon": False, "size": False, "day": False},
                         color_continuous_scale=scale, range_color=[0, 150], size_max=38, zoom=6.3,
                         center={"lat": TW_CENTER[0], "lon": TW_CENTER[1]}, map_style=os.environ.get("AIRSCOPE_MAPSTYLE", "carto-darkmatter"), height=640)
    fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", margin=dict(l=0, r=0, t=10, b=0),
                      font=dict(family="JetBrains Mono, monospace", color="#8b90a0"),
                      coloraxis_colorbar=dict(title="AQI", thickness=10))
    menus = fig.layout.updatemenus
    if menus:  # 播放速度：每天 250 毫秒
        menus[0].buttons[0].args[1]["frame"]["duration"] = 250
        menus[0].buttons[0].args[1]["transition"]["duration"] = 200
    st.plotly_chart(fig, width="stretch")
    st.markdown(f'<div class="hint">按左下角 ▶ 播放最近 {days} 天全台空品變化，泡泡越大越紅代表空氣越差，可以看到污染如何在各地擴散與消散。</div>',
                unsafe_allow_html=True)


def particles(sdf, last, site, NEON, aqi_level):
    year = sdf[sdf["date"].dt.year == sdf["date"].dt.year.max()]
    choice = st.segmented_control("比較", ["現在", "今年最乾淨的一天", "今年最糟的一天"], default="現在",
                                  label_visibility="collapsed", key="pt_choice") or "現在"
    if choice == "現在":
        aqi, pm25, label = float(last["aqi"]), last.get("pm25", np.nan), "現在"
    else:
        row = year.loc[year["aqi"].idxmin() if "乾淨" in choice else year["aqi"].idxmax()]
        aqi, pm25, label = float(row["aqi"]), row.get("pm25", np.nan), f"{row['date']:%Y/%m/%d}"
    if pd.isna(pm25):
        pm25 = aqi / 3  # 沒有 PM2.5 時用 AQI 粗估
    name = aqi_level(aqi)[0]
    cfg = {"n": int(np.clip(pm25 * 14, 25, 1600)), "color": NEON[name], "pm25": round(float(pm25), 1),
           "aqi": round(aqi), "site": site, "label": label, "level": name}
    html = """
<div id="wrap" style="position:relative;width:100%;height:440px;background:#07080b;border:1px solid #1d212b;overflow:hidden;font-family:'JetBrains Mono',monospace">
 <canvas id="c" style="position:absolute;inset:0;width:100%;height:100%"></canvas>
 <div style="position:absolute;left:24px;top:20px;color:#6b7280;font-size:11px;letter-spacing:.3em">AIR PARTICLES ／ 空氣粒子模擬</div>
 <div style="position:absolute;left:24px;top:44px;color:#fff;font:900 34px 'Noto Sans TC',sans-serif" id="t1"></div>
 <div style="position:absolute;left:24px;top:92px;font-size:13px;letter-spacing:.15em" id="t2"></div>
 <div style="position:absolute;left:24px;bottom:18px;color:#6b7280;font-size:11px;letter-spacing:.12em">每個光點 ≈ 0.07 µg/m³ PM2.5 · 移動滑鼠撥開粒子 · 按住滑鼠「吸一口氣」</div>
 <button id="b" style="position:absolute;right:20px;bottom:16px;background:transparent;color:#c6ff3d;border:1px solid #c6ff3d;padding:8px 16px;font:800 12px 'JetBrains Mono';letter-spacing:.2em;cursor:pointer">深呼吸</button>
</div>
<script>
const C = CFG;
const cv = document.getElementById('c'), ctx = cv.getContext('2d');
document.getElementById('t1').textContent = C.site + ' · ' + C.label;
const t2 = document.getElementById('t2'); t2.style.color = C.color;
t2.textContent = 'PM2.5 ' + C.pm25 + ' µg/m³ · AQI ' + C.aqi + ' · ' + C.level;
let W, H, mx = -999, my = -999, inhale = 0;
function size(){ W = cv.width = cv.offsetWidth * devicePixelRatio; H = cv.height = cv.offsetHeight * devicePixelRatio; }
size(); addEventListener('resize', size);
const P = Array.from({length: C.n}, () => ({x: Math.random()*W, y: Math.random()*H, vx: (Math.random()-.5)*.6, vy: (Math.random()-.5)*.6,
  r: (Math.random()*1.8 + .6) * devicePixelRatio, a: Math.random()*.6 + .3}));
cv.addEventListener('mousemove', e => { const b = cv.getBoundingClientRect(); mx = (e.clientX-b.left)*devicePixelRatio; my = (e.clientY-b.top)*devicePixelRatio; });
cv.addEventListener('mouseleave', () => { mx = my = -999; });
cv.addEventListener('mousedown', () => inhale = 1); addEventListener('mouseup', () => inhale = 0);
document.getElementById('b').onclick = () => { inhale = 1; setTimeout(() => inhale = 0, 1600); };
function frame(){
  ctx.fillStyle = 'rgba(7,8,11,.35)'; ctx.fillRect(0,0,W,H);
  for (const p of P){
    const dx = p.x - mx, dy = p.y - my, d2 = dx*dx + dy*dy;
    if (d2 < 14000*devicePixelRatio){ const f = 60/(d2+50); p.vx += dx*f*.02; p.vy += dy*f*.02; }
    if (inhale){ p.vx += (W/2-p.x)*.0009; p.vy += (H/2-p.y)*.0009; }
    p.vx += (Math.random()-.5)*.06; p.vy += (Math.random()-.5)*.06;
    p.vx *= .97; p.vy *= .97; p.x += p.vx; p.y += p.vy;
    if (p.x<0) p.x+=W; if (p.x>W) p.x-=W; if (p.y<0) p.y+=H; if (p.y>H) p.y-=H;
    ctx.beginPath(); ctx.arc(p.x, p.y, p.r, 0, 6.283);
    ctx.fillStyle = C.color; ctx.globalAlpha = p.a; ctx.shadowBlur = 8; ctx.shadowColor = C.color; ctx.fill();
  }
  ctx.globalAlpha = 1; ctx.shadowBlur = 0;
  requestAnimationFrame(frame);
}
frame();
</script>""".replace("CFG", json.dumps(cfg, ensure_ascii=False))
    st.iframe(html, height=446)
    st.markdown('<div class="hint">粒子數量依 PM2.5 濃度產生：切換「最乾淨」和「最糟」的一天，可以直接看到空氣裡懸浮微粒的差別。</div>',
                unsafe_allow_html=True)


def ring(sdf, site, NEON, aqi_level, fig_style):
    d = sdf[sdf["date"] > sdf["date"].max() - pd.Timedelta(days=365)]
    if len(d) < 2:
        st.info("資料天數太少，年輪還長不出來。")
        return
    theta = (d["date"].dt.dayofyear - 1) / 365 * 360
    colors = [NEON[aqi_level(v)[0]] for v in d["aqi"]]
    fig = go.Figure(go.Barpolar(r=d["aqi"], theta=theta, width=[360 / 365 * 1.05] * len(d), marker_color=colors,
                                marker_line_width=0, opacity=.95,
                                customdata=d["date"].dt.strftime("%Y-%m-%d"),
                                hovertemplate="%{customdata}<br>AQI %{r:.0f}<extra></extra>"))
    months = [f"{m}月" for m in range(1, 13)]
    fig.update_layout(polar=dict(bgcolor="rgba(0,0,0,0)", hole=.25,
                                 radialaxis=dict(showticklabels=False, gridcolor="#1d212b", linecolor="#1d212b"),
                                 angularaxis=dict(direction="clockwise", rotation=90, gridcolor="#1d212b", linecolor="#1d212b",
                                                  tickmode="array", tickvals=[i * 30 for i in range(12)], ticktext=months,
                                                  tickfont=dict(color="#8b90a0"))),
                      showlegend=False)
    a, b = st.columns([1.5, 1])
    with a:
        st.plotly_chart(fig_style(fig, 560).update_layout(title=f"{site} 空污年輪（每一根是一天，越長越差）"), width="stretch")
    with b:
        season = d.groupby(d["date"].dt.month)["aqi"].mean()
        worst, best = season.idxmax(), season.idxmin()
        st.markdown(f"""<div class="panel kpi" style="margin-top:60px">
          <div class="tag">WORST SEASON</div><div class="v" style="color:{NEON['對所有族群不健康']}">{worst} 月</div>
          <div class="s">月均 AQI {season.max():.0f}</div><br>
          <div class="tag">CLEANEST SEASON</div><div class="v" style="color:{NEON['良好']}">{best} 月</div>
          <div class="s">月均 AQI {season.min():.0f}</div><br>
          <div class="hint">像樹木年輪一樣，一圈代表一年；外凸越多的方向就是空污季。</div></div>""", unsafe_allow_html=True)
