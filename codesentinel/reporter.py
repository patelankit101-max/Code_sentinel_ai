"""
Reporter Agent (Step 7)
Assembles the final dashboard-ready JSON in the exact schema requested.
"""

SEVERITY_WEIGHT = {"Critical": 40, "High": 20, "Medium": 10, "Low": 4}


def build_report(project_name, detection, issues, repairs, validation) -> dict:
    issue_records = []
    for issue in issues:
        issue_records.append({
            "severity": issue["severity"],
            "file": issue["file"],
            "line": issue["line"],
            "problem": issue["problem"],
            "fix": _fix_description(issue, repairs),
            "confidence": issue.get("confidence", "n/a"),
            "category": issue.get("category"),
            "analysis_mode": issue.get("analysis_mode"),
            "repair_status": issue.get("repair_status", "not_attempted"),
        })

    repair_records = []
    for r in repairs:
        for c in r["changes"]:
            repair_records.append({
                "file": c["file"],
                "line": c["line"],
                "old_code": c["old_code"],
                "new_code": c["new_code"],
                "reason": c["reason"],
            })

    fixed_count = sum(1 for i in issue_records if i["repair_status"] == "auto_fixed")
    remaining_count = len(issue_records) - fixed_count
    health_score = _health_score(issue_records, validation)

    report = {
        "project": project_name,
        "language": detection["language"],
        "framework": detection.get("framework"),
        "summary": _summary_text(detection),
        "files_scanned": len(detection["source_files"]),
        "issues": issue_records,
        "issues_found": len(issue_records),
        "issues_fixed": fixed_count,
        "remaining_issues": remaining_count,
        "repairs": repair_records,
        "validation": {
            "build": validation["build"],
            "execution": validation["execution"],
            "tests": validation["tests"],
        },
        "health_score": health_score,
        "status": _status_label(health_score, validation),
    }
    return report


def _fix_description(issue, repairs):
    for r in repairs:
        if r["file"] == issue["file"]:
            for c in r["changes"]:
                if c["line"] == issue["line"] and c["problem"] == issue["problem"]:
                    return f"Auto-fixed: {c['new_code']}"
    return "Suggested: manual review required (not auto-applied, see problem description)"


def _summary_text(detection):
    s = detection["summary"]
    return (
        f"{s['project_type']} project"
        f"{' (' + s['framework'] + ')' if s.get('framework') else ''}. "
        f"Entry point: {s.get('entry_file') or 'not detected'}. "
        f"{len(detection['source_files'])} source file(s), "
        f"{len(s.get('dependencies', []))} declared dependenc(y/ies)."
    )


def _health_score(issue_records, validation):
    score = 100
    for i in issue_records:
        if i["repair_status"] == "auto_fixed":
            score -= SEVERITY_WEIGHT.get(i["severity"], 5) * 0.25  # mostly resolved
        else:
            score -= SEVERITY_WEIGHT.get(i["severity"], 5)
    if validation["remaining_syntax_errors"] > 0:
        score -= 15 * validation["remaining_syntax_errors"]
    return max(0, min(100, round(score)))


def _status_label(health_score, validation):
    if validation["remaining_syntax_errors"] > 0:
        return "BLOCKED - critical errors remain"
    if health_score >= 90:
        return "HEALTHY"
    if health_score >= 70:
        return "MINOR_ISSUES"
    if health_score >= 40:
        return "NEEDS_ATTENTION"
    return "UNHEALTHY"
