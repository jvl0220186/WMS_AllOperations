import secrets
from datetime import datetime, timezone


def make_code(prefix: str) -> str:
    day = datetime.now(timezone.utc).strftime("%Y%m%d")
    return f"{prefix}-LDO-{day}-{secrets.token_hex(3).upper()}"


def make_lpn() -> str:
    return f"LPN-{secrets.token_hex(4).upper()}"
