"""★ 2026-11-19 新增:A2A v1.0 客户端测试。

线格式依据 kernel `internal/protocol/a2a/`(A2A v1.0):
  - 方法名 `SendMessage`(首字母大写;v0.3.0 是 `message/send`)
  - **每次请求必须带 `A2A-Version: 1.0` 头**(缺失或值不匹配服务端直接拒)
  - Part 没有 `kind` 字段 —— `text` / `raw` / `url` / `data` 本身是判别器
  - 响应三种形状:task 分支 / message 分支 / legacy v0.3.0 顶层分支
"""

from __future__ import annotations

import httpx
import pytest
import respx

import wau_sdk
from wau_sdk.a2a_client import A2A_PROTOCOL_VERSION, METHOD_SEND_MESSAGE


@pytest.fixture
def mock_agent() -> respx.MockRouter:
    with respx.mock() as router:
        yield router


# 实测抓到的响应体(2026-11-19,hermes-shop01:9901)
REAL_TASK_RESPONSE = {
    "jsonrpc": "2.0",
    "id": "probe-1",
    "result": {
        "task": {
            "id": "task-281b4d78ec544907",
            "contextId": "ctx-e68fad6cada24e31",
            "status": {
                "state": "TASK_STATE_COMPLETED",
                "timestamp": "2026-11-19T12:15:22.356Z",
                "message": {
                    "role": "ROLE_AGENT",
                    "parts": [{"text": "通了", "mediaType": "text/plain"}],
                    "messageId": "5552e974436e48e39fbe3cc2f4121d95",
                    "contextId": "ctx-e68fad6cada24e31",
                },
            },
            "artifacts": [
                {
                    "artifactId": "b63889df32b04c06969bdf98583c2",
                    "parts": [{"text": "通了", "mediaType": "text/plain"}],
                }
            ],
        }
    },
}


def test_send_message_sets_a2a_version_header(mock_agent) -> None:
    """A2A-Version: 1.0 头必带 —— 缺失或值不匹配服务端直接拒。"""
    route = mock_agent.post("http://agent.test:9901/").mock(
        return_value=httpx.Response(200, json=REAL_TASK_RESPONSE)
    )
    c = wau_sdk.Client("http://mock-kernel:18400")
    c.a2a.send_message("http://agent.test:9901/", "你好")

    req = route.calls[0].request
    assert req.headers["A2A-Version"] == A2A_PROTOCOL_VERSION == "1.0"
    assert req.headers["Content-Type"] == "application/json"


def test_send_message_uses_v1_method_name(mock_agent) -> None:
    """v1.0 的方法名是 SendMessage(首字母大写)。"""
    route = mock_agent.post("http://agent.test:9901/").mock(
        return_value=httpx.Response(200, json=REAL_TASK_RESPONSE)
    )
    c = wau_sdk.Client("http://mock-kernel:18400")
    c.a2a.send_message("http://agent.test:9901/", "你好")

    import json as _json

    body = _json.loads(route.calls[0].request.content)
    assert body["method"] == METHOD_SEND_MESSAGE == "SendMessage"
    assert body["jsonrpc"] == "2.0"
    # params.message 必须带 messageId + role + parts
    msg = body["params"]["message"]
    assert msg["messageId"]
    assert msg["role"] == "user"
    assert msg["parts"] == [{"text": "你好"}]


def test_send_message_sets_bearer_token(mock_agent) -> None:
    """agent 开 pairing 认证时 token 必带。"""
    route = mock_agent.post("http://agent.test:9901/").mock(
        return_value=httpx.Response(200, json=REAL_TASK_RESPONSE)
    )
    c = wau_sdk.Client("http://mock-kernel:18400")
    c.a2a.send_message("http://agent.test:9901/", "你好", token="peer-tok-123")
    assert route.calls[0].request.headers["Authorization"] == "Bearer peer-tok-123"


def test_send_text_extracts_task_branch_text(mock_agent) -> None:
    """task 分支:从 status.message.parts / artifacts[].parts 里取文本。"""
    mock_agent.post("http://agent.test:9901/").mock(
        return_value=httpx.Response(200, json=REAL_TASK_RESPONSE)
    )
    c = wau_sdk.Client("http://mock-kernel:18400")
    text = c.a2a.send_text("http://agent.test:9901/", "你好")
    assert "通了" in text


def test_send_text_extracts_message_branch_text(mock_agent) -> None:
    """message 分支:{"message":{"parts":[...]}}。"""
    mock_agent.post("http://agent.test:9901/").mock(
        return_value=httpx.Response(200, json={
            "jsonrpc": "2.0", "id": "1",
            "result": {"message": {"messageId": "m-1", "role": "ROLE_AGENT",
                                    "parts": [{"text": "message 分支"}]}},
        })
    )
    c = wau_sdk.Client("http://mock-kernel:18400")
    assert "message 分支" in c.a2a.send_text("http://agent.test:9901/", "你好")


def test_send_text_extracts_legacy_v03_text(mock_agent) -> None:
    """legacy v0.3.0:顶层 artifacts[].parts[].kind=text。"""
    mock_agent.post("http://agent.test:9901/").mock(
        return_value=httpx.Response(200, json={
            "jsonrpc": "2.0", "id": "1",
            "result": {"kind": "task", "id": "t-1",
                       "artifacts": [{"parts": [{"kind": "text", "text": "legacy 文本"}]}]},
        })
    )
    c = wau_sdk.Client("http://mock-kernel:18400")
    assert "legacy 文本" in c.a2a.send_text("http://agent.test:9901/", "你好")


def test_send_message_raises_on_jsonrpc_error(mock_agent) -> None:
    """JSON-RPC 业务错要抛异常,不是静默返回空。"""
    mock_agent.post("http://agent.test:9901/").mock(
        return_value=httpx.Response(200, json={
            "jsonrpc": "2.0", "id": "1",
            "error": {"code": -32050, "message": "unauthorized"},
        })
    )
    c = wau_sdk.Client("http://mock-kernel:18400")
    with pytest.raises(Exception):
        c.a2a.send_message("http://agent.test:9901/", "你好")


def test_a2a_client_requires_transport() -> None:
    svc = wau_sdk.A2AClient()
    with pytest.raises(RuntimeError, match="transport"):
        svc.send_message("http://x/", "hi")


@pytest.mark.asyncio
async def test_async_send_text(mock_agent) -> None:
    mock_agent.post("http://agent.test:9901/").mock(
        return_value=httpx.Response(200, json=REAL_TASK_RESPONSE)
    )
    async with wau_sdk.AsyncClient("http://mock-kernel:18400") as c:
        text = await c.a2a.send_text("http://agent.test:9901/", "你好")
    assert "通了" in text
