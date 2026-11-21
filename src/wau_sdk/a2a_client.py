"""A2A v1.0 客户端 —— 调外部 agent。

## 2026-11-19 新增

5 个 SDK 之前**都没有 A2A 客户端** —— 只有 MCP 的 `send_message` tool
(那走 MCP,不是 A2A)。而 kernel 已经在用 A2A v1.0 调外部 agent 了
(ZeroClaw / Hermes / 边缘 agent),⇒ SDK 侧要能直连 A2A 才能自己组网。

## A2A v1.0 的线格式(实测,对着 hermes-shop01:9901)

**请求**:
```http
POST {agent_url}
Content-Type: application/json
Accept: application/json
A2A-Version: 1.0              ← ★ 必带,缺失或值不匹配服务端直接拒
Authorization: Bearer <token>  ← 可选(agent 开 pairing 认证时必带)

{"jsonrpc":"2.0","id":"<uuid>","method":"SendMessage",
 "params":{"message":{"messageId":"<uuid>","role":"user",
                      "parts":[{"text":"你好"}]}}}
```

**响应**(实测):
```json
{"jsonrpc":"2.0","id":"...","result":{
   "task":{"id":"task-...","contextId":"ctx-...",
           "status":{"state":"TASK_STATE_COMPLETED","timestamp":"...",
                     "message":{"role":"ROLE_AGENT",
                                "parts":[{"text":"...","mediaType":"text/plain"}],
                                "messageId":"...","contextId":"ctx-..."}},
           "artifacts":[{"artifactId":"...","parts":[{"text":"..."}]}]}}}
```

⚠️ **v1.0 的 Part 没有 `kind` 字段** —— 内容分支本身就是判别器
(`text` / `raw` / `url` / `data`)。旧 v0.3.0 形状的 `kind` 只在 legacy 路径兜底。

## 方法名

| 版本 | 方法名 |
|---|---|
| **v1.0** | **`SendMessage`**(首字母大写) |
| v0.3.0 | `message/send` |
| v0.2.x | `tasks/send`(已废弃) |

⇒ 本客户端默认用 `SendMessage`,可用 `method=` 覆盖。
"""

from __future__ import annotations

import uuid
from typing import Any

from wau_sdk._transport import AsyncTransport, Transport
from wau_sdk._errors import APIError

# A2A v1.0 标准方法名(首字母大写)。v0.3.0 是 "message/send"。
METHOD_SEND_MESSAGE = "SendMessage"

# A2A v1.0 协议版本 —— 每次请求都必须带这个头。
A2A_PROTOCOL_VERSION = "1.0"

# A2A 角色 → kernel 内部枚举(出站时用)。
ROLE_USER = "user"
ROLE_AGENT = "agent"


class A2AError(APIError):
    """A2A 调用失败(JSON-RPC error 或 HTTP 错误)。"""


def _extract_text(node: Any) -> str:
    """从 A2A 结构的任意节点里递归提取文本。

    覆盖 v1.0 的三种形状:
      - task 分支    : {"task":{"status":{"message":{"parts":[...]}},"artifacts":[{"parts":[...]}]}}
      - message 分支 : {"message":{"parts":[...]}}
      - legacy v0.3.0: {"kind":"task","artifacts":[{"parts":[{"kind":"text","text":"..."}]}]}
    """
    out: list[str] = []

    def walk(n: Any) -> None:
        if isinstance(n, dict):
            # Part:v1.0 用 "text" 字段本身当判别器;legacy 用 "kind":"text"
            if isinstance(n.get("text"), str) and n["text"]:
                out.append(n["text"])
            for key in ("message", "status", "artifacts", "parts", "result", "task"):
                if key in n:
                    walk(n[key])
        elif isinstance(n, list):
            for item in n:
                walk(item)

    walk(node)
    # 去重但保持顺序
    seen: set[str] = set()
    uniq: list[str] = []
    for t in out:
        if t not in seen:
            seen.add(t)
            uniq.append(t)
    return "\n".join(uniq)


class A2AClient:
    """同步 A2A v1.0 客户端。"""

    def __init__(self, client: Any = None) -> None:  # type: ignore[name-defined]  # noqa: F821
        self._transport: Transport | None = (
            client._transport if client is not None else None
        )

    def _t(self) -> Transport:
        if self._transport is None:
            raise RuntimeError(
                "A2AClient 没有 transport —— 请通过 Client(...).a2a 使用,"
                "不要直接 A2AClient() 构造。"
            )
        return self._transport

    # ---- 核心 ----

    def send_message(
        self,
        agent_url: str,
        text: str,
        token: str = "",
        context_id: str = "",
        timeout_ms: int | None = None,
        method: str = METHOD_SEND_MESSAGE,
    ) -> dict[str, Any]:
        """发一条 A2A 消息,返回**原始** JSON-RPC result。

        想要纯文本用 `send_text()`。
        """
        params = {
            "message": {
                "messageId": str(uuid.uuid4()),
                "role": ROLE_USER,
                "parts": [{"text": text}],
                **({"contextId": context_id} if context_id else {}),
            }
        }
        body = {
            "jsonrpc": "2.0",
            "id": str(uuid.uuid4()),
            "method": method,
            "params": params,
        }
        headers = {"A2A-Version": A2A_PROTOCOL_VERSION}
        if token:
            headers["Authorization"] = f"Bearer {token}"

        data = self._t().request(
            "POST",
            agent_url,
            body=body,
            headers=headers,
            timeout_ms=timeout_ms,
        )
        if not isinstance(data, dict):
            return {}
        # JSON-RPC 业务错误
        err = data.get("error")
        if isinstance(err, dict):
            raise A2AError(
                int(err.get("code", -32603) or -32603),
                str(err.get("message", "a2a error")),
            )
        result = data.get("result")
        return result if isinstance(result, dict) else {}

    def send_text(
        self,
        agent_url: str,
        text: str,
        token: str = "",
        context_id: str = "",
        timeout_ms: int | None = None,
        method: str = METHOD_SEND_MESSAGE,
    ) -> str:
        """发一条 A2A 消息,直接返回回复文本。"""
        result = self.send_message(
            agent_url, text, token=token, context_id=context_id,
            timeout_ms=timeout_ms, method=method,
        )
        return _extract_text(result)

    def get_agent_card(self, agent_url: str, timeout_ms: int | None = None) -> dict[str, Any]:
        """拉 agent 卡片(GET {agent_url}/.well-known/agent-card.json)。"""
        base = agent_url.rstrip("/")
        url = f"{base}/.well-known/agent-card.json"
        data = self._t().request("GET", url, timeout_ms=timeout_ms)
        return data if isinstance(data, dict) else {}


class AsyncA2AClient:
    """异步 A2A v1.0 客户端。"""

    def __init__(self, client: Any = None) -> None:  # type: ignore[name-defined]  # noqa: F821
        self._transport: AsyncTransport | None = (
            client._transport if client is not None else None
        )

    def _t(self) -> AsyncTransport:
        if self._transport is None:
            raise RuntimeError(
                "AsyncA2AClient 没有 transport —— 请通过 AsyncClient(...).a2a 使用,"
                "不要直接 AsyncA2AClient() 构造。"
            )
        return self._transport

    async def send_message(
        self,
        agent_url: str,
        text: str,
        token: str = "",
        context_id: str = "",
        timeout_ms: int | None = None,
        method: str = METHOD_SEND_MESSAGE,
    ) -> dict[str, Any]:
        """发一条 A2A 消息,返回**原始** JSON-RPC result。"""
        params = {
            "message": {
                "messageId": str(uuid.uuid4()),
                "role": ROLE_USER,
                "parts": [{"text": text}],
                **({"contextId": context_id} if context_id else {}),
            }
        }
        body = {
            "jsonrpc": "2.0",
            "id": str(uuid.uuid4()),
            "method": method,
            "params": params,
        }
        headers = {"A2A-Version": A2A_PROTOCOL_VERSION}
        if token:
            headers["Authorization"] = f"Bearer {token}"

        data = await self._t().request(
            "POST",
            agent_url,
            body=body,
            headers=headers,
            timeout_ms=timeout_ms,
        )
        if not isinstance(data, dict):
            return {}
        err = data.get("error")
        if isinstance(err, dict):
            raise A2AError(
                int(err.get("code", -32603) or -32603),
                str(err.get("message", "a2a error")),
            )
        result = data.get("result")
        return result if isinstance(result, dict) else {}

    async def send_text(
        self,
        agent_url: str,
        text: str,
        token: str = "",
        context_id: str = "",
        timeout_ms: int | None = None,
        method: str = METHOD_SEND_MESSAGE,
    ) -> str:
        """发一条 A2A 消息,直接返回回复文本。"""
        result = await self.send_message(
            agent_url, text, token=token, context_id=context_id,
            timeout_ms=timeout_ms, method=method,
        )
        return _extract_text(result)

    async def get_agent_card(
        self, agent_url: str, timeout_ms: int | None = None
    ) -> dict[str, Any]:
        """拉 agent 卡片。"""
        base = agent_url.rstrip("/")
        data = await self._t().request(
            "GET", f"{base}/.well-known/agent-card.json", timeout_ms=timeout_ms
        )
        return data if isinstance(data, dict) else {}
