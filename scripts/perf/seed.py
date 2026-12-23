"""Seed an ISOLATED database with a realistic heavy user for performance tests.

Refuses to run unless DATABASE_URL's database name contains "perf" (never touches real data).
Usage (from backend/):  DATABASE_URL=postgresql+psycopg://...:55432/lifeos_perf .venv/Scripts/python ../scripts/perf/seed.py
Creates perf@example.com / Secret123 (heavy user) and 20 light users.
"""

import os
import random
import sys
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

sys.path.insert(0, ".")
url = os.environ.get("DATABASE_URL", "")
if "perf" not in url.rsplit("/", 1)[-1]:
    sys.exit("Refusing to seed: DATABASE_URL must point to a database whose name contains 'perf'.")

from sqlalchemy import text  # noqa: E402

from app.core.security import hash_password  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.models import (  # noqa: E402
    CalendarEvent,
    Document,
    DocumentText,
    KnowledgeChunk,
    Note,
    PracticeRecord,
    Project,
    Reminder,
    Skill,
    StudySession,
    Task,
    Transaction,
    User,
    UserPreferences,
    UserSettings,
)
from app.utils.text import chunk_text  # noqa: E402

random.seed(42)
WORDS = (
    "project report meeting budget python sql data pipeline review design client invoice travel "
    "grocery health workout learning cloud deploy deadline research article interview resume plan "
    "family birthday rent insurance tax garden recipe book course practice algorithm database kubernetes"
).split()


def sentence(n: int = 8) -> str:
    return " ".join(random.choice(WORDS) for _ in range(n)).capitalize()


def main() -> None:
    db = SessionLocal()
    db.execute(text("TRUNCATE users CASCADE"))
    db.commit()
    pw = hash_password("Secret123")
    today = date.today()
    now = datetime.now(UTC)

    def make_user(email: str, tz: str = "Asia/Kolkata") -> User:
        u = User(email=email, password_hash=pw, full_name="Perf User")
        u.preferences = UserPreferences(timezone=tz, default_currency="INR")
        u.settings = UserSettings(privacy_ai_use_personal_data=False)
        db.add(u)
        db.flush()
        return u

    heavy = make_user("perf@example.com")
    users = [heavy] + [make_user(f"light{i}@example.com") for i in range(20)]

    for u in users:
        heavy_user = u is heavy
        n_tasks, n_notes, n_tx = (3000, 1000, 2500) if heavy_user else (60, 20, 40)
        projects = [Project(user_id=u.id, name=f"Project {i}", deadline=today + timedelta(days=i * 7)) for i in range(15 if heavy_user else 2)]
        db.add_all(projects)
        db.flush()
        for i in range(n_tasks):
            done = random.random() < 0.55
            due = today + timedelta(days=random.randint(-60, 60)) if random.random() < 0.8 else None
            db.add(
                Task(
                    user_id=u.id,
                    title=sentence(5),
                    description=sentence(20) if random.random() < 0.5 else None,
                    priority=random.choice(["low", "medium", "high"]),
                    status="completed" if done else random.choice(["not_started", "in_progress"]),
                    completed_at=now - timedelta(days=random.randint(0, 60)) if done else None,
                    due_date=due,
                    tags=random.sample(WORDS, 2),
                    project_id=random.choice(projects).id if random.random() < 0.4 else None,
                )
            )
        for i in range(n_notes):
            body = "\n\n".join(sentence(30) for _ in range(random.randint(2, 12)))
            n = Note(user_id=u.id, title=sentence(4), content=body, folder=random.choice([None, "Work", "Personal", "Ideas"]), tags=random.sample(WORDS, 2))
            db.add(n)
            db.flush()
            for j, piece in enumerate(chunk_text(f"{n.title}\n\n{body}")):
                db.add(KnowledgeChunk(user_id=u.id, source_type="note", source_id=n.id, chunk_index=j, title=n.title, content=piece))
        for i in range(n_tx):
            db.add(
                Transaction(
                    user_id=u.id,
                    kind="income" if random.random() < 0.08 else "expense",
                    description=sentence(3),
                    amount=Decimal(random.randint(50, 50000)) / 10,
                    currency="INR",
                    category=random.choice(["food", "travel", "shopping", "bills", "education", "entertainment", "healthcare", "other"]),
                    spent_on=today - timedelta(days=random.randint(0, 365)),
                )
            )
        if heavy_user:
            for i in range(300):
                start = now + timedelta(days=random.randint(-90, 90), hours=random.randint(0, 12))
                rec = {"freq": "weekly", "interval": 1, "weekdays": [], "until": None} if i < 25 else None
                db.add(CalendarEvent(user_id=u.id, title=sentence(3), start_at=start, end_at=start + timedelta(hours=1), timezone="Asia/Kolkata", recurrence=rec, reminder_minutes=15 if i % 5 == 0 else None))
            for i in range(200):
                db.add(Reminder(user_id=u.id, title=sentence(4), remind_at=now + timedelta(hours=random.randint(-500, 500)), notified_at=now if random.random() < 0.5 else None))
            skills = [Skill(user_id=u.id, name=w.capitalize(), current_level=random.randint(0, 6), target_level=8) for w in WORDS[:12]]
            db.add_all(skills)
            db.flush()
            for i in range(400):
                done = random.random() < 0.7
                db.add(StudySession(user_id=u.id, title=sentence(3), skill_id=random.choice(skills).id, scheduled_at=now + timedelta(days=random.randint(-60, 30)), duration_minutes=45, actual_minutes=40 if done else None, completed_at=now - timedelta(days=random.randint(0, 60)) if done else None))
            for i in range(500):
                db.add(PracticeRecord(user_id=u.id, title=sentence(4), skill_id=random.choice(skills).id, practiced_on=today - timedelta(days=random.randint(0, 120)), difficulty=random.choice(["easy", "medium", "hard"])))
            # 40 documents with extracted text and chunks (files themselves are not needed for these tests)
            for i in range(40):
                content = "\n\n".join(sentence(40) for _ in range(150))
                d = Document(user_id=u.id, title=f"Document {i} {sentence(2)}", original_filename=f"doc{i}.txt", extension="txt", content_type="text/plain", size_bytes=len(content), sha256="0" * 64, storage_key=f"perf/{uuid.uuid4()}", text_status="ready", text_chars=len(content))
                db.add(d)
                db.flush()
                db.add(DocumentText(document_id=d.id, user_id=u.id, content=content))
                for j, piece in enumerate(chunk_text(content)):
                    db.add(KnowledgeChunk(user_id=u.id, source_type="document", source_id=d.id, chunk_index=j, title=d.title, content=piece))
        db.commit()
    db.execute(text("ANALYZE"))
    db.commit()
    counts = {t: db.scalar(text(f"select count(*) from {t}")) for t in ("users", "tasks", "notes", "knowledge_chunks", "transactions", "events", "documents")}
    print("seeded:", counts)


if __name__ == "__main__":
    main()
