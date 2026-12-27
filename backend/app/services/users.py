"""Managing the people who may use the system."""

import re

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.passwords import hash_password
from app.models import User, UserSession
from app.models.enums import UserRole
from app.services.errors import InvalidUserError

MIN_PASSWORD_LENGTH = 12
# Enough for any passphrase.
MAX_PASSWORD_LENGTH = 200
_USERNAME = re.compile(r"[a-z0-9][a-z0-9._@-]{1,63}")


def normalize_username(username: str) -> str:
    return username.strip().lower()


def is_username(username: str) -> bool:
    return _USERNAME.fullmatch(username) is not None


class UserService:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, username: str, password: str, role: UserRole) -> User:
        username = normalize_username(username)
        if not is_username(username):
            raise InvalidUserError(
                "A user name has 2 to 64 letters, digits, dots, dashes, underscores or @."
            )
        if self._find(username):
            raise InvalidUserError(f"There is already a user named {username}.")
        _check_password(password)
        user = User(username=username, password_hash=hash_password(password), role=role)
        self._session.add(user)
        self._session.commit()
        return user

    def set_password(self, username: str, password: str) -> None:
        """Also ends every session, in case somebody else knew the old password."""
        user = self.get(username)
        _check_password(password)
        user.password_hash = hash_password(password)
        self._end_sessions(user)
        self._session.commit()

    def set_active(self, username: str, is_active: bool) -> None:
        user = self.get(username)
        user.is_active = is_active
        self._end_sessions(user)
        self._session.commit()

    def get(self, username: str) -> User:
        user = self._find(normalize_username(username))
        if user is None:
            raise InvalidUserError(f"There is no user named {username}.")
        return user

    def _find(self, username: str) -> User | None:
        return self._session.scalar(select(User).where(User.username == username))

    def _end_sessions(self, user: User) -> None:
        self._session.execute(delete(UserSession).where(UserSession.user_id == user.id))


def _check_password(password: str) -> None:
    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        raise InvalidUserError(
            f"A password has {MIN_PASSWORD_LENGTH} to {MAX_PASSWORD_LENGTH} characters."
        )
