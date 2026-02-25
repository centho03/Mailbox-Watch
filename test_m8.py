import smtplib
from email.message import EmailMessage

print("Preparing test email payload for Mailbox Watch...")

# Draft the mock email using EmailMessage
msg = EmailMessage()
msg.set_content("This is the mock test body for the monthly sales. new Please ignore.")
msg["Subject"] = "Test Sales Report"
msg["From"] = "reports@erp.internal" # Matches tier1 sender filter
msg["To"] = "monitor@localhost"

try:
    print("Connecting to local Greenmail test SMTP (localhost:3025)...")
    with smtplib.SMTP('localhost', 3025) as server:
        server.send_message(msg)
    print("✅ Success! Check the React dashboard at http://localhost:8000")
except Exception as e:
    print("❌ Failed to send mock email:", e)
