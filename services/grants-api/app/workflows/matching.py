from typing import Sequence
from uuid import UUID


async def match_business_to_grants(business_id: UUID) -> Sequence[dict]:
    """Placeholder matching workflow.

    In production this should:
    - Load business profile + evidence
    - Evaluate eligibility rules
    - Score grants and persist matches
    """
    return []
