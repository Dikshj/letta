import asyncio
import importlib
import sys
from types import ModuleType

import aiohttp
import pytest


def import_async_composio_toolset(monkeypatch):
    composio_module = ModuleType("composio")

    class ComposioToolSet:
        def __init_subclass__(cls, **kwargs):
            super().__init_subclass__()

        def __init__(self, api_key: str, entity_id: str, lock: bool = True):
            self._api_key = api_key
            self.entity_id = entity_id
            self._base_url = "https://api.composio.test"

    composio_module.ComposioToolSet = ComposioToolSet

    exceptions_module = ModuleType("composio.exceptions")

    class ApiKeyNotProvidedError(Exception):
        pass

    class ComposioSDKError(Exception):
        pass

    class ConnectedAccountNotFoundError(Exception):
        pass

    class EnumMetadataNotFound(Exception):
        pass

    class EnumStringNotFound(Exception):
        pass

    exceptions_module.ApiKeyNotProvidedError = ApiKeyNotProvidedError
    exceptions_module.ComposioSDKError = ComposioSDKError
    exceptions_module.ConnectedAccountNotFoundError = ConnectedAccountNotFoundError
    exceptions_module.EnumMetadataNotFound = EnumMetadataNotFound
    exceptions_module.EnumStringNotFound = EnumStringNotFound

    monkeypatch.setitem(sys.modules, "composio", composio_module)
    monkeypatch.setitem(sys.modules, "composio.exceptions", exceptions_module)
    sys.modules.pop("letta.functions.async_composio_toolset", None)

    return importlib.import_module("letta.functions.async_composio_toolset")


@pytest.mark.asyncio
async def test_execute_action_returns_successful_response(monkeypatch):
    module = import_async_composio_toolset(monkeypatch)
    captured = {}

    class SuccessfulResponse:
        status = 200

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            return False

        async def json(self):
            return {"data": {"ok": True}, "error": None}

    class SuccessfulSession:
        def __init__(self, *, timeout):
            captured["timeout"] = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            return False

        def post(self, endpoint, *, headers, json):
            captured["endpoint"] = endpoint
            captured["headers"] = headers
            captured["json"] = json
            return SuccessfulResponse()

    monkeypatch.setattr(module.aiohttp, "ClientSession", SuccessfulSession)
    toolset = module.AsyncComposioToolSet(api_key="test-key", entity_id="test-entity")

    result = await toolset.execute_action(action="TEST_ACTION", params={"foo": "bar"})

    assert result == {"data": {"ok": True}, "error": None}
    assert isinstance(captured["timeout"], aiohttp.ClientTimeout)
    assert captured["timeout"].total == module.DEFAULT_COMPOSIO_ACTION_TIMEOUT_SECONDS
    assert captured["endpoint"] == "https://api.composio.test/v3/tools/execute/TEST_ACTION"
    assert captured["headers"] == {"Content-Type": "application/json", "X-API-Key": "test-key"}
    assert captured["json"] == {"entity_id": "test-entity", "arguments": {"foo": "bar"}}


@pytest.mark.asyncio
async def test_execute_action_times_out_with_configured_client_timeout(monkeypatch):
    module = import_async_composio_toolset(monkeypatch)
    captured = {}

    class TimeoutSession:
        def __init__(self, *, timeout):
            captured["timeout"] = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            return False

        def post(self, *args, **kwargs):
            raise asyncio.TimeoutError

    monkeypatch.setattr(module.aiohttp, "ClientSession", TimeoutSession)
    toolset = module.AsyncComposioToolSet(
        api_key="test-key",
        entity_id="test-entity",
        request_timeout_seconds=0.01,
    )

    with pytest.raises(module.ComposioSDKError, match=r"Timed out after 0\.01 seconds"):
        await toolset.execute_action(action="TEST_ACTION", params={"foo": "bar"})

    assert isinstance(captured["timeout"], aiohttp.ClientTimeout)
    assert captured["timeout"].total == 0.01
