# 設計：SkillChecker 擴充為「體檢 → 打包 → 驗收」工具

**日期**：2026-07-03
**狀態**：待使用者複審
**專案**：`D:\Projects\skill\SkillChecker`

---

## 1. 背景與問題

打包 code-heavy 的 skill（多支 `.py` + 素材 + subprocess 編排）搬到別台電腦時，曾漏掉「重建網頁」相關程式碼。根因：

1. **主因**：打包靠「AST 追 import」挑檔，但被 `subprocess.run(["xxx.py"])` 叫的腳本沒有 import 邊，追不到 → 漏收。
2. **次因**：非 `.py` 的執行期資產（`.j2`/`.css`/`.js`/`.html` 板模）靠字串路徑 `read_text` 載入，AST 完全看不到。

SkillChecker 目前是純靜態檢查器（linter），檢查可攜性但**不打包、不搬檔、不追相依**。本設計把它擴充成能實際打包並驗收的工具。

## 2. 目標與非目標

**目標**
- 可靠地把一個 code-heavy skill 打包成可搬去別台電腦的 zip，且**不漏檔**。
- 打包後在乾淨環境自動驗收，缺檔 / 藏密鑰 / 引用逃出資料夾當場擋下。
- 保留現有檢查功能不變（原 24/26 體檢行為完全保留）。

**非目標（明確排除）**
- **不做給一般非工程背景使用者「普遍適用」**。純文字 / markdown-only 的 skill 沒有相依問題，用不到本工具的核心價值；那類直接 zip 或放同步 repo 即可。
- 不做「在乾淨環境真的跑主流程」（需入口宣告 + 帳密，難通用）——驗收只到「靜態 + 跑自帶測試」。
- 不改變 `checker.py` 既有檢查邏輯。

**定位決策**：本工具服務對象＝**寫 code 的 skill 作者（含同事）**。SKILL.md 的 `universal-skill-checker` 定位調整為「code-heavy skill 的體檢＋打包＋驗收」，拿掉「universal」的過度宣稱。

## 3. 整體架構

三個模式 + 一支一鍵編排（沿用 `finish_upload.py` 的「主程式用 subprocess 依序叫子程式」模式）：

| 模式 | 指令 | 職責 | 新/舊 |
|---|---|---|---|
| 體檢 | `python checker.py <skill>` | 現有可攜性檢查 | 保留不動 |
| 打包 | `python packer.py <skill>` | 整包搬、剔除壞的 → 產 zip + 打包清單 | 新增 |
| 驗收 | `python verify_pack.py <zip>` | 解壓乾淨環境 → 閉包檢查 + 密鑰掃描 + 跑自帶測試 | 新增 |
| 一鍵 | `python package.py <skill>` | 體檢 → 打包 → 驗收 依序跑，出總結 | 新增 |

**資料流**：
```
<skill 資料夾>
  └─(checker.py 體檢；有 error 先警告/擋)
       └─(packer.py：複製整夾 − 排除清單 → staging → zip + _PACK_MANIFEST.txt)
            └─(verify_pack.py：解壓到 temp → 3 關驗收 → 報告)
```

## 4. 元件規格

### 4.1 `packer.py`（打包引擎）
- 輸入：skill 資料夾路徑。
- 讀 `pack-exclude.json` 取得排除規則（可調）。
- 把整個資料夾複製到暫存 staging 目錄，**預設全收**，只剔除排除清單命中的。
- 壓成 `<skill名>_pack_YYYY-MM-DD.zip`。
- 產 `_PACK_MANIFEST.txt`：列出「收了哪些」「剔除了哪些、為什麼」（透明可稽核）。
- 產包內 `解壓後上手.md`：被剔除、換機要自己補的檔（如 `config.py` 照 `config.example.py` 建）、需要的 Python/Node 版本、路徑/使用者名要換的提醒。

### 4.2 `pack-exclude.json`（排除清單 — 唯一「會丟東西」處）
預設剔除四類，其餘全收（保留所有 `.example` 範本）：
- **密鑰/機器專屬**：`config.py`、`.env`、`*api_key*`、`.credentials*`、`wp_session.json`、`*.pre-*`（同檔備份）
- **自動產生**：`*_state.json`、`*-results.json`、`*.log`、`skill-check-report.md`、`skill-check-results.json`
- **暫存/垃圾**：`__pycache__/`、`*.pyc`、`.pytest_cache/`
- **版控內部**：`.git/`

> 安全性論證：資料夾內預設全收、只主動丟這四類 → 不可能漏掉「資料夾內的真實依賴」。病根「用猜的挑子集」被反轉為「預設全收、只剔壞的」。

### 4.3 `verify_pack.py`（驗收 — 全自動、免帳密）
解壓 zip 到乾淨臨時資料夾，跑三關：
1. **閉包檢查**：掃包內所有程式，抽出引用（local `import`、subprocess 字串 `.py` 目標、`open`/`read_text` 的資產路徑），確認每個都指向**包內**存在的檔。命中「指向包外絕對路徑」或「剔太多導致缺檔」→ 失敗。
2. **密鑰掃描**：掃包內容有無 `AIza`、`ghp_`、`Bearer `、`-----BEGIN * PRIVATE KEY-----`、`*_API_KEY=` 實值 → 命中即失敗。
3. **自帶測試**：包內若有 `check_setup.py` / `test_*.py`，在乾淨環境用該包 Python 跑；**無測試則跳過**（不強迫）。
- 關卡 1、2 任一失敗 → 驗收不通過、exit 非 0。關卡 3 失敗 → 警告（不一定擋，因可能缺帳密）。

### 4.4 `package.py`（一鍵編排）
依序 `checker.py` → `packer.py` → `verify_pack.py`，任一步致命失敗即中止並回報是哪步、為什麼。輸出一份彙整總結。

### 4.5 `checker.py`（重用為 pre-flight）
不改邏輯。`package.py` 先叫它；其既有的「絕對路徑偵測」正好與閉包檢查互補。
（可選）`checklist.json` 新增兩條體檢：「引用不可逃出資料夾」「密鑰勿入包」——與驗收關卡對齊，讓體檢階段就先提醒。

## 5. 產出物
- `<skill名>_pack_YYYY-MM-DD.zip`（可搬的包，內含 `解壓後上手.md`）
- `_PACK_MANIFEST.txt`（打包清單，收/剔明細）
- 驗收報告（沿用現有 report 風格，人可讀 + JSON）

## 6. 影響範圍與回滾
- **新增**：`packer.py`、`verify_pack.py`、`package.py`、`pack-exclude.json`
- **修改**：`SKILL.md`、`README.md`（新模式說明 + 定位修正）；（可選）`checklist.json` 加兩條
- **不動**：`checker.py`、`checklist.json` 既有條目 → 原檢查行為完全保留
- **回滾**：repo 有 git（master）。改壞 `git reset --hard`；新增檔直接刪。

## 7. 成功條件與邊界情況（驗收測試）

**成功長這樣**：拿 `vb-product-upload-skill` 跑 `package.py`，產出的 zip 解壓到全新資料夾後，閉包檢查 0 缺檔、密鑰掃描 0 命中、`check_setup.py` 可跑。

**必測邊界**：
1. skill 用 `subprocess.run(["x.py"])` 叫另一支 → 閉包檢查確認 `x.py` 在包內（正例應過）。
2. skill 引用包外絕對路徑（`C:\KE\...`）→ 閉包檢查應**失敗**並指出。
3. skill 藏 `config.py`（含 key）→ 應被排除清單剔除；若改藏在別的檔名 → 密鑰掃描應**攔截**。
4. 純 markdown skill（無程式）→ 打包成功、閉包/密鑰皆過、自帶測試跳過（不報錯）。
5. skill 引用 `.j2`/`.css` 素材 → 素材在包內則過；被排除清單誤剔 → 閉包檢查應抓到缺檔（防過度排除）。
6. 目標無 Python → `解壓後上手.md` 明列版本需求。

模糊的「能打包就好」不算成功；以上 6 條可驗證條件全過才算。
