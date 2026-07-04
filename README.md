# Skill Checker + Packager (Skill 檢查與打包工具)

![Badge](https://img.shields.io/badge/Status-Production--Ready-brightgreen)
![Node Version](https://img.shields.io/badge/Node.js-%3E%3D18.0.0-blue)
![Python Version](https://img.shields.io/badge/Python-%3E%3D3.8-blue)

這是一個專為 AI Skill 開發者設計的工具：既能**體檢**專案的可移植性與最佳實踐，也能把 code-heavy 的 skill（多支程式 + 素材 + subprocess 編排）**打包搬到其他電腦**，並在乾淨環境**驗收**、擋下漏檔與密鑰外洩。

## 🚀 核心功能

- **靜態程式碼掃描**：偵測硬編碼的絕對路徑、平台相關的非法路徑分隔符。
- **專案結構驗證**：檢查是否包含必要的引導文檔 (`README.md`, `SKILL.md`)。
- **IDE 相容性檢查**：驗證 `.agent/skills` 或 `.github/skills` 的結構完整性。
- **文件準確性實測**：自動提取文檔中的路徑並驗證其真實存在性以及在程式碼中的引用。
- **環境依賴聲明**：確保專案清晰定義了 Node.js/Python 版本要求與依賴套件清單。
- **視覺化報告**：自動生成包含修復優先級與建議的 Markdown 檢查報告。
- **打包與搬機**：整包搬、剔除密鑰/暫存，產出 zip；驗收關卡擋下「引用逃出資料夾」與「密鑰混入包」（詳見下方〈打包與搬機〉）。

## 🛠️ 安裝與執行

### 前置要求
- Node.js >= 18.0.0（`checker.js` 檢查器）
- Python >= 3.8（`checker.py` 檢查器 + `packer.py`/`verify_pack.py`/`package.py` 打包驗收）
  - Windows 上裸 `python` 可能是商店假捷徑，請用實際 python 全路徑或 `py -3`。

### 快速開始
1. 將此專案複製到您的本地環境。
2. 進入專案目錄執行：
   ```bash
   npm install
   ```
3. 檢查您的 Skill 專案：
   ```bash
   node checker.js <您的專案路徑>
   ```
4. **自動修復專案缺陷**：
   執行以下指令，工具將自動初始化 Git、建立 `.gitignore` 以及生成缺少的基礎文件：
   ```bash
   node checker.js --fix <您的專案路徑>
   ```

## 📊 產出物說明

執行完成後，工具會在目標專案根目錄生成以下檔案：
- `skill-check-report.md`: 詳細的檢查報告，包含分佈統計、錯誤明細及修復建議。
- `skill-check-results.json`: 機器可讀的檢查結果，適合整合進 CI/CD 流程。

## 🔍 檢查類別 (Check Categories)

- **路徑管理**：確保路徑跨平台且描述一致。
- **專案結構**：驗證組件整合度與入口文檔。
- **IDE 相容性**：支援 Antigravity 與 VSCode 等主流代碼助手。
- **文件準確性**：保證文檔中的範例與操作的可執行性。
- **版本管理**：檢查 Git 初始化與 `.gitignore` 的完備性。
- **環境依賴**：驗證版本聲明與依賴清單。

## 🔧 自定義檢查規則
您可以修改 `checklist.json` 來調整檢查權重、新增自定義規則或修改修復建議的模板。

## 打包與搬機

除了原有的可攜性體檢，本工具能把 code-heavy 的 skill 打包成 zip 搬到別台電腦：

| 模式 | 指令 |
| :--- | :--- |
| 體檢 | `python checker.py <skill>` |
| 打包 | `python packer.py <skill> [輸出夾]` |
| 驗收 | `python verify_pack.py <pack.zip>` |
| 一鍵（體檢→打包→驗收） | `python package.py <skill>` |

- 打包採「整包搬、只剔除壞的」：密鑰/設定/暫存/`.git` 依 `pack-exclude.json` 排除，其餘全收。
- 驗收會擋下「引用逃出資料夾」與「密鑰混入包」；若包內有 `check_setup.py`/`test_*.py`，會在乾淨環境試跑（**會執行包內程式碼，只驗收你信任的包**）。
- Windows 上裸 `python` 可能是商店假捷徑，請用實際 python 全路徑或 `py -3`。

---
*Powered by DeepMind Advanced Agentic Coding Team*
