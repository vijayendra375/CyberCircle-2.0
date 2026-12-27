"""Tests for bounded ASGI request-body buffering."""

import asyncio
import json

from app.core.middleware import RequestSizeLimitMiddleware


def _run(middleware, messages, downstream):
    sent = []

    async def receive():
        return messages.pop(0)

    async def send(message):
        sent.append(message)

    asyncio.run(
        middleware(
            {"type": "http", "method": "POST", "headers": [], "state": {}},
            receive,
            send,
        )
    )
    return sent, downstream


def test_chunked_body_without_content_length_is_rejected():
    called = []

    async def downstream(scope, receive, send):
        called.append(True)

    messages = [
        {"type": "http.request", "body": b"1234", "more_body": True},
        {"type": "http.request", "body": b"56", "more_body": False},
    ]
    sent, _ = _run(RequestSizeLimitMiddleware(downstream, 5), messages, downstream)
    assert called == []
    assert sent[0]["status"] == 413
    payload = json.loads(sent[1]["body"])
    assert payload["error"]["code"] == "request.too_large"


def test_oversized_content_length_is_rejected_before_reading_body():
    called = []

    async def downstream(scope, receive, send):
        called.append(True)

    middleware = RequestSizeLimitMiddleware(downstream, 5)
    sent = []

    async def receive():
        raise AssertionError("body should not be read after oversized Content-Length")

    async def send(message):
        sent.append(message)

    asyncio.run(
        middleware(
            {
                "type": "http",
                "method": "POST",
                "headers": [(b"content-length", b"6")],
                "state": {},
            },
            receive,
            send,
        )
    )
    assert called == []
    assert sent[0]["status"] == 413


def test_small_chunked_body_is_replayed_to_application():
    received = []

    async def downstream(scope, receive, send):
        chunks = []
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                break
            chunks.append(message.get("body", b""))
            if not message.get("more_body", False):
                break
        received.append(b"".join(chunks))
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    messages = [
        {"type": "http.request", "body": b"ab", "more_body": True},
        {"type": "http.request", "body": b"cde", "more_body": False},
    ]
    sent, _ = _run(RequestSizeLimitMiddleware(downstream, 5), messages, downstream)
    assert received == [b"abcde"]
    assert sent[0]["status"] == 204


def test_invalid_content_length_is_rejected():
    async def downstream(scope, receive, send):
        raise AssertionError("invalid request must not reach the application")

    sent = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    asyncio.run(
        RequestSizeLimitMiddleware(downstream, 5)(
            {
                "type": "http",
                "method": "POST",
                "headers": [(b"content-length", b"not-a-number")],
                "state": {},
            },
            receive,
            send,
        )
    )
    assert sent[0]["status"] == 400


def test_duplicate_content_length_is_rejected_even_when_identical():
    async def downstream(scope, receive, send):
        raise AssertionError("ambiguous request framing must not reach the application")

    sent = []

    async def receive():
        raise AssertionError("body should not be read for duplicate Content-Length")

    async def send(message):
        sent.append(message)

    asyncio.run(
        RequestSizeLimitMiddleware(downstream, 5)(
            {
                "type": "http",
                "method": "POST",
                "headers": [
                    (b"content-length", b"3"),
                    (b"content-length", b"3"),
                ],
                "state": {},
            },
            receive,
            send,
        )
    )
    assert sent[0]["status"] == 400
    payload = json.loads(sent[1]["body"])
    assert payload["error"]["code"] == "request.invalid_length"


def test_content_length_signs_and_whitespace_are_rejected():
    async def downstream(scope, receive, send):
        raise AssertionError("non-canonical length must not reach the application")

    for value in (b"+3", b" 3", b"3 "):
        sent = []

        async def receive():
            raise AssertionError("body should not be read for invalid Content-Length")

        async def send(message, sent=sent):
            sent.append(message)

        asyncio.run(
            RequestSizeLimitMiddleware(downstream, 5)(
                {
                    "type": "http",
                    "method": "POST",
                    "headers": [(b"content-length", value)],
                    "state": {},
                },
                receive,
                send,
            )
        )
        assert sent[0]["status"] == 400
