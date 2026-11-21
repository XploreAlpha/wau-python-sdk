"""IntentService — intent 解析 + agent 评分。

## 2026-11-19:从 gRPC stub 改成实装 HTTP

之前这个类是 **P2 stub**,4 个方法全部 `raise WauNotImplementedError`
("P2 gRPC stub, M3.1 实装")。M3.1 一直没做。

但 kernel 侧**早就有可用的 HTTP 端点**了(2026-11-19 对着生产服务器
100.125.139.145 实测确认):

```
POST /v1/intent/parse  {message, source_universe?}
    → 200 {"intent":{"type","required_skills","urgency","estimated_complexity","source_universe"}}

POST /v1/intent/score  {agents[], required_skills[], intent_type, urgency, source_universe?}
    → 200 {"scores":[{"AgentID","TotalScore","Dimensions":{...},"Rank"}]}
```

⇒ **不必等 gRPC**,直接走 HTTP 就能把 intent 服务变成可用的。

## 形状上的坑(实测)

`/v1/intent/score` 返回的 score 元素用的是 **Go 字段名**
(`AgentID` / `TotalScore` / `Dimensions`),不是 snake_case
—— 因为 `internal/scoring.AgentScore` 这个 struct **没有 json tag**。
而 `/registry/agents/{name}/score` 返回的是 camelCase
(`agentId` / `totalScore` / `dimensions`)。
⇒ 两个端点形状不一致,解析时两种都认。

## 方法映射

| SDK 方法 | HTTP 端点 |
|---|---|
| `parse_intent(text)` | `POST /v1/intent/parse` |
| `score_agents(...)` | `POST /v1/intent/score` |
| `recommend(prompt, top_k)` | `POST /v1/intent/parse` + `POST /v1/registry/lookup` + `POST /v1/intent/score`,取最高分 |
| `list_agents(online_only)` | `GET /registry/agents` |
| `health_check()` | `GET /health` |
"""

from __future__ import annotations

from typing import Any

from wau_sdk._transport import AsyncTransport, Transport
from wau_sdk.types import Agent, AgentListResponse, HealthResponse, PageOptions


# ============================
# 类型
# ============================


class IntentEntry:
    """`POST /v1/intent/parse` 解析结果。

    字段名跟 kernel 的 `proxy.IntentEntry` 1:1(snake_case)。
    """

    __slots__ = (
        "type",
        "required_skills",
        "urgency",
        "estimated_complexity",
        "source_universe",
    )

    def __init__(
        self,
        type: str = "",  # noqa: A002 — 跟 kernel 字段名一致
        required_skills: list[str] | None = None,
        urgency: str = "",
        estimated_complexity: int = 0,
        source_universe: str = "",
    ) -> None:
        self.type = type
        self.required_skills = required_skills or []
        self.urgency = urgency
        self.estimated_complexity = estimated_complexity
        self.source_universe = source_universe

    def __repr__(self) -> str:  # pragma: no cover - 调试用
        return (
            f"IntentEntry(type={self.type!r}, required_skills={self.required_skills!r}, "
            f"urgency={self.urgency!r}, estimated_complexity={self.estimated_complexity!r}, "
            f"source_universe={self.source_universe!r})"
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, IntentEntry):
            return NotImplemented
        return (
            self.type == other.type
            and self.required_skills == other.required_skills
            and self.urgency == other.urgency
            and self.estimated_complexity == other.estimated_complexity
            and self.source_universe == other.source_universe
        )


class IntentAgentScore:
    """`POST /v1/intent/score` 里一个 agent 的评分。

    kernel 返回 Go 字段名(`AgentID`/`TotalScore`/`Dimensions`/`Rank`),
    这里两种拼写都认。
    """

    __slots__ = ("agent_id", "total_score", "dimensions", "rank")

    def __init__(
        self,
        agent_id: str = "",
        total_score: float = 0.0,
        dimensions: dict[str, float] | None = None,
        rank: int = 0,
    ) -> None:
        self.agent_id = agent_id
        self.total_score = total_score
        self.dimensions = dimensions or {}
        self.rank = rank

    def __repr__(self) -> str:  # pragma: no cover - 调试用
        return (
            f"IntentAgentScore(agent_id={self.agent_id!r}, total_score={self.total_score!r}, "
            f"rank={self.rank!r})"
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, IntentAgentScore):
            return NotImplemented
        return (
            self.agent_id == other.agent_id
            and self.total_score == other.total_score
            and self.dimensions == other.dimensions
            and self.rank == other.rank
        )


# ============================
# helpers
# ============================


def _parse_intent_entry(raw: object) -> IntentEntry:
    """解析 `{"intent": {...}}` 或直接的 intent dict。"""
    if not isinstance(raw, dict):
        return IntentEntry()
    # kernel 包了一层 {"intent": {...}}
    inner = raw.get("intent")
    if isinstance(inner, dict):
        raw = inner
    skills = raw.get("required_skills") or []
    if not isinstance(skills, list):
        skills = []
    return IntentEntry(
        type=str(raw.get("type", "") or ""),
        required_skills=[str(s) for s in skills],
        urgency=str(raw.get("urgency", "") or ""),
        estimated_complexity=int(raw.get("estimated_complexity", 0) or 0),
        source_universe=str(raw.get("source_universe", "") or ""),
    )


def _parse_intent_scores(raw: object) -> list[IntentAgentScore]:
    """解析 `{"scores":[...]}`。

    score 元素字段名两套都认:
      Go 字段名   : AgentID / TotalScore / Dimensions / Rank
      camelCase   : agentId / agent_id / totalScore / total_score / dimensions / rank
    """
    if isinstance(raw, dict):
        items = raw.get("scores")
    else:
        items = raw
    if not isinstance(items, list):
        return []

    out: list[IntentAgentScore] = []
    for s in items:
        if not isinstance(s, dict):
            continue
        agent_id = str(
            s.get("AgentID") or s.get("agentId") or s.get("agent_id") or s.get("name") or ""
        )
        total = s.get("TotalScore")
        if total is None:
            total = s.get("totalScore")
        if total is None:
            total = s.get("total_score")
        dims_raw = s.get("Dimensions")
        if dims_raw is None:
            dims_raw = s.get("dimensions")
        dims: dict[str, float] = {}
        if isinstance(dims_raw, dict):
            for k, v in dims_raw.items():
                if isinstance(v, (int, float)):
                    dims[str(k)] = float(v)
        rank = s.get("Rank")
        if rank is None:
            rank = s.get("rank")
        out.append(
            IntentAgentScore(
                agent_id=agent_id,
                total_score=float(total or 0.0),
                dimensions=dims,
                rank=int(rank or 0),
            )
        )
    return out


def _parse_agent_brief(raw: object) -> Agent | None:
    """把 registry lookup / agents 列表里的元素转成 Agent。"""
    if not isinstance(raw, dict):
        return None
    skills = raw.get("skills") or []
    if not isinstance(skills, list):
        skills = []
    universes = raw.get("universes") or []
    if not isinstance(universes, list):
        universes = []
    universe = raw.get("universe")
    if isinstance(universe, str) and universe:
        universes = list(universes) + [universe]
    return Agent(
        name=str(raw.get("name", "") or ""),
        id=str(raw.get("id", "") or ""),
        url=str(raw.get("url", "") or ""),
        description=str(raw.get("description", "") or ""),
        skills=[str(s) for s in skills],
        universes=[str(u) for u in universes],
    )


# ============================
# 同步
# ============================


class IntentService:
    """同步 IntentService — 实装 kernel 的 `/v1/intent/*` + registry 查询。"""

    def __init__(self, client: Any = None) -> None:  # type: ignore[name-defined]  # noqa: F821
        # client 可为 None(向后兼容旧的无参构造);有 client 时用它的 transport。
        self._transport: Transport | None = (
            client._transport if client is not None else None
        )

    def _t(self) -> Transport:
        if self._transport is None:
            raise RuntimeError(
                "IntentService 没有 transport —— 请通过 Client(...).intent 使用,"
                "不要直接 IntentService() 构造。"
            )
        return self._transport

    # ---- 核心:intent 解析 ----

    def parse_intent(self, text: str, source_universe: str = "") -> IntentEntry:
        """POST /v1/intent/parse — 解析用户输入的 intent。"""
        body: dict[str, Any] = {"message": text}
        if source_universe:
            body["source_universe"] = source_universe
        data = self._t().request("POST", "/v1/intent/parse", body=body)
        return _parse_intent_entry(data)

    # ---- 核心:agent 评分 ----

    def score_agents(
        self,
        agents: list[str],
        required_skills: list[str] | None = None,
        intent_type: str = "",
        urgency: str = "",
        source_universe: str = "",
    ) -> list[IntentAgentScore]:
        """POST /v1/intent/score — 给 agent 列表打分(按 Rank 升序)。"""
        body: dict[str, Any] = {"agents": agents}
        if required_skills:
            body["required_skills"] = required_skills
        if intent_type:
            body["intent_type"] = intent_type
        if urgency:
            body["urgency"] = urgency
        if source_universe:
            body["source_universe"] = source_universe
        data = self._t().request("POST", "/v1/intent/score", body=body)
        scores = _parse_intent_scores(data)
        scores.sort(key=lambda s: (s.rank if s.rank else 1 << 30, -s.total_score))
        return scores

    # ---- 组合:推荐 agent ----

    def recommend(
        self,
        prompt: str,
        top_k: int = 1,
        source_universe: str = "",
    ) -> list[IntentAgentScore]:
        """推荐最合适的 agent。

        流程:parse_intent → registry lookup 拿候选 → score_agents 打分 → 取 top_k。
        (kernel 的 `/registry/tasks/simulate` 做的是同一件事,但它要 intent 服务;
         这里纯 SDK 侧拼,便于在 SDK 内部拿中间结果。)
        """
        intent = self.parse_intent(prompt, source_universe=source_universe)

        candidates = self.list_agents()
        names = [a.name for a in candidates if a.name]
        if not names:
            return []

        scores = self.score_agents(
            names,
            required_skills=intent.required_skills,
            intent_type=intent.type,
            urgency=intent.urgency,
            source_universe=source_universe or intent.source_universe,
        )
        return scores[: max(1, top_k)]

    # ---- 辅助 ----

    def list_agents(self, online_only: bool = True) -> list[Agent]:
        """GET /registry/agents — 列出 agent(kernel 返回**裸数组**)。"""
        data = self._t().request("GET", "/registry/agents")
        raw_items: list[Any] = []
        if isinstance(data, list):
            raw_items = data
        elif isinstance(data, dict):
            for key in ("agents", "cards", "items"):
                v = data.get(key)
                if isinstance(v, list):
                    raw_items = v
                    break
        agents = [a for a in (_parse_agent_brief(x) for x in raw_items) if a is not None]
        if online_only:
            agents = [a for a in agents if a.name]
        return agents

    def health_check(self) -> HealthResponse:
        """GET /health — kernel 健康检查。"""
        data = self._t().request("GET", "/health")
        if not isinstance(data, dict):
            return HealthResponse(status="unknown", version="", uptime=0.0, redis="")
        return HealthResponse(
            status=str(data.get("status", "") or ""),
            version=str(data.get("version", "") or ""),
            uptime=float(data.get("uptime", 0.0) or 0.0),
            redis=str(data.get("redis", "") or ""),
            error=data.get("error"),
        )


# ============================
# 异步
# ============================


class AsyncIntentService:
    """异步 IntentService — API 镜像。"""

    def __init__(self, client: Any = None) -> None:  # type: ignore[name-defined]  # noqa: F821
        self._transport: AsyncTransport | None = (
            client._transport if client is not None else None
        )

    def _t(self) -> AsyncTransport:
        if self._transport is None:
            raise RuntimeError(
                "AsyncIntentService 没有 transport —— 请通过 AsyncClient(...).intent 使用,"
                "不要直接 AsyncIntentService() 构造。"
            )
        return self._transport

    async def parse_intent(self, text: str, source_universe: str = "") -> IntentEntry:
        """POST /v1/intent/parse"""
        body: dict[str, Any] = {"message": text}
        if source_universe:
            body["source_universe"] = source_universe
        data = await self._t().request("POST", "/v1/intent/parse", body=body)
        return _parse_intent_entry(data)

    async def score_agents(
        self,
        agents: list[str],
        required_skills: list[str] | None = None,
        intent_type: str = "",
        urgency: str = "",
        source_universe: str = "",
    ) -> list[IntentAgentScore]:
        """POST /v1/intent/score"""
        body: dict[str, Any] = {"agents": agents}
        if required_skills:
            body["required_skills"] = required_skills
        if intent_type:
            body["intent_type"] = intent_type
        if urgency:
            body["urgency"] = urgency
        if source_universe:
            body["source_universe"] = source_universe
        data = await self._t().request("POST", "/v1/intent/score", body=body)
        scores = _parse_intent_scores(data)
        scores.sort(key=lambda s: (s.rank if s.rank else 1 << 30, -s.total_score))
        return scores

    async def recommend(
        self,
        prompt: str,
        top_k: int = 1,
        source_universe: str = "",
    ) -> list[IntentAgentScore]:
        """推荐最合适的 agent(parse → lookup → score → top_k)。"""
        intent = await self.parse_intent(prompt, source_universe=source_universe)
        candidates = await self.list_agents()
        names = [a.name for a in candidates if a.name]
        if not names:
            return []
        scores = await self.score_agents(
            names,
            required_skills=intent.required_skills,
            intent_type=intent.type,
            urgency=intent.urgency,
            source_universe=source_universe or intent.source_universe,
        )
        return scores[: max(1, top_k)]

    async def list_agents(self, online_only: bool = True) -> list[Agent]:
        """GET /registry/agents"""
        data = await self._t().request("GET", "/registry/agents")
        raw_items: list[Any] = []
        if isinstance(data, list):
            raw_items = data
        elif isinstance(data, dict):
            for key in ("agents", "cards", "items"):
                v = data.get(key)
                if isinstance(v, list):
                    raw_items = v
                    break
        agents = [a for a in (_parse_agent_brief(x) for x in raw_items) if a is not None]
        if online_only:
            agents = [a for a in agents if a.name]
        return agents

    async def health_check(self) -> HealthResponse:
        """GET /health"""
        data = await self._t().request("GET", "/health")
        if not isinstance(data, dict):
            return HealthResponse(status="unknown", version="", uptime=0.0, redis="")
        return HealthResponse(
            status=str(data.get("status", "") or ""),
            version=str(data.get("version", "") or ""),
            uptime=float(data.get("uptime", 0.0) or 0.0),
            redis=str(data.get("redis", "") or ""),
            error=data.get("error"),
        )
