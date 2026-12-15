# shared_data：MLB 共用資料層

網站和影片 pipeline 共用的資料來源。這裡**不改動**原本 `MLB_Auto_Vlog`、`MLB-StatsAPI-master` 的任何檔案。

## 資料夾結構

```
shared_data/
├─ names/
│   ├─ players_zh.csv   球員譯名表（以 mlb_id 為主鍵）← 你主要維護這份
│   └─ teams_zh.csv     30 隊中文名、聯盟分區、隊色、logo 檔名
├─ lookup.py            中文對照模組（球隊、球員、國家、獎項、守位）
├─ fetch_players.py     抓球員 → output/players/{id}.json + output/index.json
├─ fetch_teams.py       抓 30 隊 → output/teams/{id}.json + output/teams.json
├─ check_names.py       檢查譯名表的 ID 有沒有填錯
└─ output/              （執行後產生）網站與影片都讀這裡
```

## 第一次使用

在 `shared_data` 資料夾裡開終端機（只用到 Python 內建模組，不用另外安裝套件）：

```bash
python check_names.py      # 1. 確認 36 位球員的 ID 都正確
python fetch_players.py    # 2. 抓譯名表裡所有球員
python fetch_teams.py      # 3. 抓 30 隊戰績與 40 人名單
```

## players_zh.csv 欄位

| 欄位 | 說明 | 範例 |
|---|---|---|
| mlb_id | StatsAPI 球員 ID（必填） | 660271 |
| 中文名 | 網站與影片顯示的正式譯名 | 大谷翔平 |
| 簡稱 | 影片旁白、字幕用的短名，多個用 `\|` 分隔 | 大谷 |
| 英文名 | 給人看、也給 check_names.py 核對 | Shohei Ohtani |
| 台將 | 台灣球員填 `1`，其餘留空 | 1 |
| 影片ID | 相關 YouTube 影片 ID，多個用 `\|` 分隔 | dQw4w9WgXcQ |
| 備註 | 自由填寫 | |

用 Excel 編輯也可以，存檔時選「CSV UTF-8」。

**新增球員的流程：** 到 MLB.com 球員頁網址找 ID（例如 `.../player/shohei-ohtani-660271`），填一列 → `python check_names.py` → `python fetch_players.py -p <ID>`。

## 和影片程式的關係

- `output/players/{id}.json` 的欄位與舊版 `MLB_Auto_Vlog/data/player_features/{id}.json` 相同，影片程式可以直接讀，只是多了幾個網站用欄位（`league`、`siteId`、`isTaiwanese`、`videos`…）。
- 影片程式還在讀舊的 `player_name_zh.csv`。要讓兩邊同步時，執行：
  ```bash
  python check_names.py --export-legacy ../MLB_Auto_Vlog/data/player_name_zh.csv
  ```
  這會從新表產生舊格式，並自動備份原檔。
- 之後逐步把影片程式改成 `import lookup`，就能完全只維護一份表。

## 網站

```bash
python build_site.py --open   # 用 output/ 的資料產生 site/，並用瀏覽器打開
```

- 網站名稱、標語、YouTube 頻道連結：改 `site_config.json`
- 版面樣式：`site_assets/style.css`；搜尋功能：`site_assets/search.js`
- 球員頁要放影片：在 `players_zh.csv` 的「影片ID」欄填 YouTube 影片 ID（網址 `watch?v=` 後面那串）

## 發布到 GitHub Pages（第一次設定）

1. 到 GitHub 建一個新的 **Public** repository（例如 `tw-mlb`），不要勾選加入 README。
2. 用 GitHub Desktop：File → Add local repository → 選這個 `shared_data` 資料夾 → 它會提示「create a repository」，按下去 → Publish repository，選剛才建的那個。
   （或用指令：`git init`、`git add .`、`git commit -m "first"`、`git branch -M main`、`git remote add origin <repo網址>`、`git push -u origin main`）
3. 到 repo 的 **Settings → Pages**，Source 選 **GitHub Actions**。
4. 到 **Actions** 分頁，點「更新網站」→「Run workflow」。跑完後網址會顯示在 Settings → Pages，格式是 `https://<帳號>.github.io/tw-mlb/`。

之後每天台灣時間早上 6 點會自動抓資料、更新網站。你只要改 `players_zh.csv`（加譯名、填影片 ID）再 push，網站就會跟著更新。

`.gitignore` 已設定不上傳 `site/`、`output/` 和備份檔；GitHub 上會自己重新抓、重新產生。

## 為中職預留

所有輸出都有 `league` 欄位（目前固定為 `MLB`），`siteId` 帶聯盟前綴（`mlb-660271`）。之後加中職時新增 `fetch_cpbl.py`，輸出同樣格式、`league` 設為 `CPBL` 即可。
