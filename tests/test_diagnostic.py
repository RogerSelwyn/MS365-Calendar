# pylint: disable=unused-argument, line-too-long
"""Test the diagnostics."""

import pytest
from requests_mock import Mocker

from homeassistant.core import HomeAssistant

from .const import BASE_CONFIG_ENTRY, ENTITY_NAME, ENVIRONMENT_OPTIONS
from .helpers.mock_config_entry import MS365MockConfigEntry, config_entry_setup
from .integration import async_get_config_entry_diagnostics
from .integration.const_integration import DIAGNOSTIC_GRANTED_PERMISSIONS, DIAGNOSTIC_REQUESTED_PERMISSIONS, DOMAIN
from .integration.helpers_integration.mocks import MS365MOCKS


async def test_diagnostics(
    hass: HomeAssistant,
    setup_base_integration: None,
    base_config_entry: MS365MockConfigEntry,
):
    """Test Diagnostics."""
    result = await async_get_config_entry_diagnostics(hass, base_config_entry)

    assert "config_entry_data" in result
    assert result["config_entry_data"]["client_id"] == "**REDACTED**"
    assert result["config_entry_data"]["client_secret"] == "**REDACTED**"
    assert result["config_granted_permissions"] == DIAGNOSTIC_GRANTED_PERMISSIONS
    assert result["config_requested_permissions"] == DIAGNOSTIC_REQUESTED_PERMISSIONS
    assert result["config_personal_account"] is False


async def test_diagnostics_tenant_id(
    hass: HomeAssistant,
    setup_base_integration: None,
    base_config_entry: MS365MockConfigEntry,
):
    """Test Diagnostics redact the tenant id."""
    data = config_entry_setup(
        BASE_CONFIG_ENTRY, api_option_attributes={"tenant_id": "11111111-2222-3333-4444-555555555555"}
    )
    entry = MS365MockConfigEntry(domain=DOMAIN, title=ENTITY_NAME, data=data)
    entry.runtime_data = base_config_entry.runtime_data

    result = await async_get_config_entry_diagnostics(hass, entry)

    assert result["config_entry_data"]["api_options"] == {
        "country": "Default",
        "tenant_id": "**REDACTED**",
    }


async def test_diagnostics_environment_variable(
    hass: HomeAssistant,
    setup_base_integration: None,
    base_config_entry: MS365MockConfigEntry,
):
    """Test Diagnostics redact the environment variable."""
    data = config_entry_setup(
        BASE_CONFIG_ENTRY, base_attributes=ENVIRONMENT_OPTIONS, delete_attributes=["client_secret"]
    )
    entry = MS365MockConfigEntry(domain=DOMAIN, title=ENTITY_NAME, data=data)
    entry.runtime_data = base_config_entry.runtime_data

    result = await async_get_config_entry_diagnostics(hass, entry)

    assert result["config_entry_data"]["client_sec_variable"] == "**REDACTED**"
    assert result["config_entry_data"]["environment_secret"] is True


async def test_diagnostics_public(
    hass: HomeAssistant,
    setup_base_integration: None,
    base_config_entry: MS365MockConfigEntry,
):
    """Test Diagnostics for public_auth."""
    data = config_entry_setup(
        BASE_CONFIG_ENTRY, base_attributes={"public_auth": True}, delete_attributes=["client_secret"]
    )
    entry = MS365MockConfigEntry(domain=DOMAIN, title=ENTITY_NAME, data=data)
    entry.runtime_data = base_config_entry.runtime_data

    result = await async_get_config_entry_diagnostics(hass, entry)

    assert result["config_entry_data"]["public_auth"] is True
