"""Explicit fixture for the same-origin rehearsal; never a route or startup hook."""
import getpass
import json
import sys
import warnings

from app.staging import StagingPreflightError

EMAIL = "billing-rehearsal@example.invalid"
USERNAME = "billing-rehearsal"
TOPIC = "Original delivery fixture"


def original_reading_exam():
    sections = []
    for number in range(1, 4):
        facts = [f"Station {i + 1} stores parcel{i + 1}." for i in range(10)]
        items = [{"text": f"Station {i + 1} stores ____.", "answer": f"parcel{i + 1}"}
                 for i in range(10)]
        sections.append({
            "section_number": number, "question_count": 10,
            "meta": {"topic": f"Original station tour {number}"},
            "passage": {"title": f"Station tour {number}", "content": " ".join(facts)},
            "questions": {"groups": [{"type": "sentence_completion", "items": items}]},
        })
    return {"meta": {"module": "reading_full_test", "topic": TOPIC,
                     "total_questions": 30, "time_limit_minutes": 60, "version": "v1"},
            "sections": sections}


def _seed_fixture(db, password, hash_password, verify_password):
    """Run inside a guarded, dedicated fixture transaction. No reset path."""
    from sqlalchemy import text
    from app.models.models import CheckoutOrder, GeneratedPractice, StudyPassGrant, User, UserPractice

    if not 20 <= len(password.encode("utf-8")) <= 72:
        raise StagingPreflightError("Use a disposable password of 20 to 72 UTF-8 bytes")
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(1500240019)"))
    if any(db.query(model).first() is not None for model in (CheckoutOrder, StudyPassGrant, UserPractice)):
        raise StagingPreflightError("Rehearsal already has learner activity; do not reseed it")

    learners = db.query(User).limit(2).all()
    mocks = db.query(GeneratedPractice).limit(2).all()
    if not learners and not mocks:
        user = User(email=EMAIL, username=USERNAME, full_name="Synthetic checkout learner",
                    hashed_password=hash_password(password), role="free", preferred_language="en")
        mock = GeneratedPractice(skill="reading", topic=TOPIC, is_validated=True,
                                 content=json.dumps(original_reading_exam()))
        db.add_all([user, mock])
        db.flush()
        return user.id, mock.id

    if len(learners) == 1 and len(mocks) == 1:
        user, mock = learners[0], mocks[0]
        if (user.email == EMAIL and user.username == USERNAME and user.role == "free"
                and user.password_changed_at is None
                and mock.skill == "reading" and mock.topic == TOPIC and mock.is_validated
                and json.loads(mock.content) == original_reading_exam()
                and verify_password(password, user.hashed_password)):
            return user.id, mock.id

    raise StagingPreflightError("Database is not the exact unused rehearsal fixture; no changes made")


def main():
    from app.same_origin_sandbox import _create_app

    if len(sys.argv) != 1 or not sys.stdin.isatty() or not sys.stderr.isatty():
        raise StagingPreflightError("Rehearsal seed needs a private interactive terminal and no arguments")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            password = getpass.getpass("Disposable rehearsal learner password: ")
            repeated = getpass.getpass("Repeat disposable password: ")
        if password != repeated or not 20 <= len(password.encode("utf-8")) <= 72:
            raise StagingPreflightError("Supply the same disposable password of 20 to 72 UTF-8 bytes")
        _create_app(seed_only=True)
        from app.database import SessionLocal
        from app.services.auth import get_password_hash, verify_password

        with SessionLocal.begin() as db:
            _seed_fixture(db, password, get_password_hash, verify_password)
    except StagingPreflightError:
        raise
    except Exception:
        raise StagingPreflightError("Rehearsal seed failed; no fixture data committed") from None
    print(f"Unused rehearsal learner and Reading mock are ready. Sign-in email: {EMAIL}")


if __name__ == "__main__":
    main()
