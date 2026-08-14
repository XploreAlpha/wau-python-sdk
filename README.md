# wau-python-sdk

> Official Python SDK for **WAU-core-kernel** — the intelligent agent dispatch kernel.

[English](README.md) | [中文](README.zh-CN.md)

[![PyPI version](https://badge.fury.io/py/wau-sdk.svg)](https://pypi.org/project/wau-sdk/)
[![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.13-blue)](https://www.python.org)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![CI](https://github.com/XploreAlpha/wau-python-sdk/actions/workflows/ci.yml/badge.svg)](https://github.com/XploreAlpha/wau-python-sdk/actions)
[![Wheel](https://img.shields.io/pypi/wheel/wau-sdk)](https://pypi.org/project/wau-sdk/#files)

`wau-sdk` is the developer entry point to the WAU network. It gives you a typed, batteries-included
client for task dispatch, agent registry, chat completion, MCP and UCP protocol access, and bot
integrations for 8 messaging platforms — in both synchronous and asynchronous flavours.

---

## Features

- **Sync + async parity** — every service is available on both `Client` and `AsyncClient` with an
  identical method surface, so you can move between blocking and `asyncio` code without relearning
  the API.
- **7 service namespaces** — `kernel`, `agents`, `tasks`, `intent`, `handshake`, `chat`, and
  `agent_runtime`, all reachable as attributes on a single client instance.
- **MCP client** — `MCPClient` / `AsyncMCPClient` speak JSON-RPC 2.0 and wrap 8 synchronous MCP
  tools (`health_check`, `send_message`, `get_task`, `list_tasks`, `cancel_task`, …).
- **MCP SSE streaming** — `mcp_streaming` adds server-sent-event streaming on top of MCP with
  `StreamHandle`, `StreamEvent`, and `StreamOptions`.
- **UCP client** — `UCPClient` / `AsyncUCPClient` expose 11 commerce tools (products, cart,
  checkout, orders) over JSON-RPC 2.0, with Stripe-path helpers.
- **8 bot platforms** — Telegram, Discord, Webhook, Slack, Feishu, QQ, DingTalk, and Email, sharing
  one common `Bot` / `BotBuilder` contract.
- **JWT authentication** — HS256 Bearer signing with a 5-minute expiry and UUID v4 `jti` replay
  protection, plus OAuth 2.0 client-credentials and PKCE flows.
- **Retry with backoff** — exponential backoff and jitter via `tenacity`, retrying only 5xx / 429
  and network errors, never 4xx.
- **Circuit breaker** — a Python port of `wau-circuit`, byte-compatible with the Go and TypeScript
  SDKs so all three fail over identically.
- **Typed errors** — a single `WauError` root with typed 4xx subclasses, circuit and retry errors,
  and 9 handshake-specific errors.

---

## Installation

```bash
pip install wau-sdk==1.3.4
```

Requires **Python 3.10+**. Tested on 3.10, 3.11, 3.12, and 3.13.

To install from source for development:

```bash
git clone https://github.com/XploreAlpha/wau-python-sdk.git
cd wau-python-sdk
pip install -e ".[dev]"
```

> **Note:** the distribution is named `wau-sdk` on PyPI, but the import package is `wau_sdk`.

---

## Quickstart

### Synchronous — `Client`

```python
import wau_sdk

with wau_sdk.Client("http://localhost:18400") as client:
    resp = client.tasks.submit(wau_sdk.SubmitRequest(
        prompt="What is the capital of France?",
        timeout_ms=30000,
    ))
    print(resp.selected_agent, resp.response)
```

### Asynchronous — `AsyncClient`

```python
import asyncio
import wau_sdk

async def main() -> None:
    async with wau_sdk.AsyncClient("http://localhost:18400") as client:
        resp = await client.tasks.submit(wau_sdk.SubmitRequest(
            prompt="What is the capital of France?",
            timeout_ms=30000,
        ))
        print(resp.selected_agent, resp.response)

        agents = await client.agents.list()
        print(agents)

asyncio.run(main())
```

### With authentication, retry, and circuit breaking

```python
import wau_sdk

options = wau_sdk.ClientOptions(
    timeout_ms=30000,
    auth=wau_sdk.AuthConfig(
        agent_name="my-agent",
        shared_secret=b"your-shared-secret",   # bytes, not str
        role=wau_sdk.Role.TRUSTED_AGENT,
    ),
    retry=wau_sdk.RetryConfig(max_retries=3),
    circuit=wau_sdk.CircuitConfig(),
)

with wau_sdk.Client("http://localhost:18400", options) as client:
    try:
        info = client.kernel.info()
        print(info)
    except wau_sdk.CircuitOpenError:
        print("kernel is unhealthy, circuit is open")
    except wau_sdk.UnauthorizedError:
        print("bad credentials")
```

---

## Public API

Everything below is importable directly from the top-level `wau_sdk` package, which exports
**65 public names**.

### Clients

| Export | Description |
|---|---|
| `Client` | Synchronous client; exposes the 7 service namespaces |
| `AsyncClient` | Asynchronous client with the same surface |

Both clients expose these service attributes: `kernel`, `agents`, `tasks`, `intent`, `handshake`,
`chat`, `agent_runtime`.

### Configuration

| Export | Description |
|---|---|
| `ClientOptions` | Top-level configuration (timeout, retry, circuit, auth, registry URLs) |
| `RetryConfig` | Retry attempts and backoff bounds |
| `CircuitConfig` | Failure threshold and recovery window |
| `AuthConfig` | HS256 JWT credentials |
| `Role` | RBAC role enum: `KERNEL_CORE`, `TRUSTED_AGENT`, `EXTERNAL_AGENT` |

### Error hierarchy

```
WauError                              # root of every SDK error
├── APIError                          # any non-2xx HTTP response
│   ├── BadRequestError               # 400
│   ├── UnauthorizedError             # 401
│   ├── ForbiddenError                # 403
│   ├── NotFoundError                 # 404
│   └── ConflictError                 # 409
├── CircuitOpenError                  # breaker is open, request not attempted
├── MaxRetriesError                   # retry budget exhausted
├── WauNotImplementedError            # server-side stub
└── Handshake*Error                   # 9 handshake-specific errors
```

The 9 handshake errors are `HandshakeInsufficientTrustError`, `HandshakeAgentNotFoundError`,
`HandshakeTenantMismatchError`, `HandshakeRateLimitedError`, `HandshakeProtocolNotSupportedError`,
`HandshakeSessionNotFoundError`, `HandshakeAgentNoEndpointError`, `HandshakeInvalidProtocolError`,
and `HandshakeInvalidRequestError`.

### Data types

Request and response objects are plain `@dataclass` types (not Pydantic), kept byte-equal across
the WAU SDKs:

`HealthResponse`, `KernelInfo`, `Agent`, `AgentListResponse`, `AgentRegisterRequest`, `AgentScore`,
`AgentStatus`, `AgentLoad`, `PageOptions`, `PageResult`, `Task`, `SubmitRequest`, `SubmitResponse`,
`DecisionInfo`, `Candidate`, `IntentDTO`, `HandshakeRequest`, `HandshakeResponse`,
`HandshakeSessionDetail`, `HandshakeStats`, `ChatMessage`, `ChatCompletionRequest`, `ChatChoice`,
`ChatUsage`, `ChatCompletionResponse`, `RunAgentRequest`, `RunAgentResponse`, `Skill`,
`SkillListResponse`, `LoadSkillRequest`, `LoadSkillResponse`, `RegisterAgentManifest`,
`SkillPublishResponse`.

### Universe label helpers

`LabelsValidationResult`, `RESERVED_UNIVERSE_LABEL_KEYS`, `is_reserved_label_key`,
`validate_universe_labels`, `log_labels_validation`.

---

## Sub-modules

These ship with the package but are imported from their own namespaces rather than the top level.

### MCP — Model Context Protocol

```python
from wau_sdk.mcp_client import MCPClient, AsyncMCPClient

with MCPClient("https://kernel.example.com", bearer_token="...") as mcp:
    result = mcp.health_check()
```

| Module | Contents |
|---|---|
| `wau_sdk.mcp_client` | `MCPClient`, `AsyncMCPClient` — 8 synchronous tool wrappers |
| `wau_sdk.mcp_streaming` | `StreamHandle`, `StreamEvent`, `StreamOptions` — SSE streaming |
| `wau_sdk.mcp_dto` | Message, Part, Task, Artifact, AgentCard and related DTOs |
| `wau_sdk.mcp_errors` | `RPCError` plus 5 JSON-RPC and 3 MCP-specific codes |
| `wau_sdk.mcp_tools` | Tool-name constants, `ALL_TOOL_NAMES`, `is_streaming_tool` |
| `wau_sdk.mcp_auth` | `set_bearer_token`, `build_headers` |

### UCP — Universal Commerce Protocol

```python
from wau_sdk.ucp_client import UCPClient, AsyncUCPClient

with UCPClient("https://kernel.example.com", bearer_token="...") as ucp:
    cart = ucp.add_to_cart("prod-123", 2)
```

| Module | Contents |
|---|---|
| `wau_sdk.ucp_client` | `UCPClient`, `AsyncUCPClient` — 11 commerce tools |
| `wau_sdk.ucp_dto` | 8 commerce DTOs, all tenant-scoped |
| `wau_sdk.ucp_errors` | `RPCError` plus 5 UCP-specific codes (`-32101` … `-32105`) |
| `wau_sdk.ucp_stripe` | Stripe checkout path helpers |

### Bot platforms

All 8 platforms implement the shared `Bot` contract from `wau_sdk.bot.common`.

| Platform | Class | Import path |
|---|---|---|
| Telegram | `TelegramBot` | `wau_sdk.bot.telegram` |
| Discord | `DiscordBot` | `wau_sdk.bot.discord` |
| Webhook | `WebhookBot` | `wau_sdk.bot.webhook` |
| Slack | `SlackBot` | `wau_sdk.bot.slack.bot` |
| Feishu | `FeishuBot` | `wau_sdk.bot.feishu.bot` |
| QQ | `QQBot` | `wau_sdk.bot.qq.bot` |
| DingTalk | `DingTalkBot` | `wau_sdk.bot.dingtalk.bot` |
| Email | `EmailBot` | `wau_sdk.bot.email.bot` |

```python
from wau_sdk.bot.telegram import TelegramBot, new_telegram_bot
from wau_sdk.bot.slack.bot import SlackBot, new_slack_bot
```

> **Import-path note:** Telegram, Discord, and Webhook re-export their classes from the package
> `__init__.py`, so the short path works. The other five platforms currently have no `__init__.py`
> and must be imported from the deeper `...bot` module, as shown above. See
> [CONTRIBUTING.md](CONTRIBUTING.md) for the tracked follow-up.

---

## Examples

Runnable scripts live in [`examples/`](examples/). Each is a self-contained `main.py`.

| Example | What it shows |
|---|---|
| [`list_agents`](examples/list_agents/main.py) | List every online agent in the registry |
| [`submit_task`](examples/submit_task/main.py) | Submit an L4 task and print the selected agent |
| [`heartbeat_loop`](examples/heartbeat_loop/main.py) | Agent-side heartbeat and load reporting on a 60s loop |
| [`five_scenarios`](examples/five_scenarios/main.py) | Run the 5 golden contract scenarios |
| [`chat_stream`](examples/chat_stream/main.py) | Chat completion over SSE, accumulating streamed content |

```bash
cd examples/submit_task && python3 main.py "What is the capital of France?"
```

---

## Documentation

| Document | Contents |
|---|---|
| [API.md](API.md) | Full API reference — endpoints, DTOs, and errors |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Module layout and cross-SDK alignment |
| [FAQ.md](FAQ.md) | Frequently asked questions and troubleshooting |
| [QUICKSTART.md](QUICKSTART.md) | 15-minute getting-started walkthrough |
| [CHANGELOG.md](CHANGELOG.md) | Release history |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Contribution guide |
| [RELEASING.md](RELEASING.md) | Maintainer release process |
| [DEPLOY.md](DEPLOY.md) | PyPI publishing steps |

Additional guides live in [`docs/`](docs/): `quickstart.md`, `api.md`, `auth.md`, and
`retry_circuit.md`.

---

## Versioning

This release is **v1.3.4**.

The SDK follows [Semantic Versioning](https://semver.org/) and is released in **lockstep with the
WAU 19-repository set** — the kernel and every language SDK share a version number so that a given
version of `wau-sdk` is known to be wire-compatible with the same version of the kernel and its
sibling SDKs (`wau-go-sdk`, `wau-typescript-sdk`, `wau-rust-sdk`).

Practical consequences:

- Pin an exact version (`wau-sdk==1.3.4`) and upgrade it together with the rest of your WAU stack.
- Patch releases are additive per policy D60: new fields and modules may appear, but existing
  public APIs are not removed or renamed within a minor series.
- DTO field names are byte-equal across all SDKs per decision D13; changing one means changing all.

---

## Contributing

Contributions are welcome. Please read **[CONTRIBUTING.md](CONTRIBUTING.md)** first — it covers
development setup, running the test suite, linting, the Conventional Commits convention, the
version-sync policy, and the mandatory type-hints policy.

Quick loop:

```bash
pip install -e ".[dev]"
pytest tests/
ruff check src/
mypy --strict src/
```

---

## License

Released under the [MIT License](LICENSE). Copyright © 2026 youhaoxi.
