"""Unit tests: domain value objects + entities (pure, no I/O)."""

import pytest

from backend.domain.entities import AgentEvent, ReportSection, ResearchTask
from backend.domain.exceptions import ValidationError
from backend.domain.value_objects import (
    MAX_TOPIC_LENGTH,
    AgentRole,
    EventType,
    ReportSchema,
    TaskStatus,
    TopicHash,
    make_topic_snippet,
)


def test_topic_hash_is_deterministic_and_topic_sensitive() -> None:
    assert TopicHash.create("alpha topic") == TopicHash.create("alpha topic")
    assert TopicHash.create("alpha topic") != TopicHash.create("beta topic")
    assert len(TopicHash.create("alpha topic").value) == 64
    assert TopicHash.create("alpha topic").short()
    assert "alpha" not in TopicHash.create("alpha topic").value


@pytest.mark.parametrize("topic", ["", "   ", "\n\t"])
def test_topic_hash_rejects_empty_topics(topic: str) -> None:
    with pytest.raises(ValidationError):
        TopicHash.create(topic)


def test_topic_hash_rejects_oversized_topics() -> None:
    with pytest.raises(ValidationError):
        TopicHash.create("x" * (MAX_TOPIC_LENGTH + 1))


def test_topic_hash_rejects_malformed_digest() -> None:
    with pytest.raises(ValidationError):
        TopicHash("not-a-hash")


def test_make_topic_snippet_normalizes_and_truncates() -> None:
    assert make_topic_snippet("  hello \n\t  world  ") == "hello world"
    long_snippet = make_topic_snippet("word " * 100)
    assert len(long_snippet) <= 140
    assert long_snippet.endswith("…")


def test_agent_role_values_match_domain_model() -> None:
    assert [role.value for role in AgentRole] == [
        "search",
        "extract",
        "validate",
        "synthesize",
    ]
    assert AgentRole.from_str("extract") is AgentRole.EXTRACT


def test_task_status_values_match_domain_model() -> None:
    assert [s.value for s in TaskStatus] == ["pending", "running", "completed", "failed"]
    assert TaskStatus.from_str("running") is TaskStatus.RUNNING


def test_event_type_values_match_domain_model() -> None:
    assert [e.value for e in EventType] == [
        "started",
        "progress",
        "tool_call",
        "step_completed",
        "completed",
        "failed",
    ]


@pytest.mark.parametrize(
    "factory",
    [AgentRole.from_str, TaskStatus.from_str, EventType.from_str],
)
def test_enum_from_str_rejects_unknown_values(factory: object) -> None:
    with pytest.raises(ValidationError):
        factory("bogus")  # type: ignore[operator]
    with pytest.raises(ValidationError):
        factory(123)  # type: ignore[operator]


def test_report_schema_defaults_and_roundtrip() -> None:
    schema = ReportSchema()
    assert schema.version == "1.0"
    assert schema.sections == ("summary", "findings", "citations", "conclusion")
    assert ReportSchema.from_dict(schema.to_dict()) == schema


@pytest.mark.parametrize(
    "kwargs",
    [
        {"version": "  "},
        {"sections": ()},
        {"sections": ("summary", "summary")},
    ],
)
def test_report_schema_rejects_invalid_shapes(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ReportSchema(**kwargs)  # type: ignore[arg-type]


def test_report_schema_from_dict_rejects_bad_payloads() -> None:
    with pytest.raises(ValidationError):
        ReportSchema.from_dict({"version": 1, "sections": ["summary"]})
    with pytest.raises(ValidationError):
        ReportSchema.from_dict({"version": "1.0", "sections": "summary"})


def test_research_task_create_defaults_to_pending() -> None:
    task = ResearchTask.create("  Quantum   error correction ", model_version="m-1")
    assert task.status is TaskStatus.PENDING
    assert task.report_schema is None
    assert task.is_terminal is False
    assert task.topic_snippet == "Quantum error correction"
    assert task.topic_hash == TopicHash.create("  Quantum   error correction ")
    assert task.model_version == "m-1"
    assert task.created_at.tzinfo is not None


def test_research_task_create_rejects_empty_model_version() -> None:
    with pytest.raises(ValidationError):
        ResearchTask.create("a topic", model_version=" ")


def test_research_task_lifecycle_transitions() -> None:
    task = ResearchTask.create("a topic", model_version="m-1")
    with pytest.raises(ValidationError):
        task.mark_completed(ReportSchema())
    task.mark_running()
    assert task.status is TaskStatus.RUNNING
    with pytest.raises(ValidationError):
        task.mark_running()
    task.mark_completed(ReportSchema())
    assert task.status is TaskStatus.COMPLETED
    assert task.is_terminal is True
    with pytest.raises(ValidationError):
        task.mark_failed()


def test_research_task_mark_failed_from_pending_and_running() -> None:
    pending = ResearchTask.create("topic one", model_version="m-1")
    pending.mark_failed()
    assert pending.status is TaskStatus.FAILED
    running = ResearchTask.create("topic two", model_version="m-1")
    running.mark_running()
    running.mark_failed()
    assert running.status is TaskStatus.FAILED


def test_research_task_dict_roundtrip() -> None:
    task = ResearchTask.create("a topic", model_version="m-1", task_id="t-9")
    task.mark_running()
    task.mark_completed(ReportSchema(version="2.0", sections=("summary",)))
    restored = ResearchTask.from_dict(task.to_dict())
    assert restored == task
    assert restored.report_schema == ReportSchema(version="2.0", sections=("summary",))


def test_research_task_from_dict_rejects_bad_payloads() -> None:
    task = ResearchTask.create("a topic", model_version="m-1")
    good = task.to_dict()
    with pytest.raises(ValidationError):
        ResearchTask.from_dict({**good, "status": "bogus"})
    with pytest.raises(ValidationError):
        ResearchTask.from_dict({**good, "topic_hash": "short"})
    with pytest.raises(ValidationError):
        ResearchTask.from_dict({**good, "created_at": "not-a-date"})
    with pytest.raises(ValidationError):
        ResearchTask.from_dict({**good, "report_schema": "nope"})
    missing = dict(good)
    del missing["id"]
    with pytest.raises(ValidationError):
        ResearchTask.from_dict(missing)


def test_agent_event_create_copies_payload_and_roundtrips() -> None:
    payload: dict[str, object] = {"query_count": 3}
    event = AgentEvent.create("t-1", AgentRole.SEARCH, EventType.STARTED, payload)
    payload["query_count"] = 999
    assert event.payload == {"query_count": 3}
    assert AgentEvent.from_dict(event.to_dict()) == event


def test_agent_event_defaults_and_validation() -> None:
    event = AgentEvent.create("t-1", AgentRole.EXTRACT, EventType.PROGRESS)
    assert event.payload == {}
    with pytest.raises(ValidationError):
        AgentEvent.create(" ", AgentRole.SEARCH, EventType.STARTED)
    with pytest.raises(ValidationError):
        AgentEvent.from_dict({**event.to_dict(), "agent_role": "bogus"})
    with pytest.raises(ValidationError):
        AgentEvent.from_dict({**event.to_dict(), "payload": "nope"})


def test_report_section_roundtrip_and_validation() -> None:
    section = ReportSection(heading="Findings", body="Evidence…", citations=("https://x",))
    assert ReportSection.from_dict(section.to_dict()) == section
    bare = ReportSection.from_dict({"heading": "Summary", "body": "Text"})
    assert bare.citations == ()
    with pytest.raises(ValidationError):
        ReportSection(heading=" ", body="text")
    with pytest.raises(ValidationError):
        ReportSection.from_dict({"heading": "S", "body": "T", "citations": [1]})
