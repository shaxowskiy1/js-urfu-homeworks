import os
from dataclasses import dataclass
from hashlib import pbkdf2_hmac, sha256
from hmac import compare_digest
from secrets import token_bytes, token_urlsafe
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from .db import pool


router = APIRouter(prefix="/api/auth", tags=["Сессия"])
bearer = HTTPBearer(auto_error=False)
ACCESS_TTL = 15 * 60
REFRESH_TTL = 7 * 24 * 60 * 60
COOKIE_PATH = "/api/auth"
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "ALLOWED_ORIGINS",
        "http://localhost:8080,http://127.0.0.1:8080,"
        "http://localhost:8000,http://127.0.0.1:8000",
    ).split(",")
    if origin.strip()
]


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=32, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=128)


class TokenResponse(BaseModel):
    username: str
    access_token: str
    token_type: str = "bearer"
    expires_in: int = ACCESS_TTL


@dataclass(frozen=True)
class TokenPair:
    access: str
    refresh: str

    @classmethod
    def create(cls):
        return cls(token_urlsafe(32), token_urlsafe(32))


def token_hash(token: str) -> bytes:
    return sha256(token.encode()).digest()


def password_hash(password: str, salt: bytes) -> bytes:
    return pbkdf2_hmac("sha256", password.encode(), salt, 600_000)


def unauthorized(message: str = "Войдите в аккаунт.") -> HTTPException:
    return HTTPException(401, message, headers={"WWW-Authenticate": "Bearer"})


def write_session(response: Response, username: str, pair: TokenPair) -> TokenResponse:
    response.headers["Cache-Control"] = "no-store"
    response.set_cookie(
        "refresh_token",
        pair.refresh,
        max_age=REFRESH_TTL,
        path=COOKIE_PATH,
        secure=COOKIE_SECURE,
        httponly=True,
        samesite="strict",
    )
    return TokenResponse(username=username, access_token=pair.access)


def check_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin is not None and origin not in ORIGINS:
        raise HTTPException(403, "Источник запроса не разрешён.")


def current_account(
    authorization: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> int:
    if authorization is None:
        raise unauthorized()
    with pool.connection() as conn:
        session = conn.execute(
            "SELECT account_id FROM sessions WHERE access_hash = %s AND access_expires_at > now()",
            (token_hash(authorization.credentials),),
        ).fetchone()
    if session is None:
        raise unauthorized()
    return session["account_id"]


@router.post("/register", status_code=201, dependencies=[Depends(check_origin)])
def register(body: Credentials) -> dict[str, str]:
    username = body.username.lower()
    salt = token_bytes(16)
    digest = password_hash(body.password, salt)
    with pool.connection() as conn:
        account = conn.execute(
            """
            INSERT INTO accounts (username, password_salt, password_hash)
            VALUES (%s, %s, %s) ON CONFLICT (username) DO NOTHING
            RETURNING id
            """,
            (username, salt, digest),
        ).fetchone()
    if account is None:
        raise HTTPException(409, "Имя пользователя уже занято.")
    return {"username": username}


@router.post("/login", dependencies=[Depends(check_origin)])
def login(body: Credentials, response: Response) -> TokenResponse:
    username = body.username.lower()
    with pool.connection() as conn:
        account = conn.execute(
            "SELECT id, password_salt, password_hash FROM accounts WHERE username = %s",
            (username,),
        ).fetchone()
    salt = account["password_salt"] if account else bytes(16)
    digest = password_hash(body.password, salt)
    if account is None or not compare_digest(digest, account["password_hash"]):
        raise unauthorized("Неверное имя пользователя или пароль.")

    pair = TokenPair.create()
    with pool.connection() as conn:
        conn.execute(
            "DELETE FROM sessions WHERE account_id = %s AND refresh_expires_at <= now()",
            (account["id"],),
        )
        conn.execute(
            """
            INSERT INTO sessions (
                account_id, access_hash, refresh_hash, access_expires_at, refresh_expires_at
            )
            VALUES (%s, %s, %s, now() + %s * interval '1 second', now() + %s * interval '1 second')
            """,
            (account["id"], token_hash(pair.access), token_hash(pair.refresh), ACCESS_TTL, REFRESH_TTL),
        )
    return write_session(response, username, pair)


@router.post("/refresh", dependencies=[Depends(check_origin)])
def refresh(
    response: Response, refresh_token: Annotated[str | None, Cookie()] = None,
) -> TokenResponse:
    if not refresh_token:
        raise unauthorized()
    pair = TokenPair.create()
    with pool.connection() as conn:
        account = conn.execute(
            """
            UPDATE sessions AS s
            SET access_hash = %s, refresh_hash = %s,
                access_expires_at = now() + %s * interval '1 second',
                refresh_expires_at = now() + %s * interval '1 second'
            FROM accounts AS a
            WHERE a.id = s.account_id AND s.refresh_hash = %s AND s.refresh_expires_at > now()
            RETURNING a.username
            """,
            (token_hash(pair.access), token_hash(pair.refresh), ACCESS_TTL, REFRESH_TTL,
             token_hash(refresh_token)),
        ).fetchone()
    if account is None:
        raise unauthorized()
    return write_session(response, account["username"], pair)


@router.post("/logout", status_code=204, dependencies=[Depends(check_origin)])
def logout(refresh_token: Annotated[str | None, Cookie()] = None) -> Response:
    if refresh_token:
        with pool.connection() as conn:
            conn.execute("DELETE FROM sessions WHERE refresh_hash = %s", (token_hash(refresh_token),))
    response = Response(status_code=204)
    response.delete_cookie(
        "refresh_token", path=COOKIE_PATH, secure=COOKIE_SECURE, httponly=True, samesite="strict",
    )
    return response
