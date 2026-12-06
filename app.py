"""AIRSCOPE —— 空氣品質 AQI 分析與預測網頁版（Streamlit）。

執行：streamlit run app.py
瀏覽器會自動開啟 http://localhost:8501
"""
import random
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# 直接用 python app.py（或 VS Code 的「執行」按鈕）時，自動改用 streamlit 啟動網頁
if __name__ == "__main__":
    from streamlit import runtime
    if not runtime.exists():
        import subprocess
        import sys
        # 只開 localhost：瀏覽器只允許 localhost 或 https 網址使用定位
        sys.exit(subprocess.call([sys.executable, "-m", "streamlit", "run", __file__,
                                  "--server.address", "localhost", "--browser.serverAddress", "localhost"]))

import analyzer
import viz
import fetcher
import fun
import locator
from config import AQI_LEVELS, DATA_DIR, OFFLINE_CSV, POLLUTANTS, SAMPLE_CSV, aqi_level
from data_loader import clean, load_csv
from predictor import train_and_forecast

try:  # 瀏覽器定位元件；沒安裝也能執行，只是改用網路位置
    from streamlit_js_eval import get_geolocation
except ImportError:
    get_geolocation = None

st.set_page_config(page_title="AIRSCOPE ／ 空品監測終端", layout="wide", initial_sidebar_state="auto")

# 手機偵測：用瀏覽器的 User-Agent 判斷，手機上地圖變矮、粒子變少，跑起來比較順
MOBILE = viz.is_mobile()

# 告訴 Chrome 這是中文網頁、不要自動翻譯（否則英文標籤會被翻成怪字，例如 SCAN 掃描 → 掃描描）
with st.container(key="notranslate_js"):
    st.iframe("""<script>
const d = window.parent.document, h = d.documentElement;
h.setAttribute("lang", "zh-Hant"); h.setAttribute("translate", "no"); h.classList.add("notranslate");
if (!d.querySelector('meta[name="google"]')) {
  const m = d.createElement("meta"); m.name = "google"; m.content = "notranslate"; d.head.appendChild(m);
}
</script>""", height=1)

# 每個等級的霓虹色
NEON = {"良好": "#3dffa2", "普通": "#ffe03d", "對敏感族群不健康": "#ff9a3d",
        "對所有族群不健康": "#ff3d6e", "非常不健康": "#c23dff", "危害": "#ff1f1f"}
EN = {"良好": "GOOD", "普通": "MODERATE", "對敏感族群不健康": "SENSITIVE",
      "對所有族群不健康": "UNHEALTHY", "非常不健康": "VERY UNHEALTHY", "危害": "HAZARDOUS"}
PNAME = {"pm25": "PM2.5", "pm10": "PM10", "o3": "O3", "no2": "NO2", "co": "CO", "so2": "SO2"}
PMAX = {"pm25": 54, "pm10": 154, "o3": 70, "no2": 100, "co": 9, "so2": 75}  # 等級「普通」上限，用來畫比例條
ACCENT = "#c6ff3d"
MONO = "'JetBrains Mono', 'Consolas', monospace"

st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;600;700&family=JetBrains+Mono:wght@400;700;800&family=Noto+Sans+TC:wght@400;700;900&display=swap');
:root {{ --acc:{ACCENT}; --line:#1d212b; --dim:#6b7280; }}
html, body, .stApp, .stMarkdown, p, label, button, input, div[data-baseweb] {{ font-family:'Space Grotesk','Noto Sans TC',sans-serif; }}
.stApp {{ background:
  radial-gradient(1200px 500px at 85% -10%, rgba(198,255,61,.07), transparent 60%),
  linear-gradient(rgba(255,255,255,.025) 1px, transparent 1px) 0 0/100% 48px,
  linear-gradient(90deg, rgba(255,255,255,.025) 1px, transparent 1px) 0 0/48px 100%, #07080b; }}
header[data-testid="stHeader"] {{ background: transparent; }}
#MainMenu, footer, [data-testid="stDecoration"], [data-testid="stToolbarActions"], [data-testid="stMainMenu"],
[data-testid="stAppDeployButton"] {{ display:none; }}
[data-testid="stExpandSidebarButton"] {{ width:auto !important; padding:0 12px !important; gap:6px; }}
[data-testid="stExpandSidebarButton"]::after {{ content:"選單"; font-family:{MONO}; font-weight:800; font-size:.8rem; letter-spacing:.2em; color:#07080b; }}
/* 側欄收起後的「展開」按鈕：做成明顯的螢光按鈕 */
[data-testid="stExpandSidebarButton"], [data-testid="stSidebarCollapsedControl"] button {{
   visibility:visible !important; opacity:1 !important; background:var(--acc) !important; color:#07080b !important;
   border-radius:0 !important; box-shadow:0 0 18px rgba(198,255,61,.6); }}
[data-testid="stExpandSidebarButton"] svg, [data-testid="stSidebarCollapsedControl"] svg {{ color:#07080b !important; fill:#07080b !important; }}
.block-container {{ padding-top: 1.6rem; max-width: 1320px; }}
section[data-testid="stSidebar"] {{ background:#0b0c10; border-right:1px solid var(--line); }}
section[data-testid="stSidebar"] h3 {{ font-family:{MONO}; font-size:.72rem; letter-spacing:.25em; color:var(--dim); font-weight:700; }}

.topbar {{ display:flex; justify-content:space-between; align-items:flex-end; border-bottom:1px solid var(--line); padding-bottom:14px; margin-bottom:26px; }}
.brand {{ font-family:'Space Grotesk'; font-weight:700; font-size:2.6rem; letter-spacing:-.04em; line-height:1; color:#fff; }}
.brand span {{ color:var(--acc); }}
.brand small {{ display:block; font-family:{MONO}; font-size:.7rem; letter-spacing:.35em; color:var(--dim); margin-top:8px; font-weight:400; }}
.meta {{ font-family:{MONO}; font-size:.72rem; color:var(--dim); text-align:right; line-height:1.9; letter-spacing:.08em; }}
.live {{ display:inline-block; width:8px; height:8px; border-radius:50%; background:var(--acc); margin-right:8px;
         box-shadow:0 0 0 0 rgba(198,255,61,.7); animation:pulse 1.6s infinite; }}
@keyframes pulse {{ 0%{{box-shadow:0 0 0 0 rgba(198,255,61,.6)}} 70%{{box-shadow:0 0 0 12px rgba(198,255,61,0)}} 100%{{box-shadow:0 0 0 0 rgba(198,255,61,0)}} }}

.tag {{ font-family:{MONO}; font-size:.68rem; letter-spacing:.28em; color:var(--dim); text-transform:uppercase; }}
.panel {{ border:1px solid var(--line); background:rgba(15,17,23,.72); backdrop-filter: blur(6px); padding:22px 24px; position:relative; }}
.panel:before, .panel:after {{ content:""; position:absolute; width:12px; height:12px; border-color:var(--acc); border-style:solid; }}
.panel:before {{ top:-1px; left:-1px; border-width:2px 0 0 2px; }}
.panel:after {{ bottom:-1px; right:-1px; border-width:0 2px 2px 0; }}

.hero {{ display:grid; grid-template-columns: 300px 1fr; gap:34px; align-items:center; }}
.gauge {{ position:relative; width:300px; height:300px; }}
.gauge svg {{ position:absolute; inset:0; transform:rotate(-90deg); }}
.gauge .arc {{ animation: draw 1.4s cubic-bezier(.2,.8,.2,1) forwards; }}
@keyframes draw {{ from {{ stroke-dashoffset: 754; }} }}
.gauge .num {{ position:absolute; inset:0; display:flex; flex-direction:column; align-items:center; justify-content:center; }}
.gauge .num b {{ font-family:{MONO}; font-size:6.2rem; font-weight:800; line-height:1; letter-spacing:-.06em; }}
.site {{ font-family:'Noto Sans TC'; font-weight:900; font-size:4.4rem; line-height:1; color:#fff; letter-spacing:-.02em; }}
.lvl {{ font-family:{MONO}; font-weight:800; font-size:1.05rem; letter-spacing:.3em; margin:14px 0 6px; }}
.advice {{ color:#b6bac6; font-size:1.05rem; }}
.bars {{ display:grid; grid-template-columns: repeat(4,1fr); gap:18px; margin-top:26px; }}
.bar .k {{ font-family:{MONO}; font-size:.7rem; color:var(--dim); letter-spacing:.15em; }}
.bar .v {{ font-family:{MONO}; font-size:1.6rem; font-weight:700; color:#fff; }}
.bar .t {{ height:3px; background:#1d212b; margin-top:6px; }}
.bar .t i {{ display:block; height:100%; }}

.fc {{ border-left:1px solid var(--line); padding:4px 0 4px 18px; }}
.fc .d {{ font-family:{MONO}; font-size:.72rem; letter-spacing:.2em; color:var(--dim); }}
.fc .v {{ font-family:{MONO}; font-size:3.4rem; font-weight:800; line-height:1.05; letter-spacing:-.05em; }}
.fc .s {{ font-family:{MONO}; font-size:.7rem; letter-spacing:.2em; font-weight:700; }}
.fc .delta {{ font-family:{MONO}; font-size:.8rem; color:var(--dim); }}

.kpi .v {{ font-family:{MONO}; font-size:2.8rem; font-weight:800; letter-spacing:-.04em; line-height:1.1; }}
.kpi .s {{ color:var(--dim); font-size:.85rem; }}

.stTabs [data-baseweb="tab-list"] {{ gap:0; border-bottom:1px solid var(--line); }}
.stTabs [data-baseweb="tab"] {{ font-family:{MONO}; letter-spacing:.18em; font-size:.8rem; padding:12px 22px !important; color:var(--dim); background:transparent; }}
.stTabs [aria-selected="true"] {{ color:var(--acc) !important; }}
.stTabs [data-baseweb="tab-highlight"] {{ background:var(--acc); height:2px; }}
.stTabs [data-baseweb="tab-border"] {{ display:none; }}
/* ---- 互動元件 ---- */
.panel {{ transition: transform .25s ease, box-shadow .25s ease, border-color .25s; }}
.panel:hover {{ transform: translateY(-3px); border-color:#2a3040; box-shadow: 0 0 0 1px rgba(198,255,61,.15), 0 18px 40px rgba(0,0,0,.5); }}
.brand {{ position:relative; cursor:default; }}
.brand:hover {{ animation: glitch .35s steps(2) infinite; }}
@keyframes glitch {{ 0%{{text-shadow:2px 0 #ff3d6e,-2px 0 #3dffa2}} 50%{{text-shadow:-2px 0 #ff3d6e,2px 0 #3dffa2; transform:translateX(1px)}} 100%{{text-shadow:1px 0 #ff3d6e,-1px 0 #3dffa2}} }}
.stButton > button, .stDownloadButton > button {{ font-family:{MONO}; letter-spacing:.2em; font-weight:800; text-transform:uppercase;
   background:transparent; color:var(--acc); border:1px solid var(--acc); border-radius:0; padding:.7rem 1.4rem;
   clip-path: polygon(10px 0,100% 0,100% calc(100% - 10px),calc(100% - 10px) 100%,0 100%,0 10px);
   transition: all .2s; position:relative; overflow:hidden; }}
.stButton > button:hover {{ background:var(--acc); color:#07080b; box-shadow:0 0 28px rgba(198,255,61,.55); transform:translateY(-1px); }}
.stButton > button:active {{ transform:scale(.97); }}
.stButton > button[kind="primary"] {{ background:var(--acc); color:#07080b; border:none; }}
.stButton > button[kind="primary"]:hover {{ box-shadow:0 0 40px rgba(198,255,61,.8); }}
[data-testid="stSegmentedControl"] button, [data-testid="stPills"] button {{ font-family:{MONO}; border-radius:0 !important; letter-spacing:.08em; }}
.radar {{ width:180px; height:180px; border-radius:50%; margin:10px auto; position:relative;
   background: repeating-radial-gradient(circle, transparent 0 28px, rgba(198,255,61,.18) 29px 30px), #0b0d12;
   border:1px solid rgba(198,255,61,.4); overflow:hidden; }}
.radar:after {{ content:""; position:absolute; inset:0; border-radius:50%;
   background: conic-gradient(from 0deg, rgba(198,255,61,.55), transparent 25%); animation: sweep 1s linear infinite; }}
@keyframes sweep {{ to {{ transform:rotate(360deg); }} }}
.stamp {{ display:inline-block; font-family:{MONO}; font-weight:800; font-size:3.6rem; letter-spacing:.12em; padding:6px 26px;
   border:5px solid currentColor; transform:rotate(-6deg); animation: stamp .45s cubic-bezier(.2,1.6,.4,1) both; }}
@keyframes stamp {{ from {{ transform:scale(3) rotate(-14deg); opacity:0; }} }}
.verdict {{ display:grid; grid-template-columns: auto 1fr; gap:34px; align-items:center; }}
.vs {{ display:grid; grid-template-columns:1fr 90px 1fr; align-items:center; text-align:center; }}
.vs .x {{ font-family:{MONO}; font-size:2.6rem; font-weight:800; color:#ff3d6e; text-shadow:0 0 20px #ff3d6e; }}
.row {{ display:grid; grid-template-columns:1fr 150px 1fr; gap:14px; align-items:center; margin:12px 0; font-family:{MONO}; }}
.row .lab {{ text-align:center; color:var(--dim); font-size:.72rem; letter-spacing:.2em; }}
.track {{ height:10px; background:#161922; position:relative; }}
.track i {{ position:absolute; top:0; bottom:0; animation: grow .9s cubic-bezier(.2,.8,.2,1) both; }}
.track.l i {{ right:0; }} .track.r i {{ left:0; }}
@keyframes grow {{ from {{ width:0 !important; }} }}
.winner {{ font-family:{MONO}; letter-spacing:.3em; font-weight:800; color:#07080b; background:var(--acc); padding:4px 12px; display:inline-block;
   animation: blink 1s steps(2) 3; }}
@keyframes blink {{ 50% {{ opacity:.2; }} }}
.hint {{ font-family:{MONO}; font-size:.7rem; color:var(--dim); letter-spacing:.15em; }}
.cig {{ font-size:1.5rem; letter-spacing:2px; line-height:1.6; word-break:break-all; }}
.cig span {{ display:inline-block; animation: pop .3s ease both; }}
@keyframes pop {{ from {{ transform:scale(0); opacity:0; }} }}
.score {{ font-family:{MONO}; font-size:2.2rem; font-weight:800; color:var(--acc); }}
.stElementContainer:has(iframe[title*="js_eval"]) {{ position:absolute; height:0 !important; overflow:hidden; margin:0; }}
.st-key-notranslate_js {{ position:absolute; width:0; height:0; overflow:hidden; }}
.foot {{ font-family:{MONO}; font-size:.68rem; letter-spacing:.2em; color:#3b404c; text-align:center; margin-top:40px; }}

/* ---------- 手機版（螢幕寬度 ≤ 640px）：單欄、字小一點、按鈕好按 ---------- */
@media (max-width: 640px) {{
  .block-container {{ padding: 3.8rem .9rem 2rem !important; }}
  .topbar {{ flex-direction:column; align-items:flex-start; gap:12px; margin-bottom:18px; }}
  .brand {{ font-size:2.1rem; }}
  .brand small {{ letter-spacing:.18em; font-size:.62rem; }}
  .meta {{ text-align:left; line-height:1.6; font-size:.64rem; }}
  .panel {{ padding:16px 14px; }}
  .hero {{ grid-template-columns:1fr !important; gap:14px; justify-items:center; }}
  .hero > div:last-child {{ width:100%; }}
  .gauge {{ zoom:.78; }}
  .site {{ font-size:2.2rem !important; }}
  .site[style*="2rem"], .site[style*="1.8rem"] {{ font-size:1.45rem !important; line-height:1.3; }}  /* 掃描結果、定位詢問等長句標題 */
  header[data-testid="stHeader"] {{ background:rgba(7,8,11,.82); backdrop-filter:blur(8px); }}
  .lvl {{ font-size:.85rem; letter-spacing:.2em; }}
  .advice {{ font-size:.95rem; }}
  .bars {{ grid-template-columns:repeat(2,1fr); gap:12px 16px; margin-top:16px; }}
  .bar .v {{ font-size:1.3rem; }}
  .fc {{ padding-left:10px; }}
  .fc .d {{ font-size:.6rem; letter-spacing:.08em; }}
  .fc .v {{ font-size:2.5rem; }}
  .kpi {{ grid-template-columns:1fr 1fr !important; gap:14px !important; }}
  .kpi .v {{ font-size:2rem; }}
  .stamp {{ font-size:2.2rem; padding:4px 16px; border-width:4px; }}
  .verdict {{ grid-template-columns:1fr; gap:14px; justify-items:center; text-align:center; }}
  .vs {{ grid-template-columns:1fr 44px 1fr; }}
  .vs .site {{ font-size:1.7rem !important; }}
  .vs .x {{ font-size:1.6rem; }}
  .row {{ grid-template-columns:1fr 84px 1fr; gap:8px; }}
  .row .lab {{ font-size:.6rem; letter-spacing:.08em; }}
  .stTabs [data-baseweb="tab"] {{ padding:12px 12px !important; font-size:.72rem; letter-spacing:.08em; }}
  .stButton > button, .stDownloadButton > button {{ min-height:48px; padding:.8rem 1rem; letter-spacing:.12em; width:100%; }}
  [data-testid="stSegmentedControl"] button, [data-testid="stPills"] button {{ min-height:42px; }}
  .modebar-container {{ display:none !important; }}
  .score {{ font-size:1.8rem; }}
  .cig {{ font-size:1.2rem; }}
  .hint {{ letter-spacing:.06em; }}
}}
/* 觸控裝置沒有滑鼠移上去的效果：避免點一下卡片就「浮起來」 */
@media (hover: none) {{
  .panel:hover {{ transform:none; box-shadow:none; border-color:var(--line); }}
  .stButton > button:hover {{ background:transparent; color:var(--acc); box-shadow:none; transform:none; }}
  .stButton > button[kind="primary"]:hover {{ background:var(--acc); color:#07080b; }}
}}
</style>
""", unsafe_allow_html=True)


# ---------- 資料 ----------
@st.cache_data(show_spinner="LOADING DATA ...")
def get_data(source, mtime=None):  # mtime：檔案更新後自動重新讀取
    return clean(load_csv(source))


@st.cache_data(ttl=600, show_spinner=False)
def get_live(api_key, slot):
    """即時資料：每 10 分鐘最多抓一次（slot 換了就重抓）。"""
    return fetcher.fetch_live(api_key), datetime.now().strftime("%m/%d %H:%M")


@st.cache_resource(show_spinner=False)
def get_syncer(api_key):
    """背景下載器：整個網站只開一個，所有使用者共用；先補齊近一年，之後每小時更新。"""
    return fetcher.Syncer(api_key)


@st.fragment(run_every=3)
def sync_panel(syncer):
    """每 3 秒更新下載進度；新資料存檔後自動（或按一下）套用到畫面。"""
    s = syncer.status
    if s["running"] and s["total"]:
        st.progress(min(s["done"] / s["total"], 1.0),
                    text=f"背景下載中… {s['done']}/{s['total']} 天（可以照常使用）")
    elif s["running"]:
        st.caption("◌ 正在連線環境部…")
    elif s["error"]:
        st.warning(f"自動更新失敗：{s['error']}（5 分鐘後自動重試）")
    elif s["finished_at"]:
        st.caption(f"✓ 歷史資料同步完成 · {s['finished_at']} · 近 {fetcher.history_days()} 天")
    mt = fetcher.HISTORY_CSV.stat().st_mtime if fetcher.HISTORY_CSV.exists() else None
    if mt and mt != st.session_state.get("data_mtime"):
        if st.session_state.get("few_days", True) or not st.session_state.get("on_history") or not s["running"]:
            st.rerun(scope="app")  # 還在用範例/離線資料、資料很少、或整輪下載完成：直接顯示新資料
        elif st.button("⟳ 套用新下載的資料", width="stretch", key="apply_new"):
            st.rerun(scope="app")


def live_row(live, site):
    """取得某測站的即時資料（數值已轉成數字），沒有則回傳 None。"""
    if live is None or "sitename" not in live.columns:
        return None
    r = live[live["sitename"] == site]
    if r.empty:
        return None
    r = r.iloc[0]
    num = lambda k: pd.to_numeric(r.get(k), errors="coerce")
    aqi = num("aqi")
    if pd.isna(aqi):
        return None
    return {"aqi": float(aqi), "pm25": num("pm2.5"), "pm10": num("pm10"), "o3": num("o3"), "no2": num("no2"),
            "co": num("co"), "so2": num("so2"), "time": str(r.get("publishtime", ""))}


@st.cache_data(show_spinner="RUNNING FORECAST MODEL ...")
def get_forecast(df, site):
    return train_and_forecast(df, site)


def secure_origin():
    """瀏覽器只允許 https 或 localhost 網址使用定位。回傳 (是否可定位, 目前網址)。"""
    try:
        url = st.context.url or ""
    except Exception:
        return True, ""
    from urllib.parse import urlparse
    u = urlparse(url)
    return (u.scheme == "https" or u.hostname in ("localhost", "127.0.0.1")), url


def auto_locate(df):
    """定位流程：先問使用者同意 → 再請瀏覽器取得裝置位置 → 找最近測站。狀態存在 session_state["loc"]。
    status：ask（尚未詢問）/ pending（等待瀏覽器）/ done / declined（使用者選手動）/ failed"""
    all_sites = sorted(df["site"].unique())
    default = "中山" if "中山" in all_sites else all_sites[0]
    loc = st.session_state.setdefault("loc", {"status": "ask", "key": 0, "default": default})
    if "site" not in st.session_state:
        st.session_state["site"] = default
    if loc["status"] != "pending":
        return
    if get_geolocation is None:
        loc.update(status="failed", msg="缺少 streamlit-js-eval 套件，請執行 pip install -r requirements.txt")
        return
    geo = get_geolocation(component_key=f"geo_{loc['key']}")
    if geo is None:
        return  # 瀏覽器正在跳出權限詢問，等使用者回應
    if "coords" in geo:
        lat, lon = geo["coords"]["latitude"], geo["coords"]["longitude"]
        acc = geo["coords"].get("accuracy") or 0
        near, dist = locator.nearest_station(df, lat, lon)
        if near is None:
            loc.update(status="failed", msg="資料沒有測站座標，請手動選擇")
            return
        st.session_state["site"] = near
        st.session_state["county"] = "全部"
        loc.update(status="done", near=near, dist=dist, acc=acc)
        st.session_state["located_toast"] = True
        return
    code = (geo.get("error") or {}).get("code")
    ok, url = secure_origin()
    if not ok:
        msg = "這個網址不允許定位，請改用 http://localhost:8501 開啟"
    elif code == 1:
        msg = "你沒有允許定位。可點網址列左邊的圖示，把「位置」改成允許後再按「使用我的位置」"
    else:
        msg = "裝置暫時無法取得位置（請確認 Windows 設定 → 隱私權 → 位置 已開啟）"
    loc.update(status="failed", msg=msg)


from contextlib import contextmanager


@contextmanager
def safe(container, name):
    """某個功能出錯時只在該處顯示錯誤，不會讓其他功能跟著消失。"""
    with container:
        try:
            yield
        except Exception as e:  # st.rerun() 等控制流程是 BaseException，不會被攔下
            st.error(f"「{name}」暫時無法顯示：{type(e).__name__}: {e}")


def request_location():
    loc = st.session_state["loc"]
    st.session_state["loc"] = {"status": "pending", "key": loc["key"] + 1, "default": loc["default"]}


def decline_location():
    st.session_state["loc"]["status"] = "declined"


@st.cache_data(show_spinner=False)
def make_card(*args):
    return fun.share_card(*args)


def default_file():
    if fetcher.HISTORY_CSV.exists():  # 自動抓取累積的資料庫優先
        return fetcher.HISTORY_CSV, False
    if OFFLINE_CSV.exists():  # 沒有金鑰的電腦（例如老師）用隨附的離線資料
        return OFFLINE_CSV, False
    real = [p for p in sorted(DATA_DIR.glob("*.csv")) if p not in (SAMPLE_CSV, OFFLINE_CSV)]
    if real:
        return real[0], False
    if not SAMPLE_CSV.exists():
        import make_sample_data
        make_sample_data.main()
    return SAMPLE_CSV, True


def _jump_from_chart():
    """排名圖被點擊時，把點到的測站設成目前測站。"""
    sel = st.session_state.get("rank_chart")
    pts = sel.get("selection", {}).get("points", []) if sel else []
    if pts:
        st.session_state["site"] = pts[0]["y"]
        st.session_state["county"] = "全部"
        st.session_state["jumped"] = pts[0]["y"]


with st.sidebar:
    st.markdown("### 01 / DATA SOURCE")
    live = None
    # 記下這次讀取時資料庫的版本；背景下載存了新檔後，sync_panel 會發現版本不同而更新畫面
    st.session_state["data_mtime"] = fetcher.HISTORY_CSV.stat().st_mtime if fetcher.HISTORY_CSV.exists() else None
    api_key, key_src = fetcher.key_source()
    cloud = key_src == "secrets"  # 部署在 Streamlit Cloud：金鑰放在 Secrets，不讓訪客更改
    if api_key:
        syncer = get_syncer(api_key)
        try:
            live, fetched_at = get_live(api_key, datetime.now().strftime("%Y%m%d%H") + str(datetime.now().minute // 10))
            st.markdown(f'<div class="hint" style="color:{ACCENT}"><span class="live"></span>LIVE · 環境部即時資料 · {fetched_at}</div>',
                        unsafe_allow_html=True)
        except fetcher.FetchError as e:
            st.warning(f"即時資料抓取失敗：{e}。先顯示存在{'伺服器' if cloud else '電腦'}裡的資料。")
        sync_panel(syncer)
        if st.button("⟳ 立即更新", width="stretch"):
            get_live.clear()
            syncer.kick()
            st.rerun()
        with st.expander("更新紀錄與設定"):
            _hd = fetcher.history_days()
            st.caption(f"已有近 {_hd} 天資料" + ("（已滿一年，之後只補新的）。" if _hd >= fetcher.KEEP_DAYS - 1
                                              else "，背景會自動下載到滿一年。"))
            for m in syncer.status["msgs"]:
                st.caption(m)
            if cloud:
                st.caption("雲端版：網站開著時每小時自動更新，金鑰由網站管理者設定。")
            else:
                st.caption("網頁開著時每小時自動更新。想要網頁沒開也每天更新，可加入 Windows 工作排程器：")
                t = st.time_input("每天幾點更新", value=datetime.strptime("07:00", "%H:%M").time(), step=1800)
                if st.button("設定每日自動更新", width="stretch"):
                    ok_, msg_ = fetcher.install_daily_task(t.strftime("%H:%M"))
                    (st.success if ok_ else st.warning)(msg_)
                k2 = st.text_input("更換 API 金鑰", type="password", key="key_change")
                if st.button("儲存新金鑰", width="stretch", disabled=not k2):
                    fetcher.save_api_key(k2)
                    get_live.clear()
                    st.rerun()
    elif str(Path(__file__).resolve()).startswith("/mount/src"):
        # 在 Streamlit Cloud 上但管理者還沒設定 Secrets：不讓訪客自己輸入金鑰
        offline_box = st.empty()
        st.caption("網站管理者尚未設定 API 金鑰（Streamlit Cloud → Settings → Secrets），目前顯示離線資料。")
    else:
        has_offline = fetcher.HISTORY_CSV.exists() or OFFLINE_CSV.exists()
        offline_box = st.empty()  # 讀完資料後再填入「離線資料 · 更新至某日」
        # 有離線資料時，金鑰設定收進摺疊區，不打擾使用者
        key_area = st.expander("設定 API 金鑰（改用即時資料）") if has_offline else st.container()
        with key_area:
            st.markdown('<div class="hint">設定環境部 API 金鑰後，每次開啟都會自動抓最新資料。</div>',
                        unsafe_allow_html=True)
            st.link_button("① 免費申請金鑰", "https://data.moenv.gov.tw", width="stretch")
            new_key = st.text_input("② 貼上 API 金鑰", type="password")
            if st.button("③ 儲存並開始抓資料", type="primary", width="stretch", disabled=not new_key):
                fetcher.save_api_key(new_key)
                st.rerun()

    with st.expander("進階：手動匯入 CSV（備用）"):
        uploaded = st.file_uploader("上傳 AQI 歷史資料 CSV", type="csv",
                                    help="只有在無法使用 API 時才需要。來源：data.gov.tw/dataset/151824")
    if uploaded is not None:
        tmp = DATA_DIR / f"_upload_{uploaded.name}"
        tmp.write_bytes(uploaded.getvalue())
        src, is_sample = str(tmp), False
    else:
        p, is_sample = default_file()
        src = str(p)
    st.session_state["on_history"] = Path(src) == fetcher.HISTORY_CSV
    try:
        df, report = get_data(src, Path(src).stat().st_mtime)
    except ValueError as e:
        st.error(f"資料讀取失敗：{e}")
        st.stop()
    st.caption(Path(src).name.replace("_upload_", ""))
    if is_sample:
        st.warning("目前為模擬範例資料。設定 API 金鑰後會自動換成真實資料。")
    elif live is None and "offline_box" in locals():
        offline_box.markdown(f'<div class="hint" style="color:#ffe03d">◌ 離線資料 · 環境部資料更新至 {df["date"].max():%Y/%m/%d}'
                             f' · 共 {(df["date"].max() - df["date"].min()).days + 1} 天</div>', unsafe_allow_html=True)

    st.markdown("### 02 / STATION")
    auto_locate(df)
    loc = st.session_state["loc"]
    if loc["status"] == "pending":
        st.markdown('<div class="hint"><span class="live"></span>LOCATING… 請在瀏覽器跳出的視窗按「允許」</div>',
                    unsafe_allow_html=True)
    elif loc["status"] == "done":
        acc_txt = f" · 誤差約 {loc['acc'] / 1000:.1f} km" if loc.get("acc", 0) > 1000 else ""
        st.markdown(f'<div class="hint" style="color:{ACCENT}">◉ 離你最近：{loc["near"]}（{loc["dist"]:.1f} km{acc_txt}）</div>',
                    unsafe_allow_html=True)
    elif loc["status"] == "failed":
        st.markdown(f'<div class="hint" style="color:#ff9a3d">◌ {loc.get("msg", "定位失敗")}</div>', unsafe_allow_html=True)
    st.button("⌖ 使用我的位置", width="stretch", on_click=request_location)
    counties = sorted(df["county"].dropna().unique()) if "county" in df.columns else []
    county = st.selectbox("縣市", ["全部"] + counties, key="county") if counties else "全部"
    pool = df if county == "全部" else df[df["county"] == county]
    site_options = sorted(pool["site"].unique())
    if st.session_state.get("site") not in site_options:
        st.session_state["site"] = site_options[0]  # 換縣市後，原本的測站不在清單裡
    site = st.selectbox("測站", site_options, key="site")
    st.markdown('<div class="hint">TIP：在「排名」分頁直接點長條，就能瞬間切換測站</div>', unsafe_allow_html=True)

    st.markdown("### 03 / PIPELINE")
    with st.expander("資料清理報告"):
        for k, v in report.items():
            st.write(f"**{k}**：{v}")
    share_slot = st.container()  # 分享卡下載按鈕（等預測完成後再放進來）


def gauge_html(aqi, date_str, size=300, cls="arc"):
    c = neon(aqi)
    r = 120
    circ = 754
    off = circ * (1 - min(aqi / 300, 1))
    scale = size / 300
    return f"""<div class="gauge" style="width:{size}px;height:{size}px">
    <svg viewBox="0 0 300 300"><circle cx="150" cy="150" r="{r}" fill="none" stroke="#161922" stroke-width="14"/>
      <circle cx="150" cy="150" r="138" fill="none" stroke="#161922" stroke-width="1" stroke-dasharray="2 6"/>
      <circle class="{cls}" cx="150" cy="150" r="{r}" fill="none" stroke="{c}" stroke-width="14" stroke-linecap="round"
        stroke-dasharray="{circ}" stroke-dashoffset="{off:.0f}" style="filter:drop-shadow(0 0 10px {c})"/></svg>
    <div class="num"><span class="tag">AQI</span><b style="color:{c};text-shadow:0 0 30px {c}66;font-size:{6.2 * scale:.1f}rem">{aqi:.0f}</b>
      <span class="tag">{date_str}</span></div></div>""".replace("\n", " ")


def neon(v):
    return NEON[aqi_level(v)[0]]


def fig_style(fig, h=380):
    fig.update_layout(template="plotly_dark", height=h, margin=dict(l=8, r=8, t=50, b=8),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(family="JetBrains Mono, Consolas, monospace", color="#8b90a0", size=11),
                      legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0, title_text=""),
                      hoverlabel=dict(bgcolor="#0f1117", bordercolor=ACCENT, font_family="JetBrains Mono"))
    fig.update_xaxes(showgrid=False, linecolor="#1d212b", zeroline=False)
    fig.update_yaxes(gridcolor="#151820", zeroline=False)
    if MOBILE:  # 手機：圖表矮一點、字小一點，手指滑動是捲動網頁而不是拖曳縮放圖表
        fig.update_layout(height=min(h, 360), dragmode=False, font_size=10, title_font_size=12,
                          margin=dict(l=4, r=4, t=46, b=4))
    return fig


def glow_line(fig, x, y, color, name, width=2.5, fill=False):
    """霓虹發光效果：底下疊兩條半透明粗線。"""
    for w, a in [(width * 5, .08), (width * 2.5, .18)]:
        fig.add_scatter(x=x, y=y, mode="lines", line=dict(color=color, width=w, shape="spline"),
                        opacity=a, hoverinfo="skip", showlegend=False)
    fig.add_scatter(x=x, y=y, mode="lines", name=name, line=dict(color=color, width=width, shape="spline"),
                    fill="tozeroy" if fill else None,
                    fillcolor=f"rgba({int(color[1:3],16)},{int(color[3:5],16)},{int(color[5:7],16)},.07)")


# ---------- 頂部 ----------
latest = df["date"].max()
st.markdown(f"""<div class="topbar">
  <div class="brand">AIR<span>/</span>SCOPE<small>TAIWAN AIR QUALITY TERMINAL ／ 台灣空品監測終端</small></div>
  <div class="meta"><span class="live"></span>DATA THROUGH {latest:%Y.%m.%d}<br>
  {df['site'].nunique():02d} STATIONS · {len(df):,} DAILY RECORDS · RF FORECAST</div></div>""",
            unsafe_allow_html=True)

if st.session_state["loc"]["status"] == "ask":
    ok_origin, cur_url = secure_origin()
    st.markdown(f'''<div class="panel" style="margin-bottom:18px"><div class="tag">LOCATION ACCESS ／ 位置權限</div>
      <div class="site" style="font-size:1.8rem;margin:8px 0">要使用你裝置的位置，找出離你最近的測站嗎？</div>
      <div class="advice">按「允許」後，瀏覽器會再跳出視窗詢問權限。位置只用來計算距離，不會儲存或上傳。</div></div>''',
                unsafe_allow_html=True)
    if not ok_origin:
        st.warning(f"目前網址 {cur_url} 不是 localhost，瀏覽器會封鎖定位。請改用 http://localhost:8501 開啟。")
    ca, cb, _ = st.columns([1, 1, 2])
    ca.button("◉ 允許，使用我的位置", type="primary", width="stretch", on_click=request_location)
    cb.button("不用，我自己選測站", width="stretch", on_click=decline_location)

if st.session_state.pop("located_toast", None):
    _l = st.session_state["loc"]
    st.toast(f"已定位：離你最近的是 {_l['near']} 測站（{_l['dist']:.1f} km）", icon=":material/my_location:")
if st.session_state.pop("jumped", None):
    st.toast(f"已切換到 {site} 測站", icon=":material/my_location:")

# ---------- 主視覺：測站現況 ----------
sdf = df[df["site"] == site].sort_values("date")
last = sdf.iloc[-1].copy()
lv = live_row(live, site)  # 有即時資料就顯示這一小時的數值，而不是日平均
if lv:
    for k in ["aqi", *POLLUTANTS]:
        if k in lv and pd.notna(lv[k]):
            last[k] = lv[k]
lname, _, advice = aqi_level(last["aqi"])
c = NEON[lname]
bars = ""
for p in [p for p in POLLUTANTS if p in sdf.columns][:4]:
    v = last[p]
    pct = 0 if pd.isna(v) else min(v / PMAX[p] * 100, 100)
    bars += (f'<div class="bar"><div class="k">{PNAME[p]}</div><div class="v">{"—" if pd.isna(v) else f"{v:.1f}"}</div>'
             f'<div class="t"><i style="width:{pct:.0f}%;background:{c};box-shadow:0 0 10px {c}"></i></div></div>')

last_date_str = f"LIVE {pd.to_datetime(lv['time']):%m.%d %H:%M}" if lv and lv["time"] else f"{last['date']:%Y.%m.%d}"
st.markdown(f"""<div class="panel"><div class="hero">
  {gauge_html(last["aqi"], last_date_str)}
  <div>
    <div class="tag">{"◉ NEAREST TO YOU · " if st.session_state["loc"].get("near") == site else ""}STATION{' · ' + str(last['county']) if 'county' in last and pd.notna(last['county']) else ''}</div>
    <div class="site">{site}</div>
    <div class="lvl" style="color:{c}">■ {EN[lname]} ／ {lname}</div>
    <div class="advice">{advice}</div>
    <div class="bars">{bars}</div>
  </div></div></div>""", unsafe_allow_html=True)

st.write("")

# ---------- 資料不足提示（不隱藏任何功能，只說明原因） ----------
n_days = sdf["date"].nunique()
st.session_state["few_days"] = n_days < 35
if n_days < 35:
    st.markdown(f'''<div class="panel" style="border-color:#ff9a3d55;margin-bottom:14px"><div class="tag" style="color:#ff9a3d">DATA WARMING UP ／ 歷史資料不足</div>
      <div class="advice" style="margin-top:6px">{site} 目前只有 <b>{n_days} 天</b>資料。未來預測至少需要 35 天，趨勢、日曆、時光機也會比較空。
      下方所有功能都還在，資料補齊後就會完整顯示。</div></div>''', unsafe_allow_html=True)
    if api_key:
        st.caption("背景正在下載近一年資料（進度在左側欄 01 / DATA SOURCE），新資料一到畫面就會自動更新，不用重新整理。")
    else:
        st.caption("設定環境部 API 金鑰後即可自動下載歷史資料（左側欄 01 / DATA SOURCE）。")

# ---------- 預測 ----------
try:
    hist, preds, mae, base = get_forecast(df, site)
    left, right = st.columns([1, 1.5])
    with left:
        html = '<div class="panel"><div class="tag" style="margin-bottom:16px">72H FORECAST ／ 未來三天預測</div><div style="display:grid;grid-template-columns:repeat(3,1fr)">'
        prev = float(sdf["aqi"].iloc[-1])  # 和「最近一天的日平均」比較，單位一致
        for d, v in preds.items():
            n = aqi_level(v)[0]
            arrow = "▲" if v > prev + 0.5 else "▼" if v < prev - 0.5 else "■"
            html += (f'<div class="fc"><div class="d">{d:%m.%d} {"MON TUE WED THU FRI SAT SUN".split()[d.weekday()]}</div>'
                     f'<div class="v" style="color:{NEON[n]}">{v:.0f}</div><div class="s" style="color:{NEON[n]}">{EN[n]}</div>'
                     f'<div class="delta">{arrow} {v - prev:+.0f}</div></div>')
            prev = v
        html += (f'</div><div class="tag" style="margin-top:18px;letter-spacing:.12em">MODEL MAE {mae} · BASELINE {base}</div></div>')
        st.markdown(html, unsafe_allow_html=True)
    with right:
        fig = go.Figure()
        glow_line(fig, hist.index, hist.values, "#7c8cff", "歷史 60 天", fill=True)
        px_ = [hist.index[-1], *preds.index]
        py_ = [hist.values[-1], *preds.values]
        glow_line(fig, px_, py_, ACCENT, "預測", width=3)
        fig.add_scatter(x=preds.index, y=preds.values, mode="markers", showlegend=False,
                        marker=dict(size=9, color=ACCENT, line=dict(color="#07080b", width=2)))
        fig.add_vline(x=hist.index[-1], line=dict(color="#2a2f3a", dash="dot"))
        st.plotly_chart(fig_style(fig, 260), width="stretch")
    with share_slot:
        st.markdown("### 04 / SHARE")
        y_pm = sdf[sdf["date"].dt.year == sdf["date"].dt.year.max()]
        cig_year = fun.cigarettes(y_pm["pm25"]) if "pm25" in sdf.columns else 0
        card_png = make_card(site, last_date_str, float(last["aqi"]), EN[lname], lname, c, preds, cig_year)
        st.download_button("⇩ 下載分享卡", card_png, file_name=f"airscope_{site}.png", mime="image/png",
                           width="stretch")
        with st.popover("預覽分享卡", width="stretch"):
            st.image(card_png)
except ValueError as e:
    st.info(str(e))

# ---------- MISSION CONTROL：出門指數掃描 ----------
def scan_html(word, col, act, site_, msg, risk):
    return (f'<div class="panel"><div class="verdict"><span class="stamp" style="color:{col};text-shadow:0 0 18px {col}">{word}</span>'
            f'<div><div class="tag">MISSION: {act} @ {site_}</div><div class="site" style="font-size:2rem;margin:8px 0">{msg}</div>'
            f'<div class="hint">RISK SCORE {risk:.0f} = 預測 AQI × 活動強度 {ACTIVITIES[act]}</div></div></div></div>')


ACTIVITIES = {"慢跑": 1.0, "騎單車": 0.9, "散步": 0.7, "野餐": 0.8, "帶小孩出門": 1.2}
st.markdown('<div class="tag" style="margin:30px 0 10px">MISSION CONTROL ／ 今天適合出門嗎？</div>', unsafe_allow_html=True)
mc1, mc2 = st.columns([2.2, 1])
with mc1:
    act = st.segmented_control("選擇活動", list(ACTIVITIES), default="慢跑", label_visibility="collapsed")
with mc2:
    scan = st.button("▶ 開始掃描", type="primary", width="stretch")
mc_box = st.empty()
if scan and act:
    mc_box.markdown('<div class="panel" style="text-align:center"><div class="radar"></div>'
                    f'<div class="tag">SCANNING {site} ... ANALYZING 72H FORECAST</div></div>', unsafe_allow_html=True)
    time.sleep(1.4)
    try:
        _, fpreds, _, _ = get_forecast(df, site)
        nxt = float(fpreds.iloc[0])
    except ValueError:
        nxt = float(last["aqi"])
    risk = nxt * ACTIVITIES[act]  # 越劇烈或族群越敏感，權重越高
    if risk <= 60:
        word, col, msg = "GO", NEON["良好"], f"明天預測 AQI {nxt:.0f}，空氣不錯，放心去{act}吧！"
    elif risk <= 100:
        word, col, msg = "CAUTION", NEON["普通"], f"明天預測 AQI {nxt:.0f}，可以{act}，但敏感族群建議縮短時間。"
    else:
        word, col, msg = "ABORT", NEON["對所有族群不健康"], f"明天預測 AQI {nxt:.0f}，不建議{act}，改成室內活動比較好。"
    st.session_state["scan_result"] = (site, act, word, col, msg, risk)
    mc_box.markdown(scan_html(word, col, act, site, msg, risk), unsafe_allow_html=True)
    st.toast(f"掃描完成：{word}", icon=":material/radar:")
    if word == "GO":
        st.balloons()
elif st.session_state.get("scan_result", (None, None))[:2] == (site, act):
    _r = st.session_state["scan_result"]  # 切換分頁後保留上次掃描結果
    mc_box.markdown(scan_html(_r[2], _r[3], _r[1], _r[0], _r[4], _r[5]), unsafe_allow_html=True)
else:
    mc_box.markdown('<div class="panel hint" style="text-align:center;padding:30px">選一個活動，按下「開始掃描」，AI 幫你判斷明天適不適合出門</div>',
                    unsafe_allow_html=True)

# ---------- VISUAL LAB 視覺實驗室 ----------
st.markdown('<div class="tag" style="margin:34px 0 10px">VISUAL LAB ／ 視覺實驗室</div>', unsafe_allow_html=True)
lab = st.segmented_control("視覺效果", ["3D 全台地圖", "擴散動畫", "空氣粒子", "空污年輪"], default="3D 全台地圖",
                           label_visibility="collapsed", key="lab") or "3D 全台地圖"
with safe(st.container(key="labbox"), lab):
    if lab == "3D 全台地圖":
        viz.map3d(df, live, site, NEON, aqi_level)
    elif lab == "擴散動畫":
        viz.spread_animation(df, NEON)
    elif lab == "空氣粒子":
        viz.particles(sdf, last, site, NEON, aqi_level)
    else:
        viz.ring(sdf, site, NEON, aqi_level, fig_style)

# ---------- 分析分頁 ----------
st.write("")
t1, t_cal, t_tm, t_vs, t_cig, t_snd, t_game, t2, t3, t4 = st.tabs(
    ["TREND 趨勢", "CALENDAR 日曆", "TIME MACHINE 時光機", "VS 對戰", "LUNGS 吸菸換算", "SOUND 空氣之聲",
     "GAME 猜猜看", "RANKING 排名", "ALERT 超標", "CORRELATION 污染物"],
    key="main_tabs", on_change="rerun")  # 用 key 記住目前分頁，按按鈕後不會跳回第一頁

with safe(t1, "趨勢"):
    scope = st.radio("範圍", [site, "全部測站平均"], horizontal=True, label_visibility="collapsed")
    trend = analyzer.monthly_trend(df, None if scope == "全部測站平均" else site)
    ymax = max(trend.max() * 1.2, 60)
    fig = go.Figure()
    lower = 0
    for upper, name, _, _ in AQI_LEVELS:
        if lower >= ymax:
            break
        fig.add_hrect(y0=lower, y1=min(upper, ymax), fillcolor=NEON[name], opacity=.05, line_width=0, layer="below")
        if upper < ymax:
            fig.add_hline(y=upper, line=dict(color=NEON[name], width=1, dash="dot"), opacity=.35,
                          annotation_text=EN[name], annotation_position="top right",
                          annotation_font=dict(color=NEON[name], size=10))
        lower = upper
    glow_line(fig, trend.index, trend.values, ACCENT, "月平均 AQI", width=3, fill=True)
    fig.add_scatter(x=trend.index, y=trend.values, mode="markers", showlegend=False,
                    marker=dict(size=7, color=[neon(v) for v in trend.values], line=dict(color="#07080b", width=2)))
    fig.update_yaxes(range=[0, ymax])
    st.plotly_chart(fig_style(fig, 430), width="stretch")

    dist = analyzer.level_distribution(df, site).reindex([l[1] for l in AQI_LEVELS]).dropna()
    total = dist.sum()
    good = int(dist.get("良好", 0))
    bad = int(dist.drop(["良好", "普通"], errors="ignore").sum())
    seg = "".join(f'<i title="{k} {int(v)}天" style="flex:{v};background:{NEON[k]};box-shadow:0 0 12px {NEON[k]}88"></i>'
                  for k, v in dist.items())
    st.markdown(f"""<div class="panel"><div class="tag">{site} · DAYS BY LEVEL ／ 等級天數分布</div>
      <div style="display:flex;gap:3px;height:14px;margin:16px 0 22px">{seg}</div>
      <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:20px" class="kpi">
        <div><div class="tag">GOOD DAYS</div><div class="v" style="color:{NEON['良好']}">{good}</div><div class="s">良好天數 · {good / total * 100:.0f}%</div></div>
        <div><div class="tag">UNHEALTHY DAYS</div><div class="v" style="color:{NEON['對所有族群不健康']}">{bad}</div><div class="s">AQI &gt; 100 · {bad / total * 100:.1f}%</div></div>
        <div><div class="tag">WORST MONTH</div><div class="v" style="color:#fff">{trend.idxmax():%Y.%m}</div><div class="s">月均 AQI {trend.max():.0f}</div></div>
      </div></div>""", unsafe_allow_html=True)

with safe(t_cal, "日曆"):
    years = sorted(sdf["date"].dt.year.unique())
    yr = st.pills("年份", years, default=years[-1], label_visibility="collapsed") or years[-1]
    y = sdf[sdf["date"].dt.year == yr].set_index("date")["aqi"]
    full = pd.Series(index=pd.date_range(f"{yr}-01-01", f"{yr}-12-31"), dtype=float)
    full.update(y)
    first_monday = full.index[0] - pd.Timedelta(days=full.index[0].weekday())
    week = ((full.index - first_monday).days // 7).to_numpy()
    wd = full.index.weekday.to_numpy()
    grid = np.full((7, week.max() + 1), np.nan)
    text = np.full((7, week.max() + 1), "", dtype=object)
    for w_, d_, dt_, v_ in zip(week, wd, full.index, full.values):
        grid[d_, w_] = v_
        text[d_, w_] = f"{dt_:%Y-%m-%d}（{'一二三四五六日'[d_]}）<br>AQI {v_:.0f}" if not np.isnan(v_) else f"{dt_:%Y-%m-%d} 無資料"
    scale = [[0, NEON["良好"]], [50 / 200, NEON["良好"]], [51 / 200, NEON["普通"]], [100 / 200, NEON["普通"]],
             [101 / 200, NEON["對敏感族群不健康"]], [150 / 200, NEON["對敏感族群不健康"]], [151 / 200, NEON["對所有族群不健康"]],
             [1, NEON["對所有族群不健康"]]]
    fig = go.Figure(go.Heatmap(z=grid, text=text, hovertemplate="%{text}<extra></extra>", colorscale=scale,
                               zmin=0, zmax=200, xgap=3, ygap=3, showscale=False))
    month_pos = [((pd.Timestamp(f"{yr}-{m:02d}-01") - first_monday).days // 7) for m in range(1, 13)]
    fig.update_xaxes(tickvals=month_pos, ticktext=[f"{m}月" for m in range(1, 13)], showgrid=False)
    fig.update_yaxes(tickvals=list(range(7)), ticktext=list("一二三四五六日"), autorange="reversed", showgrid=False)
    st.plotly_chart(fig_style(fig, 270).update_layout(title=f"{site} · {yr} 每日空品日曆（" + ("點一下" if MOBILE else "滑鼠移上去") + "看每一天）"),
                    width="stretch")
    worst = y.nlargest(3)
    st.markdown('<div class="hint">最糟的三天：' + "、".join(f"{d:%m/%d}（AQI {v:.0f}）" for d, v in worst.items()) + "</div>",
                unsafe_allow_html=True)

with safe(t_tm, "時光機"):
    st.markdown('<div class="hint">拖曳時間軸回到任何一天，或按 PLAY 看最近 60 天的空氣變化動畫</div>', unsafe_allow_html=True)
    days = list(sdf["date"].dt.date)
    tc1, tc2 = st.columns([4, 1])
    with tc1:
        pick = st.select_slider("日期", options=days, value=days[-1], format_func=lambda d: d.strftime("%Y.%m.%d"),
                                label_visibility="collapsed")
    with tc2:
        play = st.button("▶ PLAY", width="stretch")
    tm_box = st.empty()

    def tm_frame(d):
        row = sdf[sdf["date"].dt.date == d].iloc[0]
        n = aqi_level(row["aqi"])[0]
        tm_box.markdown(f'<div class="panel"><div class="hero" style="grid-template-columns:240px 1fr">'
                        f'{gauge_html(row["aqi"], d.strftime("%Y.%m.%d"), 240, "")}'
                        f'<div><div class="tag">TIME TRAVEL ／ {site}</div><div class="site" style="font-size:3.4rem">{d:%Y.%m.%d}</div>'
                        f'<div class="lvl" style="color:{NEON[n]}">■ {EN[n]} ／ {n}</div>'
                        f'<div class="advice">那天是星期{"一二三四五六日"[d.weekday()]}，AQI {row["aqi"]:.0f}</div></div></div></div>',
                        unsafe_allow_html=True)

    if play:
        for d in days[-60:]:
            tm_frame(d)
            time.sleep(0.06)
    else:
        tm_frame(pick)

with safe(t_vs, "對戰"):
    all_sites = sorted(df["site"].unique())
    v1, v2, v3 = st.columns([2, 2, 1])
    with v1:
        a = st.selectbox("PLAYER 1", all_sites, index=all_sites.index(site))
    with v2:
        b = st.selectbox("PLAYER 2", all_sites, index=(all_sites.index(site) + 1) % len(all_sites))
    with v3:
        st.write("")
        fight = st.button("⚔ FIGHT", type="primary", width="stretch")
    if fight:
        if a == b:
            st.warning("同一個測站不能跟自己對戰！")
        else:
            def stats(x):
                d = df[df["site"] == x]["aqi"]
                return {"平均 AQI": d.mean(), "最高 AQI": d.max(), "超標天數": (d > 100).sum(),
                        "良好比例 %": (d <= 50).mean() * 100}
            sa, sb = stats(a), stats(b)
            score_a = score_b = 0
            rows = ""
            for k in sa:
                better_low = k != "良好比例 %"
                wa = sa[k] < sb[k] if better_low else sa[k] > sb[k]
                score_a += wa
                score_b += (not wa) and sa[k] != sb[k]
                m = max(sa[k], sb[k]) or 1
                ca = ACCENT if wa else "#3b404c"
                cb = ACCENT if not wa else "#3b404c"
                rows += (f'<div class="row"><div style="text-align:right">{sa[k]:.0f}'
                         f'<div class="track l"><i style="width:{sa[k] / m * 100:.0f}%;background:{ca};box-shadow:0 0 10px {ca}"></i></div></div>'
                         f'<div class="lab">{k}</div>'
                         f'<div>{sb[k]:.0f}<div class="track r"><i style="width:{sb[k] / m * 100:.0f}%;background:{cb};box-shadow:0 0 10px {cb}"></i></div></div></div>')
            win = a if score_a > score_b else b if score_b > score_a else None
            st.markdown(f'<div class="panel"><div class="vs"><div><div class="site" style="font-size:3rem">{a}</div>'
                        f'<div class="tag" style="margin-top:10px">SCORE {score_a}</div></div><div class="x">VS</div>'
                        f'<div><div class="site" style="font-size:3rem">{b}</div><div class="tag" style="margin-top:10px">SCORE {score_b}</div></div></div>'
                        f'{rows}<div style="text-align:center;margin-top:18px">'
                        f'<span class="winner">{"WINNER ／ " + win + " 空氣比較好" if win else "DRAW ／ 平手"}</span></div></div>',
                        unsafe_allow_html=True)
            st.toast(f"對戰結束：{win or '平手'}", icon=":material/trophy:")
    else:
        st.markdown('<div class="panel hint" style="text-align:center;padding:30px">選兩個測站，按 FIGHT，比比看誰的空氣比較好</div>',
                    unsafe_allow_html=True)

with safe(t_cig, "吸菸換算"):
    if "pm25" not in sdf.columns or sdf["pm25"].dropna().empty:
        st.info("這份資料沒有 PM2.5 欄位，無法換算。")
    else:
        y_pm = sdf[sdf["date"].dt.year == sdf["date"].dt.year.max()]
        cig_y = fun.cigarettes(y_pm["pm25"])
        cig_d = cig_y / max(len(y_pm), 1)
        cig_today = float(last["pm25"]) / fun.PM25_PER_CIGARETTE if pd.notna(last["pm25"]) else 0
        k1, k2, k3 = st.columns(3)
        for col_, lab, val, sub in [(k1, "TODAY", f"{cig_today:.1f}", "今天相當於抽了幾根菸"),
                                    (k2, f"YEAR {y_pm['date'].dt.year.max()}", f"{cig_y:.0f}", "這一年累積根數"),
                                    (k3, "DAILY AVG", f"{cig_d:.2f}", "平均每天")]:
            col_.markdown(f'<div class="panel kpi"><div class="tag">{lab}</div><div class="v" style="color:#ff9a3d">{val}</div>'
                          f'<div class="s">{sub}</div></div>', unsafe_allow_html=True)
        st.write("")
        if st.button("🚬 視覺化這一年的根數", key="cig_btn"):
            n = int(round(cig_y))
            icons = "".join(f'<span style="animation-delay:{i * 0.004:.3f}s">🚬</span>' for i in range(min(n, 400)))
            more = f"<div class='hint'>（只顯示前 400 根，實際 {n} 根）</div>" if n > 400 else ""
            st.markdown(f'<div class="panel"><div class="tag">{site} · 一年份</div><div class="cig">{icons}</div>{more}</div>',
                        unsafe_allow_html=True)
        st.markdown('<div class="hint" style="margin-top:12px">換算依據：Berkeley Earth 估計，每天平均 PM2.5 22 µg/m³ 對健康的影響約等於抽 1 根菸。'
                    '僅為幫助理解的概略比喻，非醫學診斷。</div>', unsafe_allow_html=True)

with safe(t_snd, "空氣之聲"):
    st.markdown('<div class="hint">把空氣品質變成音樂：每一天是一個音，空氣越差音越高；良好時聲音圓潤，不健康時會變得刺耳。</div>',
                unsafe_allow_html=True)
    span = st.segmented_control("長度", ["最近 30 天", "最近 90 天", "最近 1 年"], default="最近 90 天",
                                label_visibility="collapsed") or "最近 90 天"
    ndays = {"最近 30 天": 30, "最近 90 天": 90, "最近 1 年": 365}[span]
    seq = sdf.set_index("date")["aqi"].iloc[-ndays:]
    if st.button("♫ COMPOSE 生成音樂", type="primary", key="snd_btn"):
        st.session_state["song"] = (site, span, fun.sonify(seq.values, note_sec=0.16 if ndays <= 90 else 0.07))
    song = st.session_state.get("song")
    if song and song[:2] == (site, span):
        st.audio(song[2], format="audio/wav")
        fig = go.Figure(go.Bar(x=seq.index, y=seq.values, marker=dict(color=[neon(v) for v in seq.values], line_width=0)))
        st.plotly_chart(fig_style(fig, 220).update_layout(title=f"{site} 樂譜（{span}）", bargap=.15), width="stretch")

with safe(t_game, "猜猜看"):
    g = st.session_state.setdefault("game", {"round": 0, "score": 0, "streak": 0, "q": None, "result": None})
    if g["q"] is None:
        row = df.sample(1, random_state=random.randint(0, 10**6)).iloc[0]
        g["q"] = (row["site"], row["date"], float(row["aqi"]),
                  row["county"] if "county" in row and pd.notna(row["county"]) else "")
        g["result"] = None
    q_site, q_date, q_aqi, q_county = g["q"]
    s1, s2, s3 = st.columns(3)
    s1.markdown(f'<div class="tag">ROUND</div><div class="score">{g["round"]}</div>', unsafe_allow_html=True)
    s2.markdown(f'<div class="tag">SCORE</div><div class="score">{g["score"]}</div>', unsafe_allow_html=True)
    s3.markdown(f'<div class="tag">STREAK</div><div class="score">{"🔥" * min(g["streak"], 5) or "0"}</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="panel"><div class="tag">GUESS THE AQI ／ 猜猜那天的空氣</div>'
                f'<div class="site" style="font-size:2.6rem;margin:8px 0">{q_site} · {q_date:%Y.%m.%d}</div>'
                f'<div class="advice">{q_county or ""} · 星期{"一二三四五六日"[q_date.weekday()]} · {q_date.month} 月</div></div>',
                unsafe_allow_html=True)
    guess = st.slider("你的猜測", 0, 200, 50, key=f"guess_{g['round']}")
    b1, b2 = st.columns(2)
    if b1.button("✔ SUBMIT 送出", type="primary", width="stretch", disabled=g["result"] is not None):
        diff = abs(guess - q_aqi)
        pts = max(0, 100 - int(diff * 3))
        g["score"] += pts
        g["streak"] = g["streak"] + 1 if diff <= 10 else 0
        g["result"] = (guess, diff, pts)
        g["celebrate"] = diff <= 5
        st.rerun()  # 立刻重畫，讓上方分數同步更新
    if b2.button("↻ NEXT 下一題", width="stretch"):
        g["round"] += 1
        g["q"] = None
        st.rerun()
    if g["result"]:
        if g.pop("celebrate", False):
            st.balloons()
        guess_, diff, pts = g["result"]
        msg = "神準！" if diff <= 5 else "很接近！" if diff <= 15 else "差一點" if diff <= 30 else "差很多喔"
        st.markdown(f'<div class="panel"><div class="verdict">{gauge_html(q_aqi, "ANSWER", 180, "arc")}'
                    f'<div><div class="site" style="font-size:2.2rem">{msg} +{pts} 分</div>'
                    f'<div class="advice">你猜 {guess_}，答案是 {q_aqi:.0f}（{aqi_level(q_aqi)[0]}），差 {diff:.0f}</div></div></div></div>',
                    unsafe_allow_html=True)

with safe(t2, "排名"):
    rank = analyzer.site_ranking(df, top=100).reset_index()
    n = st.slider("顯示前幾名", 5, max(6, len(rank)), min(15, len(rank)))
    r = rank.head(n).iloc[::-1]
    colors = [neon(v) for v in r["平均AQI"]]
    fig = go.Figure(go.Bar(x=r["平均AQI"], y=r["site"], orientation="h", marker=dict(color=colors, line_width=0),
                           text=r["平均AQI"], textposition="outside", textfont=dict(color="#e8eaf0"),
                           hovertemplate="%{y}：%{x}<extra></extra>"))
    fig.update_traces(width=.55)
    fig.update_yaxes(tickfont=dict(family="Noto Sans TC", size=13, color="#e8eaf0"))
    st.markdown('<div class="hint">點一下長條，直接切換到那個測站</div>', unsafe_allow_html=True)
    fig = fig_style(fig, max(320, n * 34)).update_layout(title="AVG AQI BY STATION ／ 平均越高越差", clickmode="event+select")
    st.plotly_chart(fig, width="stretch", key="rank_chart", on_select=_jump_from_chart, selection_mode="points")

with safe(t3, "超標"):
    th = st.select_slider("超標門檻 AQI >", options=[50, 100, 150, 200], value=100)
    ud = analyzer.unhealthy_days(df, th).reset_index().rename(columns={"site": "測站"})
    st.dataframe(ud, width="stretch", hide_index=True, height=min(600, 35 * (len(ud) + 1) + 3),
                 column_config={"超標比例%": st.column_config.ProgressColumn("超標比例", format="%.1f%%",
                                                                        min_value=0, max_value=100)})

with safe(t4, "污染物"):
    corr = analyzer.pollutant_correlation(df)
    labels = [PNAME.get(x, x.upper()) for x in corr.columns]
    fig = px.imshow(corr.values, x=labels, y=labels, text_auto=".2f", zmin=-1, zmax=1, aspect="auto",
                    color_continuous_scale=[[0, "#3d6bff"], [.5, "#0f1117"], [1, ACCENT]])
    st.plotly_chart(fig_style(fig, 460).update_layout(title="CORRELATION MATRIX ／ AQI 與污染物相關係數"),
                    width="stretch")
    top = corr["aqi"].drop("aqi").abs().idxmax()
    st.markdown(f'<div class="panel"><span class="tag">KEY DRIVER</span><div class="site" style="font-size:2.4rem;margin-top:6px">'
                f'{PNAME.get(top, top)} <span style="color:{ACCENT};font-family:{MONO}">r = {corr.loc[top, "aqi"]:.2f}</span></div>'
                f'<div class="advice">在這份資料中，與 AQI 關係最密切的污染物。</div></div>', unsafe_allow_html=True)

st.markdown('<div class="foot">SOURCE: MOENV AQI HISTORICAL DATA ／ BUILT WITH PYTHON · PANDAS · SCIKIT-LEARN · STREAMLIT</div>',
            unsafe_allow_html=True)
