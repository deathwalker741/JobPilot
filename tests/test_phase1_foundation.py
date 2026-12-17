"""Phase 1 tests: Repo structure, config, SQLModel DB models, LLM wrapper & fallback, and prompts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional
from unittest.mock import MagicMock, patch

import httpx
import pytest
from pydantic import BaseModel
from sqlmodel import Session, select

from app.config import settings
from app.db import get_engine, init_db
from app.llm import LLMError, llm
from app.llm.prompts import (
    cover_note,
    email_classify,
    fit_judge,
    followup_draft,
    form_answers,
    job_extract,
    profile_extract,
    tailor_plan,
)
from app.main import app, health_check
from app.models import (
    AnswerBank,
    Application,
    ApplicationMethod,
    ApplicationStatus,
    CoverNote,
    Event,
    Job,
    JobScore,
    JobStatus,
    LLMCache,
    Message,
    MessageClassification,
    Resume,
    RunLog,
)


@pytest.fixture()
def memory_session() -> Session:
    """Provide an isolated in-memory SQLite session with all tables created."""
    test_engine = get_engine("sqlite:///:memory:")
    init_db(test_engine)
    with Session(test_engine) as session:
        yield session


def test_repo_ground_rules_files_exist() -> None:
    """Verify CLAUDE.md, .gitignore, .env.example, and pyproject.toml exist and have key rules."""
    root = Path(__file__).resolve().parent.parent
    claude_md = (root / "CLAUDE.md").read_text(encoding="utf-8")
    assert "Truthful tailoring only" in claude_md
    assert "Human in the loop for submission" in claude_md
    assert "Guardrail validator" in claude_md or "guardrail validator" in claude_md

    gitignore = (root / ".gitignore").read_text(encoding="utf-8")
    for secret_entry in ("data/", ".env", "credentials.json", "token.json"):
        assert secret_entry in gitignore


def test_health_endpoint() -> None:
    """Verify FastAPI app routes are registered and /health returns status ok."""
    routes = {getattr(r, "path", None) for r in app.routes}
    assert "/health" in routes
    result = health_check()
    assert result == {"status": "ok", "service": "jobpilot"}


def test_all_nine_database_models_crud(memory_session: Session) -> None:
    """Verify all 9 SQLModel tables from Section 6 can be created, linked, and queried."""
    # 1. jobs
    job = Job(
        source="greenhouse",
        source_id="gh-101",
        url="https://boards.greenhouse.io/acme/jobs/101",
        apply_url="https://boards.greenhouse.io/acme/jobs/101#app",
        title="Senior Python Engineer",
        company="Acme Corp",
        location="Bengaluru",
        remote_type="hybrid",
        salary_min=2500000.0,
        salary_max=3500000.0,
        salary_currency="INR",
        description_text="Build FastAPI and SQLite systems.",
        hash="hash-acme-101",
        status=JobStatus.SHORTLISTED,
    )
    memory_session.add(job)
    memory_session.commit()
    memory_session.refresh(job)
    assert job.id is not None

    # 2. job_scores
    score = JobScore(
        job_id=job.id,
        embedding_score=88.0,
        keyword_score=80.0,
        rules_score=90.0,
        llm_score=85.0,
        final_score=85.8,
        matched_skills=["Python", "FastAPI", "SQLite"],
        missing_skills=["Kubernetes"],
        rationale="Strong backend match",
    )
    memory_session.add(score)

    # 3. resumes
    resume = Resume(
        job_id=job.id,
        version=1,
        file_path_pdf="data/generated/Aarav_Sharma_Acme_Senior_Python_Engineer.pdf",
        file_path_docx="data/generated/Aarav_Sharma_Acme_Senior_Python_Engineer.docx",
        keywords_used=["Python", "FastAPI"],
        ats_score=92.5,
        diff_vs_master={"summary_changed": True},
        approved=True,
    )
    memory_session.add(resume)
    memory_session.commit()
    memory_session.refresh(resume)
    assert resume.id is not None

    # 4. cover_notes
    note = CoverNote(
        job_id=job.id,
        text="Hi Acme team, I have 4 years of Python experience...",
        approved=True,
    )
    memory_session.add(note)

    # 5. applications
    application = Application(
        job_id=job.id,
        resume_id=resume.id,
        method=ApplicationMethod.PORTAL,
        status=ApplicationStatus.APPLIED,
        notes="Submitted via Greenhouse portal",
    )
    memory_session.add(application)
    memory_session.commit()
    memory_session.refresh(application)
    assert application.id is not None

    # 6. messages
    msg = Message(
        application_id=application.id,
        direction="inbound",
        sender="recruiting@acme.com",
        subject="Application received",
        snippet="Thanks for applying to Acme Corp",
        classification=MessageClassification.ACKNOWLEDGEMENT,
        gmail_message_id="gmail-msg-001",
    )
    memory_session.add(msg)

    # 7. events
    event = Event(
        application_id=application.id,
        type="status_change",
        detail="Status changed from prepared to applied",
    )
    memory_session.add(event)

    # 8. answers_bank
    answer = AnswerBank(
        question_pattern="notice period",
        answer="30 days",
        approved=True,
    )
    memory_session.add(answer)

    # 9. runs
    run_log = RunLog(
        step="ingest",
        counts={"fetched": 10, "new": 8, "deduped": 2},
        errors=[],
    )
    memory_session.add(run_log)
    memory_session.commit()

    # Verify round-trip queries
    assert memory_session.exec(select(Job)).one().company == "Acme Corp"
    assert memory_session.exec(select(JobScore)).one().final_score == pytest.approx(85.8)
    assert memory_session.exec(select(Resume)).one().approved is True
    assert memory_session.exec(select(CoverNote)).one().approved is True
    assert memory_session.exec(select(Application)).one().status == ApplicationStatus.APPLIED
    assert (
        memory_session.exec(select(Message)).one().classification
        == MessageClassification.ACKNOWLEDGEMENT
    )
    assert memory_session.exec(select(Event)).one().type == "status_change"
    assert memory_session.exec(select(AnswerBank)).one().answer == "30 days"
    assert memory_session.exec(select(RunLog)).one().counts["new"] == 8


class SampleGreetingSchema(BaseModel):
    provider_used: str
    greeting: str


def test_sample_llm_call_works_on_at_least_two_providers(
    memory_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Acceptance test: a sample LLM call works on at least two providers (Ollama and Gemini/Groq)
    and verifies automatic fallback and SQLite caching.
    """
    monkeypatch.setattr(settings, "gemini_api_key", "test-gemini-key")
    monkeypatch.setattr(settings, "groq_api_key", "test-groq-key")

    # 1. Test Provider A: Ollama (simulated HTTP response from local Ollama endpoint)
    ollama_mock_resp = MagicMock()
    ollama_mock_resp.raise_for_status.return_value = None
    ollama_mock_resp.json.return_value = {
        "response": json.dumps({"provider_used": "ollama", "greeting": "Hello from Ollama"})
    }

    with patch("app.llm.client.httpx.Client.post", return_value=ollama_mock_resp) as mock_post:
        res_ollama = llm(
            "Say hello from Ollama",
            schema=SampleGreetingSchema,
            task="test_provider_ollama",
            providers=["ollama"],
            use_cache=False,
            db_session=memory_session,
        )
        assert res_ollama.provider_used == "ollama"
        assert res_ollama.greeting == "Hello from Ollama"
        assert mock_post.called

    # 2. Test Provider B: Gemini (simulated HTTP response from Google Gemini endpoint)
    gemini_mock_resp = MagicMock()
    gemini_mock_resp.raise_for_status.return_value = None
    gemini_mock_resp.json.return_value = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {
                            "text": json.dumps(
                                {"provider_used": "gemini", "greeting": "Hello from Gemini"}
                            )
                        }
                    ]
                }
            }
        ]
    }

    with patch("app.llm.client.httpx.Client.post", return_value=gemini_mock_resp) as mock_post:
        res_gemini = llm(
            "Say hello from Gemini",
            schema=SampleGreetingSchema,
            task="test_provider_gemini",
            providers=["gemini"],
            use_cache=False,
            db_session=memory_session,
        )
        assert res_gemini.provider_used == "gemini"
        assert res_gemini.greeting == "Hello from Gemini"
        assert mock_post.called

    # 3. Test Provider C: Groq (simulated HTTP response from Groq OpenAI-compatible endpoint)
    groq_mock_resp = MagicMock()
    groq_mock_resp.raise_for_status.return_value = None
    groq_mock_resp.json.return_value = {
        "choices": [
            {
                "message": {
                    "content": json.dumps(
                        {"provider_used": "groq", "greeting": "Hello from Groq"}
                    )
                }
            }
        ]
    }

    with patch("app.llm.client.httpx.Client.post", return_value=groq_mock_resp) as mock_post:
        res_groq = llm(
            "Say hello from Groq",
            schema=SampleGreetingSchema,
            task="test_provider_groq",
            providers=["groq"],
            use_cache=False,
            db_session=memory_session,
        )
        assert res_groq.provider_used == "groq"
        assert res_groq.greeting == "Hello from Groq"
        assert mock_post.called

    # 4. Test Fallback Chain (Ollama fails -> falls back to Gemini automatically + caches in SQLite)
    def side_effect_fallback(url: str, *args: object, **kwargs: object) -> MagicMock:
        if "11434" in url:
            raise ConnectionError("Ollama local server not running")
        return gemini_mock_resp

    with patch("app.llm.client.httpx.Client.post", side_effect=side_effect_fallback):
        res_fallback = llm(
            "Test fallback from Ollama to Gemini",
            schema=SampleGreetingSchema,
            task="test_fallback",
            providers=["ollama", "gemini"],
            use_cache=True,
            max_retries=1,
            db_session=memory_session,
        )
        assert res_fallback.provider_used == "gemini"

    # Verify response was cached in SQLite `llm_cache`
    cached_entries = memory_session.exec(select(LLMCache)).all()
    assert len(cached_entries) == 1
    assert cached_entries[0].provider == "gemini"


def test_llm_invalid_json_retry(memory_session: Session) -> None:
    """Verify that invalid JSON on attempt 1 triggers a retry and succeeds on attempt 2."""
    bad_resp = MagicMock()
    bad_resp.raise_for_status.return_value = None
    bad_resp.json.return_value = {"response": "not valid json at all"}

    good_resp = MagicMock()
    good_resp.raise_for_status.return_value = None
    good_resp.json.return_value = {
        "response": '```json\n{"provider_used": "ollama", "greeting": "Fixed JSON"}\n```'
    }

    with patch("app.llm.client.httpx.Client.post", side_effect=[bad_resp, good_resp]):
        result = llm(
            "Return greeting JSON",
            schema=SampleGreetingSchema,
            task="test_retry",
            providers=["ollama"],
            use_cache=False,
            max_retries=2,
            db_session=memory_session,
        )
        assert result.greeting == "Fixed JSON"


@pytest.mark.parametrize(
    ("module", "schema_cls", "builder_args"),
    [
        (profile_extract, profile_extract.ProfileExtractSchema, ("Sample resume text",)),
        (job_extract, job_extract.JobExtractSchema, ("Sample job description",)),
        (fit_judge, fit_judge.FitJudgeSchema, ("Profile text", "Job text")),
        (tailor_plan, tailor_plan.TailorPlanSchema, ("Profile yaml", "Job desc")),
        (
            cover_note,
            cover_note.CoverNoteSchema,
            ("Profile summary", "Acme", "Engineer", "Job desc"),
        ),
        (
            form_answers,
            form_answers.FormAnswersSchema,
            ("Notice: 30d", ["What is your notice period?"]),
        ),
        (
            email_classify,
            email_classify.EmailClassifySchema,
            ("hr@acme.com", "Interview", "Let's meet"),
        ),
        (
            followup_draft,
            followup_draft.FollowupDraftSchema,
            ("Aarav", "Acme", "Engineer", "2026-10-25", "Python"),
        ),
    ],
)
def test_all_eight_prompts_have_valid_schemas_and_two_examples(
    module: object,
    schema_cls: type[BaseModel],
    builder_args: tuple[object, ...],
    memory_session: Session,
) -> None:
    """Section 10 requirement: Each of the 8 prompt files includes its JSON schema,
    2 examples, and a unit test with fixed inputs.
    """
    examples = getattr(module, "EXAMPLES")
    assert len(examples) == 2, f"{module} must have exactly 2 examples"

    # Validate both examples against the prompt's Pydantic JSON schema
    for example in examples:
        validated = schema_cls.model_validate(example["output"])
        assert isinstance(validated, schema_cls)

    # Test build_prompt with fixed inputs through the LLM wrapper using example[0]'s output
    build_prompt_fn = getattr(module, "build_prompt")
    prompt_text = build_prompt_fn(*builder_args)
    assert isinstance(prompt_text, str) and len(prompt_text) > 10

    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    mock_resp.json.return_value = {"response": json.dumps(examples[0]["output"])}

    with patch("app.llm.client.httpx.Client.post", return_value=mock_resp):
        parsed = llm(
            prompt_text,
            schema=schema_cls,
            task=f"unit_test_{schema_cls.__name__}",
            system_prompt=getattr(module, "SYSTEM_PROMPT"),
            providers=["ollama"],
            use_cache=False,
            db_session=memory_session,
        )
        assert isinstance(parsed, schema_cls)

