"""Run the staging binding check against the existing disposable CI database."""

from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from test_study_pass_postgres import URL, pg

pytestmark = pytest.mark.skipif(not URL, reason="disposable PostgreSQL URL not provided")


def test_staging_guard_accepts_real_disposable_postgresql_binding(pg):
    from app.staging import validate_binding

    checked_sessions, _, _ = pg
    url = checked_sessions.kw["bind"].url.update_query_dict({"connect_timeout": "5"})
    engine = create_engine(url)
    try:
        validate_binding(
            SimpleNamespace(engine=engine, SessionLocal=sessionmaker(bind=engine)),
            (url.host, url.port or 5432, "test_db", "test_user"),
            text,
        )
    finally:
        engine.dispose()


def test_rehearsal_seed_is_atomic_and_does_not_reset_used_fixture(pg):
    import bcrypt
    from sqlalchemy import select

    from app.billing_rehearsal_seed import EMAIL, _seed_fixture
    from app.models.models import GeneratedPractice, User, UserPractice
    from app.staging import StagingPreflightError

    sessions, _, _ = pg
    password = "synthetic-only postgres password"

    def hash_password(raw):
        return bcrypt.hashpw(raw.encode(), bcrypt.gensalt()).decode()

    def verify_password(raw, encoded):
        return bcrypt.checkpw(raw.encode(), encoded.encode())

    with sessions.begin() as db:
        created = _seed_fixture(db, password, hash_password, verify_password)
    with sessions.begin() as db:
        assert _seed_fixture(db, password, hash_password, verify_password) == created
        user = db.scalars(select(User)).one()
        practice = db.scalars(select(GeneratedPractice)).one()
        assert (user.id, practice.id) == created
        assert user.email == EMAIL and user.role == 'free'
        assert bcrypt.checkpw(password.encode(), user.hashed_password.encode())
        assert 'reading_full_test' in practice.content
        assert db.query(UserPractice).count() == 0
    with pytest.raises(StagingPreflightError), sessions.begin() as db:
        _seed_fixture(db, "different valid disposable password", hash_password, verify_password)
    with sessions.begin() as db:
        db.add(UserPractice(user_id=created[0], practice_id=created[1]))
    with pytest.raises(StagingPreflightError), sessions.begin() as db:
        _seed_fixture(db, password, hash_password, verify_password)
    with sessions() as db:
        assert db.query(User).count() == 1
        assert db.query(GeneratedPractice).count() == 1
        assert db.query(UserPractice).count() == 1
