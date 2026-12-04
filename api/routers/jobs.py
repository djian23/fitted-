from fastapi import APIRouter, HTTPException
from db import fetchall, execute

router = APIRouter()

JOBS = {"scrape_brands", "scrape_creators", "enrich_websites", "score_all", "send_sequences", "poll_replies"}


@router.get("")
def recent_jobs():
    rows = fetchall("""
        SELECT DISTINCT ON (job) job, status, error, requested_at, started_at, finished_at
        FROM job_requests
        ORDER BY job, requested_at DESC
    """)
    return {"data": rows}


@router.post("/{job}", status_code=202)
def request_job(job: str):
    if job not in JOBS:
        raise HTTPException(404, f"Job inconnu : {job}")
    pending = fetchall(
        "SELECT id FROM job_requests WHERE job = %s AND status IN ('pending', 'running')", [job]
    )
    if pending:
        raise HTTPException(409, "Ce job est déjà en attente ou en cours")
    return execute("INSERT INTO job_requests (job) VALUES (%s) RETURNING *", [job])
