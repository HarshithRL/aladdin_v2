import contextvars
import functools
import os
from dataclasses import dataclass
from typing import Callable, Literal, Optional
from databricks.sdk import WorkspaceClient
from databricks.sdk.core import Config

from observability import get_logger

log = get_logger("auth")

AuthType = Literal[
    "pat",                 # host + token
    "basic",               # host + username + password
    "oauth-m2m",           # host + client_id + client_secret (service principal)
    "azure-client-secret", # Azure SP via azure_* params
    "google-credentials",  # Google SA via google_credentials path
    "profile",             # ~/.databrickscfg profile
    "default",             # SDK's unified auth chain (env vars, notebook, CLI, etc.)
]


def get_workspace_client(
    auth_type: AuthType = "default",
    *,
    host: Optional[str] = None,
    # PAT
    token: Optional[str] = None,
    # Basic
    username: Optional[str] = None,
    password: Optional[str] = None,
    # OAuth M2M (Databricks service principal)
    client_id: Optional[str] = None,
    client_secret: Optional[str] = None,
    # Azure service principal
    azure_client_id: Optional[str] = None,
    azure_client_secret: Optional[str] = None,
    azure_tenant_id: Optional[str] = None,
    azure_workspace_resource_id: Optional[str] = None,
    # Google service account
    google_credentials: Optional[str] = None,
    google_service_account: Optional[str] = None,
    # Config file / profile
    profile: Optional[str] = None,
    config_file: Optional[str] = None,
    # Misc
    cluster_id: Optional[str] = None,
) -> WorkspaceClient:
    """
    Build an authenticated Databricks WorkspaceClient.

    Pick an `auth_type` and pass only the params it needs. Use "default" to let
    the SDK's unified auth chain resolve credentials from env vars, the
    Databricks CLI config, notebook context, IMDS, etc.

    Reference: https://databricks-sdk-py.readthedocs.io/en/latest/clients/workspace.html
    """
    common = {"cluster_id": cluster_id} if cluster_id else {}

    if auth_type == "pat":
        _require(host=host, token=token)
        cfg = Config(host=host, token=token, auth_type="pat", **common)

    elif auth_type == "basic":
        _require(host=host, username=username, password=password)
        cfg = Config(
            host=host, username=username, password=password,
            auth_type="basic", **common,
        )

    elif auth_type == "oauth-m2m":
        _require(host=host, client_id=client_id, client_secret=client_secret)
        cfg = Config(
            host=host, client_id=client_id, client_secret=client_secret,
            auth_type="oauth-m2m", **common,
        )

    elif auth_type == "azure-client-secret":
        _require(
            azure_client_id=azure_client_id,
            azure_client_secret=azure_client_secret,
            azure_tenant_id=azure_tenant_id,
        )
        cfg = Config(
            host=host,  # optional if azure_workspace_resource_id is given
            azure_client_id=azure_client_id,
            azure_client_secret=azure_client_secret,
            azure_tenant_id=azure_tenant_id,
            azure_workspace_resource_id=azure_workspace_resource_id,
            auth_type="azure-client-secret",
            **common,
        )

    elif auth_type == "google-credentials":
        _require(host=host)
        cfg = Config(
            host=host,
            google_credentials=google_credentials,
            google_service_account=google_service_account,
            auth_type="google-credentials",
            **common,
        )

    elif auth_type == "profile":
        _require(profile=profile)
        cfg = Config(profile=profile, config_file=config_file, **common)

    elif auth_type == "default":
        # SDK resolves everything from env / CLI / notebook context.
        cfg = Config(**common) if common else None

    else:
        raise ValueError(f"Unsupported auth_type: {auth_type}")

    return WorkspaceClient(config=cfg) if cfg is not None else WorkspaceClient()


def get_user_workspace_client(
    user_token: str,
    *,
    host: Optional[str] = None,
) -> WorkspaceClient:
    """Build an OBO WorkspaceClient that acts as the end user.

    Used by tools (e.g. the Genie tool) that receive the user's OAuth
    bearer token via ``runtime.context.user_token`` -- typically
    forwarded by Databricks Apps as ``X-Forwarded-Access-Token``. All
    calls made through the returned client audit as the user, and any
    Unity Catalog row filters / column masks scoped to the user apply.

    Parameters
    ----------
    user_token
        The user's bearer token. Required.
    host
        Workspace host (e.g. ``https://<workspace>.cloud.databricks.com``).
        Defaults to the ``DATABRICKS_HOST`` environment variable.

    Raises
    ------
    ValueError
        If ``user_token`` is empty or the host cannot be resolved.
    """
    if not user_token:
        raise ValueError("user_token is required for OBO WorkspaceClient")
    resolved_host = host or os.environ.get("DATABRICKS_HOST")
    if not resolved_host:
        raise ValueError(
            "host is required (pass it explicitly or set DATABRICKS_HOST)"
        )
    cfg = Config(host=resolved_host, token=user_token, auth_type="pat")
    return WorkspaceClient(config=cfg)


def _require(**kwargs) -> None:
    missing = [k for k, v in kwargs.items() if not v]
    if missing:
        raise ValueError(f"Missing required parameter(s): {', '.join(missing)}")


# ---------------------------------------------------------------------------
# Current workspace user
#
# Identity resolves in two layers:
#
# - A *per-request override* (``_request_user_ctx``) holds the identity of the
#   end user behind the current request. In a Databricks App the platform's
#   OAuth proxy forwards the logged-in user on every request via
#   ``X-Forwarded-*`` headers; the Flask layer parses those with
#   ``resolve_user_from_headers`` and binds them with ``set_request_user``.
# - When no override is set (local dev, the agent outside a request, startup),
#   ``get_current_user`` falls back to the *workspace* identity resolved once via
#   the Databricks SDK and cached for the life of the process. Inside an App that
#   workspace identity is the app's service principal, NOT the end user — which
#   is exactly why the per-request override exists.
#
# Both layers ride a ``contextvars.ContextVar`` (thread-/task-isolated), the same
# idiom as ``database.session`` and ``observability.context``.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CurrentUser:
    """The workspace identity the application acts as."""

    username: str               # workspace login / email (unique)
    display_name: str           # human-friendly name for the UI
    databricks_id: Optional[str] = None
    active: bool = True


# Local-dev fallback when the SDK cannot resolve an identity (no Databricks
# auth configured, offline, etc.). Overridable via env so a demo can pin a name.
_FALLBACK_USERNAME = "harshith.raghunath@etexgroup.com"
_FALLBACK_DISPLAY_NAME = "Harshith Raghunath"


# Per-request end-user override. Set from the forwarded headers of a Databricks
# App request; consulted by ``get_current_user`` ahead of the cached workspace
# identity. Defaults to ``None`` (no override → fall back to the SDK identity).
_request_user_ctx: contextvars.ContextVar[Optional[CurrentUser]] = (
    contextvars.ContextVar("aladdin_request_user", default=None)
)


def set_request_user(user: CurrentUser) -> contextvars.Token:
    """Bind ``user`` as the current request's end user; returns a reset token.

    Pair with :func:`reset_request_user` in a teardown so the identity never
    leaks to the next request on a pooled worker thread.
    """
    return _request_user_ctx.set(user)


def reset_request_user(token: contextvars.Token) -> None:
    """Undo a prior :func:`set_request_user`, restoring the previous value."""
    try:
        _request_user_ctx.reset(token)
    except (ValueError, LookupError):
        # Token from another context (e.g. set/reset across threads) — clear
        # outright so a stale identity can never linger.
        _request_user_ctx.set(None)


# Headers a Databricks App's OAuth proxy forwards to identify the logged-in user.
# Present on every request regardless of user-authorization scopes (those are
# only needed for ``X-Forwarded-Access-Token`` / acting *as* the user).
_HDR_EMAIL = "X-Forwarded-Email"
_HDR_PREFERRED = "X-Forwarded-Preferred-Username"
_HDR_USER_ID = "X-Forwarded-User"


def resolve_user_from_headers(
    get_header: Callable[[str], Optional[str]],
) -> Optional[CurrentUser]:
    """Build a :class:`CurrentUser` from a request's ``X-Forwarded-*`` headers.

    ``get_header`` is a single-arg, case-insensitive header lookup (e.g.
    ``flask.request.headers.get``) so this stays framework-agnostic. Returns
    ``None`` when no user-identity headers are present (local dev, direct
    access) — callers then fall through to the cached workspace identity.
    """
    email = (get_header(_HDR_EMAIL) or "").strip()
    preferred = (get_header(_HDR_PREFERRED) or "").strip()
    if not email and not preferred:
        return None
    # Prefer the email as the canonical username so it is a real address (the
    # ``users`` table keys on it, and the UI synthesizes display email from it).
    username = email or preferred
    display_name = preferred or email or username
    databricks_id = (get_header(_HDR_USER_ID) or "").strip() or None
    return CurrentUser(
        username=username,
        display_name=display_name,
        databricks_id=databricks_id,
        active=True,
    )


def get_current_user() -> CurrentUser:
    """Return the identity for the current context.

    Prefers the per-request end-user override (set from forwarded headers in a
    Databricks App). When no override is bound, falls back to the cached
    workspace identity resolved via the Databricks SDK — which, inside an App,
    is the app's service principal.
    """
    override = _request_user_ctx.get()
    if override is not None:
        return override
    return _resolve_workspace_user()


@functools.lru_cache(maxsize=1)
def _resolve_workspace_user() -> CurrentUser:
    """Resolve the workspace identity via the Databricks SDK (cached).

    Tries the Databricks SDK first (``WorkspaceClient().current_user.me()``).
    On any failure — no local auth on a dev box, network error, etc. — logs a
    warning and falls back to the ``ALADDIN_WORKSPACE_USER`` /
    ``ALADDIN_WORKSPACE_USER_NAME`` / ``ALADDIN_WORKSPACE_USER_ID`` env vars so
    the application still boots.
    """
    try:
        me = get_workspace_client().current_user.me()
        username = (me.user_name or "").strip()
        if not username:
            raise ValueError("workspace user has no user_name")
        display_name = (me.display_name or "").strip() or username
        databricks_id = str(me.id) if getattr(me, "id", None) is not None else None
        active = True if me.active is None else bool(me.active)
        user = CurrentUser(
            username=username,
            display_name=display_name,
            databricks_id=databricks_id,
            active=active,
        )
        log.info(
            "resolved current workspace user via Databricks SDK",
            extra={"app_user": user.username, "databricks_id": user.databricks_id},
        )
        return user
    except Exception:
        fallback = CurrentUser(
            username=os.environ.get("ALADDIN_WORKSPACE_USER", _FALLBACK_USERNAME),
            display_name=os.environ.get(
                "ALADDIN_WORKSPACE_USER_NAME", _FALLBACK_DISPLAY_NAME
            ),
            databricks_id=os.environ.get("ALADDIN_WORKSPACE_USER_ID") or None,
        )
        log.warning(
            "could not resolve Databricks workspace user — using env fallback "
            "(set DATABRICKS_HOST/profile via run.ps1, or ALADDIN_WORKSPACE_USER*)",
            extra={"app_user": fallback.username},
            exc_info=True,
        )
        return fallback