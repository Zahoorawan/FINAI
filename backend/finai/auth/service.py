import uuid
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from sqlalchemy import select
from sqlalchemy.orm import Session

from finai.config import get_settings
from finai.models import User

_hasher = PasswordHasher()


class AuthError(ValueError):
    pass


def register(session: Session, email: str, password: str, full_name: str) -> User:
    if session.scalar(select(User.id).where(User.email == email)):
        raise AuthError("An account with this email already exists")
    if len(password) < 8:
        raise AuthError("Use at least 8 characters for the password")
    user = User(email=email, password_hash=_hasher.hash(password), full_name=full_name)
    session.add(user)
    session.flush()
    return user


def authenticate(session: Session, email: str, password: str) -> User:
    user = session.scalar(select(User).where(User.email == email))
    try:
        if user is None or not _hasher.verify(user.password_hash, password):
            raise AuthError("Email or password is wrong")
    except (VerifyMismatchError, InvalidHashError) as exc:
        raise AuthError("Email or password is wrong") from exc
    return user


def issue_token(user_id: uuid.UUID) -> str:
    settings = get_settings()
    expires = datetime.now(UTC) + timedelta(minutes=settings.jwt_ttl_minutes)
    return jwt.encode({"sub": str(user_id), "exp": expires}, settings.jwt_secret, algorithm="HS256")


def user_id_from_token(token: str) -> uuid.UUID:
    try:
        payload = jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])
        return uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise AuthError("Sign in again") from exc
