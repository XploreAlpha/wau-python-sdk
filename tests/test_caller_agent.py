"""调用方声明头(X-WAU-Caller-Agent)单测 — 2026-11-28

事故背景:2026-11-27 烧掉 $14,822 / 3470 次模型调用 / 平均 prompt 73,774 token。
根因是「自派活死循环」:hermes 派活给 WAU → WAU 按卡片打分把 hermes 自己
选成候选 → 派活回 hermes → hermes 又按 skill 派活 ⇒ 无限递归。

内核侧的守卫(剔除调用方自己)依赖这个头,所以 SDK 必须把它发出去。

⚠️ 设计要点:这个头**只做减法**(把自己踢出候选),不做加法(选别人)
⇒ 客户端谎报的收益是零 ⇒ 不会变成路由操纵面。
"""

from __future__ import annotations

import httpx
import pytest
import respx

import wau_sdk
from wau_sdk import AuthConfig, ClientOptions, Role


@pytest.fixture
def mock_kernel() -> respx.MockRouter:
    with respx.mock(base_url="http://mock-kernel:18400") as router:
        yield router


def _capture(mock_kernel: respx.MockRouter) -> dict[str, str]:
    """装一个会记录请求头的 handler,返回那个 dict。"""
    captured: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["X-WAU-Caller-Agent"] = request.headers.get("X-WAU-Caller-Agent", "")
        captured["Authorization"] = request.headers.get("Authorization", "")
        return httpx.Response(200, json={"status": "ok", "version": "v1.4.0", "uptime": 1.0, "redis": "connected"})

    mock_kernel.get("/health").mock(side_effect=handler)
    return captured


def test_caller_agent_header_absent_by_default(mock_kernel: respx.MockRouter) -> None:
    """默认不带这个头 —— 向后兼容(老 client 不声明 ⇒ kernel 行为不变)。"""
    captured = _capture(mock_kernel)

    with wau_sdk.Client("http://mock-kernel:18400") as c:
        c.agents.health()

    assert captured["X-WAU-Caller-Agent"] == ""


def test_caller_agent_header_from_options(mock_kernel: respx.MockRouter) -> None:
    """显式设 caller_agent ⇒ 带上这个头。"""
    captured = _capture(mock_kernel)

    opts = ClientOptions()
    opts.caller_agent = "hermes-shop01"
    with wau_sdk.Client("http://mock-kernel:18400", options=opts) as c:
        c.agents.health()

    assert captured["X-WAU-Caller-Agent"] == "hermes-shop01"


def test_caller_agent_header_from_auth_agent_name(mock_kernel: respx.MockRouter) -> None:
    """用 HS256 auth 时 ⇒ 自动取 auth.agent_name,不用显式设。"""
    captured = _capture(mock_kernel)

    opts = ClientOptions()
    opts.auth = AuthConfig(
        shared_secret=b"secret",
        agent_name="hermes-shop01",
        tenant_id="shop01",
        role=Role.EXTERNAL_AGENT,
    )
    with wau_sdk.Client("http://mock-kernel:18400", options=opts) as c:
        c.agents.health()

    assert captured["X-WAU-Caller-Agent"] == "hermes-shop01"
    assert captured["Authorization"].startswith("Bearer ")


def test_caller_agent_options_overrides_auth(mock_kernel: respx.MockRouter) -> None:
    """显式 caller_agent 优先于 auth.agent_name。"""
    captured = _capture(mock_kernel)

    opts = ClientOptions()
    opts.caller_agent = "explicit-agent"
    opts.auth = AuthConfig(
        shared_secret=b"secret",
        agent_name="hermes-shop01",
        tenant_id="shop01",
        role=Role.EXTERNAL_AGENT,
    )
    with wau_sdk.Client("http://mock-kernel:18400", options=opts) as c:
        c.agents.health()

    assert captured["X-WAU-Caller-Agent"] == "explicit-agent"


def test_caller_agent_with_api_key(mock_kernel: respx.MockRouter) -> None:
    """静态 key(走网关)场景 ⇒ caller_agent 必须显式设,且 Authorization 也要带。

    ⚠️ 这条覆盖的是 2026-11-28 顺手修的异步侧 api_key 漏注入问题。
    """
    captured = _capture(mock_kernel)

    opts = ClientOptions()
    opts.api_key = "wau_sk_test"
    opts.caller_agent = "hermes-shop01"
    with wau_sdk.Client("http://mock-kernel:18400", options=opts) as c:
        c.agents.health()

    assert captured["X-WAU-Caller-Agent"] == "hermes-shop01"
    assert captured["Authorization"] == "Bearer wau_sk_test"


@pytest.mark.asyncio
async def test_caller_agent_async(mock_kernel: respx.MockRouter) -> None:
    """异步侧也要带这个头 —— 同步/异步不一致会留下同样的坑。"""
    captured = _capture(mock_kernel)

    opts = ClientOptions()
    opts.caller_agent = "hermes-shop01"
    async with wau_sdk.AsyncClient("http://mock-kernel:18400", options=opts) as c:
        await c.agents.health()

    assert captured["X-WAU-Caller-Agent"] == "hermes-shop01"
