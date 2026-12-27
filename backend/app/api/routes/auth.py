"""Signing in and out."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from fastapi.security import OAuth2PasswordRequestForm

from app.api.dependencies import (
    AuthenticationServiceDep,
    CurrentUser,
    SessionToken,
    SettingsDep,
)
from app.api.middleware import SESSION_COOKIE
from app.core.errors import ApiError
from app.schemas.auth import SignInOut, UserOut
from app.schemas.common import ErrorResponse
from app.services.errors import InvalidCredentialsError, TooManyAttemptsError

router = APIRouter(prefix="/auth", tags=["Sign-in"])


@router.post(
    "/login",
    summary="Sign in",
    responses={401: {"model": ErrorResponse}, 429: {"model": ErrorResponse}},
)
def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    service: AuthenticationServiceDep,
    settings: SettingsDep,
    response: Response,
) -> SignInOut:
    """On the /docs page, use the Authorize button instead.

    Browsers receive a cookie that page scripts cannot read. Other programs send the token with each
    request: `Authorization: Bearer <access_token>`.
    """
    try:
        sign_in = service.sign_in(form.username, form.password)
    except InvalidCredentialsError:
        raise ApiError(
            401, "invalid_credentials", "The user name or the password is wrong."
        ) from None
    except TooManyAttemptsError:
        raise ApiError(
            429, "too_many_attempts", "Too many failed attempts. Try again in 15 minutes."
        ) from None
    response.set_cookie(
        SESSION_COOKIE,
        sign_in.token,
        max_age=settings.session_hours * 60 * 60,
        httponly=True,
        secure=settings.environment == "production",
        samesite="lax",
    )
    return SignInOut(
        access_token=sign_in.token,
        expires_at=sign_in.expires_at,
        user=UserOut.model_validate(sign_in.user),
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, summary="Sign out")
def logout(service: AuthenticationServiceDep, token: SessionToken, response: Response) -> None:
    service.sign_out(token)
    response.delete_cookie(SESSION_COOKIE)


@router.get("/me", summary="Who is signed in?")
def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)
