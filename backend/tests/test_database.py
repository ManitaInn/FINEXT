from app.database import create_database_engine


def test_create_database_engine_falls_back_to_sqlite_when_remote_db_is_unreachable():
    bad_url = "postgresql://postgres:secret@db.example.invalid:5432/postgres"

    engine = create_database_engine(bad_url)

    assert str(engine.url).startswith("sqlite")
