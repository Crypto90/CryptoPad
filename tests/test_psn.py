import base64
import io
import json
import urllib.error
import urllib.parse

import pytest

from cryptopad import psn

REDIRECT = psn.REDIRECT_PAGE + "?code=v3.AbCdEf&cid=1234"


class Answer(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class PlayStation:
    """PlayStation's token server, as far as the sign-in asks it: no network in these tests."""

    def __init__(self, user_id="1234567890123456789", fail=None):
        self.user_id = user_id
        self.fail = fail
        self.asked = []

    def __call__(self, request, timeout=None):
        self.asked.append(request)
        if self.fail:
            raise urllib.error.HTTPError(request.full_url, 400, "Bad Request", {},
                                         io.BytesIO(json.dumps({"error": "invalid_grant", "error_description": self.fail}).encode()))
        if request.get_method() == "POST":
            return Answer(json.dumps({"access_token": "tok.en-1", "refresh_token": "r", "expires_in": 3600}).encode())
        return Answer(json.dumps({"user_id": self.user_id, "online_id": "someone"}).encode())


def test_the_login_page_is_controltogethers():
    url = psn.login_url("0000000700410080" + "ab" * 16)
    parts = urllib.parse.urlsplit(url)
    q = dict(urllib.parse.parse_qsl(parts.query))
    assert url.startswith("https://auth.api.sonyentertainmentnetwork.com/2.0/oauth/authorize?")
    assert q["client_id"] == "ba495a24-818c-472b-b12d-ff231c1b5745"
    assert q["redirect_uri"] == "https://remoteplay.dl.playstation.net/remoteplay/redirect"
    assert q["scope"] == ("psn:clientapp referenceDataService:countryConfig.read pushNotification:webSocket.desktop.connect "
                          "sessionManager:remotePlaySession.system.update")
    assert (q["response_type"], q["prompt"], q["smcid"], q["duid"]) == ("code", "always", "remoteplay", "0000000700410080" + "ab" * 16)
    assert " " not in url
    duid = psn.new_duid()
    assert len(duid) == 48 and duid.startswith(psn.DUID_PREFIX) and duid != psn.new_duid()


def test_the_account_id_from_the_redirect():
    ps = PlayStation()
    got = psn.account_id_from_redirect(REDIRECT, opener=ps)
    assert got == base64.b64encode((1234567890123456789).to_bytes(8, "little")).decode()
    token, info = ps.asked
    assert token.full_url == psn.TOKEN_URL and token.get_method() == "POST"
    form = dict(urllib.parse.parse_qsl(token.data.decode()))
    assert form == {"grant_type": "authorization_code", "code": "v3.AbCdEf", "scope": psn.SCOPE, "redirect_uri": psn.REDIRECT_PAGE}
    assert token.get_header("Authorization") == "Basic " + base64.b64encode(
        b"ba495a24-818c-472b-b12d-ff231c1b5745:mvaiZkRsAsI1IBkY").decode()
    assert info.full_url == psn.TOKEN_URL + "/tok.en-1" and info.get_method() == "GET"
    assert psn.looks_like_account_id(got)


@pytest.mark.parametrize("pasted", ["", "https://example.com/?code=abc", psn.REDIRECT_PAGE, psn.REDIRECT_PAGE + "?code=",
                                    psn.REDIRECT_PAGE + "?code=a%20b%20c%3Cscript"])
def test_only_playstations_redirect_with_a_code(pasted):
    ps = PlayStation()
    with pytest.raises(psn.SignInError):
        psn.account_id_from_redirect(pasted, opener=ps)
    assert ps.asked == []


def test_a_used_code_says_so():
    with pytest.raises(psn.SignInError) as e:
        psn.account_id_from_redirect(REDIRECT, opener=PlayStation(fail="Invalid authorization code"))
    assert "Invalid authorization code" in str(e.value) and "only once" in str(e.value)


def test_account_numbers():
    assert psn.account_id_of("1") == "AQAAAAAAAAA="
    assert psn.looks_like_account_id("AQAAAAAAAAA=") and not psn.looks_like_account_id("AQAAAAAAAA==")
    for bad in ("0", "-5", str(1 << 64), "x"):
        with pytest.raises((psn.SignInError, ValueError)):
            psn.account_id_of(bad)
