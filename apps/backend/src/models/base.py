from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Declarative base for all persistence models.

    Constraint and index names are declared explicitly on every model so they
    match the DDL in docs/design/database.md and migrations/0001_init.sql
    exactly; no automatic naming convention is layered on top.
    """
