"""TasksService — 3 方法(对齐 wau-go-sdk tasks.go)

SubmitRequest 字段以 kernel 真相源为准({Prompt, TimeoutMs})。
"""

from __future__ import annotations

from wau_sdk._transport import AsyncTransport, Transport
from wau_sdk.types import Candidate, DecisionInfo, SubmitRequest, SubmitResponse, Task


class TasksService:
    """同步 TasksService"""

    def __init__(self, client: "Client") -> None:  # type: ignore[name-defined]  # noqa: F821
        self._transport: Transport = client._transport

    def submit(self, req: SubmitRequest) -> SubmitResponse:
        """POST /registry/tasks/submit (L4 真发 A2A)"""
        body: dict[str, object] = {"prompt": req.prompt}
        if req.timeout_ms is not None:
            body["timeout_ms"] = req.timeout_ms
        # ★ 2026-11-28 (B2):带 user_id ⇒ kernel 透传给 agent ⇒ agent 自己去
        # 取权威客户档案,客户端不必抄变量进 prompt。
        if req.user_id:
            body["user_id"] = req.user_id
        data = self._transport.request("POST", "/registry/tasks/submit", body=body)
        return _parse_submit_response(data)

    def simulate(self, req: SubmitRequest) -> DecisionInfo:
        """POST /registry/tasks/simulate (L3 决策,不真发)"""
        body: dict[str, object] = {"prompt": req.prompt}
        if req.timeout_ms is not None:
            body["timeout_ms"] = req.timeout_ms
        data = self._transport.request("POST", "/registry/tasks/simulate", body=body)
        return _parse_decision(data)

    def get(self, task_id: str) -> Task:
        """GET /registry/tasks/{taskID}"""
        data = self._transport.request("GET", f"/registry/tasks/{task_id}")
        return Task(**data) if data else Task(taskId=task_id)


class AsyncTasksService:
    """异步 TasksService(API 镜像)"""

    def __init__(self, client: "AsyncClient") -> None:  # type: ignore[name-defined]  # noqa: F821
        self._transport: AsyncTransport = client._transport

    async def submit(self, req: SubmitRequest) -> SubmitResponse:
        body: dict[str, object] = {"prompt": req.prompt}
        if req.timeout_ms is not None:
            body["timeout_ms"] = req.timeout_ms
        # ★ 2026-11-28 (B2):同同步侧,带 user_id。
        if req.user_id:
            body["user_id"] = req.user_id
        data = await self._transport.request("POST", "/registry/tasks/submit", body=body)
        return _parse_submit_response(data)

    async def simulate(self, req: SubmitRequest) -> DecisionInfo:
        body: dict[str, object] = {"prompt": req.prompt}
        if req.timeout_ms is not None:
            body["timeout_ms"] = req.timeout_ms
        data = await self._transport.request("POST", "/registry/tasks/simulate", body=body)
        return _parse_decision(data)

    async def get(self, task_id: str) -> Task:
        data = await self._transport.request("GET", f"/registry/tasks/{task_id}")
        return Task(**data) if data else Task(taskId=task_id)


# ============================
# helpers
# ============================


def _parse_candidates(raw: object) -> list[Candidate]:
    """解析 candidate 数组。

    ★ 2026-11-19:kernel 的 candidate 元素可能带 url 字段
    (实测 decision.candidates[].url),也可能不带(simulate 端点不带)。
    ⇒ 不能用 `Candidate(**c)`(遇未知字段就抛 TypeError),
    改成**只取已知字段**,未知字段忽略。
    """
    if not isinstance(raw, list):
        return []
    out: list[Candidate] = []
    for c in raw:
        if not isinstance(c, dict):
            continue
        out.append(
            Candidate(
                name=str(c.get("name", "")),
                score=float(c.get("score", 0.0) or 0.0),
                reason=str(c.get("reason", "") or ""),
                url=str(c.get("url", "") or ""),
            )
        )
    return out


def _parse_submit_response(data: dict[str, object] | None) -> SubmitResponse:
    if not data:
        return SubmitResponse()
    decision_data = data.get("decision", {}) or {}
    if not isinstance(decision_data, dict):
        decision_data = {}
    candidates = _parse_candidates(decision_data.get("candidates", []))
    decision = DecisionInfo(
        selected_agent=str(decision_data.get("selected_agent", "") or ""),
        score=float(decision_data.get("score", 0.0) or 0.0),
        decision_time_ms=int(decision_data.get("decision_time_ms", 0) or 0),
        candidates=candidates,
        intent_source=str(decision_data.get("intent_source", "") or ""),
    )
    dimensions = data.get("dimensions", {}) or {}
    if not isinstance(dimensions, dict):
        dimensions = {}
    return SubmitResponse(
        task_id=str(data.get("task_id", "")),
        agent_id=data.get("agent_id"),
        agent_url=data.get("agent_url"),
        score=float(data.get("score", 0.0) or 0.0),
        dimensions={str(k): float(v) for k, v in dimensions.items()},
        decision=decision,
        status=str(data.get("status", "")),
        selected_agent=data.get("selected_agent"),
        a2a_call_ms=int(data.get("a2a_call_ms", 0) or 0),
        response=data.get("response"),
        error=data.get("error"),
        source_peer=data.get("source_peer"),
        source_agent_id=data.get("source_agent_id"),
    )


def _parse_decision(data: dict[str, object] | None) -> DecisionInfo:
    """解析 POST /registry/tasks/simulate 的响应。

    ★ 2026-11-19:simulate 端点返回的是 **best_agent / best_score**
    (不是 submit 的 selected_agent / score)⇒ 旧解析永远拿到空 agent。
    ⇒ 两个名字都读,统一归一到 selected_agent / score。
    """
    if not data:
        return DecisionInfo()
    candidates = _parse_candidates(data.get("candidates", []))
    best_agent = str(data.get("best_agent", "") or "")
    selected_agent = str(data.get("selected_agent", "") or "") or best_agent
    best_score = float(data.get("best_score", 0.0) or 0.0)
    score = float(data.get("score", 0.0) or 0.0) or best_score
    skills = data.get("skills", []) or []
    if not isinstance(skills, list):
        skills = []
    return DecisionInfo(
        selected_agent=selected_agent,
        score=score,
        decision_time_ms=int(data.get("decision_time_ms", 0) or 0),
        candidates=candidates,
        best_agent=best_agent,
        best_score=best_score,
        url=str(data.get("url", "") or ""),
        reason=str(data.get("reason", "") or ""),
        skills=[str(s) for s in skills],
        intent_source=str(data.get("intent_source", "") or ""),
    )
