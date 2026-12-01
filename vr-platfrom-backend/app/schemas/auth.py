"""Auth request/response schemas."""
from pydantic import BaseModel, Field, model_validator


class RegisterRequest(BaseModel):
    username: str
    email: str
    password: str = Field(min_length=6)


class LoginRequest(BaseModel):
    identifier: str | None = None
    username: str | None = None
    password: str

    @model_validator(mode="after")
    def require_identifier(self):
        value = (self.identifier or self.username or "").strip()
        if not value:
            raise ValueError("identifier or username is required")
        self.identifier = value
        return self


class UserResponse(BaseModel):
    id: str
    username: str
    email: str


class TokenResponse(BaseModel):
    token: str
    user: UserResponse
