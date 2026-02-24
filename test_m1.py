import asyncio
from backend.config import load_config
from backend.state import SQLiteStateStore

async def main():
    print("--- Testing Config ---")
    config = load_config()
    print("Config loaded successfully.")
    print("Mailbox ID:", config.mailboxes[0].id)
    print("Group Name:", config.keyword_groups[0].name)
    print("----------------------")

    print("--- Testing Database ---")
    store = SQLiteStateStore("data/mailbox.db")
    await store.init_db()
    
    # set/get health
    await store.set_health("test_startup", "true")
    val = await store.get_health("test_startup")
    print(f"Health check: {'PASS' if val == 'true' else 'FAIL'}")

    # upsert state
    await store.upsert_keyword_state("Monthly Sales Report", status="OK", alert_count=1)
    state = await store.get_keyword_state("Monthly Sales Report")
    print(f"State fetch: {'PASS' if state and state['status'] == 'OK' else 'FAIL'}")

    # alert log
    await store.append_alert_history("Monthly Sales Report", "WARNING", "No email seen")
    alerts = await store.get_recent_alerts(limit=5)
    print(f"Alert fetch: {'PASS' if alerts and alerts[0]['status'] == 'WARNING' else 'FAIL'}")

    print("Database testing complete.")

if __name__ == "__main__":
    asyncio.run(main())
