"""自動抓取環境部開放資料（不用手動下載 CSV）。

- 即時 AQI：aqx_p_432（每小時更新，全台所有測站，含經緯度）
- 歷史 AQI：aqx_p_488（逐日下載每小時資料，存成「每站每日平均」，保留近一年）
資料存在 data/moenv_history.csv；網路斷線時就用這份本機資料。

API 金鑰（免費，https://data.moenv.gov.tw 註冊申請）讀取順序：
  1. 雲端部署：Streamlit Secrets 的 MOENV_API_KEY
  2. 環境變數 MOENV_API_KEY
  3. 專案資料夾的 api_key.txt（在網頁側欄貼上金鑰會自動建立）
單獨執行  python fetcher.py  也能更新資料（可搭配 Windows 工作排程器每天執行）。
"""
import http.client
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta

import pandas as pd

from config import BASE_DIR, DATA_DIR

BASE_URL = os.environ.get("MOENV_BASE_URL", "https://data.moenv.gov.tw/api/v2")
HISTORY_CSV = DATA_DIR / "moenv_history.csv"
STATE_JSON = DATA_DIR / "moenv_state.json"
KEY_FILE = BASE_DIR / "api_key.txt"
KEEP_DAYS = 365            # 保留近一年
CHUNK_DAYS = 30            # 由新到舊，每 30 天存檔一次（網頁可以邊下載邊顯示）
PAGE = 1000                # 每次 API 請求筆數（環境部上限 1000）
NUM_COLS = ["aqi", "so2", "co", "o3", "pm10", "pm2.5", "no2", "longitude", "latitude"]
FIELDS = "sitename,county,aqi,so2,co,o3,pm10,pm2.5,no2,longitude,latitude,datacreationdate"
_lock = threading.Lock()   # 背景下載和網頁同時寫檔時避免衝突


class FetchError(Exception):
    pass


# ---------- 金鑰 ----------
def key_source():
    """回傳 (金鑰, 來源)；來源為 secrets / env / file / None。"""
    try:
        import streamlit as st
        k = st.secrets.get("MOENV_API_KEY", "")
        if k:
            return str(k).strip(), "secrets"
    except Exception:  # 沒有 secrets.toml 或不是在 Streamlit 裡執行
        pass
    k = os.environ.get("MOENV_API_KEY", "").strip()
    if k:
        return k, "env"
    if KEY_FILE.exists():
        k = KEY_FILE.read_text(encoding="utf-8").strip()
        if k:
            return k, "file"
    return None, None


def get_api_key():
    return key_source()[0]


def save_api_key(key):
    KEY_FILE.write_text(key.strip(), encoding="utf-8")


# ---------- API ----------
def _get(dataset, api_key, **params):
    params = {"api_key": api_key, "format": "json", "limit": PAGE, **params}
    url = f"{BASE_URL}/{dataset}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": "airscope-student-project"})
    last_err = None
    for attempt in range(4):  # 網路不穩時最多試 4 次，每次多等一下
        if attempt:
            time.sleep(attempt)
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read().decode("utf-8-sig"))
            records = data.get("records", []) if isinstance(data, dict) else data
            return [{str(k).lower(): v for k, v in r.items()} for r in records]
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise FetchError("API 金鑰無效或未啟用，請確認金鑰是否正確") from e
            last_err = FetchError(f"環境部伺服器回應錯誤（HTTP {e.code}）")
        except json.JSONDecodeError:
            last_err = FetchError("環境部回傳的不是 JSON，可能是金鑰錯誤或服務維護中")
        except (UnicodeDecodeError, http.client.HTTPException):  # 從國外主機連線時，偶爾會收到損壞或不完整的內容
            last_err = FetchError("環境部回傳的資料不完整")
        except (urllib.error.URLError, TimeoutError, OSError):
            last_err = FetchError("連不到環境部網站，請檢查網路")
    raise last_err


def fetch_live(api_key):
    """抓全台測站最新一小時的 AQI（約 85 筆）。"""
    rows, offset = [], 0
    while True:
        page = _get("aqx_p_432", api_key, offset=offset)
        rows += page
        if len(page) < PAGE:
            break
        offset += PAGE
    if not rows:
        raise FetchError("即時資料是空的")
    return pd.DataFrame(rows)


def _fetch_day(api_key, day):
    """下載某一天全台的每小時資料，回傳「每站每日平均」DataFrame。"""
    a, b = day, day + timedelta(days=1)
    flt = f"datacreationdate,GR,{a:%Y-%m-%d %H:%M:%S}|datacreationdate,LT,{b:%Y-%m-%d %H:%M:%S}"
    rows, offset = [], 0
    while offset < 20 * PAGE:  # 一天約 2,000 筆；上限防止篩選失效時抓整個資料庫
        page = _get("aqx_p_488", api_key, offset=offset, filters=flt, fields=FIELDS)
        rows += page
        if len(page) < PAGE:
            break
        offset += PAGE
    if not rows:
        return pd.DataFrame()
    d = pd.DataFrame(rows)
    for c in NUM_COLS:
        if c in d.columns:
            d[c] = pd.to_numeric(d[c], errors="coerce")
    keys = ["sitename"] + (["county"] if "county" in d.columns else [])
    d = d.groupby(keys, as_index=False)[[c for c in NUM_COLS if c in d.columns]].mean().round(2)
    d["datacreationdate"] = day.strftime("%Y-%m-%d")
    return d


def fetch_days(api_key, days, progress=None, workers=6):
    """多執行緒下載多天資料。回傳 (DataFrame, 失敗天數)。"""
    out, errors = [], []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {pool.submit(_fetch_day, api_key, d): d for d in days}
        for f in as_completed(futs):
            try:
                out.append(f.result())
            except FetchError as e:
                errors.append(str(e))
            if progress:
                progress()
    if errors and len(errors) == len(days):
        raise FetchError(errors[0])
    df = pd.concat(out, ignore_index=True) if out else pd.DataFrame()
    return df, len(errors)


# ---------- 本機資料庫 ----------
def _state():
    if STATE_JSON.exists():
        try:
            st = json.loads(STATE_JSON.read_text(encoding="utf-8"))
            if st.get("v") == 3:
                return st
        except json.JSONDecodeError:
            pass
    return {"v": 3, "have": []}  # 舊版紀錄格式不同，直接重建


def _save_state(st):
    STATE_JSON.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def _merge(new):
    """把新資料併入本機資料庫（每站每天一筆），只保留近一年，先寫暫存檔再取代，避免讀到寫一半的檔案。"""
    with _lock:
        if HISTORY_CSV.exists():
            old = pd.read_csv(HISTORY_CSV, encoding="utf-8-sig", low_memory=False)
            new = pd.concat([old, new], ignore_index=True)
        new["datacreationdate"] = pd.to_datetime(new["datacreationdate"].astype(str), errors="coerce",
                                                 format="mixed").dt.strftime("%Y-%m-%d")
        cutoff = (datetime.now() - timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
        new = (new.dropna(subset=["datacreationdate"])
                  .drop_duplicates(subset=["sitename", "datacreationdate"], keep="last")
                  .query("datacreationdate >= @cutoff")
                  .sort_values(["sitename", "datacreationdate"]))
        tmp = HISTORY_CSV.with_suffix(".tmp")
        new.to_csv(tmp, index=False, encoding="utf-8-sig")
        os.replace(tmp, HISTORY_CSV)
        return new


def missing_days(state=None):
    """近一年裡還沒下載的日期（今天和昨天每次都重抓，因為資料還在增加）。"""
    state = state or _state()
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    have = set(state.get("have", []))
    days = [today - timedelta(days=i) for i in range(KEEP_DAYS)]
    return [d for d in days if d.strftime("%Y-%m-%d") not in have or d >= today - timedelta(days=1)]


def history_days(state=None):
    state = state or _state()
    yday_s = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    days = set(state.get("have", [])) | {d for d in state.get("recent", []) if d >= yday_s}
    return min(len(days), KEEP_DAYS)


def update(api_key, progress=None):
    """下載近一年所有缺少的日期（由新到舊，每 30 天存檔一次）。progress(done, total)。回傳訊息 list。"""
    state = _state()
    # 以實際存檔內容為準（檔案被刪或損毀時，紀錄也跟著修正，缺的日期會重新下載）
    present = set()
    if HISTORY_CSV.exists():
        try:
            present = set(pd.read_csv(HISTORY_CSV, usecols=["datacreationdate"], encoding="utf-8-sig")
                          ["datacreationdate"].astype(str).str[:10])
        except (ValueError, pd.errors.ParserError):
            present = set()
    state["have"] = [d for d in state["have"] if d in present]
    todo = missing_days(state)  # 由新到舊
    total, done = len(todo), 0
    msgs, failed = [], 0

    def tick():
        nonlocal done
        done += 1
        if progress:
            progress(done, total)

    for i in range(0, total, CHUNK_DAYS):
        chunk = todo[i:i + CHUNK_DAYS]
        df, nfail = fetch_days(api_key, chunk, tick)
        failed += nfail
        if not df.empty:
            _merge(df)
            got = set(df["datacreationdate"].unique())
            yday_s = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
            # 今天、昨天的資料還在增加：記在 recent，之後還會重抓；更早的才算「已完整下載」
            state["have"] = sorted(set(state["have"]) | {d for d in got if d < yday_s})
            state["recent"] = sorted(set(state.get("recent", [])) | {d for d in got if d >= yday_s})
            _save_state(state)
    keep_from = (datetime.now() - timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
    state["have"] = [d for d in state["have"] if d >= keep_from]
    yday_s = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    state["recent"] = [d for d in state.get("recent", []) if d >= yday_s]
    state["last_update"] = datetime.now().isoformat(timespec="seconds")
    _save_state(state)
    msgs.append(f"本次下載 {total} 天" + (f"，{failed} 天失敗（下次會重試）" if failed else ""))
    msgs.append(f"本機資料庫：近 {history_days(state)} 天" + ("（已滿一年）" if history_days(state) >= KEEP_DAYS - 1 else ""))
    return msgs


# ---------- 背景同步（網頁開著時自動執行） ----------
class Syncer:
    """背景執行緒：先補齊近一年，之後每小時更新一次。網頁不用等它，可以邊下載邊使用。"""

    def __init__(self, api_key, every=3600):
        self.api_key, self.every = api_key, every
        self.status = {"running": False, "done": 0, "total": 0, "msgs": [], "error": None, "finished_at": None,
                       "round": 0}
        self._wake = threading.Event()
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while True:
            self.status.update(running=True, done=0, total=0, error=None)
            try:
                msgs = update(self.api_key, progress=lambda d, t: self.status.update(done=d, total=t))
                self.status.update(msgs=msgs, finished_at=datetime.now().strftime("%m/%d %H:%M"))
            except FetchError as e:
                self.status["error"] = str(e)
            except Exception as e:  # 背景執行緒不能讓錯誤靜悄悄消失
                self.status["error"] = f"{type(e).__name__}: {e}"
            self.status["running"] = False
            self.status["round"] += 1
            self._wake.wait(self.every if not self.status["error"] else 300)
            self._wake.clear()

    def kick(self):
        """立刻再跑一輪（「立即更新」按鈕用）。"""
        self._wake.set()


def install_daily_task(time_str="07:00"):
    """在 Windows 工作排程器建立「每天自動更新資料」的工作；即使沒開網頁也會更新。回傳 (成功與否, 訊息)。"""
    import platform
    import subprocess
    script = BASE_DIR / "fetcher.py"
    if platform.system() != "Windows":
        return False, f"非 Windows 系統，請用 crontab 加入：0 7 * * * {sys.executable} {script}"
    cmd = ["schtasks", "/Create", "/F", "/SC", "DAILY", "/ST", time_str, "/TN", "AIRSCOPE_每日空品更新",
           "/TR", f'"{sys.executable}" "{script}"']
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode == 0:
        return True, f"已設定：每天 {time_str} 自動抓資料（工作排程器名稱：AIRSCOPE_每日空品更新）"
    return False, f"設定失敗：{(r.stderr or r.stdout).strip()}"




def last_update():
    return _state().get("last_update")


if __name__ == "__main__":
    key = get_api_key()
    if not key:
        sys.exit("找不到 API 金鑰：請建立 api_key.txt 或設定環境變數 MOENV_API_KEY")
    try:
        m = update(key, progress=lambda d, t: print(f"\r下載中 {d}/{t} 天", end=""))
        print()
        print("\n".join(m))
        print(f"資料已存到 {HISTORY_CSV}")
    except FetchError as e:
        sys.exit(f"更新失敗：{e}")
