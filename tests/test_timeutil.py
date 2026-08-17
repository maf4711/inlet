from datetime import UTC, datetime

from inlet.timeutil import parse_datetime


def test_parse_unix_ms_and_bson() -> None:
    dt = parse_datetime(1713350400)
    assert dt == datetime.fromtimestamp(1713350400, tz=UTC)
    bson = parse_datetime({"$date": {"$numberLong": "1738411200000"}})
    assert bson is not None
    assert bson.year == 2025
    assert parse_datetime("2026-04-01T10:00:00Z") is not None
    assert parse_datetime(None) is None
    assert parse_datetime(0) is None
