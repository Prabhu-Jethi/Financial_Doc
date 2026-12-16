"""Read-only AWS plan, service monitors and month-to-date charges using AWS CLI v2."""
import argparse
import json
import subprocess
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal


def aws_json(profile, *args):
    # Use the signed-in CLI directly. Browser login profiles otherwise require
    # a separate AWS CRT installation in the Python environment.
    command = ["aws", "--no-cli-pager", "--output", "json", "--region", "us-east-1"]
    if profile:
        command.extend(["--profile", profile])
    result = subprocess.run([*command, *args], check=True, capture_output=True, text=True)
    return json.loads(result.stdout)


def costs(profile, today: date):
    start = today.replace(day=1)
    end = today + timedelta(days=1)
    request = [
        "ce", "get-cost-and-usage", "--no-paginate",
        "--time-period", f"Start={start},End={end}",
        "--filter", "Not={Dimensions={Key=RECORD_TYPE,Values=[Credit,Refund]}}",
        "--granularity", "MONTHLY", "--metrics", "UnblendedCost",
        "--group-by", "Type=DIMENSION,Key=SERVICE", "Type=DIMENSION,Key=USAGE_TYPE",
    ]
    cursor = []
    while True:
        page = aws_json(profile, *request, *cursor)
        for period in page["ResultsByTime"]:
            for group in period["Groups"]:
                metric = group["Metrics"]["UnblendedCost"]
                if metric["Unit"] != "USD":
                    raise ValueError("Expected USD charges.")
                yield tuple(group["Keys"]), Decimal(metric["Amount"])
        if not page.get("NextPageToken"):
            break
        cursor = ["--next-page-token", page["NextPageToken"]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", help="AWS CLI profile (defaults to the active profile)")
    profile = parser.parse_args().profile
    try:
        plan = aws_json(profile, "freetier", "get-account-plan-state")
        for label in ("accountPlanType", "accountPlanStatus", "accountPlanRemainingCredits", "accountPlanExpirationDate"):
            if label in plan:
                print(label, plan[label])
    except subprocess.CalledProcessError:
        print("Account plan unavailable. Check AWS Billing for credit balance and plan expiry.")
    today = datetime.now(timezone.utc).date()
    rows = sorted(costs(profile, today), key=lambda row: row[1], reverse=True)
    print(f"Account usage through {today} UTC, before credits and refunds. Current month data may be delayed.")
    for (service, usage), amount in rows:
        if amount:
            print(f"USD {amount:10.4f}  {service} / {usage}")
    print(f"Month to date USD {sum(amount for _, amount in rows):.2f}")
    try:
        monitors = aws_json(profile, "ce", "get-anomaly-monitors")
        for monitor in monitors["AnomalyMonitors"]:
            if monitor.get("MonitorDimension") == "SERVICE":
                print("ServiceMonitorArn", monitor["MonitorArn"])
    except subprocess.CalledProcessError:
        print("Cost Anomaly Detection monitor lookup unavailable.")


if __name__ == "__main__":
    try:
        main()
    except FileNotFoundError:
        raise SystemExit("Install AWS CLI v2 and reopen the terminal.")
    except subprocess.CalledProcessError:
        raise SystemExit("AWS cost report unavailable. Check the selected profile, session and Cost Explorer access.")
