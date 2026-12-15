"""Statement -> pending suggestion -> explicit confirmation. Pending content stays in RAM."""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import threading
import unicodedata
from collections.abc import Callable
from copy import copy
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import TYPE_CHECKING, Literal
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select

from src.agentic.memory.contract import UserPreferenceMemoryItem, UserPreferenceSnapshot
from src.middlewares.auth_middleware import AuthenticatedUser
from src.models.trip_states import TripStateModel

if TYPE_CHECKING:
    from src.modules.trip.trip_dto import ItineraryCandidate
from src.modules.memory.memory_service import (
    _PRIVATE,
    MemoryService,
    _normalized,
    _plain,
    has_private_health_context,
    memory_requires_sensitive_consent,
)
from src.services.destination_registry import DestinationRegistry
from src.shared.memory_dto import (
    ApplyMemoryProposalToTripRequest,
    ConfirmMemoryProposalRequest,
    CreateMemoryProposalRequest,
    CreateMemoryRequest,
    MemoryContent,
    MemoryItemResponse,
    MemoryKind,
    MemoryProposalResponse,
    MemoryProposalResultResponse,
    TripOnlyMemoryResponse,
    UpdateMemoryRequest,
)
from src.shared.trip_profile_dto import TripPace, TripProfile

PROPOSAL_TTL = timedelta(minutes=15)
_SUBJECT = r"(?:tôi|toi|mình|minh|gia đình tôi|gia đình mình|i|we)"
_ALLERGY = re.compile(
    rf"^{_SUBJECT}\s+(?:(?:bị\s+)?dị ứng(?:\s+với)?|(?:bi\s+)?di ung(?:\s+voi)?|am allergic to)\s+(.+)$",
    re.IGNORECASE,
)
_FOOD = re.compile(
    rf"^{_SUBJECT}\s+(?P<verb>không thích|khong thich|thích|thich|dislike|like|love)\s+(?:ăn|an|món|mon|eating)\s+(?P<food>.+)$",
    re.IGNORECASE,
)
_REMEMBER = re.compile(
    r"^(?:hãy ghi nhớ(?: rằng)?|hay ghi nho(?: rang)?|please remember(?: that)?)\s+", re.IGNORECASE
)
_POI = re.compile(r"\b([a-z0-9]+(?:-[a-z0-9]+)*):poi:[A-Za-z0-9_-]+\b")
_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")


_TRIP_QUALIFIER = (
    r"(?:(?:khi|luc) (?:(?:toi|minh) )?(?:(?:di )?du lich(?: o| tai| den)?|di|den|o)"
    r"|(?:cho|trong) chuyen (?:di|den)|when (?:visiting|(?:i|we) visit|in|travell?ing to))"
)
_DESTINATION_CUE = re.compile(rf"\b(?:{_TRIP_QUALIFIER}|o|tai|in)\s+(?=\S)")
_PREFERENCE_SUBJECT = re.compile(rf"^{_SUBJECT}\s+")
_PREFERENCE_VERB = re.compile(
    r"^(?:(?:khong )?thich|prefer|like|love|dislike|(?:bi )?di ung|am allergic to|"
    r"an chay|am vegetarian|eat vegetarian|can loi di khong co bac thang|need step-free access|"
    r"da ghe|da den|visited)\b"
)
_PACE_INTENT = re.compile(r"\b(?:thich|muon|thuong|prefer|like|want)\b")
_NON_DESTINATION = re.compile(
    r"^(?:(?:cung|voi|with|by)\s|(?:(?:the )?(?:early |late )?"
    r"(?:mornings?|afternoons?|evenings?|spring|summer|autumn|fall|winter)"
    r"|(?:buoi )?(?:sang|trua|chieu|toi|dem)|(?:the )?weekends?|(?:cuoi |giua )?tuan"
    r"|(?:every|all|any|this) (?:trip|destination)s?|moi (?:chuyen di|diem den)"
    r"|advance|general|particular|(?:the )?same way|nha|nay|du lich)\b"
    r"(?=\s*(?:$|[,)]|\b(?:at|in|o|tai|and|or|va|hoac|khi|when|before|after|truoc|sau)\b)))"
)
_PACE_PHRASES = {
    "relaxed": (
        "di cham",
        "lich trinh nhe nhang",
        "nhip di nhe nhang",
        "relaxed pace",
        "slow pace",
    ),
    "moderate": ("nhip do vua phai", "nhip di vua phai", "moderate pace"),
    "packed": ("lich trinh day dac", "packed pace", "di nhieu diem"),
}


class _UnsupportedMemoryDestination(HTTPException):
    def __init__(self) -> None:
        super().__init__(422, "Please specify a supported destination for the preference")


def _has_preference_intent(plain: str) -> bool:
    if _REMEMBER.match(plain):
        return True
    subject = _PREFERENCE_SUBJECT.match(plain)
    if subject is None:
        return False
    predicate = plain[subject.end() :]
    return bool(_PREFERENCE_VERB.match(predicate)) or (
        bool(_PACE_INTENT.search(predicate))
        and any(phrase in predicate for phrases in _PACE_PHRASES.values() for phrase in phrases)
    )


@lru_cache(maxsize=1)
def _destination_qualifier() -> tuple[re.Pattern[str], dict[str, str]]:
    names = {
        _plain(name): city.destination_id
        for city in DestinationRegistry().catalog()
        for name in (city.destination_id, city.name_vi, city.name_en)
    }
    cities = "|".join(re.escape(name) for name in sorted(names, key=len, reverse=True))
    return re.compile(rf"\b(?:{_TRIP_QUALIFIER}|o|tai|in)\s+({cities})\b"), names


def _scoped_statement(source: str) -> tuple[str, str | None]:
    statement = unicodedata.normalize("NFC", source)
    qualifier, names = _destination_qualifier()
    plain = _plain(statement)
    matches = list(qualifier.finditer(plain))
    for cue in _DESTINATION_CUE.finditer(plain):
        if any(match.start() <= cue.start() < match.end() for match in matches):
            continue
        before = plain[: cue.start()].rstrip(" ,")
        after = plain[cue.end() :]
        _, separator, following = after.partition(",")
        if not (
            _has_preference_intent(before)
            or (separator and _has_preference_intent(following.lstrip()))
        ):
            continue
        # In accentless Vietnamese, "tai" can be a food noun, e.g. "an tai heo".
        if (
            cue.group().strip() == "tai"
            and re.search(r"\b(?:an|mon)$", before)
            and not re.search(r"\btại\s", statement, re.IGNORECASE)
        ):
            continue
        if not _NON_DESTINATION.match(after):
            raise _UnsupportedMemoryDestination()
    if not matches:
        return statement, None
    match = matches[0]
    suffix = plain[match.end() :]
    if len(matches) != 1 or re.match(r"\s+(?:va|hoac|and|or)\s", suffix):
        raise HTTPException(422, "Please specify one destination per preference")
    # The folded spelling is for matching only. Keep original accents in the value.
    start, end = match.span()
    offsets = [0]
    for char in statement:
        offsets.append(offsets[-1] + len(_plain(char)))
    left = statement[: offsets.index(start)].rstrip(" ,")
    right = statement[offsets.index(end) :].lstrip(" ,")
    return " ".join(filter(None, (left, right))), names[match[1]]


def extract_memory_contents(
    body: CreateMemoryProposalRequest, destination_id: str | None
) -> tuple[MemoryContent, ...]:
    """Bounded local extraction, not an LLM inference or a general language classifier."""
    if _PRIVATE.search(_plain(body.statement)):
        raise HTTPException(422, "Private identifiers or precise location must not be stored")
    found: list[MemoryContent] = []
    for raw_source in re.split(r"[;\n]|(?<=[.!?])(?=\s|$)", body.statement):
        raw_source = raw_source.strip()
        if not raw_source:
            continue
        if raw_source.endswith("?") and not _REMEMBER.match(_plain(raw_source)):
            continue
        source = raw_source.rstrip(".!?").strip()
        if not source:
            continue
        if _PRIVATE.search(_plain(source)):
            raise HTTPException(422, "Private identifiers or precise location must not be stored")
        scoped_text, explicit_destination = _scoped_statement(source)
        if (
            explicit_destination
            and body.destination_id
            and explicit_destination != body.destination_id
        ):
            raise HTTPException(422, "Preference destination differs from the selected destination")
        statement = _REMEMBER.sub("", scoped_text)
        plain = _plain(statement)
        subject = _PREFERENCE_SUBJECT.match(plain)
        kind: MemoryKind
        value: dict[str, object]
        scope, destination = body.scope, destination_id if body.scope == "destination" else None
        if explicit_destination:
            scope, destination = "destination", explicit_destination
        allergy, food = _ALLERGY.match(statement), _FOOD.match(statement)
        pace_matches = {
            pace
            for pace, phrases in _PACE_PHRASES.items()
            if any(phrase in plain for phrase in phrases)
        }
        if subject and pace_matches:
            if (
                len(pace_matches) != 1
                or re.search(r"\b(?:khong|not|never|don.t)\b", plain)
                or food
                or "cham soc" in plain
            ):
                return ()
            if not _PACE_INTENT.search(plain):
                continue
            kind, value = "pace", {"preferred_pace": next(iter(pace_matches))}
        elif allergy:
            kind, value = (
                "dietary_allergy",
                {"item": allergy[1].strip(), "label_vi": allergy[1].strip()},
            )
        elif food:
            negative = _plain(food["verb"]) in ("khong thich", "dislike")
            kind, value = (
                "food_preference",
                {
                    "preference": "dislike" if negative else "like",
                    "cuisine_or_dish": food["food"].strip(),
                },
            )
        elif subject and re.search(r"\b(?:an chay|am vegetarian|eat vegetarian)\b", plain):
            if re.search(r"\b(?:khong|not|never)\b", plain):
                return ()
            kind, value = "food_preference", {"preference": "like", "cuisine_or_dish": "vegetarian"}
        elif subject and (
            "can loi di khong co bac thang" in plain or "need step-free access" in plain
        ):
            kind, value = "mobility", {"note": statement, "requires_step_free_access": True}
        elif subject and re.search(r"\b(?:da ghe|da den|visited)\b", plain):
            poi, visited_date = _POI.search(statement), _DATE.search(statement)
            if (
                poi is None
                or visited_date is None
                or len(_POI.findall(statement)) != 1
                or len(_DATE.findall(statement)) != 1
            ):
                return ()
            if destination not in (None, poi[1]):
                raise HTTPException(422, "POI does not belong to the proposal destination")
            kind, value = "visited_poi", {"poi_id": poi[0], "visited_date": visited_date[0]}
            scope, destination = "destination", poi[1]
        elif _REMEMBER.match(scoped_text) or (
            explicit_destination
            and subject
            and re.match(r"(?:thich|khong thich|like|dislike)\s", plain[subject.end() :])
        ):
            kind, value = "general_note", {"note": statement}
        else:
            continue
        sensitive = memory_requires_sensitive_consent(kind, source, value)
        try:
            candidate = MemoryContent.model_validate(
                {
                    "kind": kind,
                    "scope": scope,
                    "destination_id": destination,
                    "sensitivity": "sensitive" if sensitive else "normal",
                    "value": value,
                    "source": source,
                }
            )
        except ValidationError:
            raise HTTPException(422, "Statement does not describe a valid memory") from None
        for prior in found:
            if (prior.scope, prior.destination_id) != (candidate.scope, candidate.destination_id):
                continue
            if prior.kind == candidate.kind and prior.kind in ("pace", "mobility"):
                if prior.value != candidate.value:
                    return ()
            if prior.kind == candidate.kind == "food_preference":
                first, second = prior.value.model_dump(), candidate.value.model_dump()
                if (
                    _normalized(first["cuisine_or_dish"]) == _normalized(second["cuisine_or_dish"])
                    and first["preference"] != second["preference"]
                ):
                    return ()
        if not any(
            existing.model_dump(exclude={"source"}) == candidate.model_dump(exclude={"source"})
            for existing in found
        ):
            found.append(candidate)
    return tuple(found) if len(found) <= 5 else ()


PRIVATE_INPUT_PLACEHOLDER = "[Thông tin riêng tư chỉ được giữ tạm để bạn chọn cách sử dụng.]"


@dataclass(frozen=True, repr=False)
class PreparedMemoryInput:
    safe_text: str
    candidates: tuple[str, ...] = ()
    needs_clarification: bool = False
    redacted: bool = False
    only_preferences: bool = False
    pace_hint: TripPace | None = None
    unsupported_destination: bool = False


def prepare_memory_input(
    statement: str | None,
    destination_id: str | None = None,
    *,
    redact: Callable[[str], str] | None = None,
    private_field: bool = False,
) -> PreparedMemoryInput:
    """Local extraction only. Raw health text never goes into a provider or durable state."""
    if not statement:
        return PreparedMemoryInput("")
    raw_parts = [
        part.strip() for part in re.split(r"[;\n]|(?<=[.!?])(?=\s|$)", statement) if part.strip()
    ]
    safe: list[str] = []
    candidates: list[str] = []
    clarification = False
    redacted = False
    health_redacted = False
    forced_private_redaction = False
    unsupported_destination = False
    task_text = False
    paces: set[TripPace] = set()
    for raw_part in raw_parts:
        is_question = raw_part.endswith("?") and not _REMEMBER.match(_plain(raw_part))
        part = raw_part.rstrip(".!?").strip()
        if not part:
            continue
        private_identifier = bool(_PRIVATE.search(_plain(part)))
        contents: tuple[MemoryContent, ...] = ()
        if not private_identifier and not is_question and len(part) <= 2000:
            try:
                contents = extract_memory_contents(
                    CreateMemoryProposalRequest(statement=part), destination_id
                )
            except _UnsupportedMemoryDestination:
                unsupported_destination = True
                continue
            except (HTTPException, ValidationError):
                clarification = True
        mobility = bool(
            re.search(
                r"^(?:toi|minh|gia dinh toi|gia dinh minh|i|we)\s+(?:can|khong the|han che|need|cannot|require)\b.*(?:cau thang|bac thang|step.free|walking|di bo)",
                _plain(part),
            )
        )
        health = (
            private_field
            or mobility
            or has_private_health_context(part)
            or any(item.sensitivity == "sensitive" for item in contents)
        )
        other_destination = bool(
            destination_id
            and contents
            and contents[0].destination_id
            and contents[0].destination_id != destination_id
        )
        if contents:
            candidates.append(part)
            paces.update(
                item.value.preferred_pace
                for item in contents
                if item.kind == "pace"
                and item.sensitivity == "normal"
                and (item.scope == "global" or item.destination_id == destination_id)
                and hasattr(item.value, "preferred_pace")
            )
            task_clause, _ = _scoped_statement(part)
            if (
                not _REMEMBER.match(task_clause)
                and contents[0].kind not in ("visited_poi", "dietary_allergy", "mobility")
                and re.search(
                    r"\d|\b(?:du lich|ngay|ngan sach|trieu|dong|nguoi|trip|budget|adults|children|days|travel)\b",
                    _plain(task_clause),
                )
            ):
                task_text = True
        elif health:
            clarification = True
        else:
            task_text = True
        if health:
            redacted = True
            health_redacted = True
        elif other_destination:
            redacted = True
            forced_private_redaction = True
        else:
            filtered = redact(part) if redact else ("[REDACTED]" if private_identifier else part)
            if private_identifier and filtered == part:
                filtered = "[REDACTED]"
                forced_private_redaction = True
            safe.append(filtered)
            redacted = redacted or filtered != part
    # Preserve ordinary input verbatim (including punctuation) for existing intake/RAG.
    redacted = redacted or unsupported_destination
    if not redacted:
        safe_text = redact(statement) if redact else statement
    elif redact and not (health_redacted or forced_private_redaction or unsupported_destination):
        safe_text = redact(statement)
    else:
        safe_text = "\n".join(safe)
    return PreparedMemoryInput(
        safe_text,
        tuple(candidates[:5]),
        clarification or unsupported_destination or len(candidates) > 5,
        redacted,
        not task_text,
        next(iter(paces)) if len(paces) == 1 else None,
        unsupported_destination,
    )


def combine_memory_inputs(*inputs: PreparedMemoryInput) -> PreparedMemoryInput:
    first = inputs[0]
    candidates = tuple(dict.fromkeys(part for item in inputs for part in item.candidates))
    return PreparedMemoryInput(
        first.safe_text,
        candidates[:5],
        any(item.needs_clarification for item in inputs) or len(candidates) > 5,
        any(item.redacted for item in inputs),
        first.only_preferences,
        first.pace_hint,
        any(item.unsupported_destination for item in inputs),
    )


@dataclass
class _Pending:
    owner: str
    session: str
    expires_at: datetime
    proposal: MemoryProposalResponse | None
    dependencies: tuple[MemoryItemResponse, ...]
    trip_id: UUID | None
    trip_version: int | None
    trip_destination: str | None
    state: Literal["pending", "saving", "confirmed", "trip_only"] = "pending"
    confirm_digest: str | None = None
    memory_id: UUID | None = None
    updated_at: datetime | None = None
    constraint: UserPreferenceMemoryItem | None = None
    profile_digest: str | None = None


def trip_profile_digest(profile: TripProfile) -> str:
    return hashlib.sha256(
        json.dumps(profile.model_dump(mode="json"), sort_keys=True).encode()
    ).hexdigest()


class MemoryProposalStore:
    """Single-worker, session-bound RAM store; no pending payloads enter Postgres."""

    def __init__(self, *, auto_cleanup: bool = False) -> None:
        self._items: dict[UUID, _Pending] = {}
        self._lock = threading.Lock()
        self._auto_cleanup = auto_cleanup
        self._wake = threading.Event()
        self._sweeper: threading.Thread | None = None

    def _sweep(self) -> None:
        while True:
            with self._lock:
                now = datetime.now(UTC)
                self._prune(now)
                if not self._items:
                    self._sweeper = None
                    return
                delay = max(
                    0.0,
                    (min(item.expires_at for item in self._items.values()) - now).total_seconds(),
                )
                self._wake.clear()
            self._wake.wait(delay)

    def _prune(self, now: datetime) -> None:
        for key in [key for key, value in self._items.items() if value.expires_at <= now]:
            del self._items[key]

    def issue(self, entries: tuple[_Pending, ...], now: datetime) -> None:
        with self._lock:
            self._prune(now)
            if (
                len(self._items) + len(entries) > 512
                or sum(item.owner == entries[0].owner for item in self._items.values())
                + len(entries)
                > 20
            ):
                raise HTTPException(503, "Pending memory capacity is temporarily unavailable")
            for entry in entries:
                assert entry.proposal is not None
                self._items[entry.proposal.proposal_id] = entry
            if self._auto_cleanup:
                if self._sweeper is None:
                    self._sweeper = threading.Thread(
                        target=self._sweep, daemon=True, name="memory-proposal-expiry"
                    )
                    self._sweeper.start()
                self._wake.set()

    def read(self, proposal_id: UUID, owner: str, session: str, now: datetime) -> _Pending:
        with self._lock:
            self._prune(now)
            entry = self._items.get(proposal_id)
            if entry is None or entry.owner != owner or entry.session != session:
                raise HTTPException(404, "Memory proposal not found")
            return copy(entry)

    def is_pending(self, proposal_id: UUID, owner: str, session: str, now: datetime) -> bool:
        with self._lock:
            self._prune(now)
            entry = self._items.get(proposal_id)
            return (
                entry is not None
                and entry.owner == owner
                and entry.session == session
                and entry.state == "pending"
                and entry.expires_at > now
            )

    def claim(
        self, proposal_id: UUID, owner: str, session: str, digest: str, now: datetime
    ) -> _Pending:
        with self._lock:
            self._prune(now)
            entry = self._items.get(proposal_id)
            if entry is None or entry.owner != owner or entry.session != session:
                raise HTTPException(404, "Memory proposal not found")
            if entry.state == "saving":
                raise HTTPException(409, "Memory proposal confirmation is already running")
            if entry.state == "trip_only":
                raise HTTPException(
                    409, "Trip-only decision cannot be changed into storage consent"
                )
            if entry.state == "confirmed":
                if digest != entry.confirm_digest:
                    raise HTTPException(409, "Memory proposal was confirmed with another decision")
                return copy(entry)
            entry.state = "saving"
            entry.confirm_digest = digest
            return copy(entry)

    def release(self, proposal_id: UUID) -> None:
        with self._lock:
            entry = self._items.get(proposal_id)
            if entry is not None and entry.state == "saving":
                entry.state, entry.confirm_digest = "pending", None

    def confirmed(self, proposal_id: UUID, result: MemoryItemResponse) -> None:
        with self._lock:
            entry = self._items.get(proposal_id)
            if entry is not None:
                entry.state, entry.memory_id, entry.updated_at = (
                    "confirmed",
                    result.memory_id,
                    result.updated_at,
                )
                entry.proposal, entry.dependencies = None, ()  # Drop raw pending content.

    def discard(self, proposal_id: UUID, owner: str, session: str, now: datetime) -> None:
        with self._lock:
            self._prune(now)
            entry = self._items.get(proposal_id)
            if entry is None or entry.owner != owner or entry.session != session:
                raise HTTPException(404, "Memory proposal not found")
            if entry.state not in ("pending", "trip_only"):
                raise HTTPException(409, "Memory proposal is already being confirmed or consumed")
            del self._items[proposal_id]

    def apply_to_trip(
        self,
        proposal_id: UUID,
        owner: str,
        session: str,
        profile: TripProfile,
        now: datetime,
        session_expires_at: datetime | None = None,
    ) -> TripOnlyMemoryResponse:
        with self._lock:
            self._prune(now)
            entry = self._items.get(proposal_id)
            if entry is None or entry.owner != owner or entry.session != session:
                raise HTTPException(404, "Memory proposal not found")
            if entry.trip_id is None or entry.trip_destination is None:
                raise HTTPException(422, "Trip-only use requires a trip-bound proposal")
            if entry.state not in ("pending", "trip_only"):
                raise HTTPException(409, "Memory proposal already has another decision")
            digest = trip_profile_digest(profile)
            if entry.state == "trip_only" and entry.profile_digest != digest:
                raise HTTPException(409, "Trip profile changed; request a new proposal")
            if entry.state == "pending":
                assert entry.proposal is not None
                content = entry.proposal
                if "trip_only" not in content.available_actions:
                    raise HTTPException(422, "Preference destination differs from the trip")
                entry.constraint = UserPreferenceMemoryItem(
                    memory_id=proposal_id,
                    kind=content.kind,
                    scope="destination",
                    destination_id=entry.trip_destination,
                    sensitivity=content.sensitivity,
                    value=content.value.model_dump(mode="json"),
                    source="Explicit trip-only confirmation",
                )
                entry.profile_digest = digest
                entry.state = "trip_only"
                entry.proposal, entry.dependencies = None, ()
            if session_expires_at is not None:
                entry.expires_at = min(entry.expires_at, session_expires_at)
            if entry.expires_at <= now:
                del self._items[proposal_id]
                raise HTTPException(404, "Memory proposal context has expired")
            self._wake.set()
            return TripOnlyMemoryResponse(
                constraint_id=proposal_id,
                trip_id=entry.trip_id,
                destination_id=entry.trip_destination,
                expires_at=entry.expires_at,
            )

    def resolve_constraints(
        self,
        owner: str,
        jti: str,
        trip_id: UUID,
        profile: TripProfile,
        ids: tuple[UUID, ...],
        snapshot: UserPreferenceSnapshot,
    ) -> UserPreferenceSnapshot:
        session = hashlib.sha256(jti.encode()).hexdigest()
        digest = trip_profile_digest(profile)
        ids = tuple(dict.fromkeys(ids))

        def valid_entries(now: datetime) -> list[_Pending]:
            self._prune(now)
            entries: list[_Pending] = []
            for key in ids:
                entry = self._items.get(key)
                if (
                    entry is None
                    or entry.owner != owner
                    or entry.session != session
                    or entry.state != "trip_only"
                    or entry.trip_id != trip_id
                    or entry.trip_destination != profile.destination_id
                ):
                    raise HTTPException(404, "Trip-only constraint not found or expired")
                if entry.profile_digest != digest:
                    raise HTTPException(409, "Trip profile changed; request a new proposal")
                entries.append(entry)
            return entries

        with self._lock:
            entries = valid_entries(datetime.now(UTC))
            result = snapshot.model_copy(
                update={
                    "trip_only_constraints": tuple(
                        entry.constraint for entry in entries if entry.constraint is not None
                    ),
                    "session_expires_at": min(entry.expires_at for entry in entries),
                }
            )

        def is_active() -> bool:
            with self._lock:
                try:
                    valid_entries(datetime.now(UTC))
                    return True
                except HTTPException:
                    return False

        result.bind_session_check(is_active)
        return result

    def session_deadline(
        self, owner: str, jti: str, trip_id: UUID, ids: tuple[UUID, ...]
    ) -> datetime:
        session = hashlib.sha256(jti.encode()).hexdigest()
        entries = [self.read(key, owner, session, datetime.now(UTC)) for key in ids]
        if any(entry.state != "trip_only" or entry.trip_id != trip_id for entry in entries):
            raise HTTPException(404, "Trip-only constraint not found or expired")
        return min(entry.expires_at for entry in entries)

    def validate_trip_only_constraint(
        self,
        *,
        constraint_id: UUID,
        owner: str,
        session: str,
        trip_id: UUID,
        destination_id: str,
        profile_digest: str,
        now: datetime,
    ) -> None:
        """Verify a trip-only RAM binding is still active at ``now`` without extending TTL."""
        with self._lock:
            self._prune(now)
            entry = self._items.get(constraint_id)
            if (
                entry is None
                or entry.owner != owner
                or entry.session != session
                or entry.state != "trip_only"
                or entry.trip_id != trip_id
                or entry.trip_destination != destination_id
                or entry.expires_at <= now
                or entry.profile_digest != profile_digest
            ):
                raise HTTPException(
                    409,
                    "Trip-only constraint expired, was revoked, or no longer matches this session; "
                    "re-apply the constraint and regenerate the itinerary preview",
                )


PENDING_MEMORY_PROPOSALS = MemoryProposalStore(auto_cleanup=True)


class MemoryProposalService:
    def __init__(
        self,
        memory: MemoryService,
        *,
        store: MemoryProposalStore | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.memory = memory
        self.db = memory.db
        self.store = store if store is not None else PENDING_MEMORY_PROPOSALS
        self.clock = clock or (lambda: datetime.now(UTC))

    async def suggest_for_input(
        self,
        user: AuthenticatedUser,
        prepared: PreparedMemoryInput,
        *,
        trip_id: UUID | None = None,
    ) -> MemoryProposalResultResponse | None:
        """Optional response-only proposal. Never roll back a successful caller write."""
        if prepared.unsupported_destination:
            supported = ", ".join(city.name_vi for city in DestinationRegistry().catalog())
            return MemoryProposalResultResponse(
                status="needs_clarification",
                message=f"Điểm đến trong sở thích chưa được hỗ trợ. Ứng dụng hỗ trợ {supported}. Chưa có sở thích nào được lưu từ nội dung này.",
            )
        if not prepared.candidates:
            if prepared.needs_clarification:
                return MemoryProposalResultResponse(
                    status="needs_clarification",
                    message=(
                        "Phần thông tin sức khỏe hoặc cá nhân trong tin nhắn chưa được dùng để lập kế hoạch và không được lưu. "
                        "Nếu cần trợ lý lưu ý, hãy nêu ngắn gọn, ví dụ “dị ứng đậu phộng” hoặc “không leo được cầu thang”."
                    ),
                )
            return None
        statement = "; ".join(prepared.candidates)
        if len(statement) > 2000:
            return MemoryProposalResultResponse(
                status="needs_clarification",
                message="Hãy tách các sở thích thành những phát biểu ngắn để xác nhận từng mục.",
            )
        try:
            result = await self.propose(
                user.user_id,
                user.jti,
                CreateMemoryProposalRequest(statement=statement, trip_id=trip_id),
                session_expires_at=user.expires_at,
            )
            if prepared.needs_clarification:
                result = result.model_copy(
                    update={
                        "message": "Chỉ áp dụng các mục bạn chọn. Một số lưu ý chưa đủ rõ; hãy nêu lại trước khi dựa vào lịch trình."
                    }
                )
            return result
        except Exception:
            return MemoryProposalResultResponse(
                status="unavailable",
                message="Chưa tạo được đề xuất. Hãy thử lại; thông tin riêng tư chưa được lưu.",
            )

    def filter_active_suggestion(
        self,
        user: AuthenticatedUser,
        suggestion: MemoryProposalResultResponse | None,
    ) -> MemoryProposalResultResponse | None:
        """Keep only proposals that are still pending in RAM, unexpired, and bound to this JWT."""
        if suggestion is None or suggestion.status != "proposed":
            return suggestion
        now = self.clock()
        session = self._session(user.jti)
        active = tuple(
            item
            for item in suggestion.proposals
            if item.confirmation_expires_at > now
            and self.store.is_pending(item.proposal_id, user.user_id, session, now)
        )
        if not active:
            return None
        if len(active) == len(suggestion.proposals):
            return suggestion
        return suggestion.model_copy(update={"proposals": active})

    @staticmethod
    def _session(jti: str) -> str:
        return hashlib.sha256(jti.encode()).hexdigest()

    async def _trip(self, owner: str, trip_id: UUID, *, lock: bool = False) -> TripStateModel:
        stmt = (
            select(TripStateModel)
            .where(
                TripStateModel.trip_id == trip_id,
                TripStateModel.user_id == owner,
                TripStateModel.deleted_at.is_(None),
                TripStateModel.expires_at > self.clock(),
            )
            .execution_options(populate_existing=True)
        )
        if lock:
            stmt = stmt.with_for_update()
        row = (await self.db.execute(stmt)).scalar_one_or_none()
        if row is None:
            raise HTTPException(404, "Trip not found")
        return row

    async def propose(
        self,
        owner: str,
        jti: str,
        body: CreateMemoryProposalRequest,
        *,
        session_expires_at: datetime | None = None,
    ) -> MemoryProposalResultResponse:
        entries: list[_Pending] = []
        now = self.clock()
        try:
            trip = await self._trip(owner, body.trip_id) if body.trip_id is not None else None
            destination = body.destination_id
            if trip is not None:
                if destination is not None and destination != trip.destination_id:
                    raise HTTPException(404, "Trip not found")
                destination = trip.destination_id
            if body.scope == "destination" and destination is None:
                raise HTTPException(422, "Trip has no destination for destination-scoped memory")
            self.memory._destination(destination)
            contents = extract_memory_contents(body, destination)
            for content in contents:
                related, conflicts = await self.memory.preview(owner, content)
                if content.sensitivity != "sensitive" and any(
                    item.sensitivity == "sensitive" for item in related
                ):
                    content = content.model_copy(update={"sensitivity": "sensitive"})
                    related, conflicts = await self.memory.preview(owner, content)
                days: Literal[30, 90] = 30 if content.sensitivity == "sensitive" else 90
                deadline = min(
                    [now + PROPOSAL_TTL, *(item.expires_at for item in related)]
                    + ([trip.expires_at] if trip is not None else [])
                )
                if session_expires_at is not None:
                    deadline = min(deadline, session_expires_at)
                proposal = MemoryProposalResponse(
                    **content.model_dump(),
                    proposal_id=uuid4(),
                    created_at=now,
                    retention_days=days,
                    proposed_expires_at=now + timedelta(days=days),
                    confirmation_expires_at=deadline,
                    requires_sensitive_consent=content.sensitivity == "sensitive",
                    conflicting_memory_ids=tuple(item.memory_id for item in conflicts),
                    conflicting_memories=conflicts,
                    trip_id=trip.trip_id if trip else None,
                    trip_version=trip.version if trip else None,
                    available_actions=("save", "trip_only", "discard")
                    if (
                        trip is not None
                        and trip.destination_id is not None
                        and (
                            content.scope == "global"
                            or content.destination_id == trip.destination_id
                        )
                    )
                    else ("save", "discard"),
                )
                entries.append(
                    _Pending(
                        owner,
                        self._session(jti),
                        deadline,
                        proposal,
                        related,
                        trip.trip_id if trip else None,
                        trip.version if trip else None,
                        trip.destination_id if trip else None,
                    )
                )
        finally:
            await self.db.rollback()  # End read transaction before waiting for confirmation.
        if not entries:
            return MemoryProposalResultResponse(
                status="needs_clarification",
                message="Hãy nêu rõ sở thích của bạn; chưa có thông tin đủ rõ để đề xuất lưu.",
            )
        issued_at = self.clock()
        if any(entry.expires_at <= issued_at for entry in entries):
            raise HTTPException(404, "Memory proposal context has expired")
        self.store.issue(tuple(entries), issued_at)
        return MemoryProposalResultResponse(
            status="proposed",
            proposals=tuple(entry.proposal for entry in entries if entry.proposal is not None),
            message="Chọn lưu cho lần sau, chỉ áp dụng cho chuyến này (nếu có trip) hoặc bỏ thông tin.",
        )

    async def _check_bindings(
        self, owner: str, entry: _Pending, *, lock_trip: bool = False
    ) -> None:
        if entry.trip_id is not None:
            trip = await self._trip(owner, entry.trip_id, lock=lock_trip)
            if trip.version != entry.trip_version or trip.destination_id != entry.trip_destination:
                raise HTTPException(409, "Trip changed; request a new memory proposal")
        for dependency in entry.dependencies:
            current = await self.memory.get(owner, dependency.memory_id)
            if current.updated_at != dependency.updated_at:
                raise HTTPException(409, "Related memory changed; request a new proposal")

    async def get(self, owner: str, jti: str, proposal_id: UUID) -> MemoryProposalResponse:
        entry = self.store.read(proposal_id, owner, self._session(jti), self.clock())
        if entry.proposal is None:
            raise HTTPException(404, "Memory proposal not found")
        try:
            await self._check_bindings(owner, entry)
            if self.clock() >= entry.expires_at:
                raise HTTPException(404, "Memory proposal not found")
            return entry.proposal
        finally:
            await self.db.rollback()

    def decline(self, owner: str, jti: str, proposal_id: UUID) -> None:
        self.store.discard(proposal_id, owner, self._session(jti), self.clock())

    async def apply_to_trip(
        self,
        owner: str,
        jti: str,
        proposal_id: UUID,
        body: ApplyMemoryProposalToTripRequest,
        *,
        session_expires_at: datetime | None = None,
    ) -> TripOnlyMemoryResponse:
        entry = self.store.read(proposal_id, owner, self._session(jti), self.clock())
        if entry.trip_id is None:
            raise HTTPException(422, "Trip-only use requires a trip-bound proposal")
        try:
            trip = await self._trip(owner, entry.trip_id)
            if (
                trip.version != body.expected_version
                or trip.destination_id != entry.trip_destination
            ):
                raise HTTPException(409, "Trip changed; load its latest version")
            if entry.state == "pending":
                await self._check_bindings(owner, entry)
            try:
                profile = TripProfile.model_validate((trip.state_json or {}).get("profile"))
            except ValidationError:
                raise HTTPException(409, "Trip profile is not ready") from None
            return self.store.apply_to_trip(
                proposal_id, owner, self._session(jti), profile, self.clock(), session_expires_at
            )
        finally:
            await self.db.rollback()

    async def confirm(
        self, owner: str, jti: str, proposal_id: UUID, body: ConfirmMemoryProposalRequest
    ) -> MemoryItemResponse:
        digest = hashlib.sha256(body.model_dump_json().encode()).hexdigest()
        entry = self.store.claim(proposal_id, owner, self._session(jti), digest, self.clock())
        if entry.state == "confirmed":
            assert entry.memory_id is not None
            current = await self.memory.get(owner, entry.memory_id)
            if current.updated_at != entry.updated_at:
                raise HTTPException(409, "Memory has changed; load the latest version")
            return current
        assert entry.proposal is not None
        try:
            proposal = entry.proposal
            if proposal.requires_sensitive_consent and not body.consent_to_sensitive_storage:
                raise HTTPException(422, "Sensitive storage requires separate explicit consent")
            if body.replace_memory_id is not None:
                conflict = next(
                    (
                        item
                        for item in proposal.conflicting_memories
                        if item.memory_id == body.replace_memory_id
                    ),
                    None,
                )
                if conflict is None:
                    raise HTTPException(422, "Replacement must be one of the displayed conflicts")
                if conflict.updated_at != body.expected_updated_at:
                    raise HTTPException(409, "Conflict changed; request a new proposal")
            elif proposal.conflicting_memory_ids:
                raise HTTPException(409, "Confirm which conflicting memory should be replaced")
            await self.memory.lock_owner(owner)
            await self._check_bindings(owner, entry, lock_trip=True)
            if self.clock() >= entry.expires_at:
                raise HTTPException(404, "Memory proposal not found")
            content = proposal.model_dump(include=set(MemoryContent.model_fields))
            content["consent_to_sensitive_storage"] = body.consent_to_sensitive_storage
            key = f"proposal-confirm:{proposal_id}"
            if body.replace_memory_id is None:
                result = await self.memory.create(
                    owner, CreateMemoryRequest.model_validate(content), key
                )
            else:
                result = await self.memory.update(
                    owner,
                    body.replace_memory_id,
                    UpdateMemoryRequest.model_validate(
                        {**content, "expected_updated_at": body.expected_updated_at}
                    ),
                    key,
                )
            self.store.confirmed(proposal_id, result)
            return result
        except (Exception, asyncio.CancelledError):
            try:
                await self.db.rollback()
            finally:
                self.store.release(proposal_id)
            raise

    async def validate_itinerary_dependencies(
        self,
        user: AuthenticatedUser,
        candidate: ItineraryCandidate,
        *,
        current_profile: TripProfile | None = None,
    ) -> None:
        """Revalidate every saved-memory and trip-only dependency before commit (D-29).

        Raises HTTP 409 on missing, expired, changed, revoked or JWT-mismatched dependencies.
        Never extends trip-only RAM TTL or silently drops a constraint.
        """
        now = self.clock()
        session_hash = self._session(user.jti)
        expected_profile_digest = trip_profile_digest(current_profile or candidate.profile)

        for dep in candidate.dependencies:
            if dep.kind == "memory":
                if dep.expires_at is not None and dep.expires_at <= now:
                    raise HTTPException(
                        409, "Memory dependency expired; regenerate the itinerary preview"
                    )
                try:
                    current = await self.memory.get(user.user_id, dep.ref_id)
                except HTTPException as exc:
                    if exc.status_code in (404, 409):
                        raise HTTPException(
                            409,
                            "Memory dependency was deleted or expired; regenerate the itinerary preview",
                        ) from None
                    raise
                if current.expires_at <= now:
                    raise HTTPException(
                        409, "Memory dependency expired; regenerate the itinerary preview"
                    )
                if current.sensitivity == "sensitive" and current.consent_at is None:
                    raise HTTPException(
                        409,
                        "Sensitive memory consent is no longer valid; regenerate the itinerary preview",
                    )
                if dep.revision is None or current.updated_at.isoformat() != dep.revision:
                    raise HTTPException(
                        409, "Memory dependency changed; regenerate the itinerary preview"
                    )
                if (
                    current.scope == "destination"
                    and current.destination_id != candidate.destination_id
                ):
                    raise HTTPException(
                        409, "Memory dependency destination mismatch; regenerate the preview"
                    )
            elif dep.kind == "trip_only_constraint":
                if candidate.target_trip_id is None:
                    raise HTTPException(
                        409,
                        "Trip-only constraint cannot bind an unpersisted create candidate",
                    )
                if dep.trip_id is not None and dep.trip_id != candidate.target_trip_id:
                    raise HTTPException(
                        409, "Trip-only constraint trip binding mismatch; regenerate the preview"
                    )
                if (
                    dep.destination_id is not None
                    and dep.destination_id != candidate.destination_id
                ):
                    raise HTTPException(
                        409,
                        "Trip-only constraint destination binding mismatch; regenerate the preview",
                    )
                if dep.expires_at is not None and dep.expires_at <= now:
                    raise HTTPException(
                        409,
                        "Trip-only constraint expired; re-apply the constraint and regenerate the preview",
                    )
                if dep.binding_digest is None or dep.binding_digest != expected_profile_digest:
                    raise HTTPException(
                        409,
                        "Trip profile changed since trip-only constraint was bound; regenerate the preview",
                    )
                self.store.validate_trip_only_constraint(
                    constraint_id=dep.ref_id,
                    owner=user.user_id,
                    session=session_hash,
                    trip_id=candidate.target_trip_id,
                    destination_id=candidate.destination_id,
                    profile_digest=expected_profile_digest,
                    now=now,
                )
