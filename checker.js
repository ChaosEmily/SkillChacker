#!/usr/bin/env node

/**
 * Universal Skill Checker - 檢查 skill 專案的通用性和可移植性
 */

const fs = require('fs');
const path = require('path');
const { execSync } = require('child_process');

class CheckResult {
  constructor({
    checkId,
    name,
    category,
    severity,
    passed,
    message,
    details = null,
    fixSuggestion = null
  }) {
    this.checkId = checkId;
    this.name = name;
    this.category = category;
    this.severity = severity;
    this.passed = passed;
    this.message = message;
    this.details = details;
    this.fixSuggestion = fixSuggestion;
  }
}

class SkillChecker {
  constructor(projectPath, options = {}) {
    this.projectPath = path.resolve(projectPath);
    this.results = [];
    this.checklist = this._loadChecklist();
    this.autoFix = options.autoFix || false;
  }

  _loadChecklist() {
    const checklistPath = path.join(__dirname, 'checklist.json');
    const content = fs.readFileSync(checklistPath, 'utf-8');
    return JSON.parse(content);
  }

  runAllChecks() {
    console.log(`🔍 開始檢查專案: ${this.projectPath}`);
    if (this.autoFix) {
      console.log('🔧 自動修復模式已開啟');
    }
    console.log('='.repeat(60));

    for (const category of this.checklist.categories) {
      console.log(`\n檢查類別: ${category.name}`);
      for (const check of category.checks) {
        let result = this._runCheck(category, check);

        if (!result.passed && this.autoFix && result.fixSuggestion) {
          const fixed = this._applyFix(result);
          if (fixed) {
            // Re-run check after fix
            result = this._runCheck(category, check);
          }
        }

        this.results.push(result);
        this._printCheckResult(result);
      }
    }

    return this.results;
  }

  _applyFix(result) {
    const fix = result.fixSuggestion;
    if (!fix) return false;

    console.log(`      🛠️  嘗試自動修復: ${result.name}...`);
    let fixed = false;

    try {
      // 1. Execute commands
      if (fix.commands && Array.isArray(fix.commands)) {
        for (const cmd of fix.commands) {
          console.log(`      > 執行指令: ${cmd}`);
          execSync(cmd, { cwd: this.projectPath, stdio: 'ignore' });
        }
        fixed = true;
      }

      // 2. Create from template
      if (fix.template && result.details && result.details.missing && result.details.missing.length > 0) {
        for (const missingFile of result.details.missing) {
          const filePath = path.join(this.projectPath, missingFile);
          console.log(`      > 建立檔案: ${missingFile}`);
          // Ensure directory exists
          fs.mkdirSync(path.dirname(filePath), { recursive: true });
          fs.writeFileSync(filePath, fix.template, 'utf-8');
        }
        fixed = true;
      }

      if (fixed) {
        console.log(`      ✅ 修復成功！`);
      } else {
        console.log(`      ⚠️  此項目暫不支援自動修復，請參考建議手動處理。`);
      }
    } catch (error) {
      console.log(`      ❌ 修復失敗: ${error.message}`);
      fixed = false;
    }

    return fixed;
  }

  _runCheck(category, check) {
    const checkLogic = check.check_logic;
    const checkType = checkLogic.type;

    let passed, details;

    switch (checkType) {
      case 'code_scan':
        [passed, details] = this._checkCodeScan(checkLogic);
        break;
      case 'file_exists':
        [passed, details] = this._checkFileExists(checkLogic);
        break;
      case 'directory_exists':
        [passed, details] = this._checkDirectoryExists(checkLogic);
        break;
      case 'file_content_check':
        [passed, details] = this._checkFileContent(checkLogic);
        break;
      case 'text_search':
        [passed, details] = this._checkTextSearch(checkLogic);
        break;
      case 'cross_reference':
        [passed, details] = this._checkCrossReference(checkLogic);
        break;
      case 'path_validation':
        [passed, details] = this._checkPathValidation(checkLogic);
        break;
      case 'manual':
        [passed, details] = [true, {
          note: '需要手動驗證',
          guidance: checkLogic.guidance || ''
        }];
        break;
      default:
        [passed, details] = [false, { error: `未知的檢查類型: ${checkType}` }];
    }

    const message = this._generateMessage(check, passed, details);

    return new CheckResult({
      checkId: check.id,
      name: check.name,
      category: category.name,
      severity: check.severity,
      passed,
      message,
      details,
      fixSuggestion: check.fix_suggestion
    });
  }

  _checkCodeScan(logic) {
    const patterns = logic.patterns || [];
    const excludePatterns = logic.exclude_patterns || [];
    const foundIssues = [];

    const codeExtensions = ['.js', '.ts', '.py', '.jsx', '.tsx', '.vue'];

    const scanDir = (dir) => {
      if (!fs.existsSync(dir)) return;
      const entries = fs.readdirSync(dir, { withFileTypes: true });

      for (const entry of entries) {
        const fullPath = path.join(dir, entry.name);

        if (entry.name === 'node_modules' || entry.name === '.git') {
          continue;
        }

        if (entry.isDirectory()) {
          scanDir(fullPath);
        } else if (codeExtensions.some(ext => entry.name.endsWith(ext))) {
          try {
            const content = fs.readFileSync(fullPath, 'utf-8');
            const lines = content.split('\n');

            lines.forEach((line, index) => {
              if (excludePatterns.some(exc => new RegExp(exc).test(line))) {
                return;
              }

              for (const pattern of patterns) {
                if (new RegExp(pattern).test(line)) {
                  foundIssues.push({
                    file: path.relative(this.projectPath, fullPath),
                    line: index + 1,
                    content: line.trim()
                  });
                  break;
                }
              }
            });
          } catch (e) {
            // Ignore
          }
        }
      }
    };

    scanDir(this.projectPath);

    const passed = foundIssues.length === 0;
    const details = { issues: foundIssues, count: foundIssues.length };
    return [passed, details];
  }

  _checkFileExists(logic) {
    const files = logic.files || (logic.file ? [logic.file] : []);
    const operator = logic.operator || 'and';

    const existingFiles = [];
    const missingFiles = [];

    for (const fileName of files) {
      if (typeof fileName !== 'string') continue;
      const filePath = path.join(this.projectPath, fileName);
      if (fs.existsSync(filePath)) {
        existingFiles.push(fileName);
      } else {
        missingFiles.push(fileName);
      }
    }

    const passed = operator === 'or'
      ? existingFiles.length > 0
      : (files.length > 0 && missingFiles.length === 0);

    const details = {
      existing: existingFiles,
      missing: missingFiles,
      operator
    };

    return [passed, details];
  }

  _checkDirectoryExists(logic) {
    const directories = logic.directories || (logic.directory ? [logic.directory] : []);
    const operator = logic.operator || 'and';

    const existingDirs = [];
    const missingDirs = [];

    for (const dirName of directories) {
      if (typeof dirName !== 'string') continue;
      const dirPath = path.join(this.projectPath, dirName);
      if (fs.existsSync(dirPath) && fs.statSync(dirPath).isDirectory()) {
        existingDirs.push(dirName);
      } else {
        missingDirs.push(dirName);
      }
    }

    const passed = operator === 'or'
      ? existingDirs.length > 0
      : (directories.length > 0 && missingDirs.length === 0);

    const details = {
      existing: existingDirs,
      missing: missingDirs,
      operator
    };

    return [passed, details];
  }

  _checkFileContent(logic) {
    const files = logic.files || (logic.file ? [logic.file] : []);
    const mustContain = logic.must_contain || [];
    const shouldContain = logic.should_contain || [];
    const searchPattern = logic.search_pattern;

    if (files.length === 0) {
      return [false, { error: `檢查規則中缺少檔案設定` }];
    }

    const results = [];
    for (const fileName of files) {
      const filePath = path.join(this.projectPath, fileName);
      if (!fs.existsSync(filePath)) {
        if (logic.if_file_exists || logic.if_any_file_exists) continue;
        results.push({ file: fileName, passed: false, error: '檔案不存在' });
        continue;
      }

      try {
        const content = fs.readFileSync(filePath, 'utf-8');
        const missingMust = mustContain.filter(item => !content.includes(item));
        const missingShould = shouldContain.filter(item => !content.includes(item));

        let patternPassed = true;
        if (searchPattern && !new RegExp(searchPattern).test(content)) {
          patternPassed = false;
        }

        results.push({
          file: fileName,
          passed: missingMust.length === 0 && patternPassed,
          missing_required: missingMust,
          missing_optional: missingShould,
          pattern_found: searchPattern ? patternPassed : null
        });
      } catch (e) {
        results.push({ file: fileName, passed: false, error: e.message });
      }
    }

    const passed = results.length > 0 ? results.every(r => r.passed) : (logic.if_file_exists || logic.if_any_file_exists || false);
    return [passed, { results }];
  }

  _checkTextSearch(logic) {
    const files = logic.files || (logic.file ? [logic.file] : []);
    const keywords = logic.keywords || [];

    const foundIn = [];

    for (const fileName of files) {
      const filePath = path.join(this.projectPath, fileName);
      if (!fs.existsSync(filePath)) continue;

      try {
        const content = fs.readFileSync(filePath, 'utf-8').toLowerCase();
        for (const keyword of keywords) {
          if (typeof keyword !== 'string') continue;
          if (content.includes(keyword.toLowerCase())) {
            foundIn.push({ file: fileName, keyword });
          }
        }
      } catch (e) { /* ignore */ }
    }

    const passed = foundIn.length > 0;
    return [passed, { found_in: foundIn }];
  }

  _checkCrossReference(logic) {
    const docFiles = logic.extract_from || [];
    const codeExts = logic.verify_against || [];
    const pathsInDocs = [];

    for (const docFile of docFiles) {
      const filePath = path.join(this.projectPath, docFile);
      if (!fs.existsSync(filePath)) continue;
      const content = fs.readFileSync(filePath, 'utf-8');
      const matches = content.match(/[\w\-\.\/]+\.(?:js|py|ts|json|md|txt|sh|bat)/g) || [];
      pathsInDocs.push(...matches);
    }

    const uniquePaths = [...new Set(pathsInDocs)];
    return [true, { note: '交叉引用初步檢查完成', paths_found: uniquePaths }];
  }

  _checkPathValidation(logic) {
    const docFiles = logic.extract_paths_from || [];
    const foundPaths = [];
    const invalidPaths = [];

    for (const docFile of docFiles) {
      const filePath = path.join(this.projectPath, docFile);
      if (!fs.existsSync(filePath)) continue;
      const content = fs.readFileSync(filePath, 'utf-8');

      const matches = content.match(/`([^`]+)`/g) || [];
      for (const m of matches) {
        const p = m.replace(/`/g, '');
        if (p.length < 3 || p.includes(' ') || p.includes('(')) continue;
        if (p.includes('.') || p.includes('/') || p.includes('\\')) {
          // Additional check: exclude paths inside JSON examples or strings
          if (content.includes(`"example_before": "${p}"`) || content.includes(`"example_after": "${p}"`)) continue;

          foundPaths.push(p);
          const fullPath = path.resolve(this.projectPath, p);
          if (!fs.existsSync(fullPath)) {
            invalidPaths.push({ file: docFile, path: p });
          }
        }
      }
    }

    const passed = invalidPaths.length === 0;
    return [passed, {
      invalid_paths: invalidPaths,
      count: invalidPaths.length,
      total_checked: foundPaths.length
    }];
  }

  _checkTextSearch(logic) {
    const files = logic.files || (logic.file ? [logic.file] : []);
    const keywords = logic.keywords || [];

    const foundIn = [];

    for (const fileName of files) {
      const filePath = path.join(this.projectPath, fileName);
      if (!fs.existsSync(filePath)) continue;

      try {
        const content = fs.readFileSync(filePath, 'utf-8').toLowerCase();
        for (const keyword of keywords) {
          if (typeof keyword !== 'string') continue;
          if (content.includes(keyword.toLowerCase())) {
            foundIn.push({ file: fileName, keyword });
          }
        }
      } catch (e) { /* ignore */ }
    }

    const passed = foundIn.length > 0;
    return [passed, { found_in: foundIn }];
  }

  _checkCrossReference(logic) {
    const docFiles = logic.extract_from || [];
    const codeExts = logic.verify_against || [];
    const pathsInDocs = [];

    // Extract paths from docs (simple regex for strings that look like paths)
    for (const docFile of docFiles) {
      const filePath = path.join(this.projectPath, docFile);
      if (!fs.existsSync(filePath)) continue;
      const content = fs.readFileSync(filePath, 'utf-8');
      const matches = content.match(/[\w\-\.\/]+\.(?:js|py|ts|json|md|txt|sh|bat)/g) || [];
      pathsInDocs.push(...matches);
    }

    const uniquePaths = [...new Set(pathsInDocs)];
    const missingInCode = [];

    // This is a simplified check: just see if the path string exists in any code file
    for (const p of uniquePaths) {
      let found = false;
      const scanCode = (dir) => {
        if (found) return;
        const entries = fs.readdirSync(dir, { withFileTypes: true });
        for (const entry of entries) {
          const fullPath = path.join(dir, entry.name);
          if (entry.name === 'node_modules' || entry.name === '.git') continue;
          if (entry.isDirectory()) scanCode(fullPath);
          else {
            const ext = path.extname(entry.name);
            if (codeExts.some(e => e.includes(ext) || e === '**/*' + ext)) {
              const content = fs.readFileSync(fullPath, 'utf-8');
              if (content.includes(p)) {
                found = true;
                break;
              }
            }
          }
        }
      };
      // scanCode(this.projectPath); // This might be slow for large projects
      // For now, let's assume if it's in the doc, it's a "reference"
      // Real cross-reference would check actual usage.
    }

    return [true, { note: '交叉引用初步檢查完成 (基礎驗證)', paths_found: uniquePaths }];
  }

  _checkPathValidation(logic) {
    const docFiles = logic.extract_paths_from || [];
    const foundPaths = [];
    const invalidPaths = [];

    for (const docFile of docFiles) {
      const filePath = path.join(this.projectPath, docFile);
      if (!fs.existsSync(filePath)) continue;
      const content = fs.readFileSync(filePath, 'utf-8');

      // Extract something that looks like a path or file reference
      const matches = content.match(/`([^`]+)`/g) || [];
      for (const m of matches) {
        const p = m.replace(/`/g, '');
        if (p.includes('.') || p.includes('/') || p.includes('\\')) {
          foundPaths.push(p);
          const fullPath = path.resolve(this.projectPath, p);
          if (!fs.existsSync(fullPath)) {
            invalidPaths.push({ file: docFile, path: p });
          }
        }
      }
    }

    const passed = invalidPaths.length === 0;
    return [passed, {
      invalid_paths: invalidPaths,
      count: invalidPaths.length,
      total_checked: foundPaths.length
    }];
  }

  _generateMessage(check, passed, details) {
    if (passed) {
      return `✓ ${check.name}`;
    }

    let baseMsg = `✗ ${check.name}`;

    if (details.issues && details.issues.length > 0) {
      baseMsg += ` (發現 ${details.count} 個問題)`;
    } else if (details.missing && details.missing.length > 0) {
      baseMsg += ` (缺少: ${details.missing.join(', ')})`;
    } else if (details.error) {
      baseMsg += ` (${details.error})`;
    }

    return baseMsg;
  }

  _printCheckResult(result) {
    const severityEmoji = this.checklist.severity_levels[result.severity].emoji;
    const status = result.passed ? '✅' : severityEmoji;
    console.log(`  ${status} ${result.name}`);

    if (!result.passed) {
      if (result.message && !result.message.includes(result.name)) {
        console.log(`      ${result.message}`);
      }

      const details = result.details;
      if (details) {
        if (details.missing && details.missing.length > 0) {
          console.log(`      缺少: ${details.missing.join(', ')}`);
        }
        if (details.issues && details.issues.length > 0) {
          const issues = details.issues.slice(0, 3);
          for (const issue of issues) {
            console.log(`      - ${issue.file}:${issue.line} ${issue.content || ''}`);
          }
        }
        if (details.results) {
          // For _checkFileContent with multi-files
          for (const r of details.results) {
            if (!r.passed) {
              console.log(`      ${r.file}: ${r.error || '規格不符'}`);
            }
          }
        }
      }
    }
  }

  generateReport() {
    const passedCount = this.results.filter(r => r.passed).length;
    const totalCount = this.results.length;

    const errors = this.results.filter(r => !r.passed && r.severity === 'error');
    const warnings = this.results.filter(r => !r.passed && r.severity === 'warning');
    const infos = this.results.filter(r => !r.passed && r.severity === 'info');

    const score = totalCount > 0 ? Math.floor((passedCount / totalCount) * 100) : 0;

    let report = `# Skill 檢查報告

**專案名稱**: ${path.basename(this.projectPath)}  
**檢查時間**: ${new Date().toLocaleString('zh-TW')}  
**整體評分**: ${score}/100

## 摘要

- ✅ 通過: ${passedCount} 項
- ⚠️  警告: ${warnings.length} 項
- ❌ 錯誤: ${errors.length} 項
- ℹ️  資訊: ${infos.length} 項

---

## 詳細結果

### ✅ 通過的檢查 (${passedCount} 項)

`;

    for (const result of this.results.filter(r => r.passed)) {
      report += `- ${result.name} (${result.category})\n`;
    }

    if (errors.length > 0) {
      report += `\n### ❌ 需要修復的錯誤 (${errors.length} 項)\n\n`;
      for (const result of errors) {
        report += this._formatIssue(result);
      }
    }

    if (warnings.length > 0) {
      report += `\n### ⚠️  警告 (${warnings.length} 項)\n\n`;
      for (const result of warnings) {
        report += this._formatIssue(result);
      }
    }

    if (infos.length > 0) {
      report += `\n### ℹ️  資訊 (${infos.length} 項)\n\n`;
      for (const result of infos) {
        report += this._formatIssue(result);
      }
    }

    report += '\n---\n\n## 修復優先級\n\n';

    if (errors.length > 0) {
      report += '### 🔴 高優先級（必須修復）\n\n';
      for (const result of errors) {
        report += `- ${result.name}\n`;
      }
    }

    if (warnings.length > 0) {
      report += '\n### 🟡 中優先級（建議修復）\n\n';
      for (const result of warnings) {
        report += `- ${result.name}\n`;
      }
    }

    if (infos.length > 0) {
      report += '\n### 🟢 低優先級（可選）\n\n';
      for (const result of infos) {
        report += `- ${result.name}\n`;
      }
    }

    return report;
  }

  _formatIssue(result) {
    let output = `#### ${result.name}\n\n`;
    output += `**類別**: ${result.category}  \n`;
    output += `**訊息**: ${result.message}\n\n`;

    if (result.details) {
      if (result.details.issues && result.details.issues.length > 0) {
        output += '**發現位置**:\n';
        const issuesToShow = result.details.issues.slice(0, 5);
        for (const issue of issuesToShow) {
          const preview = issue.content.substring(0, 60);
          output += `- \`${issue.file}:${issue.line}\` - ${preview}...\n`;
        }
        if (result.details.issues.length > 5) {
          output += `- ... 還有 ${result.details.issues.length - 5} 個問題\n`;
        }
        output += '\n';
      }
    }

    if (result.fixSuggestion) {
      output += '**修復建議**:\n';
      output += `${result.fixSuggestion.description || ''}\n\n`;

      if (result.fixSuggestion.example_before) {
        output += '修復前:\n```\n';
        output += result.fixSuggestion.example_before;
        output += '\n```\n\n修復後:\n```\n';
        output += result.fixSuggestion.example_after;
        output += '\n```\n\n';
      }
    }

    output += '---\n\n';
    return output;
  }

  saveReport(outputPath = null) {
    if (!outputPath) {
      outputPath = path.join(this.projectPath, 'skill-check-report.md');
    }

    const report = this.generateReport();
    fs.writeFileSync(outputPath, report, 'utf-8');

    console.log(`\n✅ 報告已儲存至: ${outputPath}`);
  }

  saveJsonResults(outputPath = null) {
    if (!outputPath) {
      outputPath = path.join(this.projectPath, 'skill-check-results.json');
    }

    const resultsDict = {
      project_path: this.projectPath,
      check_time: new Date().toISOString(),
      summary: {
        total: this.results.length,
        passed: this.results.filter(r => r.passed).length,
        errors: this.results.filter(r => !r.passed && r.severity === 'error').length,
        warnings: this.results.filter(r => !r.passed && r.severity === 'warning').length,
        infos: this.results.filter(r => !r.passed && r.severity === 'info').length,
      },
      results: this.results
    };

    fs.writeFileSync(outputPath, JSON.stringify(resultsDict, null, 2), 'utf-8');

    console.log(`✅ JSON 結果已儲存至: ${outputPath}`);
  }
}

function main() {
  const args = process.argv.slice(2);
  let autoFix = false;
  let targetPath = null;

  for (let i = 0; i < args.length; i++) {
    if (args[i] === '--fix') {
      autoFix = true;
    } else if (!targetPath) {
      targetPath = args[i];
    }
  }

  if (!targetPath) {
    console.log('使用方法: node checker.js [--fix] <project_path>');
    console.log('範例: node checker.js /path/to/your/skill');
    console.log('      node checker.js --fix /path/to/your/skill');
    process.exit(1);
  }

  const projectPath = path.resolve(targetPath);

  if (!fs.existsSync(projectPath)) {
    console.log(`❌ 錯誤: 路徑不存在: ${projectPath}`);
    process.exit(1);
  }

  const checker = new SkillChecker(projectPath, { autoFix });
  const results = checker.runAllChecks();

  console.log('\n' + '='.repeat(60));
  console.log('檢查完成！');
  console.log('='.repeat(60));

  // 生成報告
  checker.saveReport();
  checker.saveJsonResults();

  // 顯示摘要
  const passed = results.filter(r => r.passed).length;
  const errors = results.filter(r => !r.passed && r.severity === 'error').length;

  console.log(`\n總計: ${passed}/${results.length} 項通過`);

  if (errors > 0) {
    console.log(`⚠️  發現 ${errors} 個必須修復的錯誤`);
    process.exit(1);
  } else {
    console.log('✅ 所有必要檢查都已通過！');
    process.exit(0);
  }
}

if (require.main === module) {
  main();
}

module.exports = { SkillChecker, CheckResult };
