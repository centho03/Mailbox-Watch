"""
backend/alerter.py
------------------
Alerter & state machine for Milestone 4.

State transitions (per spec):
  CLEAR → WARNING   when elapsed > 75 % of interval
  WARNING → ALERTING  when elapsed > 100 % of interval
  ALERTING → ALERTING  if still overdue + cooldown active (email suppressed)
  ALERTING / WARNING → CLEAR  when a matching email arrives (handled in poller)

Design decisions
  - compute_status() is a pure function (no I/O) — easy to unit-test
  - On first encounter (no row in DB) we seed last_seen_at = now() so the
    group starts OK and progresses through WARNING → ALERTING over one full
    interval. This gives the demo time to show the transition.
  - WARNING state is recorded in alert_history (informational) but no email
    is sent.
  - Duplicate alert emails are suppressed via the cooldown window.
"""

from __future__ import annotations

import logging
import smtplib
from datetime import datetime, timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Status computation  (pure function — no I/O)
# ---------------------------------------------------------------------------

def compute_status(interval_minutes: int, last_seen_at: datetime | None) -> str:
    """
    Return 'OK', 'WARNING', or 'ALERTING'.

    Args:
        interval_minutes: expected delivery window from config
        last_seen_at:     UTC datetime of last matched email, or None if never seen

    Returns 'ALERTING' immediately when last_seen_at is None (caller is
    responsible for seeding a sensible initial value on first encounter).
    """
    if last_seen_at is None:
        return "ALERTING"
    elapsed = datetime.utcnow() - last_seen_at
    ratio   = elapsed.total_seconds() / (interval_minutes * 60)
    if ratio < 0.75:
        return "OK"
    elif ratio < 1.0:
        return "WARNING"
    else:
        return "ALERTING"


# ---------------------------------------------------------------------------
# Cooldown check  (pure function — no I/O)
# ---------------------------------------------------------------------------

def should_send_alert(
    last_alert_sent_at: datetime | None,
    cooldown_minutes: int,
) -> bool:
    """Return True if we are outside the cooldown window (safe to send email)."""
    if last_alert_sent_at is None:
        return True
    return datetime.utcnow() - last_alert_sent_at > timedelta(minutes=cooldown_minutes)


# ---------------------------------------------------------------------------
# Alert email
# ---------------------------------------------------------------------------

def send_alert_email(cfg, group_name: str, elapsed_str: str) -> None:
    """Build and send an HTML (+ plain-text fallback) alert email via SMTP."""
    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"[ALERT] Missing email: {group_name}"
    msg["From"]    = cfg.alerting.from_addr
    msg["To"]      = ", ".join(cfg.alerting.to_addrs)

    # ── Plain-text fallback ───────────────────────────────────────────────
    plain = (
        f"MISSING EMAIL ALERT\n\n"
        f"Keyword Group : {group_name}\n"
        f"Last seen     : {elapsed_str} ago\n\n"
        f"No matching email has arrived within the configured window.\n"
        f"Please investigate immediately.\n"
    )

    # ── HTML body ─────────────────────────────────────────────────────────
    html = f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"></head>
<body style="font-family:Arial,sans-serif;background:#f5f5f5;padding:20px;">
  <div style="max-width:560px;margin:auto;background:#fff;
              border-radius:6px;border:1px solid #e0e0e0;padding:28px;">
    <h2 style="color:#c0392b;margin-top:0;">&#9888;&#65039; Missing Email Alert</h2>
    <table style="width:100%;border-collapse:collapse;font-size:14px;">
      <tr>
        <td style="padding:6px 0;color:#555;width:140px;"><strong>Keyword Group</strong></td>
        <td style="padding:6px 0;">{group_name}</td>
      </tr>
      <tr style="background:#fafafa;">
        <td style="padding:6px 0;color:#555;"><strong>Last seen</strong></td>
        <td style="padding:6px 0;">{elapsed_str} ago</td>
      </tr>
      <tr>
        <td style="padding:6px 0;color:#555;"><strong>Detected at</strong></td>
        <td style="padding:6px 0;">{datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')} UTC</td>
      </tr>
    </table>
    <p style="margin-top:20px;padding:12px;background:#fff3cd;border-left:4px solid #ffc107;
              border-radius:3px;font-size:13px;color:#856404;">
      No matching email has arrived within the configured window.
      Please investigate immediately.
    </p>
  </div>
</body>
</html>"""

    msg.attach(MIMEText(plain, "plain"))
    msg.attach(MIMEText(html,  "html"))

    try:
        with smtplib.SMTP(cfg.alerting.smtp_host, cfg.alerting.smtp_port, timeout=10) as s:
            s.sendmail(cfg.alerting.from_addr, cfg.alerting.to_addrs, msg.as_string())
        logger.info("Alert email sent for group '%s'", group_name)
    except Exception as exc:
        logger.error("Failed to send alert email for '%s': %s", group_name, exc)


# ---------------------------------------------------------------------------
# Main alerter loop — called after every poll cycle
# ---------------------------------------------------------------------------

async def run_alerter(cfg, state_store) -> None:
    """
    Iterate over all keyword groups, recompute their status, update SQLite,
    and fire alert emails where appropriate.

    Called by the poller after each fetch cycle so statuses stay current even
    between email arrivals.
    """
    now = datetime.utcnow()

    for group in cfg.keyword_groups:
        row = await state_store.get_keyword_state(group.name)

        # ── First encounter: seed the row so the group starts OK ──────────
        if row is None:
            await state_store.upsert_keyword_state(
                group.name,
                mailbox_id=group.mailbox_id,
                status="OK",
                # Treat "now" as the effective last_seen_at so the group has
                # a full interval before it enters WARNING/ALERTING.
                last_seen_at=now.isoformat(),
                last_checked_at=now.isoformat(),
            )
            logger.info("Seeded new keyword_state row for group '%s'", group.name)
            continue   # OK on first encounter — nothing more to do this cycle

        # ── Parse stored timestamps ───────────────────────────────────────
        last_seen_at = (
            datetime.fromisoformat(row["last_seen_at"])
            if row.get("last_seen_at") else None
        )
        last_alert_sent_at = (
            datetime.fromisoformat(row["last_alert_sent_at"])
            if row.get("last_alert_sent_at") else None
        )
        previous_status = row.get("status", "OK")

        # ── Compute new status ────────────────────────────────────────────
        status = compute_status(group.interval_minutes, last_seen_at)

        updates: dict = {
            "status":           status,
            "last_checked_at":  now.isoformat(),
        }

        # ── State-machine actions ─────────────────────────────────────────
        if status == "WARNING" and previous_status != "WARNING":
            # Transitioned into WARNING — log to history, no email
            logger.warning("Group '%s' entered WARNING state", group.name)
            await state_store.append_alert_history(
                group.name, status,
                f"Approaching SLA window. Last seen: "
                f"{str(now - last_seen_at).split('.')[0] if last_seen_at else 'never'} ago.",
            )

        elif status == "ALERTING":
            elapsed_str = (
                "never"
                if last_seen_at is None
                else str(now - last_seen_at).split(".")[0]
            )

            # Fire immediately on the FIRST transition into ALERTING, even if
            # last_alert_sent_at is set from a prior run (handles restart edge-case).
            # After that, suppress repeats until the cooldown window expires.
            is_new_alert = previous_status != "ALERTING"

            if is_new_alert or should_send_alert(last_alert_sent_at, group.alert_cooldown_minutes):
                send_alert_email(cfg, group.name, elapsed_str)
                updates["last_alert_sent_at"] = now.isoformat()
                updates["alert_count"]        = (row.get("alert_count") or 0) + 1
                await state_store.append_alert_history(
                    group.name, status,
                    f"Email overdue. Last seen: {elapsed_str} ago.",
                )
                logger.error(
                    "ALERTING: group '%s' overdue by %s — alert email sent (new=%s)",
                    group.name, elapsed_str, is_new_alert,
                )
            else:
                logger.debug(
                    "Alert suppressed for '%s' (cooldown active, condition ongoing)", group.name
                )

        elif status == "OK" and previous_status in ("WARNING", "ALERTING"):
            # Recovered — log the clearance
            logger.info("Group '%s' recovered to OK", group.name)
            await state_store.append_alert_history(
                group.name, "OK",
                "Matching email received — SLA window reset.",
            )

        await state_store.upsert_keyword_state(group.name, **updates)
