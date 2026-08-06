"""
Analyzer Agent Dispatcher (Step 3)
Routes each source file to the correct language-specific analyzer and
normalizes results into the issue schema used across the whole pipeline.
"""
from pathlib import Path
from .analyzers.python_analyzer import analyze_python_file
from .analyzers.js_analyzer import analyze_js_file
from .analyzers.generic_analyzer import analyze_generic_file

EXT_LANG = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".java": "java",
    ".go": "go",
    ".rs": "rust",
    ".cs": "csharp",
}

# Which languages get REAL tool-backed analysis vs heuristic-only,
# reported honestly in the final output.
REAL_ANALYSIS_LANGS = {"python", "javascript"}


def run_static_analysis(project_root: str, source_files: list) -> list:
    """
    source_files: list of paths relative to project_root
    returns: flat list of issue dicts, each tagged with 'analysis_mode'
    """
    root = Path(project_root)
    all_issues = []

    for rel_path in source_files:
        abspath = root / rel_path
        ext = abspath.suffix
        lang = EXT_LANG.get(ext)
        if lang is None:
            continue

        try:
            if lang == "python":
                issues = analyze_python_file(str(rel_path), source=_read(abspath))
                mode = "real_ast_analysis"
            elif lang == "javascript":
                issues = analyze_js_file(str(rel_path), source=_read(abspath))
                mode = "real_syntax_check+heuristics"
            else:
                issues = analyze_generic_file(str(rel_path), lang, source=_read(abspath))
                mode = "heuristic_only_no_compiler"
        except Exception as e:
            issues = [{
                "severity": "Medium",
                "file": str(rel_path),
                "line": "unknown",
                "problem": f"Analyzer error: {e}",
                "category": "tooling_failure",
                "confidence": "40%",
            }]
            mode = "analyzer_error"

        for issue in issues:
            issue["analysis_mode"] = mode
            issue["language"] = lang
        all_issues.extend(issues)

    return all_issues


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")
