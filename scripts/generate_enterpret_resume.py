import sys
from app.models import Job
from app.resume.tailor import tailor_resume_and_cover_note
from app.db import get_session

with get_session() as session:
    job = session.get(Job, 3055)
    print("Found job in DB:", job.title, job.company)
    resume, cover = tailor_resume_and_cover_note(session, job)
    print("Tailored resume successfully generated!")
    print("PDF Path:", resume.file_path_pdf)
    print("ATS Score:", resume.ats_score)
