"""Section 7.4 & Prompt 6: Map screening questions to approved `answers_bank` and `profile.yaml`
facts, flagging anything uncertain for human review (`confident: false`).
"""

from __future__ import annotations

from typing import List, Optional
from sqlmodel import Session, select

from app.llm import LLMError, llm
from app.llm.prompts import form_answers
from app.llm.prompts.form_answers import FormAnswersSchema, QuestionAnswerItem
from app.models import AnswerBank, utcnow
from app.resume.profile import MasterProfile, load_profile


def answer_screening_questions(
    session: Session,
    questions: List[str],
    profile: Optional[MasterProfile] = None,
    use_llm: bool = False,
) -> FormAnswersSchema:
    """Resolve screening questions against `answers_bank` and `profile.yaml`."""
    active_profile = profile or load_profile()
    bank_entries = list(
        session.exec(select(AnswerBank).where(AnswerBank.approved == True)).all()  # noqa: E712
    )

    if use_llm and questions:
        facts_lines = [
            f"Name: {active_profile.contact.name}",
            f"Email: {active_profile.contact.email}",
            f"Phone: {active_profile.contact.phone}",
            f"Location: {active_profile.contact.location}",
            f"Notice period: {active_profile.notice_period}",
            f"Work authorization: {active_profile.work_authorization}",
            f"Minimum salary: {active_profile.minimum_salary} {active_profile.salary_currency}",
            f"Visa needs: {active_profile.visa_needs}",
        ]
        for s in active_profile.skills:
            if s.years is not None:
                facts_lines.append(f"Skill {s.name}: {s.years} years")
        for b in bank_entries:
            facts_lines.append(f"Approved Q/A [{b.question_pattern}]: {b.answer}")

        try:
            prompt = form_answers.build_prompt("\n".join(facts_lines), questions)
            return llm(
                prompt,
                schema=FormAnswersSchema,
                task="form_answers",
                system_prompt=form_answers.SYSTEM_PROMPT,
            )
        except LLMError:
            pass

    items: List[QuestionAnswerItem] = []
    for q in questions:
        q_low = q.lower()
        matched_item: Optional[QuestionAnswerItem] = None

        # 1. Check approved answers_bank patterns first
        for entry in bank_entries:
            if entry.question_pattern.lower() in q_low:
                entry.last_used = utcnow()
                session.add(entry)
                matched_item = QuestionAnswerItem(
                    question=q,
                    answer=entry.answer,
                    confident=True,
                    source_field=f"answers_bank.{entry.question_pattern}",
                )
                break

        # 2. Check standard MasterProfile fields
        if matched_item is None:
            if "notice" in q_low:
                matched_item = QuestionAnswerItem(
                    question=q,
                    answer=active_profile.notice_period,
                    confident=True,
                    source_field="profile.notice_period",
                )
            elif "authorization" in q_low or "legally authorized" in q_low:
                matched_item = QuestionAnswerItem(
                    question=q,
                    answer=active_profile.work_authorization,
                    confident=True,
                    source_field="profile.work_authorization",
                )
            elif "visa" in q_low or "sponsorship" in q_low:
                matched_item = QuestionAnswerItem(
                    question=q,
                    answer=active_profile.visa_needs,
                    confident=True,
                    source_field="profile.visa_needs",
                )
            elif "linkedin" in q_low and active_profile.contact.linkedin:
                matched_item = QuestionAnswerItem(
                    question=q,
                    answer=active_profile.contact.linkedin,
                    confident=True,
                    source_field="profile.contact.linkedin",
                )
            elif "github" in q_low and active_profile.contact.github:
                matched_item = QuestionAnswerItem(
                    question=q,
                    answer=active_profile.contact.github,
                    confident=True,
                    source_field="profile.contact.github",
                )
            else:
                for skill in active_profile.skills:
                    if skill.name.lower() in q_low and "year" in q_low and skill.years is not None:
                        matched_item = QuestionAnswerItem(
                            question=q,
                            answer=str(int(skill.years)),
                            confident=True,
                            source_field=f"profile.skills.{skill.name}",
                        )
                        break

        # 3. Uncertain -> flag for human review
        if matched_item is None:
            matched_item = QuestionAnswerItem(
                question=q,
                answer="NEEDS_HUMAN_REVIEW",
                confident=False,
                source_field="none",
            )

        items.append(matched_item)

    session.commit()
    return FormAnswersSchema(answers=items)

