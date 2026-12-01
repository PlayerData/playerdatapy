import base64
import hashlib
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlparse

import requests
from requests_oauthlib import OAuth2Session

from playerdatapy.auth.authorisation_code_flow_pcke import AuthorisationCodeFlowPCKE


def s256_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def token_response() -> requests.Response:
    response = requests.Response()
    response.request = requests.PreparedRequest()
    response.status_code = 200
    response.headers["Content-Type"] = "application/json"
    response._content = b'{"access_token": "test_token", "token_type": "Bearer"}'
    return response


class TestAuthorisationCodeFlowPCKE:
    """Tests for AuthorisationCodeFlowPCKE class."""

    def test_init(self):
        """Test AuthorisationCodeFlowPCKE initialization."""
        with patch(
            "playerdatapy.auth.authorisation_code_flow_base.Server"
        ) as mock_server_class:
            mock_server = MagicMock()
            mock_server_class.return_value = mock_server

            flow = AuthorisationCodeFlowPCKE(
                client_id="test_client", port=8080, token_file=".test_token"
            )

            assert flow.client_id == "test_client"
            assert flow.token_file == Path(".test_token")
            assert flow.server == mock_server
            assert flow.client_secret == ""

    def test_fetch_token_without_client_secret(self):
        """Test _fetch_token does not include client_secret (PKCE flow)."""
        with patch("playerdatapy.auth.authorisation_code_flow_base.Server"):
            flow = AuthorisationCodeFlowPCKE(
                client_id="test_client",
                port=8080,
            )

            mock_session = MagicMock()
            mock_session.fetch_token.return_value = {"access_token": "test_token"}
            flow.oauth_session = mock_session

            result = flow._fetch_token("test_code")

            # Verify client_secret is NOT passed
            mock_session.fetch_token.assert_called_once_with(
                "https://app.playerdata.co.uk/oauth/token",
                code="test_code",
            )
            # Ensure client_secret is not in the call
            call_kwargs = (
                mock_session.fetch_token.call_args[1]
                if mock_session.fetch_token.call_args[1]
                else {}
            )
            assert "client_secret" not in call_kwargs
            assert result == {"access_token": "test_token"}

    @patch("playerdatapy.auth.authorisation_code_flow_base.webbrowser")
    @patch("playerdatapy.auth.authorisation_code_flow_base.Server")
    def test_authenticate_sends_s256_challenge_and_matching_verifier(
        self, mock_server_class, mock_webbrowser, tmp_path
    ):
        """The authorise URL carries an S256 challenge and the token request
        carries the verifier it was derived from."""
        mock_server_class.return_value.wait_for_callback.return_value = "test_code"
        flow = AuthorisationCodeFlowPCKE(
            client_id="test_client", port=8080, token_file=tmp_path / "token.json"
        )

        with (
            patch.object(
                OAuth2Session, "request", return_value=token_response()
            ) as mock_request,
            patch("builtins.print"),
        ):
            flow.authenticate(redirect_uri="http://localhost:8080/callback")

        authorize_query = parse_qs(
            urlparse(mock_webbrowser.open.call_args.args[0]).query
        )
        token_body = mock_request.call_args.kwargs["data"]

        assert authorize_query["code_challenge_method"] == ["S256"]
        assert authorize_query["code_challenge"] == [
            s256_challenge(token_body["code_verifier"])
        ]
