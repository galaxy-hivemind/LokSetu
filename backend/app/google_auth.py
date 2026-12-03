"""Verifies a Google Sign-In ID token for citizens.

Google's own endpoint checks the signature and expiry; we check the rest: the token was issued
for THIS app (audience), by Google (issuer), and the email is verified.
"""

import httpx
from fastapi import HTTPException

from app.config import get_settings

TOKENINFO = "https://oauth2.googleapis.com/tokeninfo"
ISSUERS = {"accounts.google.com", "https://accounts.google.com"}


def verify_id_token(credential: str) -> dict:
    client_id = get_settings().google_client_id
    if not client_id:
        raise HTTPException(503, "Google sign-in is not set up on this server")
    try:
        r = httpx.get(TOKENINFO, params={"id_token": credential}, timeout=8)
    except httpx.HTTPError:
        raise HTTPException(
            503, "Could not reach Google to check your sign-in. Try again."
        ) from None
    if r.status_code != 200:
        raise HTTPException(401, "Google did not accept that sign-in. Please try again.")
    claims = r.json()
    if claims.get("aud") != client_id or claims.get("iss") not in ISSUERS:
        raise HTTPException(401, "That sign-in was not issued for LokSetu")
    if str(claims.get("email_verified")).lower() != "true" or not claims.get("email"):
        raise HTTPException(401, "Your Google email address is not verified")
    if not claims.get("sub"):
        raise HTTPException(401, "Google did not accept that sign-in. Please try again.")
    return claims
