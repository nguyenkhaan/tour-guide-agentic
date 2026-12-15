"""Owner-scoped UC-07 CRUD. No model or agent can authorize these writes."""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import re
import threading
import unicodedata
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid5

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import and_, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.memory.contract import UserPreferenceSnapshot
from src.agentic.memory.reader import MemoryReader
from src.agentic.runtime.context import AuthenticatedRunContext
from src.core.setting import get_settings
from src.models.memory_items import MemoryItemModel
from src.services.destination_registry import DestinationRegistry
from src.shared.memory_dto import (
    NORMAL_MEMORY_RETENTION_DAYS,
    SENSITIVE_MEMORY_RETENTION_DAYS,
    CreateMemoryRequest,
    MemoryContent,
    MemoryItemResponse,
    MemoryKind,
    MemoryPageResponse,
    UpdateMemoryRequest,
)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _normalized(value: Any) -> Any:
    if isinstance(value, str):
        folded = unicodedata.normalize("NFKC", value).casefold()
        return " ".join(folded.split())
    if isinstance(value, dict):
        return {key: _normalized(item) for key, item in value.items() if item is not None}
    if isinstance(value, list):
        return [_normalized(item) for item in value]
    return value


def _plain(value: str) -> str:
    return "".join(
        char
        for char in unicodedata.normalize("NFKD", value.casefold())
        if not unicodedata.combining(char)
    ).replace("đ", "d")


_HEALTH = re.compile(
    r"\b(?:di ung|allerg\w*|suc khoe|benh|disease|diagnos\w*|medical|health|"
    r"asthma|diabetes|pregnan\w*|mang thai|hen suyen|tieu duong|wheelchair|xe lan|"
    r"dau chan|chronic|pain|medication|huyet ap|trieu chung|chan doan|dieu tri|uong thuoc|viem|roi loan)\b"
)
_PERSON = r"(?:gia dinh (?:toi|minh)|nha (?:toi|minh)|me toi|bo toi|con toi|toi|minh|i|we)"
_REMINDER = r"(?:(?:hay ghi nho|please remember)(?:\s+(?:rang|that))?\s+)?"
_PERSONAL_STATEMENT = re.compile(rf"^{_REMINDER}{_PERSON}\s+(?P<statement>.+)")
_PRIVATE_DISCLOSURE = re.compile(
    rf"(?:^|\b(?:{_PERSON}|be|vi|do|because)\s+)(?:dang\s+|da\s+|tung\s+)?"
    r"(?:bi (?!lac\b|tre\b)|mac (?!gi\b|ao\b|quan\b)|suffer(?:s)? from\s+|was diagnosed\s+|am being treated\s+)"
)
_TRAVEL_PREFERENCE = re.compile(
    rf"^{_REMINDER}(?:{_PERSON}\s+)?"
    rf"(?:xac nhan\s+(?:rang\s+)?(?:{_PERSON}\s+)?)?"
    r"(?:(?:khong thich|thich|muon|uu tien|thuong|can|like|dislike|prefer|want to)\s+)?(?:a\s+)?"
    r"(?:lich trinh|nhip (?:do|di)|di|da ghe|da den|visited|an|am vegetarian|eat vegetarian|eating|mon|"
    r"chup anh|tham quan|du lich|ghe|nghi|khach san|tro ve|thien nhien|lich su|van hoa|am thuc|bien|"
    r"photography|sightseeing|nature|history|culture|food|beach(?:es)?|slow pace|relaxed pace|packed pace|moderate pace)\b"
)
_TRIP_LOGISTICS = (
    r"(?:\d+\s*(?:nguoi|ngay|dem|tuan|tuoi|trieu|tr|k|nghin|ngan|dong|vnd|usd)\b|"
    r"gom\b|ngan sach\b|budget\b|"
    r"(?:co|tam|khoang|chi co|du kien|du tinh|dinh chi)\s+(?:ngan sach|budget|\d)|"
    r"co\s+(?:vo|chong|con|be|tre em|ban|bo me|ong ba)\b|"
    r"(?:dinh|du dinh|tinh|len ke hoach)\s+(?:di|o|den|nghi|tham)\b|"
    r"(?:xuat phat|khoi hanh|nghi lai|luu tru)\b|"
    r"(?:la|deu la)\s+(?:cap doi|vo chong|gia dinh|nhom ban)\b|"
    r"(?:are|is)\s+(?:a\s+)?(?:family|couple|group)\s+of\b|"
    r"(?:have|has)\s+(?:a\s+)?(?:budget|\d+\s+(?:kids|children|people|adults|nights))\b)"
)
_TRAVEL_ITEM = (
    r"(?:cho o|cho nghi|cho ngu|phong|khach san|homestay|resort|villa|nha nghi|hostel|"
    r"ve|xe|xe may|o to|may bay|chuyen bay|tau|tau hoa|hanh ly|lich trinh|tour|visa|"
    r"accommodation|hotel|room|ticket|tickets|flight|car|bike|luggage|itinerary)"
)
_TRAVEL_ARRANGEMENT = (
    r"(?:(?:da|chua|dang|vua|se|already|have|has|booked|got)\s+)?"
    r"(?:co|dat|book|mua|thue|tim duoc|chuan bi|o|have|has|booked|got|need|can)\s+"
    r"(?:\S+\s+){0,3}?"
    rf"{_TRAVEL_ITEM}\b"
)
_TRIP_REQUEST = re.compile(
    r"^(?:co\s+\d+\s+(?:ngay|nguoi)|(?:co\s+)?nen\b|should\b|di\b|o\s+\S|den\b|se\s+(?:di|o|den)\b|"
    r"(?:muon|can)\s+(?:tim|hoi|biet|lap|xem|doi|dat)\b|(?:want|need)\s+to\s+(?:visit|stay|travel|plan|book)\b|"
    r"(?:muon|can)\s+(?:(?:mot|1)\s+)?(?:chuyen(?:\s+di)?|ke hoach|lich trinh|tour)\b|"
    r"(?:want|need)\s+(?:a\s+)?(?:trip|plan|itinerary|tour)\b|"
    r"(?:thich|khong thich|uu tien|like|dislike|prefer)\b|(?:am|are)\s+(?:visiting|traveling|travelling|planning)\b|"
    r"(?:bi\s+(?:lac|tre)|mac\s+(?:gi|ao|quan)|am vegetarian|eat vegetarian|have\s+\d+\s+days)\b|"
    # Trip logistics the planner needs (party size, children's ages, budget, duration, travel group).
    # Health keywords are checked before this list, so "con toi 5 tuoi bi hen suyen" stays private.
    r"(?:(?:muon|can)\s+)?chuan bi\b|"
    r"(?:chua|khong)\s+(?:chon|biet)\s+(?:thanh pho|diem den)\b|"
    r"(?:want|need)\s+(?:to\s+)?(?:pack|prepare for (?:a |the )?trip)\b|"
    # Travel arrangements ("toi co cho o roi", "minh da dat ve may bay") are trip facts, not
    # personal disclosures. Passport/ID details are deliberately not listed here.
    rf"{_TRAVEL_ARRANGEMENT}|"
    rf"{_TRIP_LOGISTICS})"
)
_CONFIRMED_SOURCE = frozenset(
    {
        "nguoi dung tu them trong ho so",
        "nguoi dung chinh sua trong ho so",
        "toi xac nhan so thich nay",
    }
)
_PRIVATE = re.compile(
    r"(?:https?://(?:maps\.|maps\.app\.|goo\.gl/maps)|geo:|"
    r"\b(?:latitude|longitude|toa do|coordinates)\b|"
    r"\b(?:lat|lon|lng)\s*[:=]\s*[+-]?\d|"
    r"(?<!\d)[+-]?\d{1,2}\.\d{4,}\s*[,;/ ]\s*[+-]?\d{1,3}\.\d{4,}(?!\d)|"
    r"\b(?:bearer|api[_-]?key|access[_-]?token|refresh[_-]?token|password|approval_id)\s*[:= ]|"
    r"\b(?:mat khau|khoa api|ma truy cap|passwd|pwd)\b|"
    r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b|"
    r"[\w.+-]+@[\w.-]+\.[a-z]{2,}|"
    r"(?<!\d)(?:\+84|0)(?:[ .-]?\d){9}(?!\d))",
    re.IGNORECASE,
)


def _text_clauses(text: str) -> tuple[str, ...]:
    clauses = re.split(r"[;\n]|[.!?]+(?=\s|$)", _plain(text))
    return tuple(" ".join(clause.split()) for clause in clauses if clause.strip())


def has_private_health_context(text: str) -> bool:
    """Withhold explicit health text and unverified personal disclosures."""
    for plain in _text_clauses(text):
        if _HEALTH.search(plain) or _PRIVATE_DISCLOSURE.search(plain):
            return True
        personal = _PERSONAL_STATEMENT.match(plain)
        if personal and not (
            _TRAVEL_PREFERENCE.match(plain)
            or _TRIP_REQUEST.match(personal["statement"])
            or plain in _CONFIRMED_SOURCE
        ):
            return True
    return False


def memory_requires_sensitive_consent(kind: MemoryKind, source: str, value: dict[str, Any]) -> bool:
    if kind in ("dietary_allergy", "mobility"):
        return True
    if any(
        has_private_health_context(text)
        for text in (source, *value.values())
        if isinstance(text, str)
    ):
        return True
    clauses = _text_clauses(source)
    if not clauses or not all(
        clause in _CONFIRMED_SOURCE or _TRAVEL_PREFERENCE.match(clause) for clause in clauses
    ):
        return True
    note = value.get("note")
    if not isinstance(note, str):
        return False
    clauses = _text_clauses(note)
    return not clauses or not all(_TRAVEL_PREFERENCE.match(clause) for clause in clauses)


@dataclass(frozen=True)
class _Receipt:
    digest: str
    memory_id: UUID
    updated_at: datetime


class MemoryWriteReceipts:
    """Bounded per-worker replay metadata; never retain raw source/value/response."""

    def __init__(self) -> None:
        self._items: OrderedDict[str, _Receipt] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: str) -> _Receipt | None:
        with self._lock:
            return self._items.get(key)

    def put(self, key: str, receipt: _Receipt) -> None:
        with self._lock:
            self._items[key] = receipt
            self._items.move_to_end(key)
            while len(self._items) > 2_048:
                self._items.popitem(last=False)


_WRITE_RECEIPTS = MemoryWriteReceipts()


class MemoryService:
    def __init__(
        self,
        db: AsyncSession,
        *,
        destinations: DestinationRegistry | None = None,
        clock: Callable[[], datetime] = _utc_now,
        receipts: MemoryWriteReceipts | None = None,
    ) -> None:
        self.db = db
        self._destinations = destinations or DestinationRegistry()
        self._clock = clock
        self._receipts = receipts if receipts is not None else _WRITE_RECEIPTS

    async def read_user_preferences(
        self, context: AuthenticatedRunContext
    ) -> UserPreferenceSnapshot:
        """Shared read boundary for API-owned services and memory tools."""
        self._destination(context.destination_id)
        return await MemoryReader(self.db).read_user_preferences(context)

    def _destination(self, destination_id: str | None) -> None:
        if destination_id is not None:
            try:
                self._destinations.get(destination_id)
            except ValueError:
                raise HTTPException(422, "Destination is not supported") from None

    def validate_content(self, body: MemoryContent) -> None:
        self._destination(body.destination_id)
        value = body.value.model_dump(mode="json", exclude_none=True)
        texts = [body.source, *(str(v) for v in value.values())]
        if any(_PRIVATE.search(_plain(part)) for part in texts):
            raise HTTPException(422, "Private identifiers or precise location must not be stored")
        if body.sensitivity == "normal" and memory_requires_sensitive_consent(
            body.kind, body.source, value
        ):
            raise HTTPException(
                422,
                "Private or unclassified memory text requires sensitive classification and consent",
            )
        if body.kind == "visited_poi":
            pois = self._destinations.list_pois(body.destination_id or "")
            if not any(poi["poi_id"] == value["poi_id"] for poi in pois):
                raise HTTPException(422, "POI does not belong to the memory destination")
            if body.value.model_dump()["visited_date"] > self._clock().date():
                raise HTTPException(422, "A future visit is not a visited POI")

    @staticmethod
    def _owned(user_id: str, now: datetime) -> tuple[Any, ...]:
        return (MemoryItemModel.user_id == user_id, MemoryItemModel.expires_at > now)

    async def _find(self, user_id: str, memory_id: UUID, *, lock: bool = False) -> MemoryItemModel:
        stmt = (
            select(MemoryItemModel)
            .where(*self._owned(user_id, self._clock()), MemoryItemModel.memory_id == memory_id)
            .execution_options(populate_existing=True)
        )
        if lock:
            stmt = stmt.with_for_update()
        row = (await self.db.execute(stmt)).scalar_one_or_none()
        if row is None:
            raise HTTPException(404, "Memory not found")
        return row

    @staticmethod
    def _response(row: MemoryItemModel) -> MemoryItemResponse:
        try:
            return MemoryItemResponse.model_validate(
                {key: getattr(row, key) for key in MemoryItemResponse.model_fields}
            )
        except ValidationError:
            # Historical malformed records must not be guessed, returned raw or leaked in errors.
            raise HTTPException(503, "Stored memory is unavailable") from None

    async def get(self, user_id: str, memory_id: UUID) -> MemoryItemResponse:
        return self._response(await self._find(user_id, memory_id))

    @staticmethod
    def _cursor_signature(user_id: str, destination_id: str | None, encoded: str) -> str:
        secret = get_settings().access_secret
        if not secret:
            raise HTTPException(503, "Pagination service is unavailable")
        message = json.dumps(["memory", user_id, destination_id, encoded], separators=(",", ":"))
        return hmac.new(secret.encode(), message.encode(), hashlib.sha256).hexdigest()

    def _encode_cursor(self, user_id: str, destination_id: str | None, row: MemoryItemModel) -> str:
        raw = json.dumps([row.created_at.isoformat(), str(row.memory_id)]).encode()
        encoded = base64.urlsafe_b64encode(raw).decode().rstrip("=")
        return f"{encoded}.{self._cursor_signature(user_id, destination_id, encoded)}"

    def _decode_cursor(
        self, user_id: str, destination_id: str | None, cursor: str
    ) -> tuple[datetime, UUID]:
        try:
            if not cursor.isascii() or len(cursor) > 512:
                raise ValueError
            encoded, signature = cursor.split(".")
            expected = self._cursor_signature(user_id, destination_id, encoded)
            if not hmac.compare_digest(signature, expected):
                raise ValueError
            stamp, memory_id = json.loads(
                base64.b64decode(encoded + "=" * (-len(encoded) % 4), altchars=b"-_", validate=True)
            )
            timestamp = datetime.fromisoformat(stamp)
            if timestamp.tzinfo is None:
                raise ValueError
            return timestamp, UUID(memory_id)
        except (ValueError, TypeError, binascii.Error, UnicodeError):
            raise HTTPException(422, "Invalid pagination cursor") from None

    async def list_memories(
        self,
        user_id: str,
        *,
        destination_id: str | None = None,
        cursor: str | None = None,
        limit: int = 20,
    ) -> MemoryPageResponse:
        self._destination(destination_id)
        stmt = select(MemoryItemModel).where(*self._owned(user_id, self._clock()))
        if destination_id is not None:
            stmt = stmt.where(
                or_(
                    MemoryItemModel.scope == "global",
                    and_(
                        MemoryItemModel.scope == "destination",
                        MemoryItemModel.destination_id == destination_id,
                    ),
                )
            )
        if cursor is not None:
            timestamp, memory_id = self._decode_cursor(user_id, destination_id, cursor)
            stmt = stmt.where(
                or_(
                    MemoryItemModel.created_at < timestamp,
                    and_(
                        MemoryItemModel.created_at == timestamp,
                        MemoryItemModel.memory_id > memory_id,
                    ),
                )
            )
        rows = list(
            (
                await self.db.scalars(
                    stmt.order_by(
                        MemoryItemModel.created_at.desc(), MemoryItemModel.memory_id.asc()
                    ).limit(limit + 1)
                )
            ).all()
        )
        page = rows[:limit]
        has_more = len(rows) > limit
        return MemoryPageResponse(
            items=tuple(self._response(row) for row in page),
            has_more=has_more,
            next_cursor=self._encode_cursor(user_id, destination_id, page[-1])
            if has_more
            else None,
        )

    async def lock_owner(self, user_id: str) -> None:
        digest = hashlib.sha256(f"memory:{user_id}".encode()).digest()
        await self.db.execute(
            text("SELECT pg_advisory_xact_lock(:key)"),
            {"key": int.from_bytes(digest[:8], "big", signed=True)},
        )

    async def _siblings(self, user_id: str, body: MemoryContent) -> list[MemoryItemModel]:
        return list(
            (
                await self.db.scalars(
                    select(MemoryItemModel).where(
                        *self._owned(user_id, self._clock()),
                        MemoryItemModel.scope == body.scope,
                        MemoryItemModel.destination_id == body.destination_id,
                        MemoryItemModel.kind == body.kind,
                    )
                )
            ).all()
        )

    @staticmethod
    def _same_subject(body: MemoryContent, row: MemoryItemModel) -> bool:
        new = _normalized(body.value.model_dump(mode="json", exclude_none=True))
        old = _normalized(row.value)
        if body.kind in ("pace", "mobility"):
            return True
        identity = {
            "food_preference": "cuisine_or_dish",
            "dietary_allergy": "item",
            "visited_poi": "poi_id",
            "general_note": "note",
        }[body.kind]
        return new.get(identity) is not None and new.get(identity) == old.get(identity)

    @classmethod
    def _conflicts(cls, body: MemoryContent, row: MemoryItemModel) -> bool:
        if not cls._same_subject(body, row):
            return False
        new = _normalized(body.value.model_dump(mode="json", exclude_none=True))
        old = _normalized(row.value)
        # Omitting an optional fact is not a contradiction. Conflicting known
        # facts, or simultaneously adding facts and dropping others, need review.
        return (
            any(new[key] != old[key] for key in new.keys() & old.keys())
            or (bool(new.keys() - old.keys()) and bool(old.keys() - new.keys()))
            or (body.sensitivity != row.sensitivity and new.keys() < old.keys())
        )

    async def preview(
        self, user_id: str, content: MemoryContent
    ) -> tuple[tuple[MemoryItemResponse, ...], tuple[MemoryItemResponse, ...]]:
        """Inspect related data without writing or granting storage consent."""
        self.validate_content(content)
        rows = await self._siblings(user_id, content)
        related = tuple(self._response(row) for row in rows if self._same_subject(content, row))
        conflicts = tuple(self._response(row) for row in rows if self._conflicts(content, row))
        return related, conflicts

    @staticmethod
    def _apply(row: MemoryItemModel, body: CreateMemoryRequest, now: datetime) -> None:
        for name in ("kind", "scope", "destination_id", "sensitivity", "source"):
            setattr(row, name, getattr(body, name))
        row.value = body.value.model_dump(mode="json", exclude_none=True)
        row.updated_at = max(now, row.updated_at + timedelta(microseconds=1))
        sensitive = body.sensitivity == "sensitive"
        row.consent_at = row.updated_at if sensitive else None
        row.expires_at = row.updated_at + timedelta(
            days=(SENSITIVE_MEMORY_RETENTION_DAYS if sensitive else NORMAL_MEMORY_RETENTION_DAYS)
        )

    @staticmethod
    def _request_key(
        user_id: str, operation: str, key: str, body: CreateMemoryRequest
    ) -> tuple[str, str]:
        fingerprint = hashlib.sha256(json.dumps([user_id, operation, key]).encode()).hexdigest()
        digest = hashlib.sha256(body.model_dump_json().encode()).hexdigest()
        return fingerprint, digest

    async def _replay(
        self, user_id: str, fingerprint: str, digest: str
    ) -> MemoryItemResponse | None:
        receipt = self._receipts.get(fingerprint)
        if receipt is None:
            return None
        if receipt.digest != digest:
            raise HTTPException(409, "Idempotency key was used for another request")
        row = await self._find(user_id, receipt.memory_id)
        if row.updated_at != receipt.updated_at:
            raise HTTPException(409, "Memory has changed; load the latest version")
        return self._response(row)

    async def create(
        self, user_id: str, body: CreateMemoryRequest, idempotency_key: str
    ) -> MemoryItemResponse:
        self.validate_content(body)
        fingerprint, digest = self._request_key(user_id, "create", idempotency_key, body)
        try:
            await self.lock_owner(user_id)
            replay = await self._replay(user_id, fingerprint, digest)
            if replay is not None:
                await self.db.commit()
                return replay
            siblings = await self._siblings(user_id, body)
            expected_value = _normalized(body.value.model_dump(mode="json", exclude_none=True))
            for existing in siblings:
                if (
                    existing.sensitivity == "sensitive"
                    and body.sensitivity == "normal"
                    and self._same_subject(body, existing)
                ):
                    saved_value = _normalized(existing.value)
                    if all(
                        expected_value[key] == saved_value[key]
                        for key in expected_value.keys() & saved_value.keys()
                    ):
                        raise HTTPException(422, "Sensitive memory cannot be downgraded")
            duplicate = next(
                (
                    row
                    for row in siblings
                    if self._same_subject(body, row) and not self._conflicts(body, row)
                ),
                None,
            )
            if (
                duplicate is not None
                and duplicate.sensitivity == "sensitive"
                and body.sensitivity != "sensitive"
            ):
                raise HTTPException(422, "Sensitive memory cannot be downgraded")
            if any(self._conflicts(body, row) for row in siblings):
                raise HTTPException(
                    409, "Conflicting memory exists; review and explicitly update it"
                )
            now = self._clock()
            row = duplicate or MemoryItemModel(
                memory_id=uuid5(NAMESPACE_URL, f"memory:{fingerprint}"),
                user_id=user_id,
                created_at=now,
                updated_at=now - timedelta(microseconds=1),
            )
            # A repeated create remains safe after worker restart while the item is unchanged.
            same = (
                duplicate is not None
                and duplicate.memory_id == uuid5(NAMESPACE_URL, f"memory:{fingerprint}")
                and duplicate.source == body.source
                and duplicate.sensitivity == body.sensitivity
            )
            covered_subset = (
                duplicate is not None
                and expected_value.keys() < _normalized(duplicate.value).keys()
            )
            if not same and not covered_subset:
                self._apply(row, body, now)
            if duplicate is None:
                self.db.add(row)
            await self.db.flush()
            response = self._response(row)
            await self.db.commit()
            self._receipts.put(fingerprint, _Receipt(digest, row.memory_id, row.updated_at))
            return response
        except IntegrityError:
            await self.db.rollback()
            raise HTTPException(409, "Memory write conflicts with current data") from None
        except Exception:
            await self.db.rollback()
            raise

    async def update(
        self, user_id: str, memory_id: UUID, body: UpdateMemoryRequest, idempotency_key: str
    ) -> MemoryItemResponse:
        self.validate_content(body)
        fingerprint, digest = self._request_key(
            user_id, f"update:{memory_id}", idempotency_key, body
        )
        try:
            await self.lock_owner(user_id)
            replay = await self._replay(user_id, fingerprint, digest)
            if replay is not None:
                await self.db.commit()
                return replay
            row = await self._find(user_id, memory_id, lock=True)
            if row.updated_at != body.expected_updated_at:
                raise HTTPException(409, "Memory has changed; load the latest version")
            if row.sensitivity == "sensitive" and body.sensitivity != "sensitive":
                raise HTTPException(422, "Sensitive memory cannot be downgraded")
            if any(
                other.memory_id != memory_id and self._same_subject(body, other)
                for other in await self._siblings(user_id, body)
            ):
                raise HTTPException(409, "Another matching or conflicting memory already exists")
            self._apply(row, body, self._clock())
            await self.db.flush()
            response = self._response(row)
            await self.db.commit()
            self._receipts.put(fingerprint, _Receipt(digest, row.memory_id, row.updated_at))
            return response
        except IntegrityError:
            await self.db.rollback()
            raise HTTPException(409, "Memory write conflicts with current data") from None
        except Exception:
            await self.db.rollback()
            raise

    async def delete(self, user_id: str, memory_id: UUID) -> None:
        try:
            await self.lock_owner(user_id)
            row = await self._find(user_id, memory_id, lock=True)
            await self.db.delete(row)
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
