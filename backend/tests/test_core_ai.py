import pytest
from unittest.mock import patch
from app.core import ai


def _patch_in_process_generate(**kwargs):
    """Force in-process path so tests are not affected by MLX_BASE_URL."""
    return (
        patch("app.core.ai._mlx_server_url", return_value=None),
        patch("app.core.ai._sync_generate", **kwargs),
    )


@pytest.mark.asyncio
async def test_generate_completion_success():
    server_patch, sync_patch = _patch_in_process_generate(return_value="AI Response")
    with server_patch, sync_patch as mock_sync_gen:
        res = await ai.generate_completion("Test prompt", "System prompt")
        assert res == "AI Response"
        mock_sync_gen.assert_called_once_with(
            "Test prompt", "System prompt", ai.CHAT_MODEL
        )


@pytest.mark.asyncio
async def test_generate_completion_with_max_tokens():
    server_patch, sync_patch = _patch_in_process_generate(return_value="AI Response")
    with server_patch, sync_patch as mock_sync_gen:
        res = await ai.generate_completion("Test prompt", "System prompt", max_tokens=512)
        assert res == "AI Response"
        mock_sync_gen.assert_called_once_with(
            "Test prompt", "System prompt", ai.CHAT_MODEL, 512
        )


@pytest.mark.asyncio
async def test_generate_completion_fallback():
    # Simulate primary model failing and fallback model succeeding
    def side_effect(prompt, system_prompt, model_name, max_tokens=4096):
        if model_name == ai.CHAT_MODEL:
            raise ValueError("GPU out of memory")
        return "Fallback Response"

    server_patch, sync_patch = _patch_in_process_generate(side_effect=side_effect)
    with server_patch, sync_patch as mock_sync_gen:
        res = await ai.generate_completion("Test prompt", "System prompt")
        assert res == "Fallback Response"
        assert mock_sync_gen.call_count == 2
        # First call with CHAT_MODEL
        mock_sync_gen.assert_any_call("Test prompt", "System prompt", ai.CHAT_MODEL)
        # Second call with FAST_MODEL
        mock_sync_gen.assert_any_call("Test prompt", "System prompt", ai.FAST_MODEL)


@pytest.mark.asyncio
async def test_generate_completion_all_fail():
    server_patch, sync_patch = _patch_in_process_generate(side_effect=ValueError("GPU failure"))
    with server_patch, sync_patch:
        res = await ai.generate_completion("Test prompt", "System prompt")
        assert res is None


@pytest.mark.asyncio
async def test_generate_completion_uses_mlx_server_when_configured():
    payload = {"choices": [{"message": {"content": "From server"}}]}
    mock_response = type("R", (), {"json": lambda self: payload, "raise_for_status": lambda self: None})()

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return None
        async def post(self, url, json=None, headers=None):
            assert url.endswith("/chat/completions")
            assert json["model"] == ai.CHAT_MODEL
            return mock_response

    with patch("app.core.ai._mlx_server_url", return_value="http://localhost:8080/v1"), \
         patch("app.core.ai._sync_generate") as mock_sync, \
         patch("httpx.AsyncClient", FakeAsyncClient):
        res = await ai.generate_completion("Test prompt", "System prompt", max_tokens=64)
        assert res == "From server"
        mock_sync.assert_not_called()


def test_parse_json_robust():
    # Valid JSON
    assert ai.parse_json_robust('{"key": "value"}') == {"key": "value"}
    # Single quotes and Python keywords
    assert ai.parse_json_robust("{'key': 'value', 'flag': null}") == {"key": "value", "flag": None}
    # Embedded JSON with text
    assert ai.parse_json_robust('Here is the json: {"key": "value"} and text') == {"key": "value"}
    # Multiple objects
    assert ai.parse_json_robust('{"a": 1} {"b": 2}') == [{"a": 1}, {"b": 2}]
