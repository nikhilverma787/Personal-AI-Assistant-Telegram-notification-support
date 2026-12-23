"""Custom SQLAlchemy column types for PostgreSQL pgvector without external package lock changes."""

from __future__ import annotations

from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.types import TypeDecorator, UserDefinedType


class _RawPgVector(UserDefinedType[str]):
    """Internal DDL target used only inside CAST(... AS vector(N)) expressions."""

    cache_ok = True

    def __init__(self, dimensions: int = 768) -> None:
        self.dimensions = dimensions

    def get_col_spec(self, **kw: Any) -> str:
        return f"vector({self.dimensions})"


class PgVector(TypeDecorator[list[float]]):
    """Maps Python list[float] to PostgreSQL pgvector vector(N) via TEXT bind + CAST."""

    impl = sa.Text
    cache_ok = True

    def __init__(self, dimensions: int = 768) -> None:
        super().__init__()
        self.dimensions = dimensions

    def process_bind_param(self, value: list[float] | None, dialect: Any) -> str | None:
        if value is None:
            return None
        return "[" + ",".join(f"{float(v):.8f}" for v in value) + "]"

    def bind_expression(self, bindvalue: Any) -> Any:
        return sa.cast(bindvalue, _RawPgVector(self.dimensions))

    def process_result_value(self, value: Any, dialect: Any) -> list[float] | None:
        if value is None:
            return None
        if isinstance(value, str):
            stripped = value.strip().lstrip("[").rstrip("]")
            if not stripped:
                return []
            return [float(part) for part in stripped.split(",")]
        if isinstance(value, list | tuple):
            return [float(part) for part in value]
        return None


@compiles(PgVector, "postgresql")
def _compile_pgvector_postgresql(type_: PgVector, compiler: Any, **kw: Any) -> str:
    return f"vector({type_.dimensions})"
