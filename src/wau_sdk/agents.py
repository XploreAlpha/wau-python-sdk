"""AgentsService — 7 方法(对齐 wau-go-sdk agents.go)"""

from __future__ import annotations

from typing import Iterator

from wau_sdk._transport import AsyncTransport, Transport
from wau_sdk.types import (
    Agent,
    AgentListResponse,
    AgentLoad,
    AgentRegisterRequest,
    AgentScore,
    AgentStatus,
    HealthResponse,
    PageOptions,
)


class AgentsService:
    """同步 AgentsService — 7 个 CRUD/状态/评分/心跳/负载方法"""

    def __init__(self, client: "Client") -> None:  # type: ignore[name-defined]  # noqa: F821
        self._transport: Transport = client._transport

    # ---- Health ----

    def health(self) -> HealthResponse:
        """GET /health"""
        data = self._transport.request("GET", "/health")
        return HealthResponse(**data) if data else HealthResponse(status="unknown")

    # ---- List / Iter ----

    def list(self, opts: PageOptions | None = None) -> AgentListResponse:
        """GET /registry/agents?page=...&pageSize=...&skill=...&status=...&search=..."""
        opts = opts or PageOptions()
        params: dict[str, str | int] = {
            "page": max(1, opts.page),
            "pageSize": max(1, min(100, opts.pageSize)),
        }
        if opts.skill:
            params["skill"] = opts.skill
        if opts.status:
            params["status"] = opts.status
        if opts.search:
            params["search"] = opts.search
        data = self._transport.request("GET", "/registry/agents", params=params)
        return _parse_agent_list(data, opts)

    def iter(self, opts: PageOptions | None = None) -> Iterator[Agent]:
        """迭代所有页(分页懒加载)"""
        opts = opts or PageOptions()
        opts.page = 1
        if opts.pageSize <= 0:
            opts.pageSize = 10
        while True:
            page = self.list(opts)
            for a in page.agents:
                yield a
            if opts.page >= page.totalPages:
                return
            opts.page += 1

    # ---- Single agent operations ----

    def get(self, name: str) -> AgentStatus:
        """GET /registry/agents/{name}/status"""
        data = self._transport.request("GET", f"/registry/agents/{name}/status")
        return _parse_agent_status(data, name)

    def score(self, name: str) -> AgentScore:
        """GET /registry/agents/{name}/score"""
        data = self._transport.request("GET", f"/registry/agents/{name}/score")
        return _parse_agent_score(data, name)

    # ---- Registration ----

    def register(self, req: AgentRegisterRequest) -> None:
        """POST /registry/agents/register (RBAC: trusted_agent / kernel_core)"""
        self._transport.request("POST", "/registry/agents/register", body={
            "name": req.name,
            "url": req.url,
            "description": req.description,
            "skills": req.skills,
            "universes": req.universes,
            # ★ 2026-11-19:带上调用凭证
            "auth_token": req.auth_token,
        })

    def deregister(self, name: str) -> None:
        """DELETE /registry/agents/{name}"""
        self._transport.request("DELETE", f"/registry/agents/{name}")

    # ---- Heartbeat / Load ----

    def heartbeat(self, agent_id: str) -> None:
        """POST /registry/agents/heartbeat"""
        self._transport.request("POST", "/registry/agents/heartbeat", body={"agentId": agent_id})

    def report_load(self, agent_id: str, load: AgentLoad) -> None:
        """POST /heartbeat/load"""
        self._transport.request("POST", "/heartbeat/load", body={
            "agentId": agent_id,
            "activeTasks": load.activeTasks,
            "maxCapacity": load.maxCapacity,
            "cpuUsage": load.cpuUsage,
            "memoryUsage": load.memoryUsage,
        })


class AsyncAgentsService:
    """异步 AgentsService(API 镜像同步版)"""

    def __init__(self, client: "AsyncClient") -> None:  # type: ignore[name-defined]  # noqa: F821
        self._transport: AsyncTransport = client._transport

    async def health(self) -> HealthResponse:
        data = await self._transport.request("GET", "/health")
        return HealthResponse(**data) if data else HealthResponse(status="unknown")

    async def list(self, opts: PageOptions | None = None) -> AgentListResponse:
        opts = opts or PageOptions()
        params: dict[str, str | int] = {
            "page": max(1, opts.page),
            "pageSize": max(1, min(100, opts.pageSize)),
        }
        if opts.skill:
            params["skill"] = opts.skill
        if opts.status:
            params["status"] = opts.status
        if opts.search:
            params["search"] = opts.search
        data = await self._transport.request("GET", "/registry/agents", params=params)
        return _parse_agent_list(data, opts)

    async def get(self, name: str) -> AgentStatus:
        data = await self._transport.request("GET", f"/registry/agents/{name}/status")
        return _parse_agent_status(data, name)

    async def score(self, name: str) -> AgentScore:
        data = await self._transport.request("GET", f"/registry/agents/{name}/score")
        return _parse_agent_score(data, name)

    async def register(self, req: AgentRegisterRequest) -> None:
        await self._transport.request("POST", "/registry/agents/register", body={
            "name": req.name, "url": req.url, "description": req.description,
            "skills": req.skills, "universes": req.universes,
            # ★ 2026-11-19:带上调用凭证
            "auth_token": req.auth_token,
        })

    async def deregister(self, name: str) -> None:
        await self._transport.request("DELETE", f"/registry/agents/{name}")

    async def heartbeat(self, agent_id: str) -> None:
        await self._transport.request("POST", "/registry/agents/heartbeat", body={"agentId": agent_id})

    async def report_load(self, agent_id: str, load: AgentLoad) -> None:
        await self._transport.request("POST", "/heartbeat/load", body={
            "agentId": agent_id,
            "activeTasks": load.activeTasks,
            "maxCapacity": load.maxCapacity,
            "cpuUsage": load.cpuUsage,
            "memoryUsage": load.memoryUsage,
        })


# ============================
# helpers — 2026-11-19
#
# kernel 的真实响应形状(2026-11-19 对着生产服务器 100.125.139.145 实测):
#
#   GET /registry/agents            → [ {...}, {...} ]        ← **裸数组**,不是 {agents:[...]}
#   GET /registry/agents/{n}/status → {"agentId","online","lastSeen","trust":{...},"circuitState":0}
#   GET /registry/agents/{n}/score  → {"agentId","totalScore","dimensions":{...}}
#
# 旧 SDK 三处都用 `X(**data)` 展开 ⇒ 遇未知字段直接抛 TypeError:
#   agents.list → "argument after ** must be a mapping, not list"
#   agents.get  → "unexpected keyword argument 'agentId'"
#   agents.score→ "unexpected keyword argument 'agentId'"
# ⇒ 全部改成**显式取字段**,未知字段忽略,两种形状都兼容。
# ============================


def _parse_agent(raw: object) -> Agent | None:
    """把一个 agent 元素 dict 转成 Agent dataclass(未知字段忽略)。"""
    if not isinstance(raw, dict):
        return None
    skills = raw.get("skills", []) or []
    if not isinstance(skills, list):
        skills = []
    universes = raw.get("universes", []) or []
    if not isinstance(universes, list):
        universes = []
    # kernel 的 GET /registry/agents 返回的是**单数** universe 字段
    # (实测元素:{"id","name","url","version","skills","universe"}),
    # 而 registry 卡片用的是**复数** universes[] ⇒ 两个都收。
    universe = raw.get("universe")
    if isinstance(universe, str) and universe and universe not in universes:
        universes = list(universes) + [universe]
    labels = raw.get("universe_labels", {}) or {}
    if not isinstance(labels, dict):
        labels = {}
    name = str(raw.get("name", "") or "")
    return Agent(
        name=name,
        id=str(raw.get("id", "") or ""),
        url=str(raw.get("url", "") or ""),
        description=str(raw.get("description", "") or ""),
        skills=[str(s) for s in skills],
        universes=[str(u) for u in universes],
        universe_labels={str(k): str(v) for k, v in labels.items()},
        trust=float(raw.get("trust", 0.0) or 0.0),
        status=str(raw.get("status", "") or ""),
        lastSeen=str(raw.get("lastSeen", "") or ""),
    )


def _parse_agent_list(data: object, opts: PageOptions | None = None) -> AgentListResponse:
    """解析 GET /registry/agents 的响应。

    兼容三种形状:
      ① 裸数组          [ {...} ]              ← kernel 生产真实形状
      ② {agents:[...]}                        ← 旧 SDK 假设的形状
      ③ {cards:[...]}                         ← wau-registry-service 的形状
    """
    opts = opts or PageOptions()
    raw_items: list[object] = []
    total = 0

    if isinstance(data, list):
        raw_items = data
        total = len(data)
    elif isinstance(data, dict):
        for key in ("agents", "cards", "items", "data"):
            v = data.get(key)
            if isinstance(v, list):
                raw_items = v
                break
        t = data.get("total")
        if isinstance(t, int):
            total = t
        else:
            total = len(raw_items)

    agents = [a for a in (_parse_agent(x) for x in raw_items) if a is not None]

    page_size = max(1, min(100, opts.pageSize))
    total_pages = max(1, (total + page_size - 1) // page_size) if total else 1
    return AgentListResponse(
        agents=agents,
        total=total,
        page=max(1, opts.page),
        pageSize=page_size,
        totalPages=total_pages,
    )


def _parse_agent_status(data: object, name: str) -> AgentStatus:
    """解析 GET /registry/agents/{name}/status 的响应。"""
    if not isinstance(data, dict):
        return AgentStatus(name=name, status="unknown")

    load_data = data.get("load", {}) or {}
    if not isinstance(load_data, dict):
        load_data = {}
    try:
        load = AgentLoad(**load_data)
    except TypeError:
        load = AgentLoad()

    trust_detail = data.get("trust", {}) or {}
    if not isinstance(trust_detail, dict):
        trust_detail = {}

    # kernel 的 status 端点给的是 online(bool) + circuitState(int),
    # 旧 SDK 期望 status(str) + trust(float) + circuit(str) ⇒ 归一。
    #
    # ⚠️ 两种形状都要认:
    #   新(kernel):{"agentId","online":bool,"lastSeen","trust":{...},"circuitState":int}
    #   旧(mock/早期):{"name","status":"online","trust":0.9,"load":{...},"circuit":"closed"}
    # ⇒ 有显式 status 字符串就用它,没有才从 online 布尔推导。
    online = bool(data.get("online", False))
    circuit_state = int(data.get("circuitState", 0) or 0)
    circuit_names = {0: "closed", 1: "open", 2: "half_open"}

    explicit_status = data.get("status")
    if isinstance(explicit_status, str) and explicit_status:
        status = explicit_status
    else:
        status = "online" if online else "offline"

    explicit_circuit = data.get("circuit")
    if isinstance(explicit_circuit, str) and explicit_circuit:
        circuit = explicit_circuit
    else:
        circuit = circuit_names.get(circuit_state, str(circuit_state))

    trust_score = float(trust_detail.get("score", 0.0) or 0.0)
    # 旧形状里 trust 是顶层 float
    if not trust_score and isinstance(data.get("trust"), (int, float)):
        trust_score = float(data["trust"])

    return AgentStatus(
        name=str(data.get("agentId", "") or data.get("name", "") or name),
        status=status,
        trust=trust_score,
        load=load,
        circuit=circuit,
        agentId=str(data.get("agentId", "") or ""),
        online=online,
        lastSeen=int(data.get("lastSeen", 0) or 0),
        trustDetail=trust_detail,
        circuitState=circuit_state,
    )


def _parse_agent_score(data: object, name: str) -> AgentScore:
    """解析 GET /registry/agents/{name}/score 的响应。

    kernel 返回 {"agentId","totalScore","dimensions":{15 个维度}}。
    旧 SDK 是平铺字段 ⇒ 保留平铺字段(从 dimensions 回填)做向后兼容。
    """
    if not isinstance(data, dict):
        return AgentScore(name=name)

    dims_raw = data.get("dimensions", {}) or {}
    if not isinstance(dims_raw, dict):
        dims_raw = {}
    dims = {str(k): float(v) for k, v in dims_raw.items() if isinstance(v, (int, float))}

    return AgentScore(
        name=str(data.get("agentId", "") or data.get("name", "") or name),
        totalScore=float(data.get("totalScore", 0.0) or 0.0),
        trustScore=float(dims.get("trustScore", 0.0)),
        skillMatch=float(dims.get("skillMatch", 0.0)),
        healthScore=float(dims.get("healthScore", 0.0)),
        loadScore=float(dims.get("loadScore", 0.0)),
        agentId=str(data.get("agentId", "") or ""),
        dimensions=dims,
    )
