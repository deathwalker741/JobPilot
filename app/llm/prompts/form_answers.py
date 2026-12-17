"""Prompt 6: form_answers — maps screening questions to approved answers or flags for review."""

from __future__ import annotations

from typing import List
from pydantic import BaseModel, Field


class QuestionAnswerItem(BaseModel):
    question: str
    answer: str
    confident: bool = Field(description="False if unsure or requires human review")
    source_field: str = Field(default="", description="Which profile/answers_bank entry backed this answer")


class FormAnswersSchema(BaseModel):
    answers: List[QuestionAnswerItem] = Field(default_factory=list)


SYSTEM_PROMPT = (
    "Map job application screening questions to the candidate's approved answers_bank and "
    "profile facts. If an answer is not clearly supported by the provided facts, set "
    "`confident: false` and flag it for human review instead of guessing."
)

EXAMPLES = [
    {
        "input": {
            "facts": "Notice period: 30 days. Work authorization: Authorized in India. Python: 4 years.",
            "questions": [
                "What is your notice period?",
                "How many years of Python experience do you have?",
                "Do you hold an active US TS/SCI security clearance?",
            ],
        },
        "output": FormAnswersSchema(
            answers=[
                QuestionAnswerItem(
                    question="What is your notice period?",
                    answer="30 days",
                    confident=True,
                    source_field="profile.notice_period",
                ),
                QuestionAnswerItem(
                    question="How many years of Python experience do you have?",
                    answer="4",
                    confident=True,
                    source_field="profile.skills.Python",
                ),
                QuestionAnswerItem(
                    question="Do you hold an active US TS/SCI security clearance?",
                    answer="NEEDS_HUMAN_REVIEW",
                    confident=False,
                    source_field="none",
                ),
            ]
        ).model_dump(),
    },
    {
        "input": {
            "facts": "Location: Bengaluru. Willing to relocate: Yes. Expected CTC: 25 LPA.",
            "questions": ["Are you open to relocating?", "What is your expected compensation?"],
        },
        "output": FormAnswersSchema(
            answers=[
                QuestionAnswerItem(
                    question="Are you open to relocating?",
                    answer="Yes",
                    confident=True,
                    source_field="answers_bank.relocation",
                ),
                QuestionAnswerItem(
                    question="What is your expected compensation?",
                    answer="25 LPA",
                    confident=True,
                    source_field="profile.minimum_salary",
                ),
            ]
        ).model_dump(),
    },
]


def build_prompt(facts_and_bank: str, questions: List[str]) -> str:
    q_list = "\n".join(f"- {q}" for q in questions)
    return (
        "Answer the following application screening questions using ONLY the approved "
        "facts and answer bank below. Flag anything uncertain with `confident: false`.\n\n"
        f"FACTS & ANSWERS BANK:\n{facts_and_bank}\n\n"
        f"QUESTIONS:\n{q_list}"
    )

