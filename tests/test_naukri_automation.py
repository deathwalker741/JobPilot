"""Unit tests for Naukri.com automation, chatbot Q&A parsing, and route dispatching.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient

from app.main import app
from app.web.automation_manager import automation_runner


def test_naukri_automation_dispatch() -> None:
    with patch.object(automation_runner, "start") as mock_start:
        client = TestClient(app)
        resp = client.post(
            "/api/automation/start",
            data={
                "ai_mode": "without_ai",
                "supervision": "true",
                "naukri_apply": "true",
                "max_jobs": "25",
            },
        )
        assert resp.status_code == 200
        mock_start.assert_called_once()
        kwargs = mock_start.call_args[1]
        assert kwargs["naukri_apply"] is True
        assert kwargs["max_jobs"] == 25


def test_naukri_jobposting_format() -> None:
    from app.sources.naukri import NAUKRI_SEARCH_URLS
    assert len(NAUKRI_SEARCH_URLS) >= 15
    assert any("associate-consultant" in u for u in NAUKRI_SEARCH_URLS)
    assert any("recommendedjobs" in u for u in NAUKRI_SEARCH_URLS)


def test_naukri_chatbot_ctc_answers() -> None:
    from app.apply.naukri_bot import _answer_naukri_chatbot_drawer
    # Verify mock drawer with no elements exits cleanly
    mock_page = MagicMock()
    mock_page.locator.return_value.first.count.return_value = 0
    answers = _answer_naukri_chatbot_drawer(mock_page, "data/master/Sample_Resume.pdf")
    assert answers == []

