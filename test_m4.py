import asyncio
import logging
from datetime import datetime, timedelta

from backend.config import load_config
from backend.state import SQLiteStateStore
from backend.alerter import Alerter

logging.basicConfig(level=logging.INFO)

async def main():
    print("--- Testing Alerter & State Machine ---")
    app_config = load_config()
    store = SQLiteStateStore()
    await store.init_db()

    # Modify config for fast testing
    group = app_config.keyword_groups[0]
    group.interval_minutes = 1 # 1 minute window
    group.alert_cooldown_minutes = 1

    alerter = Alerter(app_config, store)
    
    # Pre-populate DB with a stale `last_seen_at` 
    time_2_mins_ago = (datetime.utcnow() - timedelta(minutes=2)).isoformat()
    await store.upsert_keyword_state(
        group.name,
        mailbox_id=group.mailbox_id,
        status="OK",
        last_seen_at=time_2_mins_ago,
    )
    
    print("Pre-populated state with an old `last_seen_at` (2 minutes ago).")
    print("Computing status... (Expected: ALERTING since interval is 1m)")
    
    await alerter.check_intervals_and_alert()
    
    # Verify state update
    state = await store.get_keyword_state(group.name)
    print(f"Status in DB: {state['status']}")
    
    # Verify email was sent (we expect 'alert_count' to be 1 now and a history log created)
    print(f"Alert count in DB: {state.get('alert_count', 0)}")
    
    alerts = await store.get_recent_alerts(limit=5)
    if alerts:
        print(f"Latest alert log: {alerts[0]['status']} - {alerts[0]['message']}")
    else:
        print("No alert log found!")

if __name__ == "__main__":
    asyncio.run(main())
