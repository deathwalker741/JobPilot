import sys
sys.stdout.reconfigure(encoding="utf-8")
from sqlmodel import Session, select
from app.db import get_engine
from app.models import Job

engine = get_engine()
with Session(engine) as session:
    sample_jobs = session.exec(select(Job).where(Job.company.in_(['Target', 'Smartcoin', 'Rentomojo', 'PayU', 'Zoca Cafe', 'sbt', 'ION']))).all()
    for j in sample_jobs:
        print("="*60)
        print(f"Company: {j.company} | Title: {j.title}")
        print(f"URL: {j.url}")
        print(f"Status: {j.status}")

