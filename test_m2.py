import asyncio
import logging
from backend.config import load_config
from backend.state import SQLiteStateStore
from backend.poller import IMAPPoller

logging.basicConfig(level=logging.INFO)

async def main():
    app_config = load_config()
    store = SQLiteStateStore()
    await store.init_db()

    pollers = []
    
    # We will set the polling interval short for testing
    app_config.polling_interval_seconds = 5
    
    for mailbox_cfg in app_config.mailboxes:
        poller = IMAPPoller(mailbox_cfg, app_config, store)
        pollers.append(asyncio.create_task(poller.start()))
        
    print("Poller started. Waiting 15 seconds to receive emails...")
    
    # Send a test email using SMTP
    import smtplib
    from email.message import EmailMessage

    def send_test_email():
        print("Sending test email to IMAP...")
        msg = EmailMessage()
        msg.set_content("This is the test body for the monthly sales.")
        msg["Subject"] = "Test Sales Report"
        msg["From"] = "reports@erp.internal"
        msg["To"] = "monitor@localhost"

        try:
            s = smtplib.SMTP('localhost', 3025)
            s.send_message(msg)
            s.quit()
        except Exception as e:
            print("Failed to send test email:", e)
            
    # Need to wait till poller connects
    await asyncio.sleep(2)        
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, send_test_email)
    
    # Wait for the poller to pick it up
    await asyncio.sleep(15)
    
    for p in pollers:
        p.cancel()

if __name__ == "__main__":
    asyncio.run(main())
