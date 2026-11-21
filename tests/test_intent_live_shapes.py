"""★ 2026-11-19 新增:kernel 真实响应形状的回归测试。

背景:2026-11-19 对着生产服务器 100.125.139.145 实测,发现 SDK 的解析层
跟 kernel 的**真实响应**脱节,4 个方法在真 kernel 上直接抛 TypeError:

    agents.list  → "argument after ** must be a mapping, not list"
                    (kernel 返回**裸数组**,旧 SDK 按 {agents:[...]} 解析)
    agents.get   → "unexpected keyword argument 'agentId'"
    agents.score → "unexpected keyword argument 'agentId'"
    tasks.submit → "unexpected keyword argument 'url'"(candidate 带 url)

本文件用**真实抓到的响应体**做 mock,把这些形状钉死,防止再退化。
"""

from __future__ import annotations

import httpx
import pytest
import respx

import wau_sdk
from wau_sdk import Agent, ClientOptions, RetryConfig, CircuitConfig


@pytest.fixture
def mock_kernel() -> respx.MockRouter:
    with respx.mock(base_url="http://mock-kernel:18400") as router:
        yield router


@pytest.fixture
def client(mock_kernel: respx.MockRouter) -> wau_sdk.Client:
    with wau_sdk.Client("http://mock-kernel:18400", ClientOptions(
        retry=RetryConfig(max_retries=0),
        circuit=CircuitConfig(enabled=False),
    )) as c:
        yield c


# ── 真实抓到的响应体(2026-11-19,server 100.125.139.145)─────────────

REAL_AGENTS_ARRAY = [
    {
        "id": "hermes-shop01",
        "name": "hermes-shop01",
        "url": "http://100.125.198.80:9901/",
        "version": "",
        "skills": ["hermes_chat", "a2a", "chat"],
        "universe": "hermes-saas",
    },
    {
        "id": "matwau",
        "name": "matwau",
        "url": "http://106.53.3.108:8080/wau/dispatch",
        "version": "",
        "skills": ["multi_agent", "critic_llm"],
        "universe": "matwau",
    },
]

REAL_STATUS = {
    "agentId": "hermes-shop01",
    "online": True,
    "lastSeen": 0,
    "trust": {
        "agentId": "hermes-shop01",
        "score": 0.5,
        "successCount": 0,
        "failureCount": 0,
        "avgLatencyMs": 0,
        "lastUpdated": 1795077908,
    },
    "circuitState": 0,
}

REAL_SCORE = {
    "agentId": "hermes-shop01",
    "totalScore": 0.7450000000000002,
    "dimensions": {
        "skillMatch": 1, "trustScore": 0.5, "healthScore": 0.5, "latencyScore": 1,
        "loadScore": 0.5, "successRate": 0.5, "networkPenalty": 1,
        "bandwidthScore": 1, "authLevel": 1, "protocolCompat": 1,
        "historyCount": 0.5, "errorRate": 1, "availability": 1,
        "versionCompat": 1, "geoPenalty": 1,
    },
}

REAL_SIMULATE = {
    "best_agent": "hermes-shop01",
    "best_score": 0.6186,
    "url": "http://100.125.198.80:9901/",
    "reason": "Selected by laya hermes-shop01 (score=0.62)",
    "skills": ["hermes_chat", "a2a", "chat"],
    "candidates": [{"name": "hermes-shop01", "score": 0.6186, "reason": "laya score 0.62"}],
    "intent_source": "INTENT_SOURCE_AGENTREC",
    "decision_time_ms": 3382,
}

REAL_SUBMIT = {
    "task_id": "54297c72-fa2c-4906-a2cb-cba1eb8b1e8d",
    "agent_id": "hermes-shop02",
    "agent_url": "http://100.125.198.80:9902/",
    "score": 0.6626999974250793,
    "decision": {
        "intent_source": "INTENT_SOURCE_AGENTREC",
        "decision_time_ms": 1780,
        "score": 0.6627,
        "candidates": [
            {"name": "hermes-shop01", "score": 0.6627, "url": "http://100.125.198.80:9901/"},
            {"name": "hermes-shop02", "score": 0.2702, "url": "http://100.125.198.80:9902/"},
        ],
    },
    "status": "completed",
    "selected_agent": "hermes-shop02",
    "selected_agent_url": "http://100.125.198.80:9902/",
    "response": "ok",
    "round_trip_ms": 3077,
    "a2a_call_ms": 1294,
    "tried_agents": ["hermes-shop02", "hermes-shop01(sibling-won)"],
}

REAL_INTENT_PARSE = {
    "intent": {
        "type": "task",
        "required_skills": None,
        "urgency": "normal",
        "estimated_complexity": 1,
        "source_universe": "hermes-saas",
    }
}

REAL_INTENT_SCORE = {
    "scores": [
        {
            "AgentID": "hermes-shop01",
            "TotalScore": 0.7450000000000002,
            "Dimensions": {
                "SkillMatch": 1, "TrustScore": 0.5, "HealthScore": 0.5, "LatencyScore": 1,
                "LoadScore": 0.5, "SuccessRate": 0.5, "NetworkPenalty": 1,
                "BandwidthScore": 1, "AuthLevel": 1, "ProtocolCompat": 1,
                "HistoryCount": 0.5, "ErrorRate": 1, "Availability": 1,
                "VersionCompat": 1, "GeoPenalty": 1,
            },
            "Rank": 1,
        }
    ]
}


# ── agents.list:裸数组 ─────────────────────────────────────────────


def test_agents_list_handles_bare_array(mock_kernel, client) -> None:
    """kernel GET /registry/agents 返回**裸数组**,不是 {agents:[...]}。"""
    mock_kernel.get("/registry/agents", params={"page": "1", "pageSize": "10"}).mock(
        return_value=httpx.Response(200, json=REAL_AGENTS_ARRAY)
    )
    resp = client.agents.list()
    assert len(resp.agents) == 2
    assert resp.agents[0].name == "hermes-shop01"
    assert resp.agents[0].id == "hermes-shop01"
    assert resp.agents[0].url == "http://100.125.198.80:9901/"
    assert resp.agents[0].skills == ["hermes_chat", "a2a", "chat"]
    # universe(单数)也应并进 universes
    assert "hermes-saas" in resp.agents[0].universes
    assert resp.total == 2


def test_agents_list_still_handles_legacy_object_shape(mock_kernel, client) -> None:
    """旧的 {agents:[...]} 形状仍然要能解析(向后兼容)。"""
    mock_kernel.get("/registry/agents", params={"page": "1", "pageSize": "10"}).mock(
        return_value=httpx.Response(200, json={
            "agents": [{"name": "Whis", "url": "http://whis:18800", "skills": ["general"]}],
            "total": 1, "page": 1, "pageSize": 10, "totalPages": 1,
        })
    )
    resp = client.agents.list()
    assert len(resp.agents) == 1
    assert resp.agents[0].name == "Whis"


def test_agents_list_handles_registry_cards_shape(mock_kernel, client) -> None:
    """wau-registry-service 的 {cards:[...]} 形状也要能解析。"""
    mock_kernel.get("/registry/agents", params={"page": "1", "pageSize": "10"}).mock(
        return_value=httpx.Response(200, json={
            "cards": [{"name": "hermes-shop01", "url": "http://x:9901/", "skills": ["a2a"],
                       "universes": ["hermes-saas"]}],
            "total": 1,
        })
    )
    resp = client.agents.list()
    assert len(resp.agents) == 1
    assert resp.agents[0].name == "hermes-shop01"


# ── agents.get / agents.score ───────────────────────────────────────


def test_agents_get_parses_real_status_shape(mock_kernel, client) -> None:
    mock_kernel.get("/registry/agents/hermes-shop01/status").mock(
        return_value=httpx.Response(200, json=REAL_STATUS)
    )
    st = client.agents.get("hermes-shop01")
    assert st.name == "hermes-shop01"
    assert st.status == "online"
    assert st.agentId == "hermes-shop01"
    assert st.online is True
    assert st.trust == 0.5
    assert st.circuit == "closed"
    assert st.circuitState == 0
    assert st.trustDetail["agentId"] == "hermes-shop01"


def test_agents_score_parses_real_dimensions_shape(mock_kernel, client) -> None:
    mock_kernel.get("/registry/agents/hermes-shop01/score").mock(
        return_value=httpx.Response(200, json=REAL_SCORE)
    )
    sc = client.agents.score("hermes-shop01")
    assert sc.name == "hermes-shop01"
    assert sc.agentId == "hermes-shop01"
    assert sc.totalScore == pytest.approx(0.745)
    # dimensions 是嵌套的,且平铺字段要从它回填
    assert sc.dimensions["skillMatch"] == 1
    assert sc.skillMatch == 1
    assert sc.trustScore == 0.5
    assert sc.healthScore == 0.5
    assert sc.loadScore == 0.5


# ── tasks.simulate / tasks.submit ───────────────────────────────────


def test_tasks_simulate_parses_best_agent(mock_kernel, client) -> None:
    """simulate 返回 best_agent/best_score(不是 selected_agent/score)。"""
    mock_kernel.post("/registry/tasks/simulate").mock(
        return_value=httpx.Response(200, json=REAL_SIMULATE)
    )
    d = client.tasks.simulate(wau_sdk.SubmitRequest(prompt="查血糖"))
    assert d.selected_agent == "hermes-shop01"
    assert d.best_agent == "hermes-shop01"
    assert d.score == pytest.approx(0.6186)
    assert d.best_score == pytest.approx(0.6186)
    assert d.url == "http://100.125.198.80:9901/"
    assert d.intent_source == "INTENT_SOURCE_AGENTREC"
    assert len(d.candidates) == 1


def test_tasks_submit_parses_candidate_url(mock_kernel, client) -> None:
    """candidate 带 url 字段 —— 旧解析会抛 TypeError。"""
    mock_kernel.post("/registry/tasks/submit").mock(
        return_value=httpx.Response(200, json=REAL_SUBMIT)
    )
    r = client.tasks.submit(wau_sdk.SubmitRequest(prompt="说两个字"))
    assert r.task_id == "54297c72-fa2c-4906-a2cb-cba1eb8b1e8d"
    assert r.selected_agent == "hermes-shop02"
    assert r.status == "completed"
    assert r.response == "ok"
    assert len(r.decision.candidates) == 2
    assert r.decision.candidates[0].url == "http://100.125.198.80:9901/"
    assert r.decision.candidates[0].name == "hermes-shop01"


# ── intent(2026-11-19 从 stub 改实装)────────────────────────────────


def test_intent_parse_intent_uses_kernel_endpoint(mock_kernel, client) -> None:
    mock_kernel.post("/v1/intent/parse").mock(
        return_value=httpx.Response(200, json=REAL_INTENT_PARSE)
    )
    e = client.intent.parse_intent("帮我查血糖趋势")
    assert e.type == "task"
    assert e.urgency == "normal"
    assert e.estimated_complexity == 1
    assert e.source_universe == "hermes-saas"
    assert e.required_skills == []


def test_intent_score_agents_parses_go_field_names(mock_kernel, client) -> None:
    """kernel 的 scoring.AgentScore 没 json tag ⇒ 返回 Go 字段名。"""
    mock_kernel.post("/v1/intent/score").mock(
        return_value=httpx.Response(200, json=REAL_INTENT_SCORE)
    )
    scores = client.intent.score_agents(["hermes-shop01"])
    assert len(scores) == 1
    assert scores[0].agent_id == "hermes-shop01"
    assert scores[0].total_score == pytest.approx(0.745)
    assert scores[0].rank == 1
    assert scores[0].dimensions["SkillMatch"] == 1


def test_intent_list_agents_handles_bare_array(mock_kernel, client) -> None:
    mock_kernel.get("/registry/agents").mock(
        return_value=httpx.Response(200, json=REAL_AGENTS_ARRAY)
    )
    agents = client.intent.list_agents()
    assert len(agents) == 2
    assert agents[0].name == "hermes-shop01"


def test_intent_health_check(mock_kernel, client) -> None:
    mock_kernel.get("/health").mock(
        return_value=httpx.Response(200, json={
            "redis": "connected", "status": "ok",
            "uptime": 1708613.346685623, "version": "v1.3.4",
        })
    )
    h = client.intent.health_check()
    assert h.status == "ok"
    assert h.version == "v1.3.4"


def test_intent_recommend_pipeline(mock_kernel, client) -> None:
    """recommend = parse → list_agents → score_agents,取 top_k。"""
    mock_kernel.post("/v1/intent/parse").mock(
        return_value=httpx.Response(200, json=REAL_INTENT_PARSE)
    )
    mock_kernel.get("/registry/agents").mock(
        return_value=httpx.Response(200, json=REAL_AGENTS_ARRAY)
    )
    mock_kernel.post("/v1/intent/score").mock(
        return_value=httpx.Response(200, json=REAL_INTENT_SCORE)
    )
    scores = client.intent.recommend("查血糖趋势", top_k=1)
    assert len(scores) == 1
    assert scores[0].agent_id == "hermes-shop01"


def test_intent_service_requires_transport() -> None:
    """无参构造的 IntentService 应给出明确报错,而不是 AttributeError。"""
    svc = wau_sdk.IntentService()
    with pytest.raises(RuntimeError, match="transport"):
        svc.parse_intent("x")
