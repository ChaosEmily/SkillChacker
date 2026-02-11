# Universal Skill Checker

通用型 Skill 檢查工具，用於驗證 skill 專案是否符合通用性、可移植性和最佳實踐標準。

## 功能特點

- ✅ **全面檢查**：涵蓋 8 大類別、30+ 個檢查項目
- 🔍 **自動化掃描**：自動掃描程式碼、文檔和專案結構
- 📊 **詳細報告**：生成 Markdown 和 JSON 格式的檢查報告
- 🎯 **優先級排序**：根據嚴重程度自動排序修復項目
- 💡 **修復建議**：針對每個問題提供具體的修復建議和範例
- 🌐 **跨平台支援**：支援 Windows、Linux、macOS

## 檢查類別

### 1. 路徑管理
- 避免使用絕對路徑
- 確保路徑描述與實際一致
- 使用跨平台路徑分隔符

### 2. 專案結構
- 相關組件整合在同一專案
- 清晰的資料流向
- 存在統一入口文檔

### 3. IDE 相容性
- 支援多種 IDE/code agent
- 正確的 skill 資料夾位置

### 4. 文件準確性
- README 與程式碼一致
- 範例路徑正確
- 操作步驟可執行

### 5. 版本管理
- 使用 Git 版本控制
- 存在並正確設定 .gitignore
- 不包含測試資料在發布版本

### 6. 環境依賴聲明
- 聲明 Node.js/Python 版本
- 說明支援的作業系統
- 列出所有依賴套件
- 提供安裝說明

### 7. 跨平台測試
- 文檔說明已測試的平台
- 包含跨平台測試指引

### 8. 使用者友善性
- 提供快速開始指南
- 錯誤訊息清晰
- 不需要手動刪除檔案
- 最小化環境依賴

## 安裝

### Python 版本

需要 Python 3.7 或更高版本。

```bash
# 無需額外安裝，只需確保有 Python 3
python3 --version
```

### JavaScript 版本

需要 Node.js 14 或更高版本。

```bash
# 無需額外安裝，只需確保有 Node.js
node --version
```

## 使用方法

### 基本用法

**Python:**
```bash
python3 checker.py /path/to/your/skill
```

**JavaScript:**
```bash
node checker.js /path/to/your/skill
```

### 範例

檢查位於 `~/projects/my-skill` 的專案：

**Python:**
```bash
python3 checker.py ~/projects/my-skill
```

**JavaScript:**
```bash
node checker.js ~/projects/my-skill
```

### 輸出檔案

檢查完成後，會在專案根目錄生成兩個檔案：

1. **skill-check-report.md** - 人類可讀的完整報告
2. **skill-check-results.json** - 結構化的檢查結果（供工具使用）

## 報告範例

```markdown
# Skill 檢查報告

**專案名稱**: my-awesome-skill  
**檢查時間**: 2026-02-11 14:30:00  
**整體評分**: 85/100

## 摘要

- ✅ 通過: 25 項
- ⚠️  警告: 3 項
- ❌ 錯誤: 2 項
- ℹ️  資訊: 1 項

---

## 詳細結果

### ✅ 通過的檢查 (25 項)
- 使用跨平台路徑分隔符 (路徑管理)
- 存在統一入口文檔 (專案結構)
- 使用 Git 版本控制 (版本管理)
...

### ❌ 需要修復的錯誤 (2 項)

#### 避免使用絕對路徑

**類別**: 路徑管理  
**訊息**: ✗ 避免使用絕對路徑 (發現 3 個問題)

**發現位置**:
- `src/index.js:15` - const dataPath = 'D:/projects/data/input.txt';
- `src/utils.js:42` - const configPath = '/home/user/config.json';

**修復建議**:
將絕對路徑改為相對路徑，使用 path.join() 或 os.path.join() 來處理路徑

修復前:
```
const dataPath = 'D:/projects/data/input.txt';
```

修復後:
```
const dataPath = path.join(__dirname, 'data', 'input.txt');
```

---

### 修復優先級

#### 🔴 高優先級（必須修復）
- 避免使用絕對路徑
- 存在 .gitignore 檔案

#### 🟡 中優先級（建議修復）
- 聲明 Node.js 版本
- 說明支援的作業系統
- 提供快速開始指南
```

## 在不同 IDE 中使用

### VSCode

1. 開啟終端機（Terminal > New Terminal）
2. 執行檢查指令：
   ```bash
   python3 checker.py .
   # 或
   node checker.js .
   ```
3. 查看生成的報告檔案

### Antigravity

1. 在 command palette 中執行
2. 或通過終端運行檢查腳本

### 任何其他 IDE

只要能執行 Python 或 Node.js 腳本即可使用此工具。

## 整合到 CI/CD

### GitHub Actions

創建 `.github/workflows/skill-check.yml`：

```yaml
name: Skill Quality Check

on: [push, pull_request]

jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      
      - name: Set up Python
        uses: actions/setup-python@v4
        with:
          python-version: '3.x'
      
      - name: Run Skill Checker
        run: |
          python3 checker.py .
      
      - name: Upload Report
        uses: actions/upload-artifact@v3
        if: always()
        with:
          name: skill-check-report
          path: skill-check-report.md
```

### GitLab CI

創建或修改 `.gitlab-ci.yml`：

```yaml
skill-check:
  image: python:3.9
  script:
    - python3 checker.py .
  artifacts:
    paths:
      - skill-check-report.md
      - skill-check-results.json
    when: always
```

## 自訂檢查規則

你可以修改 `checklist.json` 來自訂檢查規則：

```json
{
  "categories": [
    {
      "id": "custom_category",
      "name": "自訂類別",
      "checks": [
        {
          "id": "custom_check",
          "name": "自訂檢查項目",
          "severity": "warning",
          "description": "檢查描述",
          "check_logic": {
            "type": "code_scan",
            "patterns": ["your_pattern"]
          },
          "fix_suggestion": {
            "description": "修復建議"
          }
        }
      ]
    }
  ]
}
```

## 進階用法

### 只檢查特定類別

編輯腳本，在 `runAllChecks()` 中過濾特定類別：

```javascript
// 只檢查路徑管理和版本控制
const categoriesToCheck = ['path_management', 'version_control'];
for (const category of this.checklist.categories) {
  if (categoriesToCheck.includes(category.id)) {
    // ... 執行檢查
  }
}
```

### 設定嚴重程度閾值

修改退出條件，例如只在有錯誤時退出：

```javascript
if (errors > 0) {
  process.exit(1);
} else {
  process.exit(0);
}
```

## 常見問題

### Q: 檢查器報告誤報怎麼辦？

A: 檢查器使用靜態分析，可能會有誤報。你可以：
1. 檢視具體情況判斷是否真的需要修復
2. 修改 `checklist.json` 調整檢查規則
3. 在程式碼中添加註釋說明為何使用特定寫法

### Q: 如何跳過某些檢查？

A: 編輯 `checklist.json`，移除不需要的檢查項目，或將其 `severity` 改為 `info`。

### Q: 支援其他程式語言嗎？

A: 目前主要支援 JavaScript/TypeScript 和 Python。要支援其他語言，需要在 `checker.py` 或 `checker.js` 中添加相應的檔案副檔名和檢查邏輯。

### Q: 可以在 pre-commit hook 中使用嗎？

A: 可以！創建 `.git/hooks/pre-commit` 檔案：

```bash
#!/bin/sh
python3 checker.py . || exit 1
```

記得設定執行權限：`chmod +x .git/hooks/pre-commit`

## 貢獻

歡迎提交 issue 和 pull request 來改進這個工具！

## 授權

MIT License

## 聯絡方式

如有問題或建議，請開 issue 討論。

---

**提示**：定期運行此檢查工具，可以確保你的 skill 保持高品質且易於被他人使用！
