import asyncio
import logging
import os
import smtplib
import ssl
from datetime import datetime, timedelta
from typing import Optional
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from backend.state import SQLiteStateStore, window_start

logger = logging.getLogger(__name__)

SMTP_TIMEOUT_SECONDS = 30

class Alerter:
    def __init__(self, app_config, state_store: SQLiteStateStore):
        self.app_config = app_config
        self.state_store = state_store

    async def check_intervals_and_alert(self, mailbox_id: Optional[str] = None):
        """Called by each poller for its own mailbox, so two pollers never alert for the same group"""
        for group in self.app_config.keyword_groups:
            if mailbox_id is not None and group.mailbox_id != mailbox_id:
                continue
            state = await self.state_store.get_keyword_state(group.name)
            
            if not state:
                # Never seen: the first window starts now
                now = datetime.utcnow()
                if not await self.state_store.get_health("startup_time"):
                    await self.state_store.set_health("startup_time", now.isoformat())
                await self.state_store.upsert_keyword_state(
                    group.name,
                    mailbox_id=group.mailbox_id,
                    monitoring_since=now,
                    last_checked_at=now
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

            current_status = self.compute_status(group.interval_minutes, window_start(state))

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
                    last_seen_text = self._format_last_seen(last_seen_at)
                    # When the mailbox is down we can't tell whether the email arrived, so say so
                    reachable = await self.state_store.get_health(f"mailbox_status_{group.mailbox_id}") != "error"
                    try:
                        # In a thread, so a slow mail server does not block the app
                        await asyncio.to_thread(self.send_alert_email, self.app_config, group.name, last_seen_text, reachable)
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
                            group.name, "ALERTING",
                            f"{'Missing email' if reachable else 'Mailbox unreachable, could not check for email'}. "
                            f"Last seen: {last_seen_text}"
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

    def _format_last_seen(self, dt: Optional[datetime]) -> str:
        if dt is None:
            return "never"
        elapsed = datetime.utcnow() - dt
        mins = int(elapsed.total_seconds() / 60)
        return f"{mins} minute(s) ago"

    def send_alert_email(self, cfg, group_name: str, last_seen_text: str, reachable: bool = True):
        if reachable:
            subject = f"[ALERT] Missing email: {group_name}"
            title = "Missing Email Alert"
            explanation = "No matching email has arrived within the configured window."
        else:
            subject = f"[ALERT] Mailbox unreachable: {group_name}"
            title = "Mailbox Unreachable"
            explanation = ("The window for this email has passed, but the mailbox can't be reached. "
                           "The email may have arrived; check the mailbox connection first.")

        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = cfg.alerting.from_addr
        msg["To"] = ", ".join(cfg.alerting.to_addrs)

        html = f"""
        <html><body>
        <h2 style="color:red">⚠ {title}</h2>
        <p><strong>Keyword Group:</strong> {group_name}</p>
        <p><strong>Last seen:</strong> {last_seen_text}</p>
        <p>{explanation}</p>
        </body></html>
        """
        msg.attach(MIMEText(html, "html"))

        alerting = cfg.alerting
        if alerting.smtp_security == "tls":
            connection = smtplib.SMTP_SSL(alerting.smtp_host, alerting.smtp_port, timeout=SMTP_TIMEOUT_SECONDS,
                                          context=ssl.create_default_context())
        else:
            connection = smtplib.SMTP(alerting.smtp_host, alerting.smtp_port, timeout=SMTP_TIMEOUT_SECONDS)

        with connection as server:
            if alerting.smtp_security == "starttls":
                server.starttls(context=ssl.create_default_context())
            if alerting.smtp_username:
                password = os.getenv(alerting.smtp_password_env)
                if not password:
                    raise RuntimeError(f"{alerting.smtp_password_env} is not set in the environment")
                server.login(alerting.smtp_username, password)
            server.sendmail(cfg.alerting.from_addr, cfg.alerting.to_addrs, msg.as_string())
