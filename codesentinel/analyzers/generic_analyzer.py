"""
Generic Heuristic Analyzer Agent
Used for languages where this sandbox has NO compiler/toolchain available
(Java has no javac here, and Go/Rust/.NET have no toolchain at all, and no
network access to fetch one). Per project rules, we do NOT fabricate
compiler output for these -- everything here is pattern-based static
inspection, and every issue is clearly tagged with reduced confidence and
category 'heuristic' so downstream reporting can label it correctly.
"""
import re

BRACE_LANGS = {"java", "go", "rust", "csharp"}


def analyze_generic_file(filepath: str, language: str, source: str = None) -> list:
    if source is None:
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            source = f.read()

    issues = []
    issues.extend(_check_brace_balance(filepath, source))
    issues.extend(_check_paren_balance(filepath, source))
    if language == "java":
        issues.extend(_check_java_specific(filepath, source))
    elif language == "go":
        issues.extend(_check_go_specific(filepath, source))
    elif language == "rust":
        issues.extend(_check_rust_specific(filepath, source))
    elif language == "csharp":
        issues.extend(_check_csharp_specific(filepath, source))
    return issues


def _check_brace_balance(filepath, source):
    depth = 0
    issues = []
    for i, line in enumerate(source.splitlines(), start=1):
        code = _strip_strings_and_comments(line)
        depth += code.count("{") - code.count("}")
        if depth < 0:
            issues.append({
                "severity": "Critical",
                "file": filepath,
                "line": i,
                "problem": "Unmatched closing brace '}' (heuristic scan)",
                "category": "heuristic_syntax",
                "confidence": "65%",
            })
            depth = 0
    if depth != 0:
        issues.append({
            "severity": "Critical",
            "file": filepath,
            "line": "EOF",
            "problem": f"Unbalanced braces: {depth} unclosed '{{' at end of file (heuristic scan, "
                       f"no compiler available to confirm)",
            "category": "heuristic_syntax",
            "confidence": "55%",
        })
    return issues


def _check_paren_balance(filepath, source):
    stripped = _strip_strings_and_comments(source)
    diff = stripped.count("(") - stripped.count(")")
    if diff != 0:
        return [{
            "severity": "High",
            "file": filepath,
            "line": "file-level",
            "problem": f"Unbalanced parentheses (delta={diff}); heuristic scan, no compiler available",
            "category": "heuristic_syntax",
            "confidence": "50%",
        }]
    return []


def _strip_strings_and_comments(text):
    text = re.sub(r'//.*', '', text)
    text = re.sub(r'"(?:[^"\\]|\\.)*"', '""', text)
    text = re.sub(r"'(?:[^'\\]|\\.)*'", "''", text)
    return text


def _check_java_specific(filepath, source):
    issues = []
    for i, line in enumerate(source.splitlines(), start=1):
        if re.search(r'catch\s*\(\s*Exception\s+\w+\s*\)\s*\{\s*\}', line):
            issues.append({
                "severity": "Medium",
                "file": filepath,
                "line": i,
                "problem": "Empty catch block swallows exceptions silently",
                "category": "code_smell",
                "confidence": "70%",
            })
        if "public static void main" not in line and re.search(r'\.printStackTrace\(\)', line):
            issues.append({
                "severity": "Low",
                "file": filepath,
                "line": i,
                "problem": "printStackTrace() used instead of a logger (poor prod diagnostics)",
                "category": "code_smell",
                "confidence": "60%",
            })
    if "public class" in source or "class " in source:
        if not re.search(r'\bpackage\s+[\w.]+;', source) and filepath.endswith(".java"):
            issues.append({
                "severity": "Low",
                "file": filepath,
                "line": 1,
                "problem": "No package declaration found (default package; not recommended)",
                "category": "config_problem",
                "confidence": "50%",
            })
    return issues


def _check_go_specific(filepath, source):
    issues = []
    for i, line in enumerate(source.splitlines(), start=1):
        if re.search(r'err\s*!=\s*nil\s*\{\s*\}', line):
            issues.append({
                "severity": "Medium",
                "file": filepath,
                "line": i,
                "problem": "Empty error-handling block after 'err != nil' check",
                "category": "code_smell",
                "confidence": "60%",
            })
        if re.search(r'^\s*_\s*,\s*err\s*:=', line) is None and re.search(r'\berr\s*:=', line):
            # naive check: err declared but is it ever checked nearby? skip -- too noisy for demo
            pass
    if "package main" in source and "func main()" not in source:
        issues.append({
            "severity": "High",
            "file": filepath,
            "line": 1,
            "problem": "'package main' declared but no func main() found in this file",
            "category": "heuristic_syntax",
            "confidence": "45%",
        })
    return issues


def _check_rust_specific(filepath, source):
    issues = []
    for i, line in enumerate(source.splitlines(), start=1):
        if ".unwrap()" in line:
            issues.append({
                "severity": "Low",
                "file": filepath,
                "line": i,
                "problem": ".unwrap() will panic on Err/None -- consider proper error handling",
                "category": "code_smell",
                "confidence": "65%",
            })
    return issues


def _check_csharp_specific(filepath, source):
    issues = []
    for i, line in enumerate(source.splitlines(), start=1):
        if re.search(r'catch\s*\{\s*\}', line) or re.search(r'catch\s*\(.*\)\s*\{\s*\}', line):
            issues.append({
                "severity": "Medium",
                "file": filepath,
                "line": i,
                "problem": "Empty catch block swallows exceptions silently",
                "category": "code_smell",
                "confidence": "70%",
            })
    return issues
