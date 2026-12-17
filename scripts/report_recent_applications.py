import sys
sys.stdout.reconfigure(encoding="utf-8")
from datetime import datetime, timezone, timedelta
from sqlmodel import Session, select
from app.db import get_engine
from app.models import Application, Job, ApplicationStatus

IST = timezone(timedelta(hours=5, minutes=30))

def main():
    engine = get_engine()
    with Session(engine) as session:
        apps = session.exec(select(Application).where(Application.status != ApplicationStatus.PREPARED)).all()
        print(f"TOTAL SUBMITTED APPLICATIONS IN DB: {len(apps)}")
        
        source_counts = {}
        method_counts = {}
        today_apps = []
        recent_24h_apps = []
        today_date = datetime.now(IST).date()
        cutoff_24h = datetime.now(timezone.utc) - timedelta(hours=24)
        
        for a in apps:
            job = session.get(Job, a.job_id)
            src = job.source if job else "unknown"
            source_counts[src] = source_counts.get(src, 0) + 1
            m = str(a.method.value if hasattr(a.method, "value") else a.method)
            method_counts[m] = method_counts.get(m, 0) + 1
            
            app_time = a.applied_at
            if app_time:
                if app_time.tzinfo is None:
                    app_time = app_time.replace(tzinfo=timezone.utc)
                if app_time >= cutoff_24h:
                    recent_24h_apps.append((a, job, app_time.astimezone(IST)))
                if app_time.astimezone(IST).date() == today_date:
                    today_apps.append((a, job, app_time.astimezone(IST)))

        print("\nBREAKDOWN BY SOURCE:")
        for k, v in sorted(source_counts.items(), key=lambda x: x[1], reverse=True):
            print(f"  • {k.upper()}: {v} applications")

        print("\nBREAKDOWN BY APPLICATION METHOD:")
        for k, v in sorted(method_counts.items(), key=lambda x: x[1], reverse=True):
            print(f"  • {k.upper()}: {v} applications")
            
        print(f"\nAPPLICATIONS SUBMITTED IN PAST 24 HOURS: {len(recent_24h_apps)}")
        print(f"APPLICATIONS SUBMITTED TODAY ({today_date}): {len(today_apps)}")
        
        recent_24h_apps.sort(key=lambda x: x[2], reverse=True)
        print("\n--- DETAILED LIST OF RECENT APPLICATIONS (LATEST FIRST) ---")
        for idx, (a, j, t) in enumerate(recent_24h_apps, 1):
            comp = j.company if j else "Unknown"
            title = j.title if j else "Unknown"
            src = j.source.upper() if j else "UNKNOWN"
            meth = a.method.value if hasattr(a.method, "value") else a.method
            time_str = t.strftime("%d-%b %I:%M %p IST")
            print(f"{idx:2d}. [{time_str}] [{src} | {meth}] {comp} — {title}")

if __name__ == "__main__":
    main()

