"""
Detector Agent (Step 1 + 2)
Scans a project folder, identifies language/framework/build system/package
manager/entry point/config files, and produces a short project summary.

This agent works purely off the filesystem -- no execution, no network.
"""
import os
import json
from pathlib import Path

# Signature files -> (language, framework_hint, build_system, package_manager)
SIGNATURES = [
    ("requirements.txt", "python", None, "pip"),
    ("pyproject.toml", "python", None, "pip/poetry"),
    ("Pipfile", "python", None, "pipenv"),
    ("setup.py", "python", None, "setuptools"),
    ("package.json", "javascript", None, "npm"),
    ("pom.xml", "java", "maven", "maven"),
    ("build.gradle", "java", "gradle", "gradle"),
    ("build.gradle.kts", "java", "gradle", "gradle"),
    ("go.mod", "go", None, "go modules"),
    ("Cargo.toml", "rust", None, "cargo"),
    ("*.csproj", "csharp", ".NET", "nuget"),
    ("*.sln", "csharp", ".NET", "nuget"),
]

ENTRY_POINT_CANDIDATES = {
    "python": ["main.py", "app.py", "manage.py", "run.py", "__main__.py"],
    "javascript": ["index.js", "server.js", "app.js", "main.js"],
    "java": ["Main.java", "App.java", "Application.java"],
    "go": ["main.go"],
    "rust": ["main.rs"],
    "csharp": ["Program.cs"],
}

LANGUAGE_EXTENSIONS = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "javascript",  # treated as JS-family for this lightweight demo
    ".tsx": "javascript",
    ".java": "java",
    ".go": "go",
    ".rs": "rust",
    ".cs": "csharp",
}

IGNORE_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist",
                "build", "target", "bin", "obj", ".idea", ".vscode"}


def _find_config_files(root: Path):
    found = []
    for sig, *_ in SIGNATURES:
        if sig.startswith("*"):
            ext = sig[1:]
            found.extend(str(p.relative_to(root)) for p in root.rglob(f"*{ext}")
                         if not any(part in IGNORE_DIRS for part in p.parts))
        else:
            p = root / sig
            if p.exists():
                found.append(sig)
    return found


def _walk_source_files(root: Path):
    files = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in IGNORE_DIRS and not d.startswith(".")]
        for fn in filenames:
            ext = Path(fn).suffix
            if ext in LANGUAGE_EXTENSIONS:
                files.append(Path(dirpath) / fn)
    return files


def detect_project(project_path: str) -> dict:
    root = Path(project_path).resolve()
    if not root.exists():
        raise FileNotFoundError(f"Project path does not exist: {project_path}")

    config_files = _find_config_files(root)
    source_files = _walk_source_files(root)

    # Vote on primary language by counting source files per language
    lang_counts = {}
    for f in source_files:
        lang = LANGUAGE_EXTENSIONS[f.suffix]
        lang_counts[lang] = lang_counts.get(lang, 0) + 1

    # Config files are a stronger signal than raw file counts
    lang_from_config = None
    build_system = None
    package_manager = None
    framework = None
    for sig, lang, build, pkg in SIGNATURES:
        target = sig if not sig.startswith("*") else None
        if target and target in config_files:
            lang_from_config = lang
            build_system = build
            package_manager = pkg
            break
        if sig.startswith("*") and any(cf.endswith(sig[1:]) for cf in config_files):
            lang_from_config = lang
            build_system = build
            package_manager = pkg
            break

    primary_language = lang_from_config or (
        max(lang_counts, key=lang_counts.get) if lang_counts else "unknown"
    )

    # Framework detection (lightweight, package.json / requirements based)
    framework = _detect_framework(root, primary_language, config_files)

    # Entry point guess
    entry_point = None
    candidates = ENTRY_POINT_CANDIDATES.get(primary_language, [])
    for c in candidates:
        matches = list(root.rglob(c))
        matches = [m for m in matches if not any(part in IGNORE_DIRS for part in m.parts)]
        if matches:
            entry_point = str(matches[0].relative_to(root))
            break
    if not entry_point and source_files:
        entry_point = str(sorted(source_files, key=lambda p: len(p.parts))[0].relative_to(root))

    dependencies = _extract_dependencies(root, primary_language, config_files)

    folder_structure = _summarize_structure(root)

    summary = {
        "project_type": primary_language,
        "framework": framework,
        "main_modules": [str(f.relative_to(root)) for f in source_files[:15]],
        "folder_structure": folder_structure,
        "dependencies": dependencies,
        "entry_file": entry_point,
    }

    return {
        "project_root": str(root),
        "language": primary_language,
        "framework": framework,
        "build_system": build_system,
        "package_manager": package_manager,
        "config_files": config_files,
        "entry_point": entry_point,
        "source_files": [str(f.relative_to(root)) for f in source_files],
        "language_breakdown": lang_counts,
        "summary": summary,
    }


def _detect_framework(root: Path, language: str, config_files: list) -> str:
    try:
        if language == "python":
            for cfg in ("requirements.txt", "pyproject.toml"):
                p = root / cfg
                if p.exists():
                    text = p.read_text(errors="ignore").lower()
                    for fw in ("flask", "django", "fastapi", "pytest"):
                        if fw in text:
                            return fw
        elif language == "javascript":
            p = root / "package.json"
            if p.exists():
                data = json.loads(p.read_text(errors="ignore"))
                deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
                for fw in ("express", "react", "next", "vue", "nestjs", "@nestjs/core"):
                    if fw in deps:
                        return fw
        elif language == "java":
            if any("build.gradle" in c for c in config_files):
                return "gradle-project"
            if "pom.xml" in config_files:
                p = root / "pom.xml"
                if p.exists() and "spring-boot" in p.read_text(errors="ignore").lower():
                    return "spring-boot"
    except Exception:
        pass
    return None


def _extract_dependencies(root: Path, language: str, config_files: list) -> list:
    deps = []
    try:
        if language == "python":
            p = root / "requirements.txt"
            if p.exists():
                deps = [l.strip() for l in p.read_text(errors="ignore").splitlines()
                        if l.strip() and not l.startswith("#")]
        elif language == "javascript":
            p = root / "package.json"
            if p.exists():
                data = json.loads(p.read_text(errors="ignore"))
                deps = list({**data.get("dependencies", {}), **data.get("devDependencies", {})}.keys())
        elif language == "go":
            p = root / "go.mod"
            if p.exists():
                deps = [l.strip() for l in p.read_text(errors="ignore").splitlines() if l.strip().startswith(("require", "\t"))]
        elif language == "rust":
            p = root / "Cargo.toml"
            if p.exists():
                deps = [l.strip() for l in p.read_text(errors="ignore").splitlines() if "=" in l and not l.startswith("[")]
    except Exception:
        pass
    return deps[:30]


def _summarize_structure(root: Path, max_depth: int = 2) -> list:
    lines = []

    def walk(d: Path, depth: int, prefix: str):
        if depth > max_depth:
            return
        try:
            entries = sorted([e for e in d.iterdir() if e.name not in IGNORE_DIRS and not e.name.startswith(".")])
        except PermissionError:
            return
        for e in entries:
            lines.append(f"{prefix}{e.name}{'/' if e.is_dir() else ''}")
            if e.is_dir():
                walk(e, depth + 1, prefix + "  ")

    walk(root, 0, "")
    return lines[:60]


if __name__ == "__main__":
    import sys
    print(json.dumps(detect_project(sys.argv[1]), indent=2))
