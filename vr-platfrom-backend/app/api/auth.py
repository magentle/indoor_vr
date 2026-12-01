"""POST /api/auth/register, POST /api/auth/login, GET /api/auth/me."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import or_, select
from app.database import get_session
from app.models.account import Account
from app.schemas.auth import RegisterRequest, LoginRequest, TokenResponse, UserResponse
from app.services.auth import hash_password, verify_password, create_token, new_uuid
from app.middleware.auth import get_current_user

router = APIRouter()


@router.post("/api/auth/register", status_code=201, response_model=TokenResponse)
async def register(body: RegisterRequest, session: AsyncSession = Depends(get_session)):
    # Check required fields
    if not body.username or not body.email or not body.password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="username, email, and password are required",
        )
    if len(body.password) < 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 6 characters",
        )

    username = body.username.strip()
    email = body.email.strip().lower()

    # Check username/email uniqueness
    result = await session.execute(
        select(Account).where(
            or_(Account.username == username, Account.email == email)
        )
    )
    existing = result.scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Username already taken"
                if existing.username == username
                else "Email already registered"
            ),
        )

    # Create account
    user_id = new_uuid()
    account = Account(
        id=user_id,
        username=username,
        email=email,
        password_hash=hash_password(body.password),
    )
    session.add(account)
    await session.commit()

    token = create_token(user_id, username)
    return {
        "token": token,
        "user": {"id": user_id, "username": username, "email": email},
    }


@router.post("/api/auth/login", response_model=TokenResponse)
async def login(body: LoginRequest, session: AsyncSession = Depends(get_session)):
    identifier = (body.identifier or body.username or "").strip()
    if not identifier or not body.password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="identifier and password are required",
        )

    result = await session.execute(
        select(Account).where(
            or_(Account.username == identifier, Account.email == identifier.lower())
        )
    )
    account = result.scalar_one_or_none()

    if not account or not verify_password(body.password, account.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid identifier or password",
        )

    token = create_token(account.id, account.username)
    return {
        "token": token,
        "user": {"id": account.id, "username": account.username, "email": account.email},
    }


@router.get("/api/auth/me")
async def me(
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    result = await session.execute(
        select(Account).where(Account.id == current_user["userId"])
    )
    account = result.scalar_one_or_none()
    if not account:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    return {
        "user": {"id": account.id, "username": account.username, "email": account.email},
    }
