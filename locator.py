"""定位：找出離使用者最近的測站。

1. 優先用瀏覽器定位（GPS / Wi-Fi，需使用者同意）
2. 使用者拒絕或失敗時，改用網路 IP 推估大概位置
3. 都失敗就回傳 None，由網頁顯示預設測站
"""
import json
import math
import urllib.request

# 備用座標：資料裡沒有經緯度時使用（常見測站，WGS84）
FALLBACK_COORDS = {
    "中山": (25.0626, 121.5265), "板橋": (25.0129, 121.4580), "桃園": (24.9947, 121.3200),
    "西屯": (24.1622, 120.6169), "斗六": (23.7118, 120.5449), "嘉義": (23.4628, 120.4405),
    "安南": (23.0481, 120.2175), "左營": (22.6748, 120.2925), "屏東": (22.6731, 120.4880),
    "花蓮": (23.9713, 121.5995), "宜蘭": (24.7479, 121.7461), "新竹": (24.8056, 120.9721),
}


def haversine(lat1, lon1, lat2, lon2):
    """兩點經緯度的地表距離（公里）。"""
    r = 6371
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def station_coords(df):
    """回傳 {測站: (緯度, 經度)}，優先使用資料內的經緯度欄位。"""
    coords = {}
    if {"lat", "lon"} <= set(df.columns):
        g = df.dropna(subset=["lat", "lon"]).groupby("site")[["lat", "lon"]].mean()
        coords = {s: (r.lat, r.lon) for s, r in g.iterrows()}
    for s in df["site"].unique():
        if s not in coords and s in FALLBACK_COORDS:
            coords[s] = FALLBACK_COORDS[s]
    return coords


def nearest_station(df, lat, lon):
    """回傳 (最近測站, 距離公里)；沒有任何座標時回傳 (None, None)。"""
    coords = station_coords(df)
    if not coords:
        return None, None
    site = min(coords, key=lambda s: haversine(lat, lon, *coords[s]))
    return site, haversine(lat, lon, *coords[site])


def ip_location(timeout=3):
    """用 IP 推估位置，回傳 (緯度, 經度, 城市) 或 None。"""
    for url, keys in [("https://ipapi.co/json/", ("latitude", "longitude", "city")),
                      ("http://ip-api.com/json/", ("lat", "lon", "city"))]:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "airscope-student-project"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                d = json.load(resp)
            lat, lon = float(d[keys[0]]), float(d[keys[1]])
            return lat, lon, d.get(keys[2], "")
        except Exception:  # 網路不通、額度用完等，換下一個服務
            continue
    return None
