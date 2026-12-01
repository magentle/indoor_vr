"""JWT token creation/verification and bcrypt password hashing."""
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional
from jose import jwt, JWTError
import bcrypt
from app.config import settings


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=settings.bcrypt_rounds)).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))


def create_token(user_id: str, username: str) -> str:
    expire = datetime.now(timezone.utc) + _parse_duration(settings.jwt_expires_in)
    payload = {
        "userId": user_id,
        "username": username,
        "exp": expire,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def _parse_duration(value: str) -> timedelta:
    """Parse compact JWT durations such as 24h, 7d, 30m, or 3600s."""
    raw = value.strip().lower()
    if not raw:
        return timedelta(hours=24)
    units = {
        "s": timedelta(seconds=1),
        "m": timedelta(minutes=1),
        "h": timedelta(hours=1),
        "d": timedelta(days=1),
    }
    suffix = raw[-1]
    if suffix in units:
        try:
            return units[suffix] * float(raw[:-1])
        except ValueError:
            return timedelta(hours=24)
    try:
        return timedelta(seconds=float(raw))
    except ValueError:
        return timedelta(hours=24)


def decode_token(token: str) -> Optional[dict]:
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except JWTError:
        return None


def new_uuid() -> str:
    return str(uuid.uuid4())
