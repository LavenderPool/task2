import pytest
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.routers.helpers import flush_or_409


class _FakeDBError(Exception):
    def __init__(self, pgcode: str) -> None:
        super().__init__(pgcode)
        self.pgcode = pgcode


class _FailingSession:
    def __init__(self, pgcode: str) -> None:
        self._pgcode = pgcode
        self.rolled_back = False

    def flush(self) -> None:
        raise IntegrityError("INSERT", {}, _FakeDBError(self._pgcode))

    def rollback(self) -> None:
        self.rolled_back = True


@pytest.mark.parametrize(
    ("pgcode", "expected_fragment"),
    [
        ("23505", "уникальности"),
        ("23503", "внешний ключ"),
        ("23001", "внешний ключ"),
        ("99999", "конфликт данных"),
    ],
)
def test_flush_or_409_maps_pg_error_to_detail(pgcode, expected_fragment):
    session = _FailingSession(pgcode)

    with pytest.raises(HTTPException) as exc_info:
        flush_or_409(session, "user")

    assert exc_info.value.status_code == 409
    assert expected_fragment in exc_info.value.detail
    assert session.rolled_back
