# pylint: disable=protected-access,redefined-outer-name, unused-argument, line-too-long, unused-import
"""Global fixtures for integration."""

import json
import sys
from unittest.mock import patch

import pytest
from requests_mock import Mocker

from homeassistant.core import HomeAssistant
from O365.utils.token import BaseTokenBackend

from .const import BASE_CONFIG_ENTRY, ENTITY_NAME, LEGACY_TOKEN, TOKEN_LOCATION
from .helpers.mock_config_entry import MS365MockConfigEntry, config_entry_setup
from .helpers.utils import build_token_file
from .integration import api
from .integration.const_integration import BASE_TOKEN_PERMS, DOMAIN, UPDATE_OPTIONS, UPDATE_TOKEN_PERMS, MS365ConfigFlow
from .integration.helpers_integration import utils_integration
from .integration.helpers_integration.mocks import MS365MOCKS

pytest_plugins = ["tests.integration.fixtures"]
THIS_MODULE = sys.modules[__name__]


@pytest.fixture(autouse=True)
def folder_setup(tmp_path):
    """Folder setup for testing session."""
    directory = tmp_path / TOKEN_LOCATION
    directory.mkdir(parents=True, exist_ok=True)


@pytest.fixture(autouse=True)
def token_storage_path_setup(tmp_path):
    """Storage paths setup."""
    tk_path = tmp_path / TOKEN_LOCATION

    with patch.object(
        api,
        "build_config_file_path",
        return_value=tk_path,
    ):
        yield


@pytest.fixture(autouse=True)
async def request_setup(current_request_with_host: None) -> None:  # pylint: disable=unused-argument
    """Request setup."""


# This fixture is used to prevent HomeAssistant from attempting to create and dismiss persistent
# notifications. These calls would fail without this fixture since the persistent_notification
# integration is never loaded during a test.
@pytest.fixture(name="skip_notifications", autouse=True)
def skip_notifications_fixture():
    """Skip notification calls."""
    with (
        patch("homeassistant.components.persistent_notification.async_create"),
        patch("homeassistant.components.persistent_notification.async_dismiss"),
    ):
        yield


@pytest.fixture
def base_config_entry(request, hass: HomeAssistant) -> MS365MockConfigEntry:
    """Create MS365 entry in Home Assistant."""
    data = config_entry_setup(BASE_CONFIG_ENTRY)
    options = None

    subentry_items = {}
    if hasattr(request, "param"):
        for key, value in request.param.items():
            if key == "options":
                options = value
            elif key == "subentry":
                subentry_items = value
            else:
                data[key] = value

    subentries = None
    if hasattr(utils_integration, "create_subentries"):
        subentries = utils_integration.create_subentries(subentry_items)

    entry = MS365MockConfigEntry(
        domain=DOMAIN,
        title=ENTITY_NAME,
        unique_id=DOMAIN,
        data=data,
        options=options,
        subentries_data=subentries,
        version=MS365ConfigFlow.VERSION,
        minor_version=MS365ConfigFlow.MINOR_VERSION,
    )
    entry.runtime_data = None
    return entry


@pytest.fixture
def v1_config_entry(request, hass: HomeAssistant) -> MS365MockConfigEntry:
    """Create MS365 entry in Home Assistant."""
    data = config_entry_setup(BASE_CONFIG_ENTRY)
    options = None
    if hasattr(request, "param"):
        for key, value in request.param.items():
            if key == "options":
                options = value
            else:
                data[key] = value
    entry = MS365MockConfigEntry(
        domain=DOMAIN,
        title=ENTITY_NAME,
        unique_id=DOMAIN,
        data=data,
        options=options,
        version=1,
        minor_version=1,
    )
    entry.runtime_data = None
    return entry


@pytest.fixture
def base_token(request, tmp_path):
    """Create the Base token."""
    perms = BASE_TOKEN_PERMS
    if hasattr(request, "param"):
        perms = request.param
    build_token_file(tmp_path, perms)


@pytest.fixture
def legacy_token(tmp_path):
    """Create a legacy token."""
    token = LEGACY_TOKEN
    filename = tmp_path / TOKEN_LOCATION / f"{DOMAIN}_{ENTITY_NAME}.token"
    with open(filename, "w", encoding="UTF8") as f:
        json.dump(token, f, ensure_ascii=False, indent=1)


@pytest.fixture
async def setup_base_integration(
    request,
    hass: HomeAssistant,
    requests_mock: Mocker,
    base_token,
    base_config_entry: MS365MockConfigEntry,
) -> None:
    """Fixture for setting up the component."""
    method_name = "standard_mocks"
    if hasattr(request, "param") and "method_name" in request.param:
        method_name = request.param["method_name"]

    mock_method = getattr(MS365MOCKS, method_name)
    mock_method(requests_mock)

    base_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(base_config_entry.entry_id)
    await hass.async_block_till_done()


@pytest.fixture
async def setup_update_integration(
    request,
    tmp_path,
    hass: HomeAssistant,
    requests_mock: Mocker,
    base_config_entry: MS365MockConfigEntry,
) -> None:
    """Fixture for setting up the component."""
    tenant_id = "fake-home-id"
    if hasattr(request, "param") and "tenant_id" in request.param:
        tenant_id = request.param["tenant_id"]
    build_token_file(tmp_path, UPDATE_TOKEN_PERMS, tenant_id=tenant_id)
    MS365MOCKS.standard_mocks(requests_mock)
    base_config_entry.add_to_hass(hass)
    data = config_entry_setup(BASE_CONFIG_ENTRY, base_attributes=UPDATE_OPTIONS)
    hass.config_entries.async_update_entry(base_config_entry, data=data)

    await hass.config_entries.async_setup(base_config_entry.entry_id)
    await hass.async_block_till_done()


@pytest.fixture
def set_home_account_id(request):
    """Set the home id to enable check for personal account."""
    user_id = "fake-user-id"
    tenant_id = "fake-home-id"
    if hasattr(request, "param") and "tenant_id" in request.param:
        tenant_id = request.param["tenant_id"]
    with patch.object(
        BaseTokenBackend,
        "get_account",
        return_value={"home_account_id": f"{user_id}.{tenant_id}", "local_account_id": user_id},
    ):
        yield
