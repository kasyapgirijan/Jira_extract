import argparse
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

import pandas as pd

from jira_core import (
    JiraClient,
    discover_fields,
    issue_to_record,
    load_config,
    load_jql,
    requested_fields,
)


def main():
    parser = argparse.ArgumentParser(
        description="Export Jira issues to Excel/CSV using the shared Jira query."
    )
    parser.add_argument("--config", help="Path to config.ini")
    parser.add_argument("--jql", help="Path to query.jql")
    parser.add_argument("--xlsx", default="jira_security_bugs.xlsx")
    parser.add_argument("--csv", default="jira_security_bugs.csv")
    args = parser.parse_args()

    cfg = load_config(args.config)
    client = JiraClient(cfg["email"], cfg["token"], cfg["cloud_id"], cfg["site_url"])

    user = client.test_auth()
    print("Authentication successful")
    print("Logged in as:", user.get("displayName"))

    custom_fields = discover_fields(client)
    fields = requested_fields(custom_fields)
    jql = load_jql(args.jql)

    print("\nRunning JQL:")
    print("-" * 72)
    print(jql)
    print("-" * 72)

    rows = []
    for _, issues in client.search_pages(jql, fields):
        for issue in issues:
            rows.append(issue_to_record(issue, cfg["site_url"], custom_fields))

    print(f"\nTotal Jira issues: {len(rows)}")
    if not rows:
        print("No issues found.")
        return

    df = pd.DataFrame(rows)
    df = df.drop(columns=["raw_json"], errors="ignore")

    df = df.rename(columns={
        "issue_id": "Issue id",
        "issue_key": "Issue key",
        "summary": "Summary",
        "description": "Description",
        "issue_type": "Issue Type",
        "status": "Status",
        "status_category": "Status Category",
        "project_key": "Project key",
        "project_name": "Project name",
        "project_type": "Project type",
        "priority": "Priority",
        "resolution": "Resolution",
        "assignee": "Assignee",
        "reporter": "Reporter",
        "creator": "Creator",
        "jira_created_at": "Created",
        "jira_updated_at": "Updated",
        "jira_resolution_at": "Resolution Date",
        "affects_versions": "Affects versions",
        "fix_versions": "Fix versions",
        "watchers": "Watchers",
        "security_level": "Security",
        "origin": "Origin",
        "cross_functional_team": "Cross Functional Team",
        "seccon": "SecCon",
        "severity": "Severity",
        "security_scan_type": "Security Scan Type",
        "security_cvss": "Security CVSS",
        "security_status_next_version": "Security Status - Next Version",
        "security_backlog_jira_id": "Security Backlog Jira ID",
        "vulnerability_category": "Vulnerability Category",
        "issue_url": "Issue URL",
    })

    for column in ("Created", "Updated", "Resolution Date"):
        if column in df.columns:
            df[column] = pd.to_datetime(df[column], errors="coerce", utc=True).dt.tz_localize(None)

    df.to_csv(args.csv, index=False, encoding="utf-8-sig")
    print("CSV:", args.csv, flush=True)
    write_excel(df, args.xlsx)
    print("Excel:", args.xlsx)


# XML 1.0 excludes these characters, but allows tabs and line breaks.
INVALID_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def excel_value(value):
    if not isinstance(value, str):
        return value
    text = INVALID_XML.sub("", value)
    return text[:32764] + "..." if len(text) > 32767 else text


def write_excel(df, filename):
    excel = df.copy()
    for column in excel.select_dtypes(include=["object", "string"]):
        excel[column] = excel[column].map(excel_value)
    # Replace the previous workbook only after the new one closes successfully.
    target = Path(filename)
    with NamedTemporaryFile(dir=target.parent, suffix=".xlsx", delete=False) as tmp:
        staging = Path(tmp.name)
    try:
        with pd.ExcelWriter(staging, engine="openpyxl") as writer:
            excel.to_excel(writer, index=False)
            for row in writer.sheets["Sheet1"].iter_rows(min_row=2):
                for cell in row:
                    if cell.data_type in ("f", "e"):
                        cell.data_type = "s"
        staging.replace(target)
    finally:
        staging.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
