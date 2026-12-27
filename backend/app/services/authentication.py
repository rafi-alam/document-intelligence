"""Signing in and out.

A session is a random token in the database rather than a signed one, so that signing out, or
switching off a user, takes effect at once.
"""

import hashlib
import logging
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.passwords import hash_password, verify_password
from app.models import SignInAttempt, User, UserSession
from app.services.errors import InvalidCredentialsError, TooManyAttemptsError
from app.services.users import is_username, normalize_username

logger = logging.getLogger(__name__)

ATTEMPT_WINDOW = timedelta(minutes=15)
MAX_ATTEMPTS = 10


@dataclass(frozen=True)
class SignIn:
    user: User
    token: str
    expires_at: datetime


class AuthenticationService:
    def __init__(self, session: Session, session_lifetime: timedelta) -> None:
        self._session = session
        self._session_lifetime = session_lifetime

    def sign_in(self, username: str, password: str) -> SignIn:
        username = normalize_username(username)
        if not is_username(username):
            raise InvalidCredentialsError
        self._record_attempt(username)
        user = self._session.scalar(select(User).where(User.username == username))
        # The same work for an unknown name, so that the time taken does not tell which names exist.
        stored_hash = user.password_hash if user else _unused_hash()
        is_correct = verify_password(password, stored_hash)
        if user is None or not is_correct or not user.is_active:
            logger.warning("Sign-in refused", extra={"username": username})
            raise InvalidCredentialsError

        token = secrets.token_urlsafe(32)
        expires_at = datetime.now(UTC) + self._session_lifetime
        self._session.execute(delete(SignInAttempt).where(SignInAttempt.username == username))
        self._session.execute(delete(UserSession).where(UserSession.expires_at < func.now()))
        self._session.add(
            UserSession(user_id=user.id, token_sha256=_fingerprint(token), expires_at=expires_at)
        )
        self._session.commit()
        logger.info("Signed in", extra={"user_id": user.id})
        return SignIn(user, token, expires_at)

    def find_user(self, token: str) -> User | None:
        """The person that a token belongs to, unless it ended or the person was switched off."""
        return self._session.scalar(
            select(User)
            .join(UserSession, UserSession.user_id == User.id)
            .where(
                UserSession.token_sha256 == _fingerprint(token),
                UserSession.expires_at > func.now(),
                User.is_active,
            )
        )

    def sign_out(self, token: str) -> None:
        self._session.execute(
            delete(UserSession).where(UserSession.token_sha256 == _fingerprint(token))
        )
        self._session.commit()

    def _record_attempt(self, username: str) -> None:
        """Saved before the password is checked, so that attempts made at once all count."""
        self._session.execute(
            delete(SignInAttempt).where(SignInAttempt.created_at < func.now() - ATTEMPT_WINDOW)
        )
        attempt = SignInAttempt(username=username)
        self._session.add(attempt)
        self._session.commit()
        count = self._session.scalar(
            select(func.count())
            .select_from(SignInAttempt)
            .where(SignInAttempt.username == username)
        )
        if (count or 0) > MAX_ATTEMPTS:
            # Refused attempts do not count, or the wait would never end.
            self._session.delete(attempt)
            self._session.commit()
            logger.warning("Too many sign-in attempts", extra={"username": username})
            raise TooManyAttemptsError


def _fingerprint(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8", "surrogatepass")).hexdigest()


@lru_cache
def _unused_hash() -> str:
    return hash_password(secrets.token_urlsafe(32))
