"""Response shapes for signing in."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import UserRole


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    username: str
    role: UserRole = Field(description="viewer can only look; editor can also make changes")


class SignInOut(BaseModel):
    access_token: str = Field(description="For programs. Browsers use the cookie instead")
    token_type: Literal["bearer"] = "bearer"  # noqa: S105  (the kind of token, not a secret)
    expires_at: datetime
    user: UserOut
