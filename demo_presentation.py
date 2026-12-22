#!/usr/bin/env python3
"""
Mailbox Watch – Live Presentation Demo Script
=============================================
Demonstrates the full monitoring cycle:
  1. System health & initial status check
  2. Send a matching email  → poller detects it → status turns OK
  3. Simulate a missed-email scenario → alerter fires → alert visible in Mailpit & API
  4. Show alert history via REST API

Start the stack with the demo settings (1-minute alert window):
  docker compose -f docker-compose.yml -f docker-compose.demo.yml up --build

It also works with the normal config, but then waits for the full window.

Services:
  - app     : http://localhost:8000
  - mailpit : http://localhost:8025  (alert emails land here)
  - greenmail: localhost:3025 SMTP / 3143 IMAP
"""

import sys
import time
import smtplib
import requests
from email.message import EmailMessage

# ── Terminal colours ──────────────────────────────────────────────────────────
RESET  = "\033[0m"
BOLD   = "\033[1m"
GREEN  = "\033[92m"
YELLOW = "\033[93m"
RED    = "\033[91m"
CYAN   = "\033[96m"
BLUE   = "\033[94m"
DIM    = "\033[2m"

BASE_URL   = "http://localhost:8000"
SMTP_HOST  = "localhost"
SMTP_PORT  = 3025          # Greenmail test SMTP
GROUP_NAME = "Monthly Sales Report"   # keyword group the demo emails match

# last_seen_at before the most recent demo email, used to recognise a new match
last_seen_before_send = None

# ── Helpers ───────────────────────────────────────────────────────────────────

def banner(text: str, colour: str = CYAN) -> None:
    width = 66
    print()
    print(colour + BOLD + "─" * width + RESET)
    print(colour + BOLD + f"  {text}" + RESET)
    print(colour + BOLD + "─" * width + RESET)


def step(number: int, text: str) -> None:
    print(f"\n{BOLD}{BLUE}[Step {number}]{RESET} {text}")


def ok(text: str) -> None:
    print(f"  {GREEN}✔  {text}{RESET}")


def warn(text: str) -> None:
    print(f"  {YELLOW}⚠  {text}{RESET}")


def fail(text: str) -> None:
    print(f"  {RED}✘  {text}{RESET}")


def info(text: str) -> None:
    print(f"  {DIM}{text}{RESET}")


def wait_until(check, timeout: int, label: str) -> bool:
    """Call check() every 2s until it returns True; False on timeout."""
    start = time.monotonic()
    while True:
        if check():
            print(f"\r  {GREEN}{label} … done!            {RESET}")
            return True
        elapsed = int(time.monotonic() - start)
        if elapsed >= timeout:
            print()
            return False
        print(f"\r  {YELLOW}{label} … {elapsed:3d}s / max {timeout}s{RESET}", end="", flush=True)
        time.sleep(2)


def get_group():
    """Current status row for the demo's keyword group, or None."""
    for row in get_json("/api/status") or []:
        if row["group_name"] == GROUP_NAME:
            return row
    return None


def require_group():
    group = get_group()
    if group is None:
        fail(f"Keyword group '{GROUP_NAME}' has no status yet – wait for the first poll and retry.")
        sys.exit(1)
    return group


def newest_alert_id() -> int:
    alerts = [a for a in get_json("/api/alerts") or [] if a["group_name"] == GROUP_NAME]
    return alerts[0]["id"] if alerts else 0


def send_email(subject: str, body: str) -> None:
    global last_seen_before_send
    last_seen_before_send = (get_group() or {}).get("last_seen_at")
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"]    = "reports@erp.internal"
    msg["To"]      = "monitor@localhost"
    msg.set_content(body)
    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=5) as s:
            s.send_message(msg)
    except Exception as e:
        fail(f"SMTP delivery failed: {e}")
        info("Make sure Greenmail is running:  docker compose up")
        sys.exit(1)
    ok(f"Email delivered to Greenmail  (subject: '{subject}')")
    info(f"From: {msg['From']}  →  To: {msg['To']}")


def wait_for_match() -> None:
    def matched():
        group = get_group()
        return bool(group) and group["status"] == "OK" and group["last_seen_at"] != last_seen_before_send

    if not wait_until(matched, 90, "Waiting for the poller"):
        fail("The email was not detected. Check the app logs:  docker compose logs app")
        sys.exit(1)


def get_json(path: str):
    url = BASE_URL + path
    try:
        r = requests.get(url, timeout=5)
        r.raise_for_status()
        return r.json()
    except requests.ConnectionError:
        fail(f"Cannot reach {url}  – is the stack running?  (`docker compose up`)")
        sys.exit(1)
    except Exception as e:
        fail(f"GET {path} failed: {e}")
        return None


def format_status(s: str) -> str:
    colours = {"OK": GREEN, "WARNING": YELLOW, "ALERTING": RED, "UNKNOWN": DIM}
    c = colours.get(s, RESET)
    return f"{c}{BOLD}{s}{RESET}"


# ── Demo steps ────────────────────────────────────────────────────────────────

def step_health_check():
    step(1, "System Health Check")
    data = get_json("/api/health")
    if data:
        status = data.get("status", "?")
        startup = data.get("startup_time", "—")
        if status == "ok":
            ok(f"Backend is healthy  (startup_time: {startup})")
        else:
            warn(f"Health response: {data}")


def step_initial_status():
    step(2, "Current Monitoring Status (before any email)")
    rows = get_json("/api/status")
    if not rows:
        warn("No keyword groups found – config may not be loaded yet.")
        return
    print()
    print(f"  {'KEYWORD GROUP':<35} {'STATUS':<12} {'INTERVAL':>10}  LAST SEEN")
    print(f"  {'─'*35} {'─'*12} {'─'*10}  {'─'*25}")
    for r in rows:
        last = r.get("last_seen_at") or "never"
        print(
            f"  {r['group_name']:<35} "
            f"{format_status(r['status']):<21} "
            f"{r['interval_minutes']:>8}m  "
            f"{last}"
        )


def step_send_matching_email():
    step(3, "Sending a Matching Email to Greenmail (IMAP inbox)")
    send_email(
        "Monthly Sales Report – Q1 ready",
        "Hi team,\n\n"
        "Please find attached the monthly revenue figures for Q1.\n"
        "The full sales report is available in the shared drive.\n\n"
        "Regards,\nERP System",
    )
    info("Keywords present: 'sales report', 'monthly revenue'")


def step_wait_for_poller():
    step(4, "Waiting for the Poller to Detect the Email")
    wait_for_match()


def step_verify_matched():
    step(5, "Verify Email Was Matched (status should be OK)")
    rows = get_json("/api/status")
    if not rows:
        warn("No status data returned.")
        return
    matched = False
    for r in rows:
        elapsed = r.get("elapsed_minutes", "?")
        print(
            f"  {r['group_name']:<35} "
            f"{format_status(r['status']):<21} "
            f"last seen {elapsed} min ago"
        )
        if r["status"] == "OK":
            matched = True
    print()
    if matched:
        ok("Poller detected the email and updated status to OK!")
    else:
        warn("Status not yet OK – the poller may still be processing.")


def step_trigger_alert_scenario():
    step(6, "Simulating a Missed Email")
    group = require_group()
    info("The next report never arrives: from here on we simply send nothing.")
    info(f"'{GROUP_NAME}' is expected every {group['interval_minutes']} minute(s).")
    if group["interval_minutes"] > 1:
        warn("Not using the demo config, so the alert takes the full window.")


def step_wait_for_alerter():
    step(7, "Waiting for the Alert to Fire")
    # Read the alert ID first, so an alert sent in between still counts as new
    previous_id = newest_alert_id()
    group = require_group()
    if group["status"] == "ALERTING":
        warn("Already alerting, and duplicates are suppressed. Run steps 3-4 first to reset it.")
        return
    timeout = group["interval_minutes"] * 60 + 90
    if not wait_until(lambda: newest_alert_id() > previous_id, timeout, "Window running out"):
        fail("No alert was sent. Check the app logs:  docker compose logs app")
        sys.exit(1)
    ok("Alert sent! See it in Mailpit: http://localhost:8025")


def step_show_alerts():
    step(8, "Alert History (via REST API)")
    alerts = get_json("/api/alerts")
    if not alerts:
        warn("No alerts recorded yet.")
        return
    print()
    print(f"  {'TIME (UTC)':<27} {'STATUS':<12} MESSAGE")
    print(f"  {'─'*27} {'─'*12} {'─'*40}")
    for a in alerts[:10]:
        ts   = a.get("triggered_at", "—")[:26]
        stat = a.get("status", "?")
        msg  = a.get("message", "")[:55]
        print(f"  {ts:<27} {format_status(stat):<21} {msg}")
    print()
    ok(f"{len(alerts)} alert(s) total in history. Check Mailpit at http://localhost:8025")


def step_send_recovery_email():
    step(9, "Recovery – Sending a Fresh Matching Email")
    send_email(
        "Sales Report – recovery test",
        "Recovery email: monthly revenue figures submitted successfully.\n"
        "Sales report is now current.\n",
    )


def step_final_status():
    step(10, "Final Status After Recovery")
    wait_for_match()
    rows = get_json("/api/status")
    if not rows:
        return
    print()
    for r in rows:
        elapsed = r.get("elapsed_minutes", "?")
        print(
            f"  {r['group_name']:<35} "
            f"{format_status(r['status']):<21} "
            f"last seen {elapsed} min ago"
        )
    print()
    ok("Demo complete! The full monitoring cycle has been demonstrated.")
    info("Dashboard   → http://localhost:8000")
    info("Mailpit UI  → http://localhost:8025")
    print()


# ── Main ──────────────────────────────────────────────────────────────────────

STEPS = {
    1:  ("Health Check",              step_health_check),
    2:  ("Initial Status",            step_initial_status),
    3:  ("Send Matching Email",       step_send_matching_email),
    4:  ("Wait for Poller",           step_wait_for_poller),
    5:  ("Verify Match",              step_verify_matched),
    6:  ("Trigger Alert Scenario",    step_trigger_alert_scenario),
    7:  ("Wait for Alerter",          step_wait_for_alerter),
    8:  ("Show Alerts",               step_show_alerts),
    9:  ("Recovery Email",            step_send_recovery_email),
    10: ("Final Status",              step_final_status),
}


def print_menu():
    print(f"\n{BOLD}Available steps:{RESET}")
    for num, (label, _) in STEPS.items():
        print(f"  {CYAN}{num:>2}{RESET}  {label}")
    print(f"  {CYAN} a{RESET}  Run ALL steps sequentially (full demo)")
    print(f"  {CYAN} q{RESET}  Quit")


def main():
    banner("Mailbox Watch  –  Live Presentation Demo", CYAN)
    print(f"  Backend : {BOLD}{BASE_URL}{RESET}")
    print(f"  Mailpit : {BOLD}http://localhost:8025{RESET}")
    print(f"  Greenmail SMTP: {BOLD}{SMTP_HOST}:{SMTP_PORT}{RESET}")

    # If a step number is passed as argument, run just that step
    if len(sys.argv) > 1:
        arg = sys.argv[1].strip().lower()
        if arg == "a":
            banner("Running full demo …", GREEN)
            for num, (_, fn) in STEPS.items():
                fn()
            return
        try:
            num = int(arg)
            if num in STEPS:
                STEPS[num][1]()
                return
        except ValueError:
            pass
        fail(f"Unknown argument: {sys.argv[1]}")
        sys.exit(1)

    # Interactive menu
    while True:
        print_menu()
        choice = input(f"\n{BOLD}Enter step number (or a/q): {RESET}").strip().lower()
        if choice == "q":
            print(f"\n{DIM}Goodbye!{RESET}\n")
            break
        elif choice == "a":
            banner("Running full demo …", GREEN)
            for num, (_, fn) in STEPS.items():
                fn()
            break
        else:
            try:
                num = int(choice)
                if num in STEPS:
                    STEPS[num][1]()
                else:
                    warn(f"Step {num} not found.")
            except ValueError:
                warn("Please enter a valid step number.")


if __name__ == "__main__":
    main()
