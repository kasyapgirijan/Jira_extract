import argparse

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

    # Excel limits cells to 32,767 characters. Keep the full text in CSV.
    excel = df.copy()
    excel["Description"] = excel["Description"].map(
        lambda s: s[:32764] + "..." if isinstance(s, str) and len(s) > 32767 else s
    )
    with pd.ExcelWriter(args.xlsx, engine="openpyxl") as writer:
        excel.to_excel(writer, index=False)
        # Jira text beginning with "=" must stay literal in the workbook.
        sheet = writer.sheets["Sheet1"]
        column = excel.columns.get_loc("Description") + 1
        for row in range(2, len(excel) + 2):
            sheet.cell(row, column).data_type = "s"
    df.to_csv(args.csv, index=False, encoding="utf-8-sig")

    print("Excel:", args.xlsx)
    print("CSV:", args.csv)


if __name__ == "__main__":
    main()
