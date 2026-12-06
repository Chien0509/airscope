# AIR/SCOPE 空氣品質 AQI 分析與預測

## 第一次使用（3 步驟）
1. 安裝套件：`pip install -U -r requirements.txt`
2. 開啟網頁：`python app.py`（或 `streamlit run app.py`，VS Code 直接按執行鍵也可以），瀏覽器會自動打開 http://localhost:8501
   - 請用 localhost 網址開啟；用 172.x.x.x 這類網址，瀏覽器會封鎖定位
3. 第一次會看到「尚未設定 API 金鑰」：
   - 到 https://data.moenv.gov.tw 註冊會員，申請免費 API 金鑰
   - 把金鑰貼到網頁左側欄，按「儲存並開始抓資料」
   - 第一次會在背景下載最近一年資料（側欄有進度條，約數分鐘），下載中也能照常使用，資料一到畫面自動更新

沒有金鑰時程式也能跑，會先用模擬範例資料。

## 資料自動更新
- 即時 AQI（aqx_p_432）：每 10 分鐘最多抓一次
- 歷史資料（aqx_p_488）：背景執行緒下載近一年，整理成「每站每日平均」存在 `data/moenv_history.csv`，只保留近一年；網頁開著時每小時再補新資料
- 網頁沒開也每天更新：側欄「更新紀錄與設定 → 設定每日自動更新」，會加入 Windows 工作排程器
- 手動更新：`python fetcher.py`
- 金鑰也可以放在 `api_key.txt` 或環境變數 `MOENV_API_KEY`（api_key.txt 請勿公開或上傳）

## 交作業前：打包給老師（老師不需要 API 金鑰）
1. 確認自己電腦已抓好資料（側欄顯示 LIVE，且「更新紀錄與設定」裡顯示已有近一年資料）
2. 執行 `python pack_for_submit.py`
3. 上一層資料夾會出現 `AIRSCOPE_繳交版.zip`，上傳這個檔案到 Moodle
   - 內含 `data/offline_daily.csv`（近一年每日資料），老師沒有金鑰也能使用全部功能，網頁會標示「離線資料 · 更新至某日」
   - 自動排除 `api_key.txt`（你的私人金鑰），不會外流

## 部署成網站（Streamlit Community Cloud，免費）
詳細步驟見「部署教學」。重點：
- 程式放到 GitHub，`api_key.txt` 已被 `.gitignore` 排除，不會上傳
- 金鑰放在 Streamlit Cloud 的 Settings → Secrets：`MOENV_API_KEY = "你的金鑰"`
- `packages.txt` 會在雲端安裝中文字型（分享卡才不會變方框）
- 雲端版訪客看不到金鑰設定，資料由伺服器自動下載、每小時更新

## 檔案結構
| 檔案 | 用途 |
|---|---|
| app.py | 網頁版主程式（Streamlit + Plotly） |
| fetcher.py | 自動抓環境部 API、累積近一年資料、每日排程 |
| locator.py | 自動定位、找最近測站 |
| viz.py | 視覺實驗室：3D 地圖、擴散動畫、空氣粒子、空污年輪 |
| fun.py | 創意功能：吸菸換算、空氣之聲、分享卡 |
| pack_for_submit.py | 一鍵打包繳交檔（產生離線資料、排除金鑰） |
| main.py | 文字選單版主程式（也會自動更新資料） |
| config.py | 路徑、AQI 等級、欄位對照表 |
| data_loader.py | 讀 CSV（自動判斷編碼）與資料清理 |
| analyzer.py | 統計分析：排名、月趨勢、超標天數、相關係數 |
| visualizer.py | matplotlib 圖表與中文字型設定 |
| predictor.py | 隨機森林預測未來 3 天 AQI |
| make_sample_data.py | 產生模擬範例資料 |
| .streamlit/config.toml | 網頁主題設定 |
| .gitignore / packages.txt | 部署用：排除金鑰、雲端安裝中文字型 |
| data/ | 資料檔：moenv_history.csv（自動抓取，不打包）、offline_daily.csv（繳交用離線資料）、sample_aqi.csv（模擬資料） |
| output/ | 圖檔與截圖 |

## 網頁功能一覽
- 一進網頁先詢問是否使用裝置位置，同意後自動切到離你最近的測站
- 左側選單收起後，按左上角螢光「選單」按鈕即可打開
- 首頁：即時 AQI 環形儀表、污染物、未來 3 天預測
- VISUAL LAB 視覺實驗室：3D 全台地圖（可旋轉）、擴散動畫、空氣粒子模擬、空污年輪（地圖底圖需要網路）
- MISSION CONTROL：選活動按 SCAN，判斷明天適不適合出門
- 分頁：趨勢／空品日曆／時光機／VS 對戰／吸菸換算／空氣之聲／猜 AQI 遊戲／排名（可點長條切換測站）／超標天數／污染物相關性
- 側欄：自動更新狀態、選測站、下載分享卡、手動匯入 CSV（備用）
