"""OAuthAuthorizationServerProvider implementation backed by SQLite storage.

Implements the 9-method Protocol from `mcp.server.auth.provider`. The provider
is the heart of the Authorization Server — `create_auth_routes` wires it to
the standard `/authorize`, `/token`, `/register` endpoints automatically.

Login (collecting the user's password) lives outside the provider; see
`oauth.login`. The provider's `authorize` method just hands off to the login
page, and `issue_authorization_code` is called once login succeeds.
"""

from __future__ import annotations

import secrets
import time
from urllib.parse import urlencode

from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    OAuthAuthorizationServerProvider,
    OAuthToken,
    RefreshToken,
)
from mcp.shared.auth import OAuthClientInformationFull
from pydantic import AnyUrl

from mcp_weather.storage.sqlite_store import SQLiteStorage


class WeatherAuthProvider(
    OAuthAuthorizationServerProvider[AuthorizationCode, RefreshToken, AccessToken]
):
    def __init__(
        self,
        storage: SQLiteStorage,
        server_url: str,
        login_path: str = "/login",
        access_token_ttl: int = 3600,
        refresh_token_ttl: int = 86400 * 30,
        scopes: list[str] | None = None,
    ) -> None:
        self.storage = storage
        self.server_url = server_url.rstrip("/")
        self.login_path = login_path
        self.access_token_ttl = access_token_ttl
        self.refresh_token_ttl = refresh_token_ttl
        self.scopes = scopes or ["mcp"]

    @staticmethod
    def _key(namespace: str, ident: str) -> str:
        return f"oauth:{namespace}:{ident}"

    # ---- Client registration (RFC 7591) ----

    async def get_client(
        self, client_id: str
    ) -> OAuthClientInformationFull | None:
        data = self.storage.get(self._key("client", client_id))
        if data is None:
            return None
        return OAuthClientInformationFull.model_validate(data)

    async def register_client(
        self, client_info: OAuthClientInformationFull
    ) -> None:
        self.storage.set(
            self._key("client", client_info.client_id),
            client_info.model_dump(mode="json"),
        )

    # ---- Authorization (/authorize) ----

    async def authorize(
        self,
        client: OAuthClientInformationFull,
        params: AuthorizationParams,
    ) -> str:
        """Stash the request, redirect to the login page."""
        state_token = secrets.token_urlsafe(32)
        self.storage.set(
            self._key("authstate", state_token),
            {
                "client_id": client.client_id,
                "redirect_uri": str(params.redirect_uri),
                "redirect_uri_provided_explicitly": params.redirect_uri_provided_explicitly,
                "code_challenge": params.code_challenge,
                "scopes": params.scopes or self.scopes,
                "state": params.state,
                "resource": params.resource,
            },
            ttl_seconds=600,
        )
        return f"{self.server_url}{self.login_path}?state={state_token}"

    async def issue_authorization_code(
        self, state_token: str
    ) -> tuple[str, str] | None:
        """Called by the login handler after a successful password check.

        Returns (auth_code, full_redirect_url_with_code) or None if state expired.
        """
        auth_params = self.storage.get(self._key("authstate", state_token))
        if auth_params is None:
            return None
        code = secrets.token_urlsafe(32)
        self.storage.set(
            self._key("code", code),
            {
                "client_id": auth_params["client_id"],
                "redirect_uri": auth_params["redirect_uri"],
                "redirect_uri_provided_explicitly": auth_params[
                    "redirect_uri_provided_explicitly"
                ],
                "code_challenge": auth_params["code_challenge"],
                "scopes": auth_params["scopes"],
                "resource": auth_params.get("resource"),
                "expires_at": time.time() + 300,
            },
            ttl_seconds=300,
        )
        self.storage.delete(self._key("authstate", state_token))

        params: dict[str, str] = {"code": code}
        if auth_params.get("state"):
            params["state"] = auth_params["state"]
        redirect_uri = auth_params["redirect_uri"]
        sep = "&" if "?" in redirect_uri else "?"
        return code, f"{redirect_uri}{sep}{urlencode(params)}"

    # ---- Authorization code exchange (/token grant_type=authorization_code) ----

    async def load_authorization_code(
        self,
        client: OAuthClientInformationFull,
        authorization_code: str,
    ) -> AuthorizationCode | None:
        data = self.storage.get(self._key("code", authorization_code))
        if data is None or data["client_id"] != client.client_id:
            return None
        return AuthorizationCode(
            code=authorization_code,
            client_id=data["client_id"],
            redirect_uri=AnyUrl(data["redirect_uri"]),
            redirect_uri_provided_explicitly=data[
                "redirect_uri_provided_explicitly"
            ],
            scopes=data["scopes"],
            code_challenge=data["code_challenge"],
            expires_at=data["expires_at"],
            resource=data.get("resource"),
        )

    async def exchange_authorization_code(
        self,
        client: OAuthClientInformationFull,
        authorization_code: AuthorizationCode,
    ) -> OAuthToken:
        # One-time use
        self.storage.delete(self._key("code", authorization_code.code))
        return self._issue_tokens(
            client_id=client.client_id,
            scopes=authorization_code.scopes,
            resource=authorization_code.resource,
        )

    # ---- Refresh token exchange (/token grant_type=refresh_token) ----

    async def load_refresh_token(
        self,
        client: OAuthClientInformationFull,
        refresh_token: str,
    ) -> RefreshToken | None:
        data = self.storage.get(self._key("refresh", refresh_token))
        if data is None or data["client_id"] != client.client_id:
            return None
        return RefreshToken(
            token=refresh_token,
            client_id=data["client_id"],
            scopes=data["scopes"],
            expires_at=int(data["expires_at"]),
        )

    async def exchange_refresh_token(
        self,
        client: OAuthClientInformationFull,
        refresh_token: RefreshToken,
        scopes: list[str],
    ) -> OAuthToken:
        old_data = self.storage.get(self._key("refresh", refresh_token.token))
        resource = old_data.get("resource") if old_data else None
        # Rotate refresh token (RFC 6749 Section 6 + OAuth 2.1)
        self.storage.delete(self._key("refresh", refresh_token.token))
        return self._issue_tokens(
            client_id=client.client_id,
            scopes=scopes or refresh_token.scopes,
            resource=resource,
        )

    # ---- Access token validation (used by ProviderTokenVerifier) ----

    async def load_access_token(self, token: str) -> AccessToken | None:
        data = self.storage.get(self._key("token", token))
        if data is None:
            return None
        return AccessToken(
            token=token,
            client_id=data["client_id"],
            scopes=data["scopes"],
            expires_at=int(data["expires_at"]),
            resource=data.get("resource"),
        )

    # ---- Revocation ----

    async def revoke_token(
        self, token: AccessToken | RefreshToken
    ) -> None:
        if isinstance(token, AccessToken):
            self.storage.delete(self._key("token", token.token))
        else:
            self.storage.delete(self._key("refresh", token.token))

    # ---- Internal ----

    def _issue_tokens(
        self,
        client_id: str,
        scopes: list[str],
        resource: str | None,
    ) -> OAuthToken:
        access = secrets.token_urlsafe(32)
        refresh = secrets.token_urlsafe(32)
        now = time.time()
        self.storage.set(
            self._key("token", access),
            {
                "client_id": client_id,
                "scopes": scopes,
                "resource": resource,
                "expires_at": now + self.access_token_ttl,
            },
            ttl_seconds=self.access_token_ttl,
        )
        self.storage.set(
            self._key("refresh", refresh),
            {
                "client_id": client_id,
                "scopes": scopes,
                "resource": resource,
                "expires_at": now + self.refresh_token_ttl,
            },
            ttl_seconds=self.refresh_token_ttl,
        )
        return OAuthToken(
            access_token=access,
            token_type="Bearer",
            expires_in=self.access_token_ttl,
            scope=" ".join(scopes),
            refresh_token=refresh,
        )
