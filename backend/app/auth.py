"""Bearer token authentication.

The browser signs in with Google Identity Services and sends the Google ID token in
`Authorization: Bearer <token>`. The backend verifies signature, expiry, issuer and that the
audience is our OAuth client. The tenant id is the token's `sub`, which Google never reuses.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

import cachecontrol
import requests
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token

_TENANT_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class AuthError(Exception):
    """The token is missing, invalid, or not for this application."""


@dataclass(frozen=True)
class Principal:
    tenant_id: str
    email: str
    name: str = ""


Verifier = Callable[[str], Principal]


def google_verifier(client_id: str) -> Verifier:
    if not client_id:
        raise RuntimeError("GOOGLE_CLIENT_ID is not set")
    # Cache Google's signing certificates; a plain Request would download them on every call.
    session = cachecontrol.CacheControl(requests.Session())
    transport = google_requests.Request(session=session)

    def verify(token: str) -> Principal:
        try:
            claims = id_token.verify_oauth2_token(token, transport, audience=client_id)
        except Exception as exc:  # google-auth raises ValueError and transport errors
            raise AuthError("invalid token") from exc
        if not claims.get("email_verified", False):
            raise AuthError("email is not verified")
        sub = str(claims.get("sub", ""))
        if not _TENANT_RE.match(sub):
            raise AuthError("unusable subject")
        return Principal(tenant_id=sub, email=str(claims.get("email", "")), name=str(claims.get("name", "")))

    return verify
