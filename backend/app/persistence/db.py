"""Engine and transaction handling."""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings
from app.domain.errors import DomainError


@lru_cache
def get_engine() -> Engine:
    url = get_settings().database_url
    # A pooler like Neon's gives each transaction any connection, which may not know our prepared statements.
    options = {"prepare_threshold": None} if "-pooler." in url else {}
    return create_engine(url, pool_pre_ping=True, pool_size=10, connect_args=options)


def new_session() -> Session:
    return sessionmaker(get_engine(), expire_on_commit=False)()


@contextmanager
def unit_of_work() -> Iterator[Session]:
    """One transaction. A refusal marked keep=True still saves the case it opened."""
    session = new_session()
    try:
        yield session
        session.commit()
    except DomainError as err:
        if err.keep:
            session.commit()
        else:
            session.rollback()
        raise
    except BaseException:
        session.rollback()
        raise
    finally:
        session.close()
