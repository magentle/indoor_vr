"""FastAPI JWT authentication dependency.

Provides get_current_user (required auth) and get_optional_user (optional auth)
as FastAPI Depends() callables.
"""
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from app.services.auth import decode_token

security = HTTPBearer(auto_error=False)


def _extract_user(credentials: HTTPAuthorizationCredentials | None, required: bool) -> dict | None:
    if credentials is None:
        if required:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required",
            )
        return None

    payload = decode_token(credentials.credentials)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )
    return {"userId": payload["userId"], "username": payload["username"]}


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
) -> dict:
    """Dependency: require a valid Bearer token. Returns {userId, username}."""
    return _extract_user(credentials, required=True)


async def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
) -> dict | None:
    """Dependency: extract user from Bearer token if present, else None."""
    return _extract_user(credentials, required=False)
