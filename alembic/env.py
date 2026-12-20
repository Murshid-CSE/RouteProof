"""Use the application's DATABASE_URL, including the local SQLite fallback."""

from alembic import context
from routeproof.db import Base, database_url, make_engine


def run() -> None:
    if context.is_offline_mode():
        context.configure(
            url=database_url(), target_metadata=Base.metadata, literal_binds=True
        )
        with context.begin_transaction():
            context.run_migrations()
        return

    engine = make_engine()
    try:
        with engine.connect() as conn:
            context.configure(connection=conn, target_metadata=Base.metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


run()
