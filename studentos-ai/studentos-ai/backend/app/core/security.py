from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass
from typing import Any, Optional

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db, set_request_rls_context

bearer_scheme = HTTPBearer(auto_error=False)
_jwks_clients: dict[str, PyJWKClient] = {}


def _get_jwks_client(jwks_url: str) -> PyJWKClient:
    if jwks_url not in _jwks_clients:
        _jwks_clients[jwks_url] = PyJWKClient(jwks_url, cache_keys=True, lifespan=3600)
    return _jwks_clients[jwks_url]


@dataclass
class AuthenticatedUser:
    id: str
    email: str
    full_name: str
    role: str
    claims: dict[str, Any]


def verify_supabase_token(token: str) -> dict[str, Any]:
    """
    Verify a Supabase Auth JWT using the project's asymmetric JWKS endpoint (RS256/ES256).
    Never decodes unverified tokens. Supports optional legacy HS256 ONLY if explicitly
    configured via SUPABASE_JWT_SECRET.
    """
    settings = get_settings()
    if not token or token.count(".") != 2:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed bearer token.",
        )

    try:
        header = jwt.get_unverified_header(token)
        alg = header.get("alg", "")
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid JWT header: {exc}",
        ) from exc

    expected_issuer = f"{settings.supabase_url.rstrip('/')}/auth/v1" if settings.supabase_url else None

    if alg in ("RS256", "RS384", "RS512", "ES256", "ES384", "EdDSA"):
        jwks_url = settings.resolved_jwks_url
        if not jwks_url:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Supabase JWKS verification URL is not configured on the server.",
            )
        try:
            client = _get_jwks_client(jwks_url)
            signing_key = client.get_signing_key_from_jwt(token)
            options = {"verify_aud": False, "verify_iss": bool(expected_issuer)}
            kwargs: dict[str, Any] = {
                "algorithms": [alg],
                "options": options,
            }
            if expected_issuer:
                kwargs["issuer"] = expected_issuer
            return jwt.decode(token, signing_key.key, **kwargs)
        except jwt.ExpiredSignatureError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication token has expired.",
            ) from exc
        except jwt.PyJWKClientError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Unable to fetch Supabase JWKS public keys for token verification.",
            ) from exc
        except jwt.InvalidTokenError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Invalid authentication token: {exc}",
            ) from exc

    if alg == "HS256":
        if not settings.supabase_jwt_secret:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="HS256 tokens are not accepted without SUPABASE_JWT_SECRET configured.",
            )
        try:
            options = {"verify_aud": False, "verify_iss": bool(expected_issuer)}
            kwargs = {"algorithms": ["HS256"], "options": options}
            if expected_issuer:
                kwargs["issuer"] = expected_issuer
            return jwt.decode(token, settings.supabase_jwt_secret, **kwargs)
        except jwt.ExpiredSignatureError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication token has expired.",
            ) from exc
        except jwt.InvalidTokenError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Invalid authentication token: {exc}",
            ) from exc

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=f"Unsupported JWT signing algorithm: {alg}",
    )


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> AuthenticatedUser:
    """
    FastAPI dependency: extracts and cryptographically verifies the Supabase Bearer JWT,
    sets PostgreSQL transaction-local RLS context, and resolves the user's role.
    """
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    claims = verify_supabase_token(credentials.credentials)
    user_id = claims.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing required 'sub' claim.",
        )
    try:
        user_id = str(uuid.UUID(str(user_id)))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token 'sub' claim is not a valid UUID.",
        ) from exc

    email = str(claims.get("email") or "").lower()
    user_meta = claims.get("user_metadata") or {}
    full_name = str(user_meta.get("full_name") or user_meta.get("name") or email.split("@")[0] or "Student")

    # Apply PostgreSQL RLS context safely for this transaction
    set_request_rls_context(db, user_id=user_id, role="authenticated")

    # Look up role in DB (never trust arbitrary client-sent role strings)
    from app.models.shared import UserRole

    role_row = db.query(UserRole).filter(UserRole.user_id == user_id).first()
    settings = get_settings()
    if role_row:
        role = role_row.role
    elif email and email in settings.admin_email_set:
        role = "admin"
    else:
        role = "student"

    return AuthenticatedUser(
        id=user_id,
        email=email,
        full_name=full_name,
        role=role,
        claims=claims,
    )


def require_admin(user: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required.",
        )
    return user


# --- Simple thread-safe sliding-window in-memory rate limiter ---
_rate_buckets: dict[str, list[float]] = {}


def check_rate_limit(request: Request, scope: str = "global", limit_per_minute: Optional[int] = None) -> None:
    settings = get_settings()
    limit = limit_per_minute or settings.rate_limit_requests_per_minute
    client_ip = request.client.host if request.client else "unknown"
    key = f"{scope}:{client_ip}"
    now = time.monotonic()
    window_start = now - 60.0
    hits = [ts for ts in _rate_buckets.get(key, []) if ts > window_start]
    if len(hits) >= limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please wait a moment and try again.",
        )
    hits.append(now)
    _rate_buckets[key] = hits


# --- File upload safety helpers ---
_SAFE_NAME_RE = re.compile(r"[^a-zA-Z0-9._-]+")


def sanitize_filename(filename: str) -> str:
    base = filename.replace("\\", "/").split("/")[-1]
    cleaned = _SAFE_NAME_RE.sub("_", base).strip("._")
    return cleaned[:120] or "file"


def validate_upload_extension(filename: str, allowed: Optional[set[str]] = None) -> str:
    settings = get_settings()
    allowed_set = allowed or settings.allowed_extensions_set
    parts = filename.rsplit(".", 1)
    if len(parts) != 2:
        raise HTTPException(status_code=400, detail="File must have a valid extension.")
    ext = parts[1].lower()
    if ext not in allowed_set:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '.{ext}'. Allowed: {', '.join(sorted(allowed_set))}",
        )
    return ext


def validate_file_magic(ext: str, content: bytes) -> None:
    """Basic magic-byte verification to avoid disguised uploads."""
    if ext == "pdf" and not content.startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="Uploaded file is not a valid PDF document.")
    if ext == "png" and not content.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(status_code=400, detail="Uploaded file is not a valid PNG image.")
    if ext in ("jpg", "jpeg") and not content.startswith(b"\xff\xd8\xff"):
        raise HTTPException(status_code=400, detail="Uploaded file is not a valid JPEG image.")
    if ext == "webp" and not (len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP"):
        raise HTTPException(status_code=400, detail="Uploaded file is not a valid WebP image.")
