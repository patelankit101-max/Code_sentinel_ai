# CodeSentinel AI

A working, runnable multi-agent pipeline that detects a project's language/framework,
statically analyzes it, applies minimal safe repairs, re-validates, and produces a
dashboard-ready JSON report — matching the 7-step workflow (Detect → Understand →
Analyze → Root Cause → Repair → Validate → Report).

This is **real code that actually runs**, not a mockup. It was tested end-to-end
against the sample projects included in `sample_projects/`.

## Honesty guarantees (important)

This environment has: Python 3.12, Node 22, a Java *runtime* (no `javac`), and
**no network access** (so no `pip install`, `npm install`, `go build` with modules,
`cargo build`, or `dotnet build` are possible). The system is built around that
reality instead of pretending otherwise:

| Language   | Analysis                                   | Validation                              |
|------------|---------------------------------------------|------------------------------------------|
| Python     | **Real** — `ast` module + `py_compile`      | **Real** — actually recompiles the file  |
| JavaScript | **Real** — `node --check` (Node's own parser) + regex heuristics | **Real** — actually re-parses with Node |
| Java       | Heuristic only (regex/brace-balance)        | `"Simulated Result based on Static Analysis"` (no `javac` available) |
| Go/Rust/C# | Heuristic only                              | `"Simulated Result based on Static Analysis"` |

Every issue is tagged with an `analysis_mode` field (`real_ast_analysis`,
`real_syntax_check+heuristics`, or `heuristic_only_no_compiler`) so a dashboard
can visually distinguish verified findings from best-effort ones. Confidence
percentages are lower for heuristic-only checks.

## Architecture (agents)

```
codesentinel/
  detector.py           Step 1-2: language/framework/build system/entry point + summary
  analyzer.py            Step 3: dispatches files to the right language analyzer
  analyzers/
    python_analyzer.py   real AST-based checks (syntax, unused imports, bare except,
                          mutable defaults, singleton comparisons, undefined names)
    js_analyzer.py        real `node --check` syntax validation + heuristics
    generic_analyzer.py   heuristic-only fallback for Java/Go/Rust/C#
  repairer.py             Step 5: mechanical, reversible auto-fixes only
                          (everything else is flagged manual_review_required —
                          we never guess-fix things that need understanding intent)
  validator.py            Step 6: re-checks repaired code, real where possible
  reporter.py             Step 7: builds the final JSON + health score + status
  orchestrator.py         wires all agents together; never mutates your original
                          files unless you pass --apply (writes a *_repaired/ copy)
main.py                   CLI entry point
sample_projects/          3 demo projects used to prove the pipeline actually works:
  python_buggy/           unused imports, bare except, mutable default, == None,
                          undefined names, and a real syntax error
  js_buggy/                var usage, == vs ===, implicit global, and a real syntax error
  java_buggy/              empty catch block, missing package (heuristic path demo)
  python_ok/               clean project — positive control (should score 100)
```

## Deploying on Streamlit Cloud

`main.py` is a **CLI** script (built on `argparse`) — Streamlit launches your
script with zero command-line arguments, so pointing Streamlit at `main.py`
directly always fails with `error: the following arguments are required:
project_path`. That's expected `argparse` behavior, not a bug in the pipeline.

Use **`streamlit_app.py`** as the entry point instead — it's a real dashboard
UI that calls the same `codesentinel.orchestrator.run_pipeline()` function
programmatically (upload a project as a `.zip`, or pick a bundled sample, and
it renders the report as an interactive dashboard with a JSON download).

Steps:
1. Push this whole folder to GitHub (keep `codesentinel/`, `streamlit_app.py`,
   `requirements.txt`, and `sample_projects/` together).
2. In Streamlit Cloud, set **Main file path** to `streamlit_app.py` (not `main.py`).
3. `requirements.txt` at the repo root already pins `streamlit` for the platform to install.

Note: I could not literally execute Streamlit in the sandbox that built this
(no `streamlit` package and no network access to install it there), so
`streamlit_app.py` is verified for correct Python syntax and reuses the
already-tested `run_pipeline()` function, but its live rendering hasn't been
checked in a real Streamlit runtime — if you hit a UI-specific issue after
deploying, paste the traceback and I'll fix it.

## CLI Usage

```bash
# Analyze only, print JSON to stdout
python3 main.py sample_projects/python_buggy

# Write report to a file
python3 main.py sample_projects/python_buggy --out report.json

# Also apply safe fixes directly to the original files (still conservative —
# a <project>_repaired/ copy is ALWAYS written regardless of this flag)
python3 main.py sample_projects/python_buggy --apply
```

## What auto-repair actually does

Only mechanically safe, reversible fixes are auto-applied:
- Python: remove unused imports, `except:` → `except Exception:`, `== None` → `is None`
- JavaScript: `==`/`!=` → `===`/`!==`, `var` → `let`

Everything else (real syntax errors, undefined names, mutable defaults, heuristic
brace-mismatch guesses for uncompiled languages) is **flagged with a suggested
fix but not auto-applied** — auto-editing code you can't verify compiles is how
you turn one bug into two. This matches the brief's "be conservative, never
invent files, prefer minimal fixes" rules.

## Verified test results (from actual runs in this sandbox)

| Project | Issues found | Auto-fixed | Build | Health |
|---|---|---|---|---|
| `python_buggy` | 9 | 5 | FAIL (1 real syntax error remains in `utils.py`) | 0/100, BLOCKED |
| `js_buggy` | 7 | 4 | FAIL (1 real syntax error remains in `broken.js`) | 27/100, BLOCKED |
| `java_buggy` | 2 | 0 (no auto-fix rule for Java yet) | PASS (partially simulated) | 86/100, MINOR_ISSUES |
| `python_ok` | 0 | 0 | PASS | 100/100, HEALTHY |

## Known limitations (by design, for this "lightweight demo" scope)

- No network → cannot install dependencies, so we can't truly *build* JS/Python
  projects with dependencies, only parse/compile the source files themselves.
- No `javac`/Go/Rust/.NET toolchains in this sandbox → those languages get
  pattern-based heuristics, clearly labeled, not real compiler diagnostics.
- Undefined-name detection is function-scope heuristic, not full dataflow —
  confidence is capped at 60% and it's never auto-"fixed" for that reason.
- Auto-repair coverage is intentionally narrow (6 rule types) rather than
  attempting to autonomously rewrite arbitrary logic bugs.

## Extending it

- Add a new language: create `analyzers/<lang>_analyzer.py`, register it in
  `analyzer.py`'s `EXT_LANG` dict, and add signatures to `detector.py`.
- Add a new auto-fix: add a branch in `repairer.py::_try_fix` keyed off the
  issue's `category`/`problem` text — keep it mechanical and reversible.
- To get *real* Java/Go/Rust/.NET validation, install `javac`/`go`/`cargo`/
  `dotnet` in the host environment — `validator.py` already has the hook
  points (`REAL_CHECK_LANGS`) to wire in real compiles once available.
