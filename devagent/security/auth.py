"""Azure Entra ID authentication and RBAC.

Integrates with Azure Active Directory for:
- User authentication (SSO via device code or managed identity)
- Role-based access control (map AD groups to agent permissions)
- Token validation for API mode
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import structlog

logger = structlog.get_logger()


@dataclass
class UserInfo:
    """Authenticated user information."""

    user_id: str
    email: str
    display_name: str
    groups: list[str]
    roles: list[str]


# Map Azure AD groups to agent permission levels
DEFAULT_ROLE_MAP = {
    "DevAgent-Admins": "autonomous",      # Full access, no prompts
    "DevAgent-PowerUsers": "local",        # Auto-approve local ops
    "DevAgent-Users": "read-only",         # Read-only auto-approve
    "DevAgent-Viewers": "ask",             # Ask for everything
}


class EntraAuth:
    """Azure Entra ID (formerly Azure AD) authentication.

    Supports:
    - Device code flow (CLI on laptops)
    - Client credential flow (server-to-server)
    - Managed identity (Azure VMs)

    Usage:
        auth = EntraAuth(tenant_id="...", client_id="...")
        user = await auth.authenticate_interactive()
        perm_mode = auth.get_permission_mode(user)
    """

    def __init__(
        self,
        tenant_id: str,
        client_id: str,
        client_secret: str = "",
        role_map: dict[str, str] | None = None,
    ):
        self._tenant_id = tenant_id
        self._client_id = client_id
        self._client_secret = client_secret
        self._role_map = role_map or DEFAULT_ROLE_MAP

        # Lazy import — MSAL may not be installed in all environments
        self._msal_app = None

    def _get_msal_app(self):
        """Initialize MSAL application on first use."""
        if self._msal_app is None:
            from msal import PublicClientApplication, ConfidentialClientApplication

            authority = f"https://login.microsoftonline.com/{self._tenant_id}"

            if self._client_secret:
                self._msal_app = ConfidentialClientApplication(
                    self._client_id,
                    authority=authority,
                    client_credential=self._client_secret,
                )
            else:
                self._msal_app = PublicClientApplication(
                    self._client_id,
                    authority=authority,
                )
        return self._msal_app

    async def authenticate_interactive(self) -> UserInfo:
        """Authenticate using device code flow (for CLI on laptops).

        Prints a URL and code for the user to complete login in browser.
        """
        app = self._get_msal_app()
        scopes = ["User.Read", "GroupMember.Read.All"]

        flow = app.initiate_device_flow(scopes=scopes)
        if "user_code" not in flow:
            raise RuntimeError(f"Device flow failed: {flow.get('error_description', 'unknown')}")

        logger.info("auth_device_flow", message=flow["message"])
        print(f"\n{flow['message']}\n")

        # This blocks until user completes login
        result = app.acquire_token_by_device_flow(flow)

        if "access_token" not in result:
            raise RuntimeError(f"Auth failed: {result.get('error_description', 'unknown')}")

        # Extract user info from token claims
        claims = result.get("id_token_claims", {})
        return UserInfo(
            user_id=claims.get("oid", ""),
            email=claims.get("preferred_username", ""),
            display_name=claims.get("name", ""),
            groups=claims.get("groups", []),
            roles=claims.get("roles", []),
        )

    async def authenticate_managed_identity(self) -> UserInfo:
        """Authenticate using Azure Managed Identity (for Azure VMs)."""
        from azure.identity.aio import ManagedIdentityCredential

        credential = ManagedIdentityCredential()
        token = await credential.get_token("https://graph.microsoft.com/.default")

        # Use token to call MS Graph for user info
        import aiohttp
        async with aiohttp.ClientSession() as session:
            headers = {"Authorization": f"Bearer {token.token}"}
            async with session.get("https://graph.microsoft.com/v1.0/me", headers=headers) as resp:
                data = await resp.json()

            # Get group memberships
            async with session.get(
                "https://graph.microsoft.com/v1.0/me/memberOf",
                headers=headers,
            ) as resp:
                groups_data = await resp.json()
                groups = [
                    g.get("displayName", "")
                    for g in groups_data.get("value", [])
                    if g.get("@odata.type") == "#microsoft.graph.group"
                ]

        return UserInfo(
            user_id=data.get("id", ""),
            email=data.get("mail", data.get("userPrincipalName", "")),
            display_name=data.get("displayName", ""),
            groups=groups,
            roles=[],
        )

    def get_permission_mode(self, user: UserInfo) -> str:
        """Map user's group membership to an agent permission mode.

        Returns the highest privilege level matched.
        Priority order: autonomous > local > read-only > ask
        """
        priority = {"autonomous": 4, "local": 3, "read-only": 2, "ask": 1}
        best_mode = "ask"

        for group in user.groups:
            mode = self._role_map.get(group)
            if mode and priority.get(mode, 0) > priority.get(best_mode, 0):
                best_mode = mode

        logger.info(
            "auth_permission_resolved",
            user=user.email,
            groups=user.groups,
            mode=best_mode,
        )
        return best_mode

    def validate_token(self, token: str) -> UserInfo | None:
        """Validate a JWT token (for API/server mode).

        Returns UserInfo if valid, None if invalid.
        """
        try:
            import jwt
            from jwt import PyJWKClient

            jwks_url = f"https://login.microsoftonline.com/{self._tenant_id}/discovery/v2.0/keys"
            jwks_client = PyJWKClient(jwks_url)
            signing_key = jwks_client.get_signing_key_from_jwt(token)

            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=self._client_id,
                issuer=f"https://login.microsoftonline.com/{self._tenant_id}/v2.0",
            )

            return UserInfo(
                user_id=claims.get("oid", ""),
                email=claims.get("preferred_username", ""),
                display_name=claims.get("name", ""),
                groups=claims.get("groups", []),
                roles=claims.get("roles", []),
            )
        except Exception as e:
            logger.warning("token_validation_failed", error=str(e))
            return None
