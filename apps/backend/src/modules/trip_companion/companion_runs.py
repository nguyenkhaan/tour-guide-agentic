"""In-process companion run registry (D-26 job pattern, D-27).

Runs live only in this worker: a restart loses running jobs and clients report them as
interrupted instead of re-posting.
"""

import asyncio
from dataclasses import dataclass
from uuid import UUID

from src.modules.trip_companion.companion_dto import CompanionRunResponse

RUN_TTL_SECONDS = 900
MAX_RUN_RECORDS = 256
MAX_ACTIVE_RUNS_PER_USER = 2
MAX_ACTIVE_RUNS_TOTAL = 32
MAX_STEPS = 12


@dataclass
class CompanionRun:
    owner: str
    trip_id: UUID
    destination_id: str
    session_id: UUID
    client_turn_id: str
    fingerprint: str
    response: CompanionRunResponse
    touched: float
    task: asyncio.Task[None] | None = None
    # Set once the answer is being written: Stop then waits instead of cancelling mid-commit.
    persisting: bool = False


COMPANION_RUNS: dict[UUID, CompanionRun] = {}
# (owner, trip_id) -> client_turn_id while a POST is between its checks and registration.
# Reserved synchronously (no await in between), so a concurrent POST for the same trip sees it.
RESERVED: dict[tuple[str, UUID], str] = {}


def prune(now: float) -> None:
    """Drop finished runs past their TTL, then oldest finished runs beyond the cap."""
    for key, record in list(COMPANION_RUNS.items()):
        if record.response.status != "running" and now - record.touched > RUN_TTL_SECONDS:
            del COMPANION_RUNS[key]
    finished = sorted(
        (record.touched, key)
        for key, record in COMPANION_RUNS.items()
        if record.response.status != "running"
    )
    while len(COMPANION_RUNS) >= MAX_RUN_RECORDS and finished:
        del COMPANION_RUNS[finished.pop(0)[1]]


def active_for(owner: str) -> list[CompanionRun]:
    return [
        record
        for record in COMPANION_RUNS.values()
        if record.owner == owner and record.response.status == "running"
    ]


def active_total() -> int:
    running = sum(record.response.status == "running" for record in COMPANION_RUNS.values())
    return running + len(RESERVED)


def reserved_for(owner: str) -> int:
    return sum(key[0] == owner for key in RESERVED)


def find_turn(owner: str, trip_id: UUID, client_turn_id: str) -> CompanionRun | None:
    for record in COMPANION_RUNS.values():
        if (
            record.owner == owner
            and record.trip_id == trip_id
            and record.client_turn_id == client_turn_id
        ):
            return record
    return None
