from datetime import datetime, timezone
from typing import Optional

def to_utc_iso(value: Optional[str]) -> Optional[str]:
    """The database holds UTC times with no timezone; mark them so browsers don't read them as local"""
    if not value:
        return value
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return value
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()
