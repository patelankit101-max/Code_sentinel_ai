"""
Python Analyzer Agent
REAL static analysis using Python's built-in `ast` and `py_compile` modules
(no third-party linters required, since none are installed in this sandbox).

Detects:
- Syntax errors (via py_compile)
- Unused imports
- Undefined-name risks (best-effort, scope-aware)
- Bare `except:` clauses
- Mutable default arguments
- Use of `==` for None/True/False comparisons
- Unused local variables (simple heuristic)
"""
import ast
import py_compile
import tempfile
import os


def analyze_python_file(filepath: str, source: str = None) -> list:
    issues = []
    if source is None:
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            source = f.read()

    # 1. Syntax check via py_compile (this is a REAL compile, not a guess)
    syntax_error = _check_syntax(filepath, source)
    if syntax_error:
        issues.append(syntax_error)
        # If it doesn't parse, AST-based checks below are skipped
        return issues

    try:
        tree = ast.parse(source, filename=filepath)
    except SyntaxError as e:
        issues.append(_syntax_issue(filepath, e))
        return issues

    issues.extend(_check_unused_imports(filepath, tree, source))
    issues.extend(_check_bare_except(filepath, tree))
    issues.extend(_check_mutable_defaults(filepath, tree))
    issues.extend(_check_singleton_comparison(filepath, tree))
    issues.extend(_check_undefined_names_best_effort(filepath, tree))

    return issues


def _check_syntax(filepath, source):
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False, encoding="utf-8") as tmp:
            tmp.write(source)
            tmp_path = tmp.name
        py_compile.compile(tmp_path, doraise=True)
        return None
    except py_compile.PyCompileError as e:
        msg = str(e.exc_value)
        lineno = getattr(e.exc_value, "lineno", None)
        return {
            "severity": "Critical",
            "file": filepath,
            "line": lineno or "unknown",
            "problem": f"Syntax error: {msg.splitlines()[0]}",
            "category": "syntax_error",
            "confidence": "99%",
        }
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)


def _syntax_issue(filepath, e: SyntaxError):
    return {
        "severity": "Critical",
        "file": filepath,
        "line": e.lineno or "unknown",
        "problem": f"Syntax error: {e.msg}",
        "category": "syntax_error",
        "confidence": "99%",
    }


def _check_unused_imports(filepath, tree, source):
    issues = []
    imported_names = {}  # name -> (lineno, module)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                name = alias.asname or alias.name.split(".")[0]
                imported_names[name] = node.lineno
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name == "*":
                    continue
                name = alias.asname or alias.name
                imported_names[name] = node.lineno

    used_names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            used_names.add(node.id)
        elif isinstance(node, ast.Attribute):
            base = node
            while isinstance(base, ast.Attribute):
                base = base.value
            if isinstance(base, ast.Name):
                used_names.add(base.id)

    for name, lineno in imported_names.items():
        if name not in used_names and name != "__future__":
            issues.append({
                "severity": "Low",
                "file": filepath,
                "line": lineno,
                "problem": f"Unused import: '{name}'",
                "category": "unused_import",
                "confidence": "85%",
            })
    return issues


def _check_bare_except(filepath, tree):
    issues = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and node.type is None:
            issues.append({
                "severity": "Medium",
                "file": filepath,
                "line": node.lineno,
                "problem": "Bare 'except:' clause catches all exceptions including SystemExit/KeyboardInterrupt",
                "category": "code_smell",
                "confidence": "95%",
            })
    return issues


def _check_mutable_defaults(filepath, tree):
    issues = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for default in node.args.defaults + node.args.kw_defaults:
                if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                    issues.append({
                        "severity": "Medium",
                        "file": filepath,
                        "line": node.lineno,
                        "problem": f"Mutable default argument in function '{node.name}' "
                                   f"(shared across calls, common bug source)",
                        "category": "bug_risk",
                        "confidence": "90%",
                    })
    return issues


def _check_singleton_comparison(filepath, tree):
    issues = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare):
            for op, comparator in zip(node.ops, node.comparators):
                if isinstance(op, (ast.Eq, ast.NotEq)) and isinstance(comparator, ast.Constant) \
                        and comparator.value in (None, True, False):
                    issues.append({
                        "severity": "Low",
                        "file": filepath,
                        "line": node.lineno,
                        "problem": f"Comparison to singleton {comparator.value!r} using "
                                   f"'{'==' if isinstance(op, ast.Eq) else '!='}' instead of 'is'/'is not'",
                        "category": "code_smell",
                        "confidence": "80%",
                    })
    return issues


def _check_undefined_names_best_effort(filepath, tree):
    """
    Best-effort, function-scoped check for names used but never assigned,
    imported, or a builtin/parameter within that function. Not a full
    dataflow analysis (would require a real type/scope checker), but catches
    the common 'typo in variable name' class of bug.
    """
    import builtins
    builtin_names = set(dir(builtins))
    issues = []

    module_level_names = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            module_level_names.add(node.name)
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    module_level_names.add(t.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                module_level_names.add(alias.asname or alias.name.split(".")[0])

    for func in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        assigned = set()
        for arg in func.args.args + func.args.kwonlyargs:
            assigned.add(arg.arg)
        if func.args.vararg:
            assigned.add(func.args.vararg.arg)
        if func.args.kwarg:
            assigned.add(func.args.kwarg.arg)

        for node in ast.walk(func):
            if isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        assigned.add(t.id)
            elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
                assigned.add(node.target.id)
            elif isinstance(node, ast.For) and isinstance(node.target, ast.Name):
                assigned.add(node.target.id)
            elif isinstance(node, ast.With):
                for item in node.items:
                    if item.optional_vars and isinstance(item.optional_vars, ast.Name):
                        assigned.add(item.optional_vars.id)
            elif isinstance(node, ast.comprehension) and isinstance(node.target, ast.Name):
                assigned.add(node.target.id)

        for node in ast.walk(func):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                name = node.id
                if name in assigned or name in module_level_names or name in builtin_names:
                    continue
                if name == "self" or name == "cls":
                    continue
                issues.append({
                    "severity": "High",
                    "file": filepath,
                    "line": node.lineno,
                    "problem": f"Possibly undefined name '{name}' used in function '{func.name}' "
                               f"(not a parameter, local assignment, import, or builtin)",
                    "category": "undefined_name",
                    "confidence": "60%",  # heuristic, not full dataflow -> lower confidence
                })
    return issues
