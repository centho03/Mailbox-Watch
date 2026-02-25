"""
send_test_email.py
------------------
Injects a test email into Greenmail to simulate an expected email arriving.
Usage:
    python send_test_email.py                            # Monthly Sales Report
    python send_test_email.py "Daily Backup Confirmation"
    python send_test_email.py "Monthly Sales Report" localhost 3025
"""

import smtplib
import sys
from email.mime.text import MIMEText

group   = sys.argv[1] if len(sys.argv) > 1 else "Monthly Sales Report"
host    = sys.argv[2] if len(sys.argv) > 2 else "localhost"
port    = int(sys.argv[3]) if len(sys.argv) > 3 else 3025

# Pick sender and body that match the configured sender_filter + keywords
SENDERS = {
    "Monthly Sales Report":       "reports@erp.internal",
    "Daily Backup Confirmation":  "backup@systems.internal",
}
BODIES = {
    "Monthly Sales Report":       "Monthly sales report attached. Monthly revenue: $1,234,567.",
    "Daily Backup Confirmation":  "Backup completed successfully. All files verified.",
}
from_addr = SENDERS.get(group, "reports@erp.internal")
body = BODIES.get(group, f"Here is the {group.lower()} data for this period.")

msg = MIMEText(body)
msg["Subject"] = group
msg["From"]    = from_addr
msg["To"]      = "monitor@localhost"

with smtplib.SMTP(host, port, timeout=5) as s:
    s.sendmail(from_addr, ["monitor@localhost"], msg.as_string())

print(f"✓ Test email sent  group='{group}'  from={from_addr}  via {host}:{port}")
