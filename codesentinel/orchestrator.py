"""
Orchestrator
Runs the full CodeSentinel pipeline: Detect -> Analyze -> Repair -> Validate -> Report.

By default this NEVER overwrites the user's original files -- repaired
versions are written to a sibling `<project>_repaired/` directory. Pass
write_in_place=True to apply fixes directly (still only the mechanically
safe ones from repairer.py).
"""
import json
import shutil
from pathlib import Path

from .detector import detect_project
from .analyzer import run_static_analysis
from .repairer import apply_repairs
from .validator import validate_project
from .reporter import build_report


def run_pipeline(project_path: str, write_in_place: bool = False, output_dir: str = None) -> dict:
    project_path = str(Path(project_path).resolve())
    project_name = Path(project_path).name

    # Step 1-2: Detect + understand
    detection = detect_project(project_path)

    # Step 3: Static analysis
    issues = run_static_analysis(project_path, detection["source_files"])

    # Step 5: Auto-repair (mechanical fixes only)
    repairs = apply_repairs(project_path, issues)

    # Materialize repaired files into a separate output directory (never
    # silently mutate the user's original project).
    repaired_sources = {r["file"]: r["repaired_source"] for r in repairs}
    if repairs:
        target_dir = Path(output_dir) if output_dir else Path(project_path).parent / f"{project_name}_repaired"
        _write_repaired_copy(project_path, target_dir, repaired_sources)
        repaired_project_path = str(target_dir)
    else:
        repaired_project_path = None

    if write_in_place:
        for rel_path, new_source in repaired_sources.items():
            (Path(project_path) / rel_path).write_text(new_source, encoding="utf-8")

    # Step 6: Validation (re-check the repaired source, real where possible)
    validation = validate_project(
        project_path, detection["source_files"], repaired_sources, detection["language_breakdown"]
    )

    # Step 7: Final report
    report = build_report(project_name, detection, issues, repairs, validation)
    report["repaired_copy_path"] = repaired_project_path
    report["detection_details"] = {
        "build_system": detection.get("build_system"),
        "package_manager": detection.get("package_manager"),
        "config_files": detection.get("config_files"),
        "entry_point": detection.get("entry_point"),
        "language_breakdown": detection.get("language_breakdown"),
    }
    return report


def _write_repaired_copy(project_path, target_dir, repaired_sources):
    src = Path(project_path)
    target_dir = Path(target_dir)
    if target_dir.exists():
        shutil.rmtree(target_dir)
    shutil.copytree(src, target_dir, ignore=shutil.ignore_patterns(
        ".git", "node_modules", "__pycache__", ".venv", "venv"
    ))
    for rel_path, new_source in repaired_sources.items():
        dest = target_dir / rel_path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(new_source, encoding="utf-8")
