from unittest.mock import AsyncMock, MagicMock

import pytest


class MockAsyncContextManager:
    """Mimics an async context manager for `async with`."""
    def __init__(self, response):
        self._response = response

    async def __aenter__(self):
        return self._response

    async def __aexit__(self, *args):
        pass


@pytest.mark.asyncio
async def test_send_request_streams_content():
    from vllm_inference import _send_request

    mock_response = AsyncMock()
    mock_response.content = MagicMock()

    chunks = [
        b'data: {"choices":[{"delta":{"content":"Hello"}}],"object":"chat.completion.chunk"}\n',
        b'data: {"choices":[{"delta":{"content":" world"}}],"object":"chat.completion.chunk"}\n',
        b"data: [DONE]\n",
    ]

    def sync_iter():
        for c in chunks:
            yield c

    mock_response.content.__aiter__.return_value = sync_iter()

    mock_session = MagicMock()
    mock_session.post.return_value = MockAsyncContextManager(mock_response)

    await _send_request(mock_session, "test-model", [{"role": "user", "content": "hi"}])

    mock_session.post.assert_called_once()


@pytest.mark.asyncio
async def test_send_request_with_reasoning():
    from vllm_inference import _send_request

    mock_response = AsyncMock()
    mock_response.content = MagicMock()

    chunks = [
        b'data: {"choices":[{"delta":{"reasoning":"thinking..."}}],"object":"chat.completion.chunk"}\n',
        b'data: {"choices":[{"delta":{"content":"answer"}}],"object":"chat.completion.chunk"}\n',
        b"data: [DONE]\n",
    ]

    def sync_iter():
        for c in chunks:
            yield c

    mock_response.content.__aiter__.return_value = sync_iter()

    mock_session = MagicMock()
    mock_session.post.return_value = MockAsyncContextManager(mock_response)

    await _send_request(mock_session, "test-model", [{"role": "user", "content": "q"}])


@pytest.mark.asyncio
async def test_send_request_empty_delta():
    from vllm_inference import _send_request

    mock_response = AsyncMock()
    mock_response.content = MagicMock()

    chunks = [
        b'data: {"choices":[{"delta":{}}],"object":"chat.completion.chunk"}\n',
        b"data: [DONE]\n",
    ]

    def sync_iter():
        for c in chunks:
            yield c

    mock_response.content.__aiter__.return_value = sync_iter()

    mock_session = MagicMock()
    mock_session.post.return_value = MockAsyncContextManager(mock_response)

    await _send_request(mock_session, "m", [])
