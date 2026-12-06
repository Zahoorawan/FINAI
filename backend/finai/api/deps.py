import uuid
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from finai.auth.service import AuthError, user_id_from_token
from finai.db import get_session
from finai.ingestion.service import Imports
from finai.ledger import Ledger
from finai.models import User

_bearer = HTTPBearer(auto_error=False)

DbSession = Annotated[Session, Depends(get_session)]


def current_user(
    session: DbSession, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]
) -> User:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in first")
    try:
        user_id: uuid.UUID = user_id_from_token(credentials.credentials)
    except AuthError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc)) from exc
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in again")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def ledger(session: DbSession, user: CurrentUser) -> Ledger:
    return Ledger(session, user.id)


UserLedger = Annotated[Ledger, Depends(ledger)]


def imports(session: DbSession, user: CurrentUser, user_ledger: UserLedger) -> Imports:
    return Imports(session, user_ledger, user.id)


UserImports = Annotated[Imports, Depends(imports)]
