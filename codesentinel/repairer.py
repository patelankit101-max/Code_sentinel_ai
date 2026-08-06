"""
Repair Agent (Step 5)
Applies MINIMAL, mechanically-safe fixes only. Anything that requires
understanding intent (undefined names, real syntax errors, heuristic brace
mismatches in languages we can't compile) is left as a flagged issue with a
suggested fix but NOT auto-applied, because guessing wrong here would corrupt
working code -- that violates the "be conservative" rule.

Auto-fixable categories (mechanical, low-risk, reversible):
  - python: unused_import          -> remove the import line
  - python: bare except:           -> except Exception:
  - python: singleton == / !=      -> is / is not
  - javascript: loose equality     -> strict equality (===, !==)
  - javascript: var -> let         -> textual swap of the keyword

Everything else: repair_status = "manual_review_required"
"""
from pathlib import Path
import re

AUTO_FIXABLE = {
    "unused_import",
    "code_smell",  # only for the specific sub-cases handled below
}


def apply_repairs(project_root: str, issues: list) -> list:
    """
    Groups issues by file, applies safe fixes in-place (on the ORIGINAL file
    on disk is NOT done automatically here -- we return proposed repairs with
    old/new snippets; the orchestrator decides whether to write them).
    Returns a list of repair records.
    """
    root = Path(project_root)
    repairs = []
    by_file = {}
    for issue in issues:
        by_file.setdefault(issue["file"], []).append(issue)

    for rel_path, file_issues in by_file.items():
        abspath = root / rel_path
        if not abspath.exists():
            continue
        try:
            original = abspath.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        lines = original.splitlines(keepends=True)
        new_lines = list(lines)
        file_repairs = []

        for issue in sorted(file_issues, key=lambda i: _line_key(i["line"]), reverse=True):
            fix = _try_fix(issue, new_lines)
            if fix:
                new_lines = fix["new_lines"]
                file_repairs.append({
                    "file": rel_path,
                    "line": issue["line"],
                    "category": issue["category"],
                    "problem": issue["problem"],
                    "old_code": fix["old_code"],
                    "new_code": fix["new_code"],
                    "reason": fix["reason"],
                    "repair_status": "auto_fixed",
                })
                issue["repair_status"] = "auto_fixed"
            else:
                issue["repair_status"] = "manual_review_required"

        if file_repairs:
            repaired_source = "".join(new_lines)
            repairs.append({
                "file": rel_path,
                "changes": list(reversed(file_repairs)),
                "repaired_source": repaired_source,
            })

    return repairs


def _line_key(line):
    try:
        return int(line)
    except (ValueError, TypeError):
        return -1


def _try_fix(issue, lines):
    category = issue["category"]
    line_no = issue["line"]
    if not isinstance(line_no, int) and not (isinstance(line_no, str) and line_no.isdigit()):
        return None
    idx = int(line_no) - 1
    if idx < 0 or idx >= len(lines):
        return None
    old_line = lines[idx]

    # Python: remove unused import
    if category == "unused_import":
        new_lines = lines[:idx] + lines[idx + 1:]
        return {
            "new_lines": new_lines,
            "old_code": old_line.rstrip("\n"),
            "new_code": "(line removed)",
            "reason": "Unused import removed to avoid namespace pollution / linter warnings.",
        }

    # Python: bare except -> except Exception
    if "Bare 'except:'" in issue["problem"]:
        new_line = re.sub(r'except\s*:', 'except Exception:', old_line)
        if new_line != old_line:
            new_lines = list(lines)
            new_lines[idx] = new_line
            return {
                "new_lines": new_lines,
                "old_code": old_line.rstrip("\n"),
                "new_code": new_line.rstrip("\n"),
                "reason": "Narrowed bare except to Exception so SystemExit/KeyboardInterrupt propagate normally.",
            }

    # Python: singleton comparison == None -> is None (and variants)
    if "Comparison to singleton" in issue["problem"]:
        new_line = old_line
        new_line = re.sub(r'==\s*None\b', 'is None', new_line)
        new_line = re.sub(r'!=\s*None\b', 'is not None', new_line)
        new_line = re.sub(r'==\s*True\b', 'is True', new_line)
        new_line = re.sub(r'==\s*False\b', 'is False', new_line)
        if new_line != old_line:
            new_lines = list(lines)
            new_lines[idx] = new_line
            return {
                "new_lines": new_lines,
                "old_code": old_line.rstrip("\n"),
                "new_code": new_line.rstrip("\n"),
                "reason": "Singleton comparisons should use identity ('is') not equality.",
            }

    # JS: loose equality -> strict equality
    if "Loose equality" in issue["problem"]:
        new_line = re.sub(r'(?<![=!])==(?!=)', '===', old_line)
        new_line = re.sub(r'(?<!!)!=(?!=)', '!==', new_line)
        if new_line != old_line:
            new_lines = list(lines)
            new_lines[idx] = new_line
            return {
                "new_lines": new_lines,
                "old_code": old_line.rstrip("\n"),
                "new_code": new_line.rstrip("\n"),
                "reason": "Strict equality avoids implicit type coercion bugs.",
            }

    # JS: var -> let
    if "Use of 'var'" in issue["problem"]:
        new_line = re.sub(r'^(\s*)var\b', r'\1let', old_line)
        if new_line != old_line:
            new_lines = list(lines)
            new_lines[idx] = new_line
            return {
                "new_lines": new_lines,
                "old_code": old_line.rstrip("\n"),
                "new_code": new_line.rstrip("\n"),
                "reason": "Block-scoped 'let' avoids var hoisting pitfalls.",
            }

    return None
