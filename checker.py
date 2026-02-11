#!/usr/bin/env python3
"""
Universal Skill Checker - 檢查 skill 專案的通用性和可移植性
"""

import os
import re
import json
import sys
from pathlib import Path
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, asdict
from datetime import datetime


@dataclass
class CheckResult:
    """檢查結果資料類別"""
    check_id: str
    name: str
    category: str
    severity: str
    passed: bool
    message: str
    details: Optional[Dict[str, Any]] = None
    fix_suggestion: Optional[Dict[str, Any]] = None


class SkillChecker:
    """Skill 檢查器主類別"""
    
    def __init__(self, project_path: str):
        self.project_path = Path(project_path).resolve()
        self.results: List[CheckResult] = []
        self.checklist = self._load_checklist()
        
    def _load_checklist(self) -> Dict:
        """載入檢查清單設定"""
        checklist_path = Path(__file__).parent / 'checklist.json'
        with open(checklist_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    
    def run_all_checks(self) -> List[CheckResult]:
        """執行所有檢查"""
        print(f"🔍 開始檢查專案: {self.project_path}")
        print("=" * 60)
        
        for category in self.checklist['categories']:
            print(f"\n檢查類別: {category['name']}")
            for check in category['checks']:
                result = self._run_check(category, check)
                self.results.append(result)
                self._print_check_result(result)
        
        return self.results
    
    def _run_check(self, category: Dict, check: Dict) -> CheckResult:
        """執行單一檢查"""
        check_logic = check['check_logic']
        check_type = check_logic['type']
        
        # 根據檢查類型執行不同的邏輯
        if check_type == 'code_scan':
            passed, details = self._check_code_scan(check_logic)
        elif check_type == 'file_exists':
            passed, details = self._check_file_exists(check_logic)
        elif check_type == 'directory_exists':
            passed, details = self._check_directory_exists(check_logic)
        elif check_type == 'file_content_check':
            passed, details = self._check_file_content(check_logic)
        elif check_type == 'text_search':
            passed, details = self._check_text_search(check_logic)
        elif check_type == 'manual':
            passed, details = True, {'note': '需要手動驗證', 'guidance': check_logic.get('guidance', '')}
        else:
            passed, details = False, {'error': f'未知的檢查類型: {check_type}'}
        
        message = self._generate_message(check, passed, details)
        
        return CheckResult(
            check_id=check['id'],
            name=check['name'],
            category=category['name'],
            severity=check['severity'],
            passed=passed,
            message=message,
            details=details,
            fix_suggestion=check.get('fix_suggestion')
        )
    
    def _check_code_scan(self, logic: Dict) -> tuple[bool, Dict]:
        """掃描程式碼中的模式"""
        patterns = logic.get('patterns', [])
        exclude_patterns = logic.get('exclude_patterns', [])
        found_issues = []
        
        # 掃描所有程式碼檔案
        code_extensions = ['.js', '.ts', '.py', '.jsx', '.tsx', '.vue']
        for ext in code_extensions:
            for file_path in self.project_path.rglob(f'*{ext}'):
                if 'node_modules' in file_path.parts or '.git' in file_path.parts:
                    continue
                
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        content = f.read()
                        lines = content.split('\n')
                        
                        for i, line in enumerate(lines, 1):
                            # 跳過排除的模式
                            if any(re.search(exc, line) for exc in exclude_patterns):
                                continue
                            
                            # 檢查匹配的模式
                            for pattern in patterns:
                                if re.search(pattern, line):
                                    found_issues.append({
                                        'file': str(file_path.relative_to(self.project_path)),
                                        'line': i,
                                        'content': line.strip()
                                    })
                except Exception as e:
                    continue
        
        passed = len(found_issues) == 0
        details = {'issues': found_issues, 'count': len(found_issues)}
        return passed, details
    
    def _check_file_exists(self, logic: Dict) -> tuple[bool, Dict]:
        """檢查檔案是否存在"""
        files = logic.get('files', [])
        operator = logic.get('operator', 'and')
        
        existing_files = []
        missing_files = []
        
        for file_name in files:
            file_path = self.project_path / file_name
            if file_path.exists():
                existing_files.append(file_name)
            else:
                missing_files.append(file_name)
        
        if operator == 'or':
            passed = len(existing_files) > 0
        else:  # and
            passed = len(missing_files) == 0
        
        details = {
            'existing': existing_files,
            'missing': missing_files,
            'operator': operator
        }
        return passed, details
    
    def _check_directory_exists(self, logic: Dict) -> tuple[bool, Dict]:
        """檢查目錄是否存在"""
        directories = logic.get('directories', [])
        operator = logic.get('operator', 'and')
        
        existing_dirs = []
        missing_dirs = []
        
        for dir_name in directories:
            dir_path = self.project_path / dir_name
            if dir_path.is_dir():
                existing_dirs.append(dir_name)
            else:
                missing_dirs.append(dir_name)
        
        if operator == 'or':
            passed = len(existing_dirs) > 0
        else:  # and
            passed = len(missing_dirs) == 0
        
        details = {
            'existing': existing_dirs,
            'missing': missing_dirs,
            'operator': operator
        }
        return passed, details
    
    def _check_file_content(self, logic: Dict) -> tuple[bool, Dict]:
        """檢查檔案內容"""
        file_name = logic.get('file')
        must_contain = logic.get('must_contain', [])
        should_contain = logic.get('should_contain', [])
        
        file_path = self.project_path / file_name
        
        if not file_path.exists():
            if logic.get('if_file_exists') or logic.get('if_any_file_exists'):
                return True, {'note': f'檔案 {file_name} 不存在，跳過檢查'}
            return False, {'error': f'檔案 {file_name} 不存在'}
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            missing_must = [item for item in must_contain if item not in content]
            missing_should = [item for item in should_contain if item not in content]
            
            passed = len(missing_must) == 0
            details = {
                'missing_required': missing_must,
                'missing_optional': missing_should
            }
            return passed, details
            
        except Exception as e:
            return False, {'error': str(e)}
    
    def _check_text_search(self, logic: Dict) -> tuple[bool, Dict]:
        """在文檔中搜尋關鍵字"""
        files = logic.get('files', [])
        keywords = logic.get('keywords', [])
        
        found_in = []
        
        for file_name in files:
            file_path = self.project_path / file_name
            if not file_path.exists():
                continue
            
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read().lower()
                    
                    for keyword in keywords:
                        if keyword.lower() in content:
                            found_in.append({'file': file_name, 'keyword': keyword})
                            break
            except Exception:
                continue
        
        passed = len(found_in) > 0
        details = {'found_in': found_in}
        return passed, details
    
    def _generate_message(self, check: Dict, passed: bool, details: Dict) -> str:
        """生成檢查結果訊息"""
        if passed:
            return f"✓ {check['name']}"
        else:
            base_msg = f"✗ {check['name']}"
            
            # 根據 details 添加具體資訊
            if 'issues' in details and details['issues']:
                base_msg += f" (發現 {details['count']} 個問題)"
            elif 'missing' in details and details['missing']:
                base_msg += f" (缺少: {', '.join(details['missing'])})"
            elif 'error' in details:
                base_msg += f" ({details['error']})"
            
            return base_msg
    
    def _print_check_result(self, result: CheckResult):
        """列印單一檢查結果"""
        severity_emoji = self.checklist['severity_levels'][result.severity]['emoji']
        status = "✅" if result.passed else severity_emoji
        print(f"  {status} {result.name}")
        
        if not result.passed and result.details and 'issues' in result.details:
            for issue in result.details['issues'][:3]:  # 只顯示前 3 個
                print(f"      - {issue['file']}:{issue['line']}")
    
    def generate_report(self) -> str:
        """生成檢查報告"""
        passed_count = sum(1 for r in self.results if r.passed)
        total_count = len(self.results)
        
        errors = [r for r in self.results if not r.passed and r.severity == 'error']
        warnings = [r for r in self.results if not r.passed and r.severity == 'warning']
        infos = [r for r in self.results if not r.passed and r.severity == 'info']
        
        score = int((passed_count / total_count) * 100) if total_count > 0 else 0
        
        report = f"""# Skill 檢查報告

**專案名稱**: {self.project_path.name}  
**檢查時間**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  
**整體評分**: {score}/100

## 摘要

- ✅ 通過: {passed_count} 項
- ⚠️  警告: {len(warnings)} 項
- ❌ 錯誤: {len(errors)} 項
- ℹ️  資訊: {len(infos)} 項

---

## 詳細結果

### ✅ 通過的檢查 ({passed_count} 項)

"""
        
        for result in [r for r in self.results if r.passed]:
            report += f"- {result.name} ({result.category})\n"
        
        if errors:
            report += f"\n### ❌ 需要修復的錯誤 ({len(errors)} 項)\n\n"
            for result in errors:
                report += self._format_issue(result)
        
        if warnings:
            report += f"\n### ⚠️  警告 ({len(warnings)} 項)\n\n"
            for result in warnings:
                report += self._format_issue(result)
        
        if infos:
            report += f"\n### ℹ️  資訊 ({len(infos)} 項)\n\n"
            for result in infos:
                report += self._format_issue(result)
        
        report += "\n---\n\n## 修復優先級\n\n"
        
        if errors:
            report += "### 🔴 高優先級（必須修復）\n\n"
            for result in errors:
                report += f"- {result.name}\n"
        
        if warnings:
            report += "\n### 🟡 中優先級（建議修復）\n\n"
            for result in warnings:
                report += f"- {result.name}\n"
        
        if infos:
            report += "\n### 🟢 低優先級（可選）\n\n"
            for result in infos:
                report += f"- {result.name}\n"
        
        return report
    
    def _format_issue(self, result: CheckResult) -> str:
        """格式化問題描述"""
        output = f"#### {result.name}\n\n"
        output += f"**類別**: {result.category}  \n"
        output += f"**訊息**: {result.message}\n\n"
        
        if result.details:
            if 'issues' in result.details and result.details['issues']:
                output += "**發現位置**:\n"
                for issue in result.details['issues'][:5]:  # 最多顯示 5 個
                    output += f"- `{issue['file']}:{issue['line']}` - {issue['content'][:60]}...\n"
                if len(result.details['issues']) > 5:
                    output += f"- ... 還有 {len(result.details['issues']) - 5} 個問題\n"
                output += "\n"
        
        if result.fix_suggestion:
            output += "**修復建議**:\n"
            output += f"{result.fix_suggestion.get('description', '')}\n\n"
            
            if 'example_before' in result.fix_suggestion:
                output += "修復前:\n```\n"
                output += result.fix_suggestion['example_before']
                output += "\n```\n\n修復後:\n```\n"
                output += result.fix_suggestion['example_after']
                output += "\n```\n\n"
        
        output += "---\n\n"
        return output
    
    def save_report(self, output_path: Optional[str] = None):
        """儲存報告"""
        if output_path is None:
            output_path = self.project_path / 'skill-check-report.md'
        
        report = self.generate_report()
        
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(report)
        
        print(f"\n✅ 報告已儲存至: {output_path}")
    
    def save_json_results(self, output_path: Optional[str] = None):
        """儲存 JSON 格式的結果"""
        if output_path is None:
            output_path = self.project_path / 'skill-check-results.json'
        
        results_dict = {
            'project_path': str(self.project_path),
            'check_time': datetime.now().isoformat(),
            'summary': {
                'total': len(self.results),
                'passed': sum(1 for r in self.results if r.passed),
                'errors': sum(1 for r in self.results if not r.passed and r.severity == 'error'),
                'warnings': sum(1 for r in self.results if not r.passed and r.severity == 'warning'),
                'infos': sum(1 for r in self.results if not r.passed and r.severity == 'info'),
            },
            'results': [asdict(r) for r in self.results]
        }
        
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(results_dict, f, ensure_ascii=False, indent=2)
        
        print(f"✅ JSON 結果已儲存至: {output_path}")


def main():
    """主函式"""
    if len(sys.argv) < 2:
        print("使用方法: python checker.py <project_path>")
        print("範例: python checker.py /path/to/your/skill")
        sys.exit(1)
    
    project_path = sys.argv[1]
    
    if not os.path.exists(project_path):
        print(f"❌ 錯誤: 路徑不存在: {project_path}")
        sys.exit(1)
    
    checker = SkillChecker(project_path)
    results = checker.run_all_checks()
    
    print("\n" + "=" * 60)
    print("檢查完成！")
    print("=" * 60)
    
    # 生成報告
    checker.save_report()
    checker.save_json_results()
    
    # 顯示摘要
    passed = sum(1 for r in results if r.passed)
    errors = sum(1 for r in results if not r.passed and r.severity == 'error')
    
    print(f"\n總計: {passed}/{len(results)} 項通過")
    
    if errors > 0:
        print(f"⚠️  發現 {errors} 個必須修復的錯誤")
        sys.exit(1)
    else:
        print("✅ 所有必要檢查都已通過！")
        sys.exit(0)


if __name__ == '__main__':
    main()
