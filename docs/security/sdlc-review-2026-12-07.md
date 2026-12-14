# 0921temp CWA 天氣網站安全檢查報告

檢查日期：2026-12-07（臺灣時間）  
範圍：[helen861230-ux/0921temp](https://github.com/helen861230-ux/0921temp)，`main` commit `c755b9855cc74874e227037544532d308f3273c7`。涵蓋 Next.js API、Streamlit UI、SQLite 存取及資料更新流程。

> **12/14 更新**　[四項補充驗證與執行證據](scan-and-remediation-2026-12-07.md) 已收錄 Kali Linux 上的 Gitleaks、npm audit、本機 HTTP 及權限檢查。以下保留 12/07 受測版本的原始紀錄。動態安全測試與正式主機掃描仍待驗證。

## 結論

目前可從程式碼確認：**Next.js 同步端點沒有驗證或頻率限制**；若將 Next.js 服務開放到網際網路，任何能連到網站的人都能反覆發起向 CWA 的請求與 SQLite 寫入。另有公開即時資料代理的資源消耗風險，以及 Streamlit 強制更新按鈕在對外服務時的相似風險。儲存庫文件描述的是本機展示，**這些是對外部署時會暴露的缺陷，並不表示已證實目前有公開可利用的網站**。本報告沒有執行 Kali Linux、ZAP、Nmap、Nikto、Semgrep、`npm audit` 或線上滲透測試；沒有確認漏洞已遭利用，也沒有驗證套件 CVE。

## 方法與限制

- 使用 GitHub 連接讀取上述 commit 的程式碼，逐一追蹤公開路由、外部 CWA 請求、資料庫寫入與 UI 觸發；核對 `.gitignore`、README 與部署說明。
- 此工作區沒有專案原始碼副本，無法連到 GitHub 下載，也沒有 Kali／ZAP／Semgrep。未執行服務、沒有可掃描的公開網址，無法做動態測試、量測實際流量、檢查部署層防護或查詢最新套件漏洞資料庫。
- 嚴重程度依「網站公開且沒有額外反向代理保護」評估；若服務只綁定 `127.0.0.1`，外部攻擊面大幅降低。若已另設身分驗證或流量限制，需重新評估。

## 發現

### F-01｜高（公開部署時）：任何訪客可觸發資料同步和 SQLite 寫入

**證據：** [`app/api/sync/route.ts:8-20`](https://github.com/helen861230-ux/0921temp/blob/c755b9855cc74874e227037544532d308f3273c7/app/api/sync/route.ts#L8-L20) 接受 POST、驗證 `limit` 後直接向 CWA 取資料並呼叫 `ingestWeather()`；[`lib/sync.ts:5-15`](https://github.com/helen861230-ux/0921temp/blob/c755b9855cc74874e227037544532d308f3273c7/lib/sync.ts#L5-L15) 會寫入 SQLite。程式沒有呼叫者身分驗證、授權、CSRF 保護、頻率限制或互斥控制。首頁提供同步按鈕（`app/page.tsx:108-118,285-314`），但隱藏按鈕也不能保護 API。

**影響：** 外部請求能反覆觸發對 CWA 的請求、資料庫交易及伺服器資源使用；單次 `limit` 限制為 1–5000 仍無法限制請求次數。重複觀測不會無限新增同筆資料，但仍會重複執行處理與測站更新。未發現可由此端點任意指定資料庫內容的直接證據。

**修正：** 將同步移至只有管理者能執行的背景排程／CLI；如必須保留 HTTP 端點，在伺服器端驗證管理者身分與權限，加上嚴格的端點頻率限制、並發控制及逾時。先在測試環境驗證未登入請求被拒絕，且重複請求受到限制。

### F-02｜中（公開部署時）：即時 CWA 代理可被反覆呼叫，查詢上限未經完整驗證

**證據：** [`app/api/cwa/route.ts:4-15`](https://github.com/helen861230-ux/0921temp/blob/c755b9855cc74874e227037544532d308f3273c7/app/api/cwa/route.ts#L4-L15) 將使用者的 `limit` 用 `parseInt` 解析後轉送；沒有與 `/api/weather`、`/api/sync` 一致的 1–5000 限制。`raw=true` 可回傳最多三筆 CWA 原始物件（同檔 24–31 行）。[`lib/cwa.ts:154-181`](https://github.com/helen861230-ux/0921temp/blob/c755b9855cc74874e227037544532d308f3273c7/lib/cwa.ts#L154-L181) 每次呼叫都向 CWA 發送帶伺服器金鑰的請求，使用 `cache: "no-store"`，20 秒逾時，並解析完整 JSON。此路由未見頻率限制。

**影響：** 訪客可以反覆消耗伺服器與 CWA API 額度；例如 `limit=100abc` 會被解析為 100，而負數和非常大的整數也沒有在本地拒絕。CWA 如何處理這些值尚未測試。原始回應可能增加資料暴露面，但未發現金鑰本身會在成功回應中返回。

**修正：** 嚴格驗證整數範圍與 `stationId`、`county` 的長度；加入快取及每來源的頻率限制；如前端只需 SQLite 內容，移除公開即時代理與 `raw` 選項。避免將上游詳細錯誤直接返回使用者。

### F-03｜中（Streamlit 對外服務時）：更新按鈕可繞過一般 15 分鐘節流

**證據：** [`app.py:18-26`](https://github.com/helen861230-ux/0921temp/blob/c755b9855cc74874e227037544532d308f3273c7/app.py#L18-L26) 每次頁面執行都可能檢查更新，側欄的「立即更新資料」以 `force=True` 呼叫 `update_history`；[`auto_update.py:19-25`](https://github.com/helen861230-ux/0921temp/blob/c755b9855cc74874e227037544532d308f3273c7/auto_update.py#L19-L25) 只有 `not force` 才套用 900 秒限制；同檔 33–41 行會啟動 Node 同步、回補 CWA 日資料與匯出 CSV。

**影響：** 若 Streamlit 對公眾開放，任何訪客均可反覆要求較昂貴的更新。鎖可限制同時執行，但不能限制訪客重複發起。預設 README 使用 `127.0.0.1` 本機展示，此情境的外部風險較低。

**修正：** 僅讓管理者觸發強制更新；將資料更新改為伺服器端排程，UI 只讀結果；保留所有觸發方式共用的節流與冷卻時間。

### F-04｜低：錯誤訊息與診斷輸出過於詳細

**證據：** [`app/api/cwa/route.ts:32-39`](https://github.com/helen861230-ux/0921temp/blob/c755b9855cc74874e227037544532d308f3273c7/app/api/cwa/route.ts#L32-L39)、[`app/api/weather/route.ts:41-48`](https://github.com/helen861230-ux/0921temp/blob/c755b9855cc74874e227037544532d308f3273c7/app/api/weather/route.ts#L41-L48)、[`app/api/sync/route.ts:31-38`](https://github.com/helen861230-ux/0921temp/blob/c755b9855cc74874e227037544532d308f3273c7/app/api/sync/route.ts#L31-L38) 將例外 `message` 放入 HTTP 500 回應；[`scripts/inspect-cwa.mjs:37-50`](https://github.com/helen861230-ux/0921temp/blob/c755b9855cc74874e227037544532d308f3273c7/scripts/inspect-cwa.mjs#L37-L50) 在終端顯示 API 金鑰前七碼與後四碼，並輸出 CWA 錯誤回應文字。尚未證實完整金鑰會透過這些路徑洩漏。

**修正：** 對外只回傳固定的錯誤代碼／訊息，內部記錄經過遮罩的錯誤；診斷腳本不要輸出任何金鑰片段或未檢查的上游錯誤內容。

## 有利的既有措施及未確認項

- Next.js SQLite 查詢使用具名參數（`lib/db.ts:186-222`），Python 查詢將使用者選擇放入 SQL 參數（`database.py:144-153`）；`active_table()` 只從固定三個表名選擇。**在已檢查路徑中未找到直接 SQL 注入證據**。
- `.gitignore` 排除 `.env*`、SQLite 資料、PEM 與 Streamlit secrets；所讀 commit 的檔案樹未包含 `.env.local` 或資料庫。這不代表歷史提交或實際部署環境已完成密鑰檢查。
- `lib/cwa.ts` 使用固定 HTTPS 端點與 20 秒逾時；`fetch_weather.py` 未關閉 TLS 憑證驗證。
- 未執行 `npm audit`、`pip-audit`，因此 **Next.js、React、Streamlit 等依賴的已知 CVE 狀態未知**；版本號本身不足以宣稱有或沒有 CVE。
- 未執行 ZAP／Nmap／Nikto；HTTP 安全標頭、TLS、開放埠、實際部署身分驗證及真實可利用性均未驗證。

## 工具與後續驗證

| 階段 | 適合工具 | 是否需要你安裝 |
|---|---|---|
| 程式碼審查 | 人工追蹤、Semgrep（選用） | 本報告的人工檢查不需要；自動規則掃描才需要 Semgrep |
| Node 依賴漏洞 | `npm audit --json`（對 `package-lock.json`） | 有 Node/npm 與網路可執行，不需要 Kali Linux |
| Python 依賴漏洞 | `pip-audit`（對 `requirements.txt`；版本範圍需先解析） | 需要安裝 `pip-audit` 並可連線漏洞資料庫 |
| 運行中的網站 | OWASP ZAP Baseline | 需要可連的本機或公開網址；可用 Docker，無須安裝完整 Kali Linux |
| 主機服務與設定 | Nmap、Nikto（視部署而定） | 僅掃描你管理且允許測試的主機；本機展示通常不必先裝 |

**建議順序：** 先處理 F-01，再限制 F-02 與 F-03；取得本機原始碼後執行依賴掃描；在隔離的測試服務上執行 ZAP 被動基礎掃描。動態掃描結果應另附原始輸出、日期、目標與重現步驟，再更新本報告。Kali Linux 是工具發行版，這項工作不需要先安裝整套 Kali。

參考：[OWASP API4:2023 資源耗用](https://api-security.owasp.org/editions/2023/en/0xa4-unrestricted-resource-consumption/)、[ZAP Baseline 官方文件](https://www.zaproxy.org/docs/docker/baseline-scan/)、[npm audit 官方文件](https://docs.npmjs.com/cli/commands/npm-audit/)。

---

## 附圖所示 SDLC 驗收架構：本專案對照

附圖的 `Flask`、`architecture.md` 等屬教學範例。本 repo 中查到的是 Streamlit 主展示與保留的 Next.js GIS／API；沒有將不存在的 Flask 模組或教學檔案列為完成交付。

| 實際資料流 | 元件與證據 | 信任邊界 |
|---|---|---|
| 歷史／預報展示 | CWA API／CODiS → `fetch_weather.py`、`backfill_history.py`、`parse_weather.py` 等 ETL → `data.db` → `database.py` → `app.py` Streamlit／Folium GIS | 外部 CWA 回應進入本機解析器；訪客的 UI 操作進入 Streamlit；資料庫屬伺服器本機狀態 |
| 即時 GIS | CWA API → `lib/cwa.ts`／`scripts/sync-db.mjs` 或 `POST /api/sync` → `data/weather.db` → `GET /api/weather` → `app/page.tsx`、`components/TaiwanWeatherMap.tsx` | HTTP 訪客 → Next.js API；Next.js → CWA（使用伺服器金鑰）；API → SQLite 寫入／查詢 |
| 即時代理 | HTTP 訪客 → `GET /api/cwa` → CWA API → HTTP 訪客 | 用戶查詢參數進入伺服器，伺服器替訪客消耗 CWA 配額 |

**範圍假設：** repo 的 `README.md` 與 `docs/legacy-gis.md` 說明本機綁定 `127.0.0.1`，且未提供公開部署網址。兩個 UI 不應混為單一 Flask 網站；實際上線架構、反向代理與主機防火牆待確認。

## 安全需求、控制與驗收計畫

狀態定義：**已核對**＝來源碼有可追溯證據，但不等於網路測試通過；**未符合（靜態）**＝在所檢查路徑缺少控制；**待驗證**＝缺少運行環境、測試結果或部署設定。每項均列目的、設計控制、可觀察的驗收條件與證據來源。

| ID／目標 | 目的與設計控制 | 驗收條件 | 目前證據／狀態 |
|---|---|---|---|
| SR-01 機密性／最少回傳 | 金鑰只留伺服器；API 僅回傳前端需要的欄位，移除可選原始資料；遮罩例外內容 | API 回應、公開 JS、日誌均不含完整或部分金鑰；`/api/cwa` 僅回傳核定欄位；錯誤不暴露內部路徑 | `.gitignore:33-48` 排除 env／DB；`lib/cwa.ts:160-175` 將金鑰送往 CWA；`app/api/cwa/route.ts:24-39` 有 `rawSample`／例外回傳；`scripts/inspect-cwa.mjs:37-50` 印出部分金鑰。**部分已核對，輸出最小化未符合（靜態），部署祕密待驗證** |
| SR-02 完整性／資料契約 | 對 CWA 資料做型態、日期、數值與筆數驗證；SQLite 採參數化查詢和交易 | 無效、缺漏或重複輸入應拒絕或按既定規則處理，既有有效資料不被部分更新；異常日期／數值不進庫 | `parse_weather.py:67-119`、`database.py:71-131`、`lib/db.ts:114-169,186-222` 有規則與參數化 SQL。**程式設計已核對；負向測試未執行** |
| SR-03 可用性／受控資源 | 更新與即時代理加頻率限制、並發控制、快取及逾時；同步不可由匿名訪客反覆執行 | 超量請求應收到可預期的 429／拒絕回應；重複點擊不重複啟動 ETL；既有資料在上游錯誤後仍可讀 | `app/api/sync/route.ts:8-20`、`app/api/cwa/route.ts:4-15` 缺請求頻率限制；`auto_update.py:19-25` 的 `force` 可略過 900 秒；`lib/cwa.ts:169-175` 設 20 秒逾時。**部分未符合（靜態），負載測試待驗證** |
| SR-04 最小權限／更新權限 | 同步是管理操作，應由背景排程／CLI 或經授權的管理者執行 | 匿名／一般用戶的 POST 被拒；管理者可完成同步；GET 不造成寫入；所有敏感路由伺服器端檢查權限 | `app/api/sync/route.ts:8-20,43-50` 拒絕 GET，但 POST 無授權檢查；`app.py:21-25` 顯示強制更新按鈕。**未符合（對外公開情境），本機隔離待確認** |
| SR-05 秘密保護／傳輸 | CWA 金鑰不出現在版本庫、前端和未遮罩日誌；網站對外時配置 HTTPS 與安全標頭 | 已部署環境的回應採 HTTPS；檢查標頭／憑證；金鑰掃描歷史提交與部署設定不含暴露 | 固定 CWA HTTPS URL 與 `.gitignore` 已核對；公開部署、HTTPS 標頭及 Git 歷史祕密掃描**待驗證**；部分金鑰診斷輸出見 F-04 |
| SR-06 可稽核性／錯誤處理 | 記錄必要管理事件、結果與失敗原因，避免記錄金鑰；對外統一錯誤格式 | 可追溯更新時間、操作者與結果；對外錯誤只有代碼與一般訊息；內部記錄無祕密 | `app/api/sync/route.ts:23-39` 回傳時間／錯誤，但未見操作者紀錄；三個 API 直接回傳例外訊息。**部分未符合（靜態），日誌留存待驗證** |

### HTTP 介面逐項檢核

| 路由／方法 | URL 參數與資料契約 | 預期回應／安全檢核 | 目前狀態 |
|---|---|---|---|
| `GET /api/weather` | `county`、`station_id`、`limit`、`stats`；`limit` 必須為 1–5000 整數 | 200 JSON 只含必要測站／統計；非法 `limit` 為 400；錯誤為一致且不暴露內部細節；上線 HTTPS／標頭需驗證 | `app/api/weather/route.ts:8-50` 已核對 `limit` 與 JSON；`county`、`station_id` 長度未限制；例外細節會返回；標頭未測 |
| `GET /api/cwa` | `limit`、`stationId`、`county`、`raw` | 嚴格型態、範圍與長度；移除不必要 `raw`；限制訪客呼叫頻率；失敗採一般訊息 | `app/api/cwa/route.ts:4-41` 的 `parseInt` 與 `rawSample` 不符合最小回傳／嚴格輸入目標；運行測試未做 |
| `POST /api/sync` | `limit` 1–5000 整數；沒有 request body 契約 | 未授權 401／403；超量 429；核准管理者才可同步；GET 405；失敗不洩漏細節 | `app/api/sync/route.ts:8-50` 已核對 `limit`／GET 405 的程式邏輯；管理者授權與節流缺失；實際 HTTP 結果未測 |
| Streamlit 控件 | 地區／日期與「立即更新資料」 | 使用者輸入不得改寫任意 SQL 或讓匿名訪客反覆觸發更新 | `database.py:144-153` 參數化；`app.py:21-25` 更新按鈕未設角色限制；部署可達性待驗證 |

`200 OK` 只代表請求成功，**不能證明授權、資料最小化、秘密保護或資料正確性**。本表的 HTTP 狀態碼是驗收條件或程式推得的路徑，並非已量測的 HTTP 證據。

## AI 協作、人工審查與最小修正紀錄

| 項目 | 本次紀錄 |
|---|---|
| AI 輔助初查 | 逐檔追蹤 API、資料流與 SQLite 操作，提出 F-01～F-04 與 SR-01～SR-06；每項附程式碼行號與適用情境 |
| 人工審查 | **待使用者／課程指導者確認**：實際交付以 Streamlit 還是 Next.js 為主、是否公開部署、同步功能是否必須由 UI 操作、原始 CWA 回應是否有正當用途；本報告未冒稱完成獨立人工複核 |
| 最小必要變更 | **建議，尚未修改程式**：優先隔離或保護 `POST /api/sync`，限制 `/api/cwa`，移走公開強制更新，統一錯誤訊息；只改與所列風險直接相關的路徑 |
| Diff 摘要 | 本次 **沒有對 repo 提交或修改**。變更檔案／行數：0。報告擴充不等於完成修補；修補後需另附 `git diff --stat`、實際行號、修改目的與複驗結果 |

## 測試證據與可追溯狀態

| 測試項目 | 期望結果 | 實際執行／證據 | 判定 |
|---|---|---|---|
| 原始碼安全控制核對 | 找到 API 邊界、輸入規則、權限與回傳範圍 | GitHub commit 固定版本的 `app/api/*`、`lib/*`、`app.py` 等程式碼；詳見 F-01～F-04 | **已執行靜態核對**，有缺失 |
| 匿名 `POST /api/sync` | 公開部署時應拒絕，且不讀寫 CWA／DB | 未啟動 Next.js、未送 HTTP 請求；程式碼缺授權檢查 | **未執行動態測試；靜態未符合** |
| `/api/cwa?limit=100abc` 等負向輸入 | 非法數值應 400，不能向 CWA 轉送 | 僅核對 `parseInt` 與參數轉送；未送請求 | **未執行動態測試；靜態未符合** |
| Streamlit 多次強制更新 | 匿名無法觸發，或所有觸發均受節流 | 僅核對 `force` 條件與按鈕；未實際點擊／測資源耗用 | **未執行動態測試；靜態未符合** |
| 正常功能回歸 | 地圖／表格查詢、資料同步、匯出 CSV 正常；不損既有資料 | repo 有 `tests/*.test.mjs`、`tests_python/*.py`，本次未執行 | **未執行，不能標示通過** |
| 依賴安全、被動掃描與部署層 | `npm audit`、`pip-audit`、ZAP Baseline、TLS／標頭與必要主機檢查留存原始結果 | 沒有本機程式副本、可連的服務或相關工具輸出 | **未執行／待驗證** |

**證據規格：** 後續每次測試需記錄 commit SHA、目標環境／URL（可遮罩網域）、工具及版本、執行時間、命令或步驟、輸入（不含金鑰）、原始輸出、預期與實際結果、處理人及複驗日期。敏感資訊在分享前遮罩。

## 整合驗收與決策

| 檢核點 | 判定與理由 |
|---|---|
| 證據可追溯 | **PASS（限靜態核對）**：發現對應固定 commit 與程式碼行號；測試沒有原始執行輸出 |
| 機密未暴露 | **HOLD**：已見診斷腳本輸出部分金鑰；未檢查部署日誌、歷史提交及實際 API 回應 |
| 範圍明確 | **PASS（程式範圍）**：Streamlit 與 Next.js 分別描述；實際對外部署範圍待確認 |
| 功能與安全均核對 | **HOLD**：功能測試與 HTTP／負向測試未執行 |
| 結論有理由 | **PASS**：以具體程式路徑、條件及未測範圍支持，不把未執行列為通過 |
| 最終發布／安全驗收 | **HOLD**：若要公開部署，先修補 F-01～F-03，再執行功能與安全複驗；本報告不是安全認證 |

**優先改善：** (1) 決定正式展示入口與部署方式；(2) 封閉或授權同步操作；(3) 控制 CWA 代理與 Streamlit 更新頻率；(4) 縮小回傳和錯誤資訊；(5) 補上依賴、HTTP、功能回歸與部署測試證據。以上任何「待驗證」項目都不能記作「通過」。