# 0921temp CWA 網站：靜態掃描與修補建議報告

日期：2026-12-07（臺灣）  
目標：[helen861230-ux/0921temp](https://github.com/helen861230-ux/0921temp)，`main` commit `c755b9855cc74874e227037544532d308f3273c7`  
工作範圍：**掃描與提出修補建議；未修改或提交網站程式**。

## 2026-12-14 補充驗證｜四項安全檢查

[GitHub Actions 執行紀錄](https://github.com/helen861230-ux/0921temp/actions/runs/49273150557) · [受測版本 7824da95](https://github.com/helen861230-ux/0921temp/tree/7824da95f2519b960bb592686570e66855c47ce0) · [一頁摘要](https://helen861230-ux.github.io/0921temp/security/one-page-summary-2026-12-07.html)

**驗收仍待完成。** 工作流程成功代表取得下列證據。12/07 的四項程式碼發現與本次套件警示分別計算。GitHub Pages 提供靜態資源，無法據此推定 Next.js API 或 Streamlit 在正式環境的可達性。

| 項目 | 結果 | 後續驗收 |
|---|---|---|
| 第三方套件安全分析 | npm audit 回報 12 項警示，極高 2、高 3、中 7。Python 7 項依賴僅 1 項固定版本。 | 先核對極高與高風險套件的部署用途。Python 待查。 |
| 機密資訊掃描 | Kali Linux 2026.4 執行 Gitleaks，提交快照 0 命中。 | Git 歷史與部署祕密未涵蓋。 |
| 動態網站安全測試 | 本機首頁與 JSON 均回應 200，六區資料齊全。僅完成功能測試。 | ZAP 未執行。安全標頭與錯誤回應待驗。 |
| 網路及主機安全掃描 | 測試服務僅綁定 127.0.0.1，兩個靜態檔權限均為 0644。 | Nmap 未執行。正式主機與防火牆未驗證。 |

### 證據與修補優先順序

1. **先核對套件。** Ubuntu runner 使用 npm 11.19.1 分析 package-lock.json，依賴總數 446，含開發依賴。只保留統計，無法從這份紀錄判定個別套件、CVE、修正版或實際可利用性。先區分正式與開發用途，確認極高及高風險項目的影響，再規劃升級、功能回歸與複驗。requirements.txt 僅 Streamlit 固定為 1.50.0，需依實際部署清單補驗 Python 套件。未執行 pip-audit。
2. **確認機密管理。** 官方 Kali Rolling 容器掛載受測提交的唯讀檔案，Gitleaks 回傳 0，報告命中數 0。版本指令未提供有效版號，映像摘要為 `sha256:a79b63a1439fb97f56f1029996d85769660f739127ea1137e7f633b95aed9b93`。未追蹤檔案、過往提交、雲端設定及執行日誌不在範圍內。F-04 的日誌風險仍需另驗。若確認曾公開有效金鑰，應撤銷並輪替。
3. **補驗應用程式。** Python 暫時提供 docs 目錄，GET / 回傳 text/html，GET /weather.json 回傳 application/json，最新日期 2026-12-13。僅確認標題與六區資料。待在授權測試環境核對安全標頭、錯誤資訊最小化與角色權限，留存去識別化 HTTP 證據。
4. **確認主機邊界。** 0644 代表僅擁有者可寫入，檢查限本次 runner 的 index.html 與 weather.json。正式環境需以管理者提供的服務清單、防火牆設定與平台權限紀錄核對最小權限。未對 GitHub Pages 或 Streamlit 共用基礎設施進行網路掃描。

僅新增檢查紀錄及文件，未修補或複驗。人工審查與風險接受決議待填。

---

## 12/07 原始審查摘要

| 等級 | 發現 | 適用情境 | 建議 |
|---|---|---|---|
| 高 | F-01：`POST /api/sync` 無管理者授權與頻率限制 | Next.js 對外開放時 | 關閉公開同步入口，或加伺服器端管理者授權與節流 |
| 中 | F-02：`GET /api/cwa` 無嚴格 `limit` 驗證、無節流，可選回傳原始物件 | Next.js 對外開放時 | 限制參數、資料欄位與呼叫頻率；優先使用 SQLite 快取 |
| 中 | F-03：Streamlit「立即更新資料」可略過 15 分鐘一般節流 | Streamlit 對外開放時 | 管理者限定或改背景排程；所有觸發共用節流 |
| 低 | F-04：API 回傳例外內容，診斷腳本顯示部分金鑰 | API 錯誤／診斷日誌可能被查看時 | 統一外部錯誤，移除金鑰片段輸出 |

**關鍵限定：** 此 repo 文件描述本機展示，未提供公開服務網址。上表是程式碼缺陷及其在公開部署時的風險，**不代表目前存在已確認的公開可攻擊網站**。沒有執行利用程式、攻擊流量或線上掃描。

```mermaid
flowchart TD
    A["訪客 HTTP 請求"] --> B["Next.js API"]
    B --> C["CWA API 與金鑰"]
    B --> D["SQLite 寫入與查詢"]
    E["建議：授權、驗證、節流"] --> B
```

另一路資料流是 CWA／CODiS → Python ETL → `data.db` → Streamlit／Folium。此專案**沒有 Flask**，教學附圖的 Flask 架構不適用。

## 實際掃描紀錄

- 透過已連結的 GitHub 帳號取得上述 commit 的 **23 個原始碼與設定檔**（包含三個 Next.js API 路由、`lib/`、Python 更新／資料庫程式、前端、`package.json`、`requirements.txt` 與 `.gitignore`），複製至本次暫存工作區；沒有改動遠端 repo。
- 使用本機 `rg` 對以下類別做規則搜尋：公開路由與 HTTP 方法、`parseInt` 與輸入驗證、授權／節流、API 金鑰與 `Authorization`、原始回應與錯誤訊息、`force`／subprocess 更新、SQL 拼接與參數化查詢、危險 HTML／執行函式等；逐項追蹤上下文，排除單純關鍵字命中。
- 核查範圍不包括 `package-lock.json` 的即時弱點資料庫比對、Git 歷史祕密掃描、部署設定、主機與實際 HTTP 回應。本環境沒有 Semgrep／Bandit／ZAP／Nmap／Nikto，也無法連線下載專案依賴；**本報告是本機規則搜尋加人工程式碼確認，不是 Kali 工具或 DAST 的輸出**。
- 未執行 `npm audit`、`pip-audit`、ZAP、Nmap、Nikto、功能測試或動態重現。所有「預期驗證」均為日後可執行的測試條件，**不是本次通過結果**。

## 逐項發現與修補建議

### F-01｜高：匿名可觸發同步寫入（公開部署條件）

**掃描命中與確認：** [`app/api/sync/route.ts:8-20`](https://github.com/helen861230-ux/0921temp/blob/c755b9855cc74874e227037544532d308f3273c7/app/api/sync/route.ts#L8-L20) 的 POST 只檢查 `limit`，然後直接向 CWA 請求並呼叫 `ingestWeather`；[`lib/sync.ts:5-15`](https://github.com/helen861230-ux/0921temp/blob/c755b9855cc74874e227037544532d308f3273c7/lib/sync.ts#L5-L15) 對 SQLite 寫入。路由內未見授權、節流或並發限制。`GET` 回 405（同路由 43–50 行），但不能限制 POST。

**可能影響：** 若 API 對外可達，訪客可反覆消耗 CWA 請求額度與伺服器／資料庫資源。`UNIQUE` 防止相同觀測無限累加，仍有重複更新成本。沒有證據顯示訪客可提交任意測站內容。

**建議修法：** 首選僅由 CLI／排程進行同步並移除公開寫入路由；如 UI 必須操作，伺服器端驗證管理者身分與權限，加入來源與端點頻率限制、並發鎖、逾時與事件紀錄。

**未來驗證：** 在隔離測試環境，匿名 POST 應回 401／403 且不呼叫 CWA、不改 DB；管理者同步一次成功；短時間重複請求應受限。**本次未執行。**

### F-02｜中：即時代理輸入及資源控制不足

**掃描命中與確認：** [`app/api/cwa/route.ts:4-30`](https://github.com/helen861230-ux/0921temp/blob/c755b9855cc74874e227037544532d308f3273c7/app/api/cwa/route.ts#L4-L30) 用 `parseInt` 解析 `limit`，沒有數字格式或上限檢查；`raw=true` 回傳最多三筆未正規化原始物件。[`lib/cwa.ts:154-181`](https://github.com/helen861230-ux/0921temp/blob/c755b9855cc74874e227037544532d308f3273c7/lib/cwa.ts#L154-L181) 每次使用伺服器金鑰呼叫 CWA，設 `cache: "no-store"` 與 20 秒逾時；路由未見節流。

**可能影響：** 反覆呼叫會消耗資源和上游配額；`limit=100abc` 在 JavaScript 被解析為 100。CWA 對極端參數的實際反應未測。原始物件回傳增加不必要的資料面；沒有證據顯示成功回應直接含金鑰。

**建議修法：** 採嚴格數字格式與 1–5000（或較小業務上限）驗證；限制 `county`／`stationId` 長度；移除 `raw` 對外選項；用短期快取或由 SQLite 供前端讀取，並加入節流。

**未來驗證：** 非法 `limit` 返回 400 且不上游；超量返回受控狀態；正常請求只返回核定欄位。**本次未執行。**

### F-03｜中：Streamlit 強制更新繞過一般節流（公開部署條件）

**掃描命中與確認：** [`app.py:18-26`](https://github.com/helen861230-ux/0921temp/blob/c755b9855cc74874e227037544532d308f3273c7/app.py#L18-L26) 顯示「立即更新資料」按鈕並傳 `force=True`；[`auto_update.py:19-41`](https://github.com/helen861230-ux/0921temp/blob/c755b9855cc74874e227037544532d308f3273c7/auto_update.py#L19-L41) 僅對非 force 請求套用 900 秒檢查，之後執行 Node 同步、回補與 CSV 匯出。

**可能影響：** 若 Streamlit 開放給訪客，任何人可多次啟動昂貴更新；鎖防同時執行但不防連續觸發。本機綁 `127.0.0.1` 的部署風險較低。

**建議修法：** 限管理者使用強制更新，或改為排程更新，UI 只讀；所有觸發方式共享冷卻時間與執行狀態。

**未來驗證：** 訪客無法強制更新，重複點擊不會連續發出 CWA 請求，正常顯示與 CSV 仍可用。**本次未執行。**

### F-04｜低：錯誤與診斷內容可能透露內部資訊

**掃描命中與確認：** [`app/api/cwa/route.ts:32-39`](https://github.com/helen861230-ux/0921temp/blob/c755b9855cc74874e227037544532d308f3273c7/app/api/cwa/route.ts#L32-L39)、[`app/api/weather/route.ts:41-48`](https://github.com/helen861230-ux/0921temp/blob/c755b9855cc74874e227037544532d308f3273c7/app/api/weather/route.ts#L41-L48)、[`app/api/sync/route.ts:31-38`](https://github.com/helen861230-ux/0921temp/blob/c755b9855cc74874e227037544532d308f3273c7/app/api/sync/route.ts#L31-L38) 將例外 `message` 回給用戶；[`scripts/inspect-cwa.mjs:37-50`](https://github.com/helen861230-ux/0921temp/blob/c755b9855cc74874e227037544532d308f3273c7/scripts/inspect-cwa.mjs#L37-L50) 顯示金鑰前七碼／後四碼並可能輸出上游錯誤文字。

**可能影響：** 某些例外會透露內部設定或檔案路徑；診斷輸出可能流入共享日誌。未證實完整金鑰已洩漏。

**建議修法：** 對外回傳固定錯誤代碼／一般訊息；內部日誌遮罩請求 URL、金鑰與上游回應；診斷腳本不顯示金鑰片段。

**未來驗證：** 模擬缺金鑰、DB 不可寫與上游錯誤，檢查 HTTP 回應與日誌不含金鑰、其片段或敏感路徑。**本次未執行。**

## 未發現直接證據與未覆蓋範圍

- 已檢查的 SQLite 寫入與查詢使用預備語句／佔位參數（`lib/db.ts:114-169,186-222`；`database.py:144-153`）；Python 動態表名來自固定的 `active_table()` 返回值。**未見這些路徑的直接 SQL 注入證據**，不等同整個系統已被證明無 SQL 注入。
- `.gitignore` 排除 `.env*`、`.db`、`*.pem`；所讀 commit 檔案樹未包含實際金鑰。**未掃 Git 歷史或部署祕密**。
- 未檢查公開部署的 TLS、HTTP 安全標頭、Cookie、開放埠、第三方服務限額、真實登入機制與套件 CVE；不能標「通過」。
- `package.json` 和 `requirements.txt` 已取得，但依賴是否存在已知漏洞需實際執行 `npm audit`、`pip-audit` 或等效資料庫比對；本次未執行。

## 交付判定與下一步

| 項目 | 狀態 |
|---|---|
| 23 檔靜態規則搜尋＋逐項程式碼確認 | **完成** |
| 修補方案與未來驗證條件 | **完成（建議）** |
| 網站程式修補、diff、修補後複驗 | **未執行（本次範圍外）** |
| Kali／ZAP 動態掃描、依賴 CVE 掃描、部署驗證 | **未執行** |

若後續只需要更完整的掃描證據，可在可運行的隔離環境提供專案副本與本機測試網址，補上依賴掃描及 ZAP Baseline；這不要求先安裝整套 Kali Linux。任何新證據均應記錄工具版本、目標、時間、輸出與人工判讀，並明確更新本報告的狀態。

參考：[OWASP API4:2023 資源耗用](https://api-security.owasp.org/editions/2023/en/0xa4-unrestricted-resource-consumption/)、[ZAP Baseline](https://www.zaproxy.org/docs/docker/baseline-scan/)、[npm audit](https://docs.npmjs.com/cli/commands/npm-audit/)。