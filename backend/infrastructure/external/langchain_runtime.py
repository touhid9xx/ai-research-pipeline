"""LangChain agent runtime adapter (AgentRuntimePort) — BACKEND-B3.

One ``create_agent`` graph per AgentRole (LangChain 1.0 + LangGraph
runtime), built by ``build_agent`` with:
  - stub tools per role (search_topic / extract_evidence / validate_evidence)
  - middleware: SummarizationMiddleware (long-history guard),
    PIIMiddleware redaction (email, credit_card) on inputs, and
    HumanInTheLoopMiddleware with interrupts disabled for the stub tools
    (real tools get interrupt_on=True entries when they land)

The chat model is injected (composition builds it): ``build_stub_model``
gives a deterministic offline FakeListChatModel subclass whose ``bind_tools``
is a no-op — the stub never emits tool calls, it returns one fixed JSON
summary. Swap in a real provider model in composition later; nothing else
here changes. Tool/graph state lives in LangGraph; Celery (B5) only
dispatches steps — the two are deliberately not conflated.

Every step records agent_step_total / agent_step_duration_seconds (rule 15)
and model calls are timeout-bounded by the use case (rule 11).
"""

import json
import time
from collections.abc import Sequence
from typing import Any

from langchain.agents import create_agent
from langchain.agents.middleware import (
    HumanInTheLoopMiddleware,
    PIIMiddleware,
    SummarizationMiddleware,
)
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.tools import BaseTool, tool

from backend.core.config import Settings
from backend.core.logging import get_logger
from backend.core.metrics import record_agent_step
from backend.domain.exceptions import AgentExecutionError
from backend.domain.value_objects import AgentRole

logger = get_logger("langchain_runtime")

STUB_SUMMARY = "Stub agent step completed (deterministic offline model)."


# ---------------------------------------------------------------------------
# Stub tools (replaced by real search/extract/validate integrations later)
# ---------------------------------------------------------------------------
@tool
def search_topic(query: str) -> str:
    """Stub web search: return candidate source titles for a query."""
    return f"Stub search results for {query!r}: [source-a, source-b, source-c]"


@tool
def extract_evidence(text: str) -> str:
    """Stub extraction: echo back a bounded evidence snippet."""
    snippet = " ".join(text.split())[:200]
    return f"Stub extracted evidence: {snippet!r}"


@tool
def validate_evidence(claims: str) -> str:
    """Stub validation: report no contradictions in the stub corpus."""
    return f"Stub validation of {len(claims)} chars: no contradictions found."


TOOLS_BY_ROLE: dict[AgentRole, list[BaseTool]] = {
    AgentRole.SEARCH: [search_topic],
    AgentRole.EXTRACT: [extract_evidence],
    AgentRole.VALIDATE: [validate_evidence],
    AgentRole.SYNTHESIZE: [],
}

SYSTEM_PROMPTS: dict[AgentRole, str] = {
    AgentRole.SEARCH: "You are the Search agent. Find candidate sources for the topic.",
    AgentRole.EXTRACT: "You are the Extract agent. Pull structured evidence from sources.",
    AgentRole.VALIDATE: "You are the Validate agent. Score credibility and cross-check claims.",
    AgentRole.SYNTHESIZE: (
        "You are the Synthesize agent. Compose a cited, structured report. "
        "Respond with a JSON object containing a summary field."
    ),
}


# ---------------------------------------------------------------------------
# Model / middleware / graph construction
# ---------------------------------------------------------------------------
class _StubChatModel(FakeListChatModel):
    """FakeListChatModel that tolerates bind_tools (create_agent binds tools
    when present; the stub simply returns itself and never calls tools)."""

    def bind_tools(self, tools: Any, **kwargs: Any) -> Any:
        return self


def build_stub_model() -> BaseChatModel:
    """Deterministic offline model returning one fixed JSON summary."""
    return _StubChatModel(responses=[json.dumps({"summary": STUB_SUMMARY})])


def build_model(settings: Settings) -> BaseChatModel:
    """Select the chat model from settings (temperature=0, rule 30).

    ``stub`` (default) is the deterministic offline model; ``ollama``
    uses a local Ollama server (ChatOllama, lazily connected).
    """
    if settings.llm_provider == "ollama":
        from langchain_ollama import ChatOllama

        return ChatOllama(
            base_url=settings.ollama_base_url,
            model=settings.ollama_model,
            temperature=0,
        )
    return build_stub_model()


def build_middleware(model: BaseChatModel, tools: Sequence[BaseTool]) -> list[Any]:
    """Middleware stack wired into every agent graph (rule: HITL +
    summarization + PII redaction)."""
    return [
        SummarizationMiddleware(model, trigger=("tokens", 4000), keep=("messages", 20)),
        PIIMiddleware("email", strategy="redact", apply_to_input=True),
        PIIMiddleware("credit_card", strategy="redact", apply_to_input=True),
        # Stub tools are side-effect free, so no approval interrupt yet;
        # real tools flip their entry to True when they land.
        HumanInTheLoopMiddleware(interrupt_on={t.name: False for t in tools}),
    ]


def build_agent(agent_role: AgentRole, *, model: BaseChatModel) -> Any:
    """Build one role's LangGraph agent via LangChain 1.0 create_agent."""
    tools = TOOLS_BY_ROLE[agent_role]
    return create_agent(
        model,
        tools=tools,
        system_prompt=SYSTEM_PROMPTS[agent_role],
        middleware=build_middleware(model, tools),
        name=f"{agent_role.value}-agent",
    )


def _last_message_content(result: object) -> str:
    """Extract the final AIMessage text from a create_agent result."""
    messages: Any = result.get("messages") if isinstance(result, dict) else None
    if not messages:
        return ""
    content: Any = getattr(messages[-1], "content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, dict) and isinstance(block.get("text"), str):
                parts.append(block["text"])
            elif isinstance(block, str):
                parts.append(block)
        return "".join(parts)
    return str(content)


def _parse_output(content: str) -> dict[str, object]:
    """Parse a JSON-object model response; {} for free-text responses."""
    try:
        data = json.loads(content)
    except (json.JSONDecodeError, ValueError):
        return {}
    if isinstance(data, dict):
        return {str(k): v for k, v in data.items()}
    return {}


class LangChainAgentRuntime:
    """AgentRuntimePort over per-role LangChain create_agent graphs."""

    def __init__(self, model: BaseChatModel, *, model_version: str) -> None:
        self.model_version = model_version
        self._agents: dict[AgentRole, Any] = {
            role: build_agent(role, model=model) for role in AgentRole
        }

    async def ping(self) -> bool:
        return bool(self._agents)

    async def run_step(
        self, *, task_id: str, agent_role: AgentRole, topic: str
    ) -> dict[str, object]:
        agent = self._agents[agent_role]
        prompt = (
            f"Task ID: {task_id}\n"
            f"Topic: {topic}\n\n"
            f"Perform the {agent_role.value} step for this research task. "
            "Respond with a JSON object containing a summary field."
        )
        started = time.monotonic()
        try:
            result = await agent.ainvoke({"messages": [{"role": "user", "content": prompt}]})
        except Exception as exc:
            record_agent_step(agent_role.value, "failed", time.monotonic() - started)
            logger.warning(
                "agent_step_failed task_id=%s agent_role=%s error_type=%s",
                task_id,
                agent_role.value,
                type(exc).__name__,
            )
            raise AgentExecutionError(
                f"{agent_role.value} agent step failed for task {task_id}"
            ) from exc
        record_agent_step(agent_role.value, "completed", time.monotonic() - started)

        content = _last_message_content(result)
        output: dict[str, object] = _parse_output(content)
        summary = output.get("summary")
        if not isinstance(summary, str) or not summary:
            output["summary"] = content[:1000] or STUB_SUMMARY
        output["agent_role"] = agent_role.value
        output["model_version"] = self.model_version
        return output

    async def aclose(self) -> None:
        # Graphs are stateless here (no checkpointer persistence): nothing
        # to flush. Real provider clients, when wired, close in composition.
        return None
