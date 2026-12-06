"""Unit tests: LangChain runtime with a stub model (no network, no API key)."""

import pytest
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from prometheus_client import REGISTRY

from backend.core.config import Settings
from backend.domain.exceptions import AgentExecutionError
from backend.domain.value_objects import AgentRole
from backend.infrastructure.external import langchain_runtime as runtime_module
from backend.infrastructure.external.langchain_runtime import (
    STUB_SUMMARY,
    TOOLS_BY_ROLE,
    LangChainAgentRuntime,
    build_agent,
    build_middleware,
    build_model,
    build_stub_model,
    extract_evidence,
    search_topic,
    validate_evidence,
)


def _runtime() -> LangChainAgentRuntime:
    return LangChainAgentRuntime(build_stub_model(), model_version="stub-test-1.0")


def test_build_model_defaults_to_stub() -> None:
    settings = Settings(_env_file=None, environment="test")
    assert isinstance(build_model(settings), FakeListChatModel)


def test_build_model_ollama_when_configured() -> None:
    settings = Settings(
        _env_file=None,
        environment="test",
        llm_provider="ollama",
        ollama_base_url="http://localhost:11434",
        ollama_model="qwen2:7b",
    )
    model = build_model(settings)
    assert type(model).__name__ == "ChatOllama"
    assert model.model == "qwen2:7b"  # type: ignore[attr-defined]


async def test_agent_runtime_with_stub_model_returns_structured_output() -> None:
    runtime = _runtime()
    assert runtime.model_version == "stub-test-1.0"
    assert await runtime.ping() is True
    output = await runtime.run_step(
        task_id="t-1", agent_role=AgentRole.SEARCH, topic="solid-state batteries"
    )
    assert output["summary"] == STUB_SUMMARY
    assert output["agent_role"] == "search"
    assert output["model_version"] == "stub-test-1.0"


async def test_agent_runtime_records_completed_metric() -> None:
    before = REGISTRY.get_sample_value(
        "agent_step_total", {"agent_role": "extract", "status": "completed"}
    )
    await _runtime().run_step(task_id="t-2", agent_role=AgentRole.EXTRACT, topic="topic")
    after = REGISTRY.get_sample_value(
        "agent_step_total", {"agent_role": "extract", "status": "completed"}
    )
    assert after == (before or 0.0) + 1.0


async def test_agent_runtime_wraps_model_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    class BrokenAgent:
        async def ainvoke(self, payload: object) -> dict[str, object]:
            raise RuntimeError("model exploded")

    monkeypatch.setattr(runtime_module, "build_agent", lambda *args, **kwargs: BrokenAgent())
    runtime = _runtime()
    with pytest.raises(AgentExecutionError):
        await runtime.run_step(task_id="t-3", agent_role=AgentRole.VALIDATE, topic="topic")


def test_build_agent_creates_graph_for_every_role() -> None:
    model = build_stub_model()
    for role in AgentRole:
        agent = build_agent(role, model=model)
        assert agent is not None
        assert hasattr(agent, "ainvoke")


def test_build_middleware_wires_summarization_pii_and_human_in_the_loop() -> None:
    tools = TOOLS_BY_ROLE[AgentRole.SEARCH]
    names = [type(m).__name__ for m in build_middleware(build_stub_model(), tools)]
    assert names == [
        "SummarizationMiddleware",
        "PIIMiddleware",
        "PIIMiddleware",
        "HumanInTheLoopMiddleware",
    ]


def test_tool_stubs_are_deterministic() -> None:
    assert "batteries" in search_topic.invoke({"query": "batteries"})
    assert search_topic.invoke({"query": "batteries"}) == search_topic.invoke(
        {"query": "batteries"}
    )
    assert "evidence" in extract_evidence.invoke({"text": "some source text"})
    assert "no contradictions" in validate_evidence.invoke({"claims": "claim one"})


def test_tools_by_role_mapping() -> None:
    assert [t.name for t in TOOLS_BY_ROLE[AgentRole.SEARCH]] == ["search_topic"]
    assert [t.name for t in TOOLS_BY_ROLE[AgentRole.EXTRACT]] == ["extract_evidence"]
    assert [t.name for t in TOOLS_BY_ROLE[AgentRole.VALIDATE]] == ["validate_evidence"]
    assert TOOLS_BY_ROLE[AgentRole.SYNTHESIZE] == []
