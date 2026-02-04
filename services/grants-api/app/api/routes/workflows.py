from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel

from app.services.queue import QueueClient

router = APIRouter()
queue_client = QueueClient()


class WorkflowRunRequest(BaseModel):
    run_mode: str = "auto"  # auto | manual


@router.post("/applications/{application_id}/run")
async def run_application_workflow(application_id: UUID, payload: WorkflowRunRequest):
    draft_job = queue_client.enqueue(
        "redtape_agents.tasks.draft_application",
        str(application_id),
    )
    audit_job = queue_client.enqueue(
        "redtape_agents.tasks.audit_application",
        str(application_id),
    )
    return {
        "application_id": application_id,
        "status": "queued",
        "run_mode": payload.run_mode,
        "jobs": [draft_job.id, audit_job.id],
    }


@router.post("/grants/refresh")
async def refresh_grants_catalog():
    job = queue_client.enqueue("redtape_agents.tasks.research_grants")
    return {"status": "queued", "job_id": job.id}
