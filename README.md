# 智創機器人程式說明站 (robot-guide)

> **2026-11-23 部署方式變更：本站已併入官網共用容器 `ccmtc-guides`（網址不變）。**
> 改完內容後先在本專案建置出 `site/`，再到 `../ccmtc-guides` 執行 `./deploy_nas.sh`。
> 本專案的 `deploy_nas.sh` 與獨立容器已停用。

> **2026-11 存取方式變更：本站已改為公開，不需通行碼。**
> 存取設定統一在 `ccmtc-official/ccmtc-portal/src/config/sites.mjs`（`auth: null`）。
> 下文的通行碼相關章節保留作為紀錄；日後要恢復，在該檔把 `auth` 改回註解中的設定，並在 NAS 的 `.env` 補回環境變數即可。

屏東縣車城國中／車城自造教育科技中心參加 **2026 全國 AI 智創機器人競賽（物資能源爭霸戰 ＆ 風暴狙擊手／標靶爭奪賽）** 的專屬程式說明與調參指南網站。
採用純靜態架構（HTML + CSS + 原生 JS），掛在科技中心官網底下的 `/robot/`，**對外公開**。

> 線上網址：<https://ccmtc.mooo.com/robot/>（公開）  
> 官網入口：首頁「快速入口」機器人卡片，以及全站導覽列「機器人指南」  
> 目前版本：**v2.1 正式版**（更新日期：2026-10-23）

---

## 一、網站內容與頁面導覽

全站共 10 個核心頁面與下載專區，針對不同使用者分流：

| 頁面路徑 | 頁面名稱 | 核心內容說明 | 主要讀者 |
|---|---|---|---|
| `index.html` | 首頁 | 三條路徑分流（我要上場／我要調車／我要看程式）與版本下載 | 全部 |
| `match/checklist.html` | 賽前檢查與比賽流程 | 賽前 3 分鐘可勾選清單（存 localStorage），機器人 A（自動）與 B（手動）對照 | 選手 |
| `match/card.html` | A6 口袋卡列印 | A6 隨身口袋卡（一頁 A4 列印兩張）：按鍵速查、P1~P7 填寫欄、MAC 欄位 | 選手 |
| `controls/index.html` | 按鍵總表與模擬器 | PS3 與主控板按鍵總表（車種 × 模式），內建互動式 OLED 螢幕模擬器 | 選手、老師 |
| `controls/pairing.html` | 搖桿 MAC 配對教學 | 主控板 A+B 配對教學（開機 3 秒視窗、B=+10／A=+1、30 秒逾時、自動重開機） | 老師、選手 |
| `tuning/index.html` | P1~P7 路徑調參 | 全國賽迷宮場地與路徑 SVG 圖解、現場目視偏差修正口訣、車身半寬座標提醒 | 老師、選手 |
| `tech/state-machine.html` | 狀態機流程圖 | 完整狀態機圖（SVG）：開機視窗、車種切換、模式 0~3、中止回模式 0、配對精靈 | 老師、技術 |
| `tech/build.html` | 燒錄與 EEPROM 位址 | `.tb` 積木與 `.ino` 原始碼差異、EEPROM（位址 0~15）與 NVS 鍵名表、燒錄步驟 | 技術 |
| `tech/code.html` | .ino 程式碼導讀 | VS Code 風格逐段程式碼＋右側註解、自訂函式與函式庫指令總表、基礎語法與需載入函式庫分色標示（由 `build/code_page_src.py` 產生） | 選手、老師 |
| `tech/v7rc.html` | V7RC 手機版（老師參考） | 手機 V7RC App（Game ADV）遙控的 .ino 版本：按鍵佈局、模式、可調常數與下載 | 老師 |
| `faq.html` | 常見問題排解 (FAQ) | 賽場異常快速處置（搖桿連不上、PAIR CANCEL、自動化卡牆、參數被還原等） | 全部 |
| `downloads/` | 下載專區 | 提供 v2.1 `.tb`、`.ino`、Markdown 指南與整站離線包 `robot-guide-offline.zip` | 老師、技術 |

---

## 二、系統架構與安全機制

```
瀏覽器 ──HTTPS──> DSM 反向代理 ──> ccmtc-portal (Next.js, 3040)
                                        │
                                        ├── src/middleware.js  ← 伺服器端通行碼驗證（/robot 專用）
                                        │
                                        └──rewrite──> robot 容器 (nginx:alpine, 內網 80)
                                                          └── /volume1/docker/robot-guide/site
```

### 架構設計要點

1. **伺服器端通行碼防護**：
   - 絕不在靜態 HTML/JS 中檢查通行碼（避免檢視原始碼即外洩）。
   - 由外層 Next.js middleware 統一攔截 `/robot` 請求，即使訪客關閉瀏覽器 JavaScript 也無法繞過。
   - 認證通過後核發 HttpOnly 簽章 Cookie（`robot_pass`），有效期 30 天，由 `HMAC-SHA256(通行碼, 'robot-guide-v1')` 產生。通行碼變更時所有舊 Cookie 即刻失效。
2. **容器隔離與內網通信**：
   - `robot` 容器僅在 Docker 內網宣告 `expose: ["80"]`，**不對主機或公網映射任何連接埠**。
   - 所有外部流量必須經由 `ccmtc-portal` 的反向代理 rewrite 進入。
3. **快取兩道防線（規範 07）**：
   - **防線一（內容雜湊）**：建置腳本自動計算 `rg.css` 與 `rg.js` 的 MD5 前 8 碼並注入 `?v=<hash>`。
   - **防線二（HTTP 標頭）**：`nginx.conf` 明確配置 `Cache-Control: no-cache, must-revalidate`，杜絕瀏覽器啟發式快取。
4. **100% 離線可用**：
   - 不使用任何外部 CDN（如 Google Fonts），字體採用系統標準字型堆疊。
   - 提供 `robot-guide-offline.zip`，於無網路賽場解壓縮後雙擊 `index.html` 即可完整運作（包含 OLED 模擬器與勾選記憶）。

---

## 三、目錄結構

```
robot-guide/
├── site/                     ← 站台靜態內容（部署時整包 rsync 至 NAS）
│   ├── index.html
│   ├── assets/
│   │   ├── rg.css            ← 全站共用樣式（全域 class 均帶 rg- 前綴）
│   │   └── rg.js             ← 深淺色、字級切換、檢查清單記憶、OLED 模擬器共用
│   ├── match/                ← 賽前檢查清單 (checklist.html)、口袋卡 (card.html)
│   ├── controls/             ← 按鍵總表與模擬器 (index.html)、配對教學 (pairing.html)
│   ├── tuning/               ← P1~P7 路徑調參與目視修正 (index.html)
│   ├── tech/                 ← 狀態機圖、燒錄與 EEPROM 表、審查紀錄
│   ├── faq.html              ← 常見問題排解
│   └── downloads/            ← 程式檔、指南與離線 zip (robot-guide-offline.zip)
├── build/                    ← 建置與驗證工具（本機端使用，不上線）
│   ├── build_site.py         ← 冪等建置腳本：注入共用導覽/頁尾、快取破壞雜湊、產出離線 zip
│   ├── verify_site.py        ← 全面驗證腳本：--quick 靜態檢查、--url 線上回歸驗證
│   ├── nav.html              ← 全站共用導覽列模板
│   ├── page-template.html    ← 頁面通用 HTML 骨架
│   ├── code_page_src.py      ← 產生 tech/code.html（讀下載區 .ino，改 .ino 後要重跑）
│   └── facts.md              ← v2.1 程式唯一事實表 (Single Source of Truth)
├── nginx.conf                ← 容器 Nginx 設定（absolute_redirect off、快取標頭配置）
├── docker-compose.yml        ← 本機獨立測試用（埠號 3080:80）
├── deploy_nas.sh             ← 一鍵部署腳本（rsync 同步 + 容器重啟 + 線上路由驗證）
├── README.md                 ← 本說明文件
└── .gitignore                ← 版控排除設定
```

---

## 四、首次部署三步驟

### 步驟 1：在 NAS 設定專屬通行碼（機密不落地）

SSH 登入 NAS，以無回顯方式將 `ROBOT_PASS` 追加至 `ccmtc-official` 的 `.env`（切勿將密碼寫在腳本或對話中）：

```bash
cd /volume1/docker/ccmtc-official && stty -echo && printf '請輸入機器人站通行碼: ' && read P && stty echo && echo && printf 'ROBOT_PASS=%s\n' "$P" >> .env && unset P && chmod 600 .env && echo "✅ ROBOT_PASS 已寫入 .env"
```

### 步驟 2：部署更新 ccmtc-portal

確認 `ccmtc-portal` 包含新的 `siteAuth.js`、`middleware.js`、`/robot-login` 頁面與 compose 內的 `robot` 服務定義後，執行部署：

```bash
cd ~/Projects/NAS網站部署/車城科技中心/ccmtc-official/ccmtc-portal
./deploy_nas.sh
```

### 步驟 3：部署 robot-guide

在專案目錄執行一鍵部署腳本（本機自動編譯驗證 → rsync 上傳 → 重啟容器 → 驗證導向）：

```bash
cd ~/Projects/NAS網站部署/車城科技中心/robot-guide
./deploy_nas.sh
```

---

## 五、日常維護與操作

### 1. 更新頁面內容與重新建置

當編輯修改 `site/` 內容或新增說明時：

```bash
# 1. 執行冪等編譯（自動更新導覽列、頁尾、快取雜湊並重新打包離線 zip）
python3 build/build_site.py

# 2. 執行本機靜態全項驗證（10 頁完整性、雜湊、內部連結、WCAG 對比度等）
python3 build/verify_site.py --quick

# 3. 部署至 NAS
./deploy_nas.sh
```

### 2. 更換網站通行碼

若賽事結束或需更換通行碼：

1. SSH 登入 NAS：`ssh kevinkid@100.96.102.35`
2. 編輯 `.env`：`vi /volume1/docker/ccmtc-official/.env`，修改 `ROBOT_PASS` 數值。
3. 重啟 portal 容器使新通行碼生效：
   ```bash
   cd /volume1/docker/ccmtc-official
   sudo /var/packages/ContainerManager/target/usr/bin/docker-compose up -d portal
   ```
4. 原本已登入使用者的 Cookie 將立即失效，重新造訪時會自動導向 `/robot-login` 重新驗證。

### 3. 離線壓縮包說明

`build_site.py` 會自動在 `site/downloads/robot-guide-offline.zip` 產生全站壓縮檔。打包過程採用固定時間戳（`2026-10-23`）與排序機制，保證二進位產物完全冪等。教練與選手可隨身存放於 USB 隨身碟，在無網路賽場直接解壓使用。

---

## 六、常見狀況與疑難排解

| 狀況／HTTP 狀態碼 | 可能原因 | 排除處置方式 |
|---|---|---|
| **HTTP 503 Service Unavailable** | NAS 的 `.env` 尚未設定 `ROBOT_PASS` | 依「首次部署步驟 1」在 NAS 的 `/volume1/docker/ccmtc-official/.env` 補上 `ROBOT_PASS=...`，並重啟 portal 容器。 |
| **HTTP 502 Bad Gateway** | `robot` 容器尚未啟動或崩潰 | 檢查容器狀態：`sudo docker ps -a \| grep robot`；檢視錯誤日誌：`sudo docker logs robot-guide`。 |
| **HTTP 200（未要求通行碼直接放行）** | `ccmtc-portal` 的 middleware 未生效 | 檢查 `ccmtc-portal` 的 `src/middleware.js` 是否有正確部署並包含 `/robot` matcher。 |
| **HTTP 302 / 307（導向至 /robot-login）** | 正常安全行為（未登入） | 屬於正常機制，輸入通行碼後即可獲得 30 天登入憑證並自動導回目標頁面。 |
| **版面跑版或樣式未更新** | 瀏覽器快取舊版 CSS | 執行 `python3 build/build_site.py` 重新生成快取破壞雜湊，並確認 `nginx.conf` 有設定 `no-cache`。 |
| **本機執行 verify_site.py 報 ❌ 錯誤** | 缺少共用標籤、對比度不足或含絕對用語 | 依據驗證腳本輸出的檔案與錯誤說明修正對應 HTML 內容，確認通過後方可部署。 |
