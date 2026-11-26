from typing import Annotated

from fastapi import Depends

from src.modules.memory.memory_dependency import get_memory_service
from src.modules.memory.memory_service import MemoryService
from src.modules.memory_proposal.memory_proposal_service import MemoryProposalService


def get_memory_proposal_service(
    memory: Annotated[MemoryService, Depends(get_memory_service)],
) -> MemoryProposalService:
    return MemoryProposalService(memory)
