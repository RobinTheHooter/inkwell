"""Lightweight demo auth.

Users are seeded; everyone shares one demo password. On login we hand out a signed,
expiring token (itsdangerous) that the SPA sends as `Authorization: Bearer <token>`.
This is deliberately not production auth -- see ARCHITECTURE.md.
"""

import hmac

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy.orm import Session

from . import config
from .db import get_db
from .models import User

_serializer = URLSafeTimedSerializer(config.SECRET_KEY, salt="ajaia-auth")
_bearer = HTTPBearer(auto_error=False)


def issue_token(user: User) -> str:
    return _serializer.dumps({"uid": user.id})


def check_password(password: str) -> bool:
    return hmac.compare_digest(password.encode(), config.DEMO_PASSWORD.encode())


def current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    unauthorized = HTTPException(
        status.HTTP_401_UNAUTHORIZED, "Please sign in again", headers={"WWW-Authenticate": "Bearer"}
    )
    if creds is None:
        raise unauthorized
    try:
        data = _serializer.loads(creds.credentials, max_age=config.TOKEN_MAX_AGE_SECONDS)
    except (BadSignature, SignatureExpired):
        raise unauthorized
    user = db.get(User, data.get("uid"))
    if user is None:
        raise unauthorized
    return user
