from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlparse

from requests_oauthlib import OAuth2Session

from playerdatapy.auth.authorisation_code_flow import AuthorisationCodeFlow

from .oauth_helpers import s256_challenge, token_response


class TestAuthorisationCodeFlow:
    """Tests for AuthorisationCodeFlow class."""

    def test_init(self):
        """Test AuthorisationCodeFlow initialization."""
        with patch(
            "playerdatapy.auth.authorisation_code_flow_base.Server"
        ) as mock_server_class:
            mock_server = MagicMock()
            mock_server_class.return_value = mock_server

            flow = AuthorisationCodeFlow(
                client_id="test_client",
                port=8080,
                client_secret="test_secret",
                token_file=".test_token",
            )

            assert flow.client_id == "test_client"
            assert flow.client_secret == "test_secret"
            assert flow.token_file == Path(".test_token")
            assert flow.server == mock_server

    def test_fetch_token_with_client_secret(self):
        """Test _fetch_token includes client_secret."""
        with patch("playerdatapy.auth.authorisation_code_flow_base.Server"):
            flow = AuthorisationCodeFlow(
                client_id="test_client",
                port=8080,
                client_secret="test_secret",
            )

            mock_session = MagicMock()
            mock_session.fetch_token.return_value = {"access_token": "test_token"}
            flow.oauth_session = mock_session

            result = flow._fetch_token("test_code")

            mock_session.fetch_token.assert_called_once_with(
                "https://app.playerdata.co.uk/oauth/token",
                code="test_code",
                client_secret="test_secret",
            )
            assert result == {"access_token": "test_token"}

    @patch("playerdatapy.auth.authorisation_code_flow_base.webbrowser")
    @patch("playerdatapy.auth.authorisation_code_flow_base.Server")
    def test_authenticate_sends_s256_challenge_with_verifier_and_client_secret(
        self, mock_server_class, mock_webbrowser, tmp_path
    ):
        """The authorise URL carries an S256 challenge and the token request
        carries the verifier it was derived from alongside the client secret."""
        mock_server_class.return_value.wait_for_callback.return_value = "test_code"
        flow = AuthorisationCodeFlow(
            client_id="test_client",
            port=8080,
            client_secret="test_secret",
            token_file=tmp_path / "token.json",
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
        token_request = mock_request.call_args.kwargs
        client_credentials = token_request["auth"]

        assert authorize_query["code_challenge_method"] == ["S256"]
        assert authorize_query["code_challenge"] == [
            s256_challenge(token_request["data"]["code_verifier"])
        ]
        assert (client_credentials.username, client_credentials.password) == (
            "test_client",
            "test_secret",
        )
