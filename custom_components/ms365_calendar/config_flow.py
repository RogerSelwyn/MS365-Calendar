"""Configuration flow for the skyq platform."""

from collections.abc import Mapping
import functools as ft
import logging
from typing import Any, Self
from urllib.parse import parse_qs, urlparse

from aiohttp import web_response
import probatio

from homeassistant import data_entry_flow
from homeassistant.components.http import HomeAssistantView
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import section
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers.network import get_url
from homeassistant.helpers.selector import BooleanSelector

from .classes.api import MS365Account, MS365Token
from .classes.config_entry import MS365ConfigEntry
from .const import (
    AUTH_CALLBACK_DATA,
    AUTH_CALLBACK_NAME,
    AUTH_CALLBACK_PATH_ALT,
    AUTH_ERROR_ALREADY_CONFIGURED,
    AUTH_ERROR_AUTHENTICATING,
    AUTH_ERROR_INVALID_TENANT,
    CONF_ALT_AUTH_METHOD,
    CONF_API_COUNTRY,
    CONF_API_OPTIONS,
    CONF_AUTH_URL,
    CONF_CLIENT_ID,
    CONF_CLIENT_SECRET,
    CONF_CLIENT_SECRET_VARIABLE,
    CONF_ENTITY_NAME,
    CONF_ENVIRONMENT_SECRET,
    CONF_FAILED_PERMISSIONS,
    CONF_PUBLIC_AUTH,
    CONF_SHARED_MAILBOX,
    CONF_TENANT_ID,
    CONF_URL,
    COUNTRY_URLS,
    DEFAULT_TENANT_ID,
    ERROR_INVALID_SHARED_MAILBOX,
    ERROR_INVALID_TENANT,
    ERROR_INVALID_URL,
    ERROR_PERSONAL_ACCOUNT,
    MS365_CLIENT_SECRET,
    OAUTH_REDIRECT_URL,
    TOKEN_ERROR_FILE,
    TOKEN_FILE_CORRUPTED,
    TOKEN_FILE_OUTDATED,
    CountryOptions,
)
from .helpers.utils import (
    async_check_personal_account,
    get_country,
    get_credentials,
    get_tenant_id,
)
from .integration import config_flow_integration
from .integration.config_flow_integration import (
    INTEGRATION_CONFIG_MINOR_VERSION,
    INTEGRATION_CONFIG_VERSION,
    INTEGRATION_PERSONAL_ACCOUNT_SUPPORTED,
    MS365OptionsFlowHandler,
    integration_reconfigure_schema,
    integration_validate_schema,
)
from .integration.const_integration import DOMAIN
from .integration.permissions_integration import Permissions
from .integration.schema_integration import CONFIG_SCHEMA_INTEGRATION
from .schema import CONFIG_SCHEMA, REQUEST_AUTHORIZATION_DEFAULT_SCHEMA

_LOGGER = logging.getLogger(__name__)


class MS365ConfigFlow(ConfigFlow, domain=DOMAIN):
    """Example config flow."""

    VERSION = INTEGRATION_CONFIG_VERSION
    MINOR_VERSION = INTEGRATION_CONFIG_MINOR_VERSION

    def __init__(self) -> None:
        """Initialise the configuration flow."""
        self._permissions = []
        self._ms365account = None
        self.entity_name = None
        self._url = None
        self._flow = None
        self._callback_urls = None
        self._user_input = {}
        self._config_schema: dict[probatio.Required, type[str | int]] | None = None
        self._reconfigure = False
        self._entry: MS365ConfigEntry | None = None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        """MS365 options callback."""
        return MS365OptionsFlowHandler(config_entry)

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        """Return the subentry types."""
        if hasattr(config_flow_integration, "integration_subentry_flows"):
            return config_flow_integration.integration_subentry_flows()
        return {}  # pragma: no cover

    def is_matching(self, other_flow: Self) -> bool:  # pragma: no cover
        """Return True if other_flow is matching this flow."""
        return other_flow.entity_name == self.entity_name

    async def async_step_user(self, user_input=None):
        """Handle the initial step."""
        errors = (
            self._validate_user_input_against_schema(user_input) if user_input else {}
        )
        if user_input and not errors:
            self._user_input = user_input

            if not self._reconfigure:
                self.entity_name = user_input.get(CONF_ENTITY_NAME)
            else:
                user_input[CONF_ENTITY_NAME] = self.entity_name

            alt_auth_method = self._user_input.get(CONF_ALT_AUTH_METHOD)
            errors = await self._validate_user_input_for_auth(
                user_input, alt_auth_method
            )

            if not errors:
                if alt_auth_method:
                    return await self.async_step_request_alt()

                return await self.async_step_request_default()

        data = self._config_schema or CONFIG_SCHEMA | CONFIG_SCHEMA_INTEGRATION
        return self.async_show_form(
            step_id="user", data_schema=probatio.Schema(data), errors=errors
        )

    async def _validate_user_input_for_auth(self, user_input, alt_auth_method):
        credentials, error = get_credentials(user_input)
        if error:
            return {CONF_ENVIRONMENT_SECRET: error}

        main_resource = user_input.get(CONF_SHARED_MAILBOX)
        token_backend = MS365Token(self.hass, user_input)
        self._permissions = Permissions(self.hass, user_input, token_backend)
        self._ms365account = MS365Account(self._permissions, user_input)
        auth_error = await self.hass.async_add_executor_job(
            self._ms365account.try_authentication,
            credentials,
            main_resource,
            self.entity_name,
        )
        auth_error = await self._async_delete_unreadable_token(
            auth_error, token_backend
        ) or await self._async_get_authorization_url(alt_auth_method, user_input)

        if auth_error == AUTH_ERROR_INVALID_TENANT:
            return {CONF_API_OPTIONS: auth_error}

        if auth_error:
            attr_name = CONF_CLIENT_ID if self._reconfigure else CONF_ENTITY_NAME
            return {attr_name: AUTH_ERROR_AUTHENTICATING}

        return {}

    async def _async_get_authorization_url(self, alt_auth_method, user_input):
        scope = self._permissions.requested_permissions
        try:
            self._url, self._flow = await self.hass.async_add_executor_job(
                ft.partial(
                    self._ms365account.account.get_authorization_url,
                    requested_scopes=scope,
                    redirect_uri=get_callback_url(
                        self.hass, alt_auth_method, user_input
                    ),
                )
            )
        except ValueError as err:
            _LOGGER.warning(ERROR_INVALID_TENANT, err)
            return AUTH_ERROR_INVALID_TENANT
        return False

    async def async_step_request_default(
        self, user_input: dict[str, str] | None = None
    ) -> ConfigFlowResult:
        """Handle the confirm step of a fix flow."""
        errors = {}
        if user_input is not None:
            errors = await self._async_validate_response(user_input)
            if not errors:
                return await self._async_create_update_entry()

        return self.async_show_form(
            step_id="request_default",
            data_schema=probatio.Schema(REQUEST_AUTHORIZATION_DEFAULT_SCHEMA),
            description_placeholders={
                CONF_AUTH_URL: self._url,
                CONF_ENTITY_NAME: self.entity_name,
                CONF_FAILED_PERMISSIONS: self._failed_perms(),
            },
            errors=errors,
        )

    async def async_step_request_alt(
        self, user_input: dict[str, str] | None = None
    ) -> ConfigFlowResult:
        """Handle the confirm step of a fix flow."""
        errors = {}
        if user_input is not None:
            errors = await self._async_validate_response(user_input)
            if not errors:
                return await self._async_create_update_entry()

        if self._callback_urls is None:
            self._callback_urls = _async_get_callback_urls(self.hass)
            self._callback_urls[self._flow["state"]] = ""

        return self.async_show_form(
            step_id="request_alt",
            description_placeholders={
                CONF_AUTH_URL: self._url,
                CONF_ENTITY_NAME: self.entity_name,
                CONF_FAILED_PERMISSIONS: self._failed_perms(),
            },
            errors=errors,
        )

    def _failed_perms(self):
        return (
            f"\n\nMissing - {', '.join(self._permissions.failed_permissions)}"
            if self._permissions.failed_permissions
            else None
        )

    async def _async_create_update_entry(self):
        if self._reconfigure:
            # The update listener of a loaded entry reloads it when the data changes
            loaded = self._entry.state is ConfigEntryState.LOADED
            changed = self.hass.config_entries.async_update_entry(
                self._entry, data=self._user_input
            )
            if not (loaded and changed):
                self.hass.config_entries.async_schedule_reload(self._entry.entry_id)
            return self.async_abort(reason="reconfigure_successful")

        subentries = None
        if hasattr(config_flow_integration, "subentry_setup"):
            subentries = config_flow_integration.subentry_setup(
                self._user_input[CONF_ENTITY_NAME]
            )
        return self.async_create_entry(
            title=self.entity_name, data=self._user_input, subentries=subentries
        )

    async def _async_validate_response(self, user_input):
        errors = {}
        alt_auth_method = self._user_input.get(CONF_ALT_AUTH_METHOD)
        error_key = "base" if alt_auth_method else CONF_URL
        url = (
            self._callback_urls.get(self._flow["state"], "")
            if alt_auth_method
            else user_input[CONF_URL]
        )
        if url[:5].lower() == "http:":
            url = f"https:{url[5:]}"
        query = parse_qs(urlparse(url).query)
        if "code" not in query and "error" not in query:
            errors[error_key] = "invalid_url"
            return errors

        if (
            not INTEGRATION_PERSONAL_ACCOUNT_SUPPORTED
            and await async_check_personal_account(
                self.hass, self._ms365account.account
            )
        ):
            _LOGGER.warning(ERROR_PERSONAL_ACCOUNT)
            errors[error_key] = "personal_account"
            return errors  # pragma: no cover

        if self._ms365account.account.username:
            await self.hass.async_add_executor_job(
                ft.partial(
                    self._ms365account.account.con.token_backend.remove_data,
                    username=self._ms365account.account.username,
                )
            )
        credentials, __ = get_credentials(self._user_input)

        main_resource = self._user_input.get(CONF_SHARED_MAILBOX)

        try:
            result = await self.hass.async_add_executor_job(
                ft.partial(
                    self._ms365account.account.request_token,
                    url,
                    flow=self._flow,
                    redirect_uri=get_callback_url(
                        self.hass, alt_auth_method, self._user_input
                    ),
                )
            )
        except ValueError as err:
            _LOGGER.warning(ERROR_INVALID_URL, err)
            errors[error_key] = "invalid_url"
            return errors

        if result is not True:
            _LOGGER.error(TOKEN_ERROR_FILE)
            errors[error_key] = "token_file_error"
            return errors

        __ = await self.hass.async_add_executor_job(
            self._ms365account.try_authentication,
            credentials,
            main_resource,
            self.entity_name,
        )
        if (
            self._ms365account.account.username
            == self._ms365account.account.main_resource
        ):
            self._user_input[CONF_SHARED_MAILBOX] = None
            _LOGGER.warning(
                ERROR_INVALID_SHARED_MAILBOX, self._ms365account.account.username
            )

        error = await self._permissions.async_check_authorizations()
        if error:
            errors[error_key] = error

        return errors

    async def async_step_reconfigure(
        self,
        user_input: Mapping[str, Any] | None = None,  # pylint: disable=unused-argument
    ) -> ConfigFlowResult:
        """Trigger a reconfiguration flow."""
        self._entry = self._get_reconfigure_entry()
        assert self._entry
        return await self._redo_configuration(self._entry.data)

    async def _redo_configuration(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Re-run configuration step."""

        self._reconfigure = True
        self.entity_name = entry_data[CONF_ENTITY_NAME]
        country = get_country(entry_data)
        tenant_id = get_tenant_id(entry_data)

        self._config_schema = {
            probatio.Required(
                CONF_CLIENT_ID, default=entry_data[CONF_CLIENT_ID]
            ): probatio.All(cv.string, probatio.Strip),
            probatio.Required(
                CONF_PUBLIC_AUTH, default=entry_data.get(CONF_PUBLIC_AUTH, False)
            ): BooleanSelector(),
            data_entry_flow.Required(
                CONF_ENVIRONMENT_SECRET,
                default=entry_data.get(CONF_ENVIRONMENT_SECRET, False),
                visible=[{"field": CONF_PUBLIC_AUTH, "value": False}],
            ): BooleanSelector(),
            data_entry_flow.Required(
                CONF_CLIENT_SECRET,
                default=entry_data.get(CONF_CLIENT_SECRET),
                visible=[
                    {"field": CONF_ENVIRONMENT_SECRET, "value": False},
                    {"field": CONF_PUBLIC_AUTH, "value": False},
                ],
            ): probatio.All(cv.string, probatio.Strip),
            data_entry_flow.Required(
                CONF_CLIENT_SECRET_VARIABLE,
                default=entry_data.get(
                    CONF_CLIENT_SECRET_VARIABLE, MS365_CLIENT_SECRET
                ),
                visible=[
                    {"field": CONF_ENVIRONMENT_SECRET, "value": True},
                    {"field": CONF_PUBLIC_AUTH, "value": False},
                ],
            ): probatio.All(cv.string, probatio.Strip),
            probatio.Optional(
                CONF_ALT_AUTH_METHOD,
                default=entry_data[CONF_ALT_AUTH_METHOD],
            ): BooleanSelector(),
            probatio.Required(CONF_API_OPTIONS): section(
                probatio.Schema(
                    {
                        probatio.Required(
                            CONF_API_COUNTRY,
                            default=country,
                        ): probatio.In(CountryOptions),
                        probatio.Optional(
                            CONF_TENANT_ID,
                            default=tenant_id if tenant_id != DEFAULT_TENANT_ID else "",
                        ): probatio.All(cv.string, probatio.Strip),
                    }
                ),
                {"collapsed": True},
            ),
        }
        self._config_schema |= integration_reconfigure_schema(entry_data)

        return await self.async_step_user()

    def _check_existing(self, entity_name):
        config_entries = self.hass.config_entries.async_entries(DOMAIN)
        return any(
            config_entry.data.get(CONF_ENTITY_NAME) == entity_name
            for config_entry in config_entries
        )

    def _validate_user_input_against_schema(self, user_input):
        if not self._reconfigure and self._check_existing(
            user_input.get(CONF_ENTITY_NAME)
        ):
            return {CONF_ENTITY_NAME: AUTH_ERROR_ALREADY_CONFIGURED}
        return integration_validate_schema(user_input)

    async def _async_delete_unreadable_token(self, auth_error, token_backend):
        # A reconfigure replaces the token, so one that cannot be read is deleted
        if (
            auth_error in [TOKEN_FILE_CORRUPTED, TOKEN_FILE_OUTDATED]
            and self._reconfigure
            and self._ms365account.account
        ):
            await self.hass.async_add_executor_job(token_backend.delete_token)
            return False
        return auth_error

    @callback
    def async_remove(self) -> None:
        """Remove the flow from the authorization callbacks."""
        if self._callback_urls is not None:
            self._callback_urls.pop(self._flow["state"], None)


def get_callback_url(hass: HomeAssistant, alt_config, user_input):
    """Get the callback URL."""
    if alt_config:
        return f"{get_url(hass, prefer_external=True)}{AUTH_CALLBACK_PATH_ALT}"

    country = user_input[CONF_API_OPTIONS][CONF_API_COUNTRY]
    return COUNTRY_URLS[country][OAUTH_REDIRECT_URL]


@callback
def _async_get_callback_urls(hass: HomeAssistant):
    """Get the returned urls and register the callback view for this flow."""
    token_urls = hass.data.setdefault(AUTH_CALLBACK_DATA, {})
    # A view registered later at this path takes it over, so register for every flow
    hass.http.register_view(MS365AuthCallbackView(token_urls))
    return token_urls


class MS365AuthCallbackView(HomeAssistantView):
    """MS365 Authorization Callback View."""

    requires_auth = False
    url = AUTH_CALLBACK_PATH_ALT
    name = AUTH_CALLBACK_NAME

    def __init__(self, token_urls) -> None:
        """Initialize."""
        self.token_urls = token_urls

    async def get(self, request):
        """Receive authorization token."""
        state = request.query.get("state")
        if state in self.token_urls:
            self.token_urls[state] = str(request.url)
            return web_response.Response(
                headers={"content-type": "text/html"},
                text="<script>window.close()</script>This window can be closed",
            )

        return web_response.Response(
            headers={"content-type": "text/html"},
            text="<script>window.close()</script>Invalid call to /api/ms365",
        )
