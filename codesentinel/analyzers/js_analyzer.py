"""
JavaScript/Node Analyzer Agent
REAL syntax validation via `node --check` (Node's own parser, no linter
package required/installed), plus lightweight regex-based heuristics for
common issues since no ESLint config is assumed to exist.
"""
import subprocess
import re
import tempfile
import os


def analyze_js_file(filepath: str, source: str = None) -> list:
    issues = []
    if source is None:
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            source = f.read()

    syntax_issue = _check_syntax(filepath, source)
    if syntax_issue:
        issues.append(syntax_issue)
        return issues  # skip heuristics if it doesn't even parse

    issues.extend(_check_loose_equality(filepath, source))
    issues.extend(_check_var_usage(filepath, source))
    issues.extend(_check_console_log(filepath, source))
    issues.extend(_check_undeclared_assignment(filepath, source))
    return issues


def _check_syntax(filepath, source):
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".js", delete=False, encoding="utf-8") as tmp:
            tmp.write(source)
            tmp_path = tmp.name
        result = subprocess.run(
            ["node", "--check", tmp_path],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode != 0:
            stderr = result.stderr.strip()
            line_match = re.search(r":(\d+)", stderr)
            lineno = line_match.group(1) if line_match else "unknown"
            first_line = stderr.splitlines()[-1] if stderr.splitlines() else stderr
            # Try to grab the actual "SyntaxError: ..." line
            err_line = next((l for l in stderr.splitlines() if "Error" in l), first_line)
            return {
                "severity": "Critical",
                "file": filepath,
                "line": lineno,
                "problem": f"Syntax error: {err_line.strip()}",
                "category": "syntax_error",
                "confidence": "99%",
            }
        return None
    except FileNotFoundError:
        return None  # node not available; skip real syntax check
    except subprocess.TimeoutExpired:
        return {
            "severity": "Medium",
            "file": filepath,
            "line": "unknown",
            "problem": "Syntax check timed out",
            "category": "tooling",
            "confidence": "50%",
        }
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)


def _check_loose_equality(filepath, source):
    issues = []
    for i, line in enumerate(source.splitlines(), start=1):
        # crude but effective: flag == / != not part of === / !==
        for m in re.finditer(r'(?<![=!])(==|!=)(?!=)', line):
            issues.append({
                "severity": "Low",
                "file": filepath,
                "line": i,
                "problem": f"Loose equality '{m.group(1)}' used instead of strict "
                           f"'{m.group(1)}{'='}'  (type coercion risk)",
                "category": "code_smell",
                "confidence": "75%",
            })
    return issues


def _check_var_usage(filepath, source):
    issues = []
    for i, line in enumerate(source.splitlines(), start=1):
        if re.match(r'^\s*var\s+\w', line):
            issues.append({
                "severity": "Low",
                "file": filepath,
                "line": i,
                "problem": "Use of 'var' (function-scoped, hoisting pitfalls); prefer 'let' or 'const'",
                "category": "code_smell",
                "confidence": "70%",
            })
    return issues


def _check_console_log(filepath, source):
    issues = []
    for i, line in enumerate(source.splitlines(), start=1):
        if re.search(r'console\.log\(', line):
            issues.append({
                "severity": "Low",
                "file": filepath,
                "line": i,
                "problem": "Leftover console.log statement (possible debug artifact)",
                "category": "code_smell",
                "confidence": "55%",
            })
    return issues


def _check_undeclared_assignment(filepath, source):
    """Flag assignments with no var/let/const/this./module. prefix at statement start
    -- classic accidental-global bug (would throw in strict mode)."""
    issues = []
    declared = set(re.findall(r'\b(?:var|let|const|function)\s+(\w+)', source))
    for i, line in enumerate(source.splitlines(), start=1):
        m = re.match(r'^\s*([a-zA-Z_$][\w$]*)\s*=\s*[^=]', line)
        if m:
            name = m.group(1)
            if name not in declared and name not in ("module", "exports", "this"):
                issues.append({
                    "severity": "Medium",
                    "file": filepath,
                    "line": i,
                    "problem": f"Assignment to '{name}' without prior declaration "
                               f"(implicit global / possible typo)",
                    "category": "bug_risk",
                    "confidence": "55%",
                })
    return issues
