import asyncio
from backend.config import load_config
from backend.state import SQLiteStateStore
from backend.matcher import Matcher

async def main():
    print("--- Testing Matching Pipeline ---")
    
    app_config = load_config()
    store = SQLiteStateStore()
    await store.init_db()

    matcher = Matcher(app_config, store)
    
    # 1. Test Email Parsing
    from email.message import EmailMessage
    msg = EmailMessage()
    msg.set_content("Here is the monthly revenue figures for Q1.")
    msg["Subject"] = "=?UTF-8?Q?Sales_report_is_ready?="
    msg["From"] = "reports@erp.internal"

    raw_bytes = msg.as_bytes()
    
    print("Testing parser...")
    parsed = backend.matcher.parse_message(raw_bytes)
    print("Parsed Subject:", parsed.subject)
    print("Parsed Sender:", parsed.sender)
    print("Parsed Body starts with:", parsed.body[:20])

    print("\nRunning matcher...")
    await matcher.match_and_process("main", raw_bytes)
    
    state = await store.get_keyword_state("Monthly Sales Report")
    
    if state and state['last_seen_at']:
        print("MATCH SUCCESSFUL: Database was updated with last_seen_at!")
    else:
        print("MATCH FAILED: DB state not updated.")

if __name__ == "__main__":
    import backend.matcher
    asyncio.run(main())
