import logging
import smtplib
from datetime import datetime, timedelta
from typing import Optional
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from backend.state import SQLiteStateStore

logger = logging.getLogger(__name__)

class Alerter:
    def __init__(self, app_config, state_store: SQLiteStateStore):
        self.app_config = app_config
        self.state_store = state_store

    async def check_intervals_and_alert(self):
        """Called by poller loop periodically to check all keyword groups"""
        for group in self.app_config.keyword_groups:
            state = await self.state_store.get_keyword_state(group.name)
            
            # If no state yet, we initialize it
            if not state:
                # Treat 'never seen' as having been seen at startup so it triggers an alert after 1 window
                startup_time_str = await self.state_store.get_health("startup_time")
                if not startup_time_str:
                    now = datetime.utcnow()
                    await self.state_store.set_health("startup_time", now.isoformat())
                    startup_time = now
                else:
                    startup_time = datetime.fromisoformat(startup_time_str)

                # Initialize DB row implicitly by writing OK status
                await self.state_store.upsert_keyword_state(
                    group.name,
                    mailbox_id=group.mailbox_id,
                    last_seen_at=startup_time,
                    last_checked_at=datetime.utcnow()
                )
                state = await self.state_store.get_keyword_state(group.name)

            if not state:
                continue

            last_seen_str = state.get('last_seen_at')
            last_alert_str = state.get('last_alert_sent_at')
            
            # Using datetime strings in SQLite, we parse them
            # For this context, standard isoformat or strings are used
            # Ensure proper parsing:
            try:
                last_seen_at = datetime.fromisoformat(last_seen_str) if last_seen_str else None
            except:
                last_seen_at = None
                
            try:
                last_alert_sent_at = datetime.fromisoformat(last_alert_str) if last_alert_str else None
            except:
                last_alert_sent_at = None

            current_status = self.compute_status(group.interval_minutes, last_seen_at)

            # Check if status has changed or if it just remained the same
            previous_status = state.get("status", "OK")
            
            # Always update latest status and last checked
            await self.state_store.upsert_keyword_state(
                group.name,
                status=current_status,
                last_checked_at=datetime.utcnow()
            )

            # Transition logging
            if current_status != previous_status:
                logger.info(f"Group '{group.name}' status changed: {previous_status} -> {current_status}")

            if current_status == "ALERTING":
                if self.should_send_alert(last_alert_sent_at, last_seen_at, group.alert_cooldown_minutes):
                    elapsed_str = self._format_elapsed(last_seen_at)
                    try:
                        self.send_alert_email(self.app_config, group.name, elapsed_str)
                        logger.info(f"Sent ALERT email for group '{group.name}'")
                        
                        # Update state
                        alert_count = state.get('alert_count', 0) + 1
                        await self.state_store.upsert_keyword_state(
                            group.name,
                            last_alert_sent_at=datetime.utcnow(),
                            alert_count=alert_count
                        )
                        
                        # Log to history
                        await self.state_store.append_alert_history(
                            group.name, "ALERTING", f"Missing email. Last seen: {elapsed_str} ago"
                        )
                    except Exception as e:
                        logger.error(f"Failed to send alert email for {group.name}: {e}")

    def compute_status(self, interval_minutes: int, last_seen_at: Optional[datetime]) -> str:
        if last_seen_at is None:
            return "ALERTING"   # Never seen — immediately alert
        elapsed = datetime.utcnow() - last_seen_at
        ratio = elapsed.total_seconds() / (interval_minutes * 60)
        
        if ratio < 0.75:
            return "OK"
        elif ratio < 1.0:
            return "WARNING"
        else:
            return "ALERTING"

    def should_send_alert(self, last_alert_sent_at: Optional[datetime], last_seen_at: Optional[datetime],
                          cooldown_minutes: Optional[int] = None) -> bool:
        if last_alert_sent_at is None:
            return True
        # A matching email arrived since the last alert, so this is a new incident
        if last_seen_at is not None and last_alert_sent_at < last_seen_at:
            return True
        # Same incident: only remind once the cooldown has passed
        if cooldown_minutes is None:
            return False
        return datetime.utcnow() - last_alert_sent_at >= timedelta(minutes=cooldown_minutes)

    def _format_elapsed(self, dt: Optional[datetime]) -> str:
        if dt is None:
            return "Never"
        elapsed = datetime.utcnow() - dt
        mins = int(elapsed.total_seconds() / 60)
        return f"{mins} minute(s)"

    def send_alert_email(self, cfg, group_name: str, elapsed_str: str):
        msg = MIMEMultipart("alternative")
        msg["Subject"] = f"[ALERT] Missing email: {group_name}"
        msg["From"] = cfg.alerting.from_addr
        msg["To"] = ", ".join(cfg.alerting.to_addrs)

        html = f"""
        <html><body>
        <h2 style="color:red">⚠ Missing Email Alert</h2>
        <p><strong>Keyword Group:</strong> {group_name}</p>
        <p><strong>Last seen:</strong> {elapsed_str} ago</p>
        <p>No matching email has arrived within the configured window.</p>
        </body></html>
        """
        msg.attach(MIMEText(html, "html"))

        host = cfg.alerting.smtp_host

        with smtplib.SMTP(host, cfg.alerting.smtp_port) as server:
            server.sendmail(cfg.alerting.from_addr, cfg.alerting.to_addrs, msg.as_string())
