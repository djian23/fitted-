from fastapi import APIRouter, HTTPException

from db import execute, fetchall

router = APIRouter()

JOBS = {"enrich_websites", "score_all", "send_sequences", "poll_replies", "recurring_searches", "analyse_ia"}


@router.get("")
def recent_jobs():
    return {"data": fetchall("""
        SELECT DISTINCT ON (job) job, status, error, requested_at, started_at, finished_at
        FROM job_requests ORDER BY job, requested_at DESC""")}


@router.post("/{job}", status_code=202)
def request_job(job: str):
    if job not in JOBS:
        raise HTTPException(404, f"Job inconnu : {job}")
    if fetchall("SELECT id FROM job_requests WHERE job = %s AND status IN ('pending', 'running')", [job]):
        raise HTTPException(409, "Ce job est déjà en attente ou en cours")
    return execute("INSERT INTO job_requests (job) VALUES (%s) RETURNING *", [job])
