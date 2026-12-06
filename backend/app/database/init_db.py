"""Database schema initialization helper."""

from backend.app.database.session import Base, SessionLocal, engine
from backend.app.models import (  # noqa: F401 - register models on Base.metadata
    AuditLog,
    BatchJob,
    Conversation,
    PolicyRule,
    SystemConfig,
    Violation,
)
from backend.app.services.sample_loader import (
    load_sample_dataset,
    seed_default_policies_and_config,
)


def init_database(seed_samples: bool = True) -> None:
    """Create tables and seed default policies, configs, and optional sample records."""
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_default_policies_and_config(db)
        if seed_samples:
            load_sample_dataset(db, only_if_empty=True)
    finally:
        db.close()
