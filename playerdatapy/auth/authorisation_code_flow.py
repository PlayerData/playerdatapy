from pathlib import Path
from typing import Optional, Union

from .authorisation_code_flow_base import AuthorisationCodeFlowBase


class AuthorisationCodeFlow(AuthorisationCodeFlowBase):
    """Handles oauth2 authorisation code flow with PKCE and a client secret, and token management."""

    pkce = "S256"

    def __init__(
        self,
        client_id: str,
        port: int,
        client_secret: str,
        token_file: Optional[Union[str, Path]] = None,
        base_url: Optional[str] = None,
    ):
        super().__init__(
            client_id, port, token_file, base_url, client_secret=client_secret
        )

    def _fetch_token(self, code: str) -> dict:
        """Exchange authorization code for access token."""
        return self.oauth_session.fetch_token(
            f"{self.api_base_url}/oauth/token",
            code=code,
            client_secret=self.client_secret,
        )
