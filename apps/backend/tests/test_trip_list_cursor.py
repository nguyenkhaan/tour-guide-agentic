import base64
import json
import unittest
import uuid
from datetime import UTC, datetime, timedelta, timezone

from fastapi import HTTPException

from src.modules.trip.trip_dto import TripListResponse
from src.modules.trip.trip_service import decode_trip_cursor, encode_trip_cursor


class TripListCursorTest(unittest.TestCase):
    def test_round_trip_normalizes_to_utc(self) -> None:
        trip_id = uuid.uuid4()
        local = datetime(2026, 11, 18, 9, 30, tzinfo=timezone(timedelta(hours=7)))

        decoded_ts, decoded_id = decode_trip_cursor(encode_trip_cursor(local, trip_id))

        self.assertEqual(decoded_ts, local.astimezone(UTC))
        self.assertEqual(decoded_id, trip_id)

    def test_rejects_tampered_or_foreign_cursors(self) -> None:
        foreign = (
            base64.urlsafe_b64encode(
                json.dumps(
                    {"k": "sessions", "ts": "2026-11-18T00:00:00+00:00", "id": str(uuid.uuid4())}
                ).encode()
            )
            .decode()
            .rstrip("=")
        )
        naive = (
            base64.urlsafe_b64encode(
                json.dumps(
                    {"k": "trips", "ts": "2026-11-18T00:00:00", "id": str(uuid.uuid4())}
                ).encode()
            )
            .decode()
            .rstrip("=")
        )
        for token in ["", "not-base64!", foreign, naive, "a" * 600]:
            with self.subTest(token=token[:20]), self.assertRaises(HTTPException) as caught:
                decode_trip_cursor(token)
            self.assertEqual(caught.exception.status_code, 422)

    def test_list_response_keeps_next_cursor_optional(self) -> None:
        self.assertIsNone(TripListResponse(items=[]).next_cursor)


if __name__ == "__main__":
    unittest.main()
