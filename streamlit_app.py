"""
CodeSentinel AI - Streamlit Dashboard

This is the DEPLOYMENT entry point for Streamlit Cloud / `streamlit run`.
It wraps the same codesentinel pipeline used by main.py (CLI), but drives it
programmatically instead of through argparse -- which is why main.py alone
can't be the Streamlit entry point (Streamlit launches your script with zero
CLI args, so main.py's required `project_path` positional argument always
fails immediately).

Deploy: set this file (streamlit_app.py) as the "Main file path" in Streamlit
Cloud's app settings, not main.py.
"""
import json
import shutil
import tempfile
import zipfile
from pathlib import Path

import streamlit as st

from codesentinel.orchestrator import run_pipeline

st.set_page_config(page_title="CodeSentinel AI", page_icon="🛡️", layout="wide")

SEVERITY_COLOR = {"Critical": "#d32f2f", "High": "#f57c00", "Medium": "#fbc02d", "Low": "#388e3c"}
STATUS_COLOR = {
    "HEALTHY": "#2e7d32", "MINOR_ISSUES": "#9e9d24", "NEEDS_ATTENTION": "#ef6c00",
    "UNHEALTHY": "#c62828", "BLOCKED - critical errors remain": "#b71c1c",
}


def _extract_upload(uploaded_file) -> str:
    """Save an uploaded .zip to a temp dir and extract it; returns the project path."""
    tmp_dir = Path(tempfile.mkdtemp(prefix="codesentinel_upload_"))
    zip_path = tmp_dir / "upload.zip"
    zip_path.write_bytes(uploaded_file.getvalue())
    extract_dir = tmp_dir / "project"
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(extract_dir)
    # If the zip contains a single top-level folder, descend into it
    entries = [p for p in extract_dir.iterdir() if not p.name.startswith("__MACOSX")]
    if len(entries) == 1 and entries[0].is_dir():
        return str(entries[0])
    return str(extract_dir)


def _render_report(report: dict):
    status = report["status"]
    color = STATUS_COLOR.get(status, "#616161")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Health Score", f"{report['health_score']}/100")
    c2.metric("Issues Found", report["issues_found"])
    c3.metric("Auto-Fixed", report["issues_fixed"])
    c4.metric("Remaining", report["remaining_issues"])

    st.markdown(
        f"<div style='padding:10px;border-radius:6px;background:{color}20;"
        f"border-left:5px solid {color}'><b>Status:</b> {status}</div>",
        unsafe_allow_html=True,
    )
    st.write("")
    st.subheader("Project Summary")
    st.write(f"**{report['project']}** — {report['language']}"
              f"{' / ' + report['framework'] if report.get('framework') else ''}")
    st.caption(report["summary"])

    det = report.get("detection_details", {})
    with st.expander("Detection details"):
        st.json(det)

    st.subheader(f"Issues ({report['issues_found']})")
    if not report["issues"]:
        st.success("No issues found.")
    else:
        for issue in sorted(report["issues"], key=lambda i: ["Critical", "High", "Medium", "Low"].index(i["severity"])):
            color = SEVERITY_COLOR.get(issue["severity"], "#616161")
            fixed = issue["repair_status"] == "auto_fixed"
            badge = "✅ auto-fixed" if fixed else "🔧 manual review"
            mode = issue.get("analysis_mode", "")
            real = "🟢 real analysis" if "real" in mode else "🟡 heuristic (no compiler available)"
            with st.expander(f"[{issue['severity']}] {issue['file']}:{issue['line']} — {issue['problem'][:80]}"):
                st.markdown(
                    f"<span style='color:{color};font-weight:bold'>{issue['severity']}</span> "
                    f"&nbsp;|&nbsp; {badge} &nbsp;|&nbsp; {real} &nbsp;|&nbsp; "
                    f"confidence: {issue['confidence']}",
                    unsafe_allow_html=True,
                )
                st.write(f"**Problem:** {issue['problem']}")
                st.write(f"**Fix:** {issue['fix']}")

    if report["repairs"]:
        st.subheader(f"Applied Repairs ({len(report['repairs'])})")
        for r in report["repairs"]:
            st.markdown(f"**{r['file']}:{r['line']}** — {r['reason']}")
            col1, col2 = st.columns(2)
            col1.code(r["old_code"], language=None)
            col2.code(r["new_code"], language=None)

    st.subheader("Validation")
    v = report["validation"]
    st.write(f"**Build:** {v['build']}")
    st.write(f"**Execution:** {v['execution']}")
    st.write(f"**Tests:** {v['tests']}")

    st.subheader("Raw JSON Report")
    report_json = json.dumps(report, indent=2, default=str)
    st.download_button("Download report.json", report_json, file_name="codesentinel_report.json",
                        mime="application/json")
    with st.expander("View raw JSON"):
        st.code(report_json, language="json")


def main():
    st.title("🛡️ CodeSentinel AI")
    st.caption("Multi-agent static analysis, minimal auto-repair, and validation — "
               "real checks where tooling exists (Python/JS), honestly-labeled heuristics elsewhere.")

    tab_upload, tab_samples = st.tabs(["Upload a project", "Try a sample project"])

    project_path = None
    apply_fixes = st.sidebar.checkbox(
        "Apply safe fixes in-place (in addition to always producing a repaired copy)",
        value=False,
    )
    st.sidebar.info(
        "This deployment has Python and Node available for **real** syntax/AST checks. "
        "Java/Go/Rust/.NET get heuristic-only analysis (no compilers installed, no network) "
        "and are labeled accordingly in the report."
    )

    with tab_upload:
        uploaded = st.file_uploader("Upload a project as a .zip file", type=["zip"])
        if uploaded is not None:
            project_path = _extract_upload(uploaded)
            st.success(f"Extracted to a temp workspace ({sum(1 for _ in Path(project_path).rglob('*'))} entries).")

    with tab_samples:
        sample_root = Path(__file__).parent / "sample_projects"
        if sample_root.exists():
            options = sorted([p.name for p in sample_root.iterdir() if p.is_dir()])
            choice = st.selectbox("Pick a bundled sample project", options)
            if st.button("Load sample"):
                project_path = str(sample_root / choice)
        else:
            st.warning("No sample_projects/ folder found alongside this app.")

    if project_path:
        st.divider()
        with st.spinner("Running Detect → Analyze → Repair → Validate → Report pipeline..."):
            try:
                report = run_pipeline(project_path, write_in_place=apply_fixes)
            except Exception as e:
                st.error(f"Pipeline failed: {e}")
                return
        _render_report(report)


if __name__ == "__main__":
    main()
