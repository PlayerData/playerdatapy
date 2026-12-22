import base64
import hashlib

import requests


def s256_challenge(verifier: str) -> str:
    """Return the S256 PKCE code challenge for a code verifier."""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def token_response() -> requests.Response:
    """Return a successful token endpoint response."""
    response = requests.Response()
    response.request = requests.PreparedRequest()
    response.status_code = 200
    response.headers["Content-Type"] = "application/json"
    response._content = b'{"access_token": "test_token", "token_type": "Bearer"}'
    return response
