# wau-python-sdk

> **WAU-core-kernel** 官方 Python SDK —— 智能体调度内核的接入入口。

[English](README.md) | [中文](README.zh-CN.md)

[![PyPI version](https://badge.fury.io/py/wau-sdk.svg)](https://pypi.org/project/wau-sdk/)
[![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.13-blue)](https://www.python.org)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![CI](https://github.com/XploreAlpha/wau-python-sdk/actions/workflows/ci.yml/badge.svg)](https://github.com/XploreAlpha/wau-python-sdk/actions)
[![Wheel](https://img.shields.io/pypi/wheel/wau-sdk)](https://pypi.org/project/wau-sdk/#files)

`wau-sdk` 是开发者接入 WAU 网络的入口。它提供一套带完整类型标注、开箱即用的客户端,覆盖任务调度、
Agent 注册表、Chat 补全、MCP 与 UCP 协议访问,以及 8 个消息平台的 Bot 集成 —— 同步与异步两套接口
完全对等。

---

## 核心特性

- **同步 / 异步对等** —— 每个服务在 `Client` 与 `AsyncClient` 上都有完全一致的方法签名,在阻塞式
  代码与 `asyncio` 代码之间切换无需重新学习 API。
- **7 个服务命名空间** —— `kernel`、`agents`、`tasks`、`intent`、`handshake`、`chat`、
  `agent_runtime`,全部作为属性挂在同一个 client 实例上。
- **MCP 客户端** —— `MCPClient` / `AsyncMCPClient` 走 JSON-RPC 2.0,封装 8 个同步 MCP 工具
  (`health_check`、`send_message`、`get_task`、`list_tasks`、`cancel_task` 等)。
- **MCP SSE 流式** —— `mcp_streaming` 在 MCP 之上提供 server-sent-event 流式能力,包含
  `StreamHandle`、`StreamEvent`、`StreamOptions`。
- **UCP 客户端** —— `UCPClient` / `AsyncUCPClient` 通过 JSON-RPC 2.0 暴露 11 个商业工具
  (商品、购物车、结账、订单),并附带 Stripe 路径辅助函数。
- **8 个 Bot 平台** —— Telegram、Discord、Webhook、Slack、飞书、QQ、钉钉、Email,共用同一套
  `Bot` / `BotBuilder` 契约。
- **JWT 鉴权** —— HS256 Bearer 签名,5 分钟过期,UUID v4 `jti` 防重放,另支持 OAuth 2.0
  client-credentials 与 PKCE 流程。
- **重试与退避** —— 基于 `tenacity` 的指数退避 + 抖动,只重试 5xx / 429 与网络错误,绝不重试 4xx。
- **熔断器** —— `wau-circuit` 的 Python 移植版,与 Go、TypeScript SDK 字节级一致,三端故障转移
  行为完全相同。
- **类型化错误** —— 统一以 `WauError` 为根,包含带类型的 4xx 子类、熔断与重试错误,以及 9 个
  握手专用错误。

---

## 安装

```bash
pip install wau-sdk==1.3.4
```

要求 **Python 3.10+**。已在 3.10、3.11、3.12、3.13 上测试通过。

从源码安装以进行开发:

```bash
git clone https://github.com/XploreAlpha/wau-python-sdk.git
cd wau-python-sdk
pip install -e ".[dev]"
```

> **注意:** 在 PyPI 上的发行包名为 `wau-sdk`,但导入包名是 `wau_sdk`。

---

## 快速开始

### 同步 —— `Client`

```python
import wau_sdk

with wau_sdk.Client("http://localhost:18400") as client:
    resp = client.tasks.submit(wau_sdk.SubmitRequest(
        prompt="What is the capital of France?",
        timeout_ms=30000,
    ))
    print(resp.selected_agent, resp.response)
```

### 异步 —— `AsyncClient`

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

### 配合鉴权、重试与熔断

```python
import wau_sdk

options = wau_sdk.ClientOptions(
    timeout_ms=30000,
    auth=wau_sdk.AuthConfig(
        agent_name="my-agent",
        shared_secret=b"your-shared-secret",   # 必须是 bytes,不是 str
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

## 公开 API

以下内容全部可从顶层 `wau_sdk` 包直接导入,该包共导出 **65 个公开名称**。

### 客户端

| 导出 | 说明 |
|---|---|
| `Client` | 同步客户端,挂载 7 个服务命名空间 |
| `AsyncClient` | 异步客户端,接口完全对等 |

两个客户端都提供以下服务属性:`kernel`、`agents`、`tasks`、`intent`、`handshake`、`chat`、
`agent_runtime`。

### 配置

| 导出 | 说明 |
|---|---|
| `ClientOptions` | 顶层配置(超时、重试、熔断、鉴权、注册表 URL) |
| `RetryConfig` | 重试次数与退避区间 |
| `CircuitConfig` | 失败阈值与恢复窗口 |
| `AuthConfig` | HS256 JWT 凭证 |
| `Role` | RBAC 角色枚举:`KERNEL_CORE`、`TRUSTED_AGENT`、`EXTERNAL_AGENT` |

### 错误层级

```
WauError                              # 所有 SDK 错误的根类
├── APIError                          # 任何非 2xx HTTP 响应
│   ├── BadRequestError               # 400
│   ├── UnauthorizedError             # 401
│   ├── ForbiddenError                # 403
│   ├── NotFoundError                 # 404
│   └── ConflictError                 # 409
├── CircuitOpenError                  # 熔断开启,请求未发出
├── MaxRetriesError                   # 重试次数耗尽
├── WauNotImplementedError            # 服务端 stub
└── Handshake*Error                   # 9 个握手专用错误
```

9 个握手错误分别为:`HandshakeInsufficientTrustError`、`HandshakeAgentNotFoundError`、
`HandshakeTenantMismatchError`、`HandshakeRateLimitedError`、
`HandshakeProtocolNotSupportedError`、`HandshakeSessionNotFoundError`、
`HandshakeAgentNoEndpointError`、`HandshakeInvalidProtocolError`、
`HandshakeInvalidRequestError`。

### 数据类型

请求与响应对象均为普通 `@dataclass`(不是 Pydantic),在各语言 WAU SDK 之间保持字节级一致:

`HealthResponse`、`KernelInfo`、`Agent`、`AgentListResponse`、`AgentRegisterRequest`、
`AgentScore`、`AgentStatus`、`AgentLoad`、`PageOptions`、`PageResult`、`Task`、`SubmitRequest`、
`SubmitResponse`、`DecisionInfo`、`Candidate`、`IntentDTO`、`HandshakeRequest`、
`HandshakeResponse`、`HandshakeSessionDetail`、`HandshakeStats`、`ChatMessage`、
`ChatCompletionRequest`、`ChatChoice`、`ChatUsage`、`ChatCompletionResponse`、`RunAgentRequest`、
`RunAgentResponse`、`Skill`、`SkillListResponse`、`LoadSkillRequest`、`LoadSkillResponse`、
`RegisterAgentManifest`、`SkillPublishResponse`。

### Universe 标签辅助函数

`LabelsValidationResult`、`RESERVED_UNIVERSE_LABEL_KEYS`、`is_reserved_label_key`、
`validate_universe_labels`、`log_labels_validation`。

---

## 子模块

以下模块随包一同发布,但需从各自的命名空间导入,而非顶层。

### MCP —— Model Context Protocol

```python
from wau_sdk.mcp_client import MCPClient, AsyncMCPClient

with MCPClient("https://kernel.example.com", bearer_token="...") as mcp:
    result = mcp.health_check()
```

| 模块 | 内容 |
|---|---|
| `wau_sdk.mcp_client` | `MCPClient`、`AsyncMCPClient` —— 8 个同步工具封装 |
| `wau_sdk.mcp_streaming` | `StreamHandle`、`StreamEvent`、`StreamOptions` —— SSE 流式 |
| `wau_sdk.mcp_dto` | Message、Part、Task、Artifact、AgentCard 等 DTO |
| `wau_sdk.mcp_errors` | `RPCError` + 5 个 JSON-RPC 码 + 3 个 MCP 专用码 |
| `wau_sdk.mcp_tools` | 工具名常量、`ALL_TOOL_NAMES`、`is_streaming_tool` |
| `wau_sdk.mcp_auth` | `set_bearer_token`、`build_headers` |

### UCP —— Universal Commerce Protocol

```python
from wau_sdk.ucp_client import UCPClient, AsyncUCPClient

with UCPClient("https://kernel.example.com", bearer_token="...") as ucp:
    cart = ucp.add_to_cart("prod-123", 2)
```

| 模块 | 内容 |
|---|---|
| `wau_sdk.ucp_client` | `UCPClient`、`AsyncUCPClient` —— 11 个商业工具 |
| `wau_sdk.ucp_dto` | 8 个商业 DTO,全部带租户隔离 |
| `wau_sdk.ucp_errors` | `RPCError` + 5 个 UCP 专用码(`-32101` … `-32105`) |
| `wau_sdk.ucp_stripe` | Stripe 结账路径辅助函数 |

### Bot 平台

8 个平台全部实现 `wau_sdk.bot.common` 中的共享 `Bot` 契约。

| 平台 | 类 | 导入路径 |
|---|---|---|
| Telegram | `TelegramBot` | `wau_sdk.bot.telegram` |
| Discord | `DiscordBot` | `wau_sdk.bot.discord` |
| Webhook | `WebhookBot` | `wau_sdk.bot.webhook` |
| Slack | `SlackBot` | `wau_sdk.bot.slack.bot` |
| 飞书 | `FeishuBot` | `wau_sdk.bot.feishu.bot` |
| QQ | `QQBot` | `wau_sdk.bot.qq.bot` |
| 钉钉 | `DingTalkBot` | `wau_sdk.bot.dingtalk.bot` |
| Email | `EmailBot` | `wau_sdk.bot.email.bot` |

```python
from wau_sdk.bot.telegram import TelegramBot, new_telegram_bot
from wau_sdk.bot.slack.bot import SlackBot, new_slack_bot
```

> **导入路径说明:** Telegram、Discord、Webhook 三个平台在各自 `__init__.py` 中重导出了类,
> 因此短路径可用。其余五个平台目前没有 `__init__.py`,必须按上例从更深一层的 `...bot` 模块导入。
> 相关待办见 [CONTRIBUTING.md](CONTRIBUTING.md)。

---

## 示例

可直接运行的脚本位于 [`examples/`](examples/),每个都是自包含的 `main.py`。

| 示例 | 演示内容 |
|---|---|
| [`list_agents`](examples/list_agents/main.py) | 列出注册表中所有在线 agent |
| [`submit_task`](examples/submit_task/main.py) | 提交 L4 任务并打印被选中的 agent |
| [`heartbeat_loop`](examples/heartbeat_loop/main.py) | Agent 端 60 秒定时心跳与负载上报 |
| [`five_scenarios`](examples/five_scenarios/main.py) | 跑通 5 个黄金契约场景 |
| [`chat_stream`](examples/chat_stream/main.py) | 基于 SSE 的 Chat 补全,累加流式内容 |

```bash
cd examples/submit_task && python3 main.py "What is the capital of France?"
```

---

## 文档

| 文档 | 内容 |
|---|---|
| [API.md](API.md) | 完整 API 参考 —— 端点、DTO 与错误 |
| [ARCHITECTURE.md](ARCHITECTURE.md) | 模块结构与跨 SDK 对齐 |
| [FAQ.md](FAQ.md) | 常见问题与排障 |
| [QUICKSTART.md](QUICKSTART.md) | 15 分钟上手指引 |
| [CHANGELOG.md](CHANGELOG.md) | 版本历史 |
| [CONTRIBUTING.md](CONTRIBUTING.md) | 贡献指南 |
| [RELEASING.md](RELEASING.md) | 维护者发版流程 |
| [DEPLOY.md](DEPLOY.md) | PyPI 发布步骤 |

更多指南位于 [`docs/`](docs/):`quickstart.md`、`api.md`、`auth.md`、`retry_circuit.md`。

---

## 版本策略

当前版本为 **v1.3.4**。

本 SDK 遵循[语义化版本](https://semver.org/lang/zh-CN/),并与 **WAU 19 仓库集合保持 lockstep
同步发版** —— 内核与所有语言 SDK 共用同一版本号,因此某个版本的 `wau-sdk` 必然与同版本的内核
及兄弟 SDK(`wau-go-sdk`、`wau-typescript-sdk`、`wau-rust-sdk`)在 wire 层兼容。

实践要点:

- 请锁定精确版本(`wau-sdk==1.3.4`),并与 WAU 技术栈其余部分一同升级。
- 补丁版本按 D60 策略仅做增量:可能新增字段与模块,但同一 minor 系列内不会移除或重命名既有公开 API。
- DTO 字段名按 D13 决策在所有 SDK 之间字节级一致 —— 改一个就必须改全部。

---

## 贡献

欢迎贡献代码。请先阅读 **[CONTRIBUTING.md](CONTRIBUTING.md)**,其中涵盖开发环境搭建、运行测试、
代码检查、Conventional Commits 规范、版本同步策略,以及强制的类型标注策略。

快速上手:

```bash
pip install -e ".[dev]"
pytest tests/
ruff check src/
mypy --strict src/
```

---

## 许可证

基于 [MIT 许可证](LICENSE) 发布。版权所有 © 2026 youhaoxi。
