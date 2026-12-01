"""Your PlayStation account's ID, needed once to link a console for Remote Play.

The same sign-in as ControlTogether's (gui/src/psnaccountid.cpp, gui/include/psnaccountid.h, based
on a script by grill2010): you sign in on PlayStation's own page in your browser, which ends on
PlayStation's redirect page. You paste that page's address into CryptoPad. CryptoPad trades the code
in it for a token, asks for the account's ``user_id``, and keeps only that number: 8 bytes, little
endian, in base64. That is the form the console's linking wants. Neither the token nor the
password is ever kept; CryptoPad never sees the password at all.
"""

from __future__ import annotations

import base64
import json
import re
import secrets
import urllib.error
import urllib.parse
import urllib.request

#: Remote Play's own client, as in ControlTogether (PSNAuth in psnaccountid.h)
CLIENT_ID = "ba495a24-818c-472b-b12d-ff231c1b5745"
CLIENT_SECRET = "mvaiZkRsAsI1IBkY"
SCOPE = ("psn:clientapp referenceDataService:countryConfig.read pushNotification:webSocket.desktop.connect "
         "sessionManager:remotePlaySession.system.update")
REDIRECT_PAGE = "https://remoteplay.dl.playstation.net/remoteplay/redirect"
AUTHORIZE_URL = "https://auth.api.sonyentertainmentnetwork.com/2.0/oauth/authorize"
TOKEN_URL = "https://auth.api.sonyentertainmentnetwork.com/2.0/oauth/token"
#: chiaki_holepunch_generate_client_device_uid: this prefix, then 16 random bytes in hex
DUID_PREFIX = "0000000700410080"

ACCOUNT_ID = re.compile(r"^[A-Za-z0-9+/]{11}=$")


class SignInError(Exception):
    """A sign-in that did not work, with a sentence for people."""


def new_duid() -> str:
    return DUID_PREFIX + secrets.token_hex(16)


def login_url(duid: str | None = None) -> str:
    """PlayStation's sign-in page, as ControlTogether opens it (QmlBackend::psnLoginUrl)."""
    query = [
        ("service_entity", "urn:service-entity:psn"), ("response_type", "code"), ("client_id", CLIENT_ID),
        ("redirect_uri", REDIRECT_PAGE), ("scope", SCOPE), ("request_locale", "en_US"), ("ui", "pr"),
        ("service_logo", "ps"), ("layout_type", "popup"), ("smcid", "remoteplay"), ("prompt", "always"),
        ("PlatformPrivacyWs1", "minimal"), ("duid", duid or new_duid()),
    ]
    return AUTHORIZE_URL + "?" + urllib.parse.urlencode(query, quote_via=urllib.parse.quote, safe=":/")


def code_from_redirect(url: str) -> str:
    """The code in the address PlayStation's page ends on (QmlBackend::handlePsnLoginRedirect)."""
    url = (url or "").strip()
    if not url.startswith(REDIRECT_PAGE):
        raise SignInError("Paste the whole address your browser shows after signing in: it starts with "
                          + REDIRECT_PAGE + ".")
    code = (urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).get("code") or [""])[0]
    if not re.fullmatch(r"[A-Za-z0-9._~-]{4,200}", code):
        raise SignInError("That address holds no sign-in code. Sign in again and paste the new address.")
    return code


def account_id_of(user_id) -> str:
    """The account ID as the console's linking wants it: the user_id in 8 bytes, little endian, base64."""
    number = int(str(user_id).strip())
    if not 0 < number < 1 << 64:
        raise SignInError("PlayStation sent an account number CryptoPad does not understand.")
    return base64.b64encode(number.to_bytes(8, "little")).decode()


def looks_like_account_id(text: str) -> bool:
    """An account ID pasted as it is (as ControlTogether shows it): 8 bytes in base64."""
    text = (text or "").strip()
    return bool(ACCOUNT_ID.match(text)) and len(base64.b64decode(text)) == 8


def _basic_auth() -> str:
    return "Basic " + base64.b64encode(f"{CLIENT_ID}:{CLIENT_SECRET}".encode()).decode()


def _json(request, opener) -> dict:
    try:
        with opener(request, timeout=15) as r:
            data = json.loads(r.read(65536).decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read(65536).decode("utf-8"))
        except (ValueError, OSError):
            body = {}
        why = body.get("error_description") or body.get("error") or f"HTTP {e.code}"
        raise SignInError(f"PlayStation did not accept the sign-in ({why}). Its code works only once and only "
                          "for a few minutes: sign in again and paste the new address.") from None
    except (OSError, ValueError) as e:
        raise SignInError(f"PlayStation could not be reached ({e}). Try again in a moment.") from None
    if not isinstance(data, dict):
        raise SignInError("PlayStation gave an answer CryptoPad does not understand.")
    return data


def account_id_from_redirect(url: str, opener=urllib.request.urlopen) -> str:
    """Signs in with the code from the pasted address and returns the account ID (PSNAccountID)."""
    code = code_from_redirect(url)
    body = urllib.parse.urlencode([
        ("grant_type", "authorization_code"), ("code", code), ("scope", SCOPE), ("redirect_uri", REDIRECT_PAGE),
    ], quote_via=urllib.parse.quote, safe=":/").encode()
    token = _json(urllib.request.Request(TOKEN_URL, data=body, method="POST", headers={
        "Authorization": _basic_auth(), "Content-Type": "application/x-www-form-urlencoded"}), opener)
    access = token.get("access_token")
    if not isinstance(access, str) or not re.fullmatch(r"[A-Za-z0-9._~+/=-]{8,4096}", access):
        raise SignInError("PlayStation sent no token. Sign in again and paste the new address.")
    info = _json(urllib.request.Request(TOKEN_URL + "/" + urllib.parse.quote(access, safe=""), method="GET", headers={
        "Authorization": _basic_auth(), "Content-Type": "application/json"}), opener)
    if "user_id" not in info:
        raise SignInError("PlayStation sent no account number. Sign in again and paste the new address.")
    try:
        return account_id_of(info["user_id"])
    except ValueError:
        raise SignInError("PlayStation sent an account number CryptoPad does not understand.") from None
