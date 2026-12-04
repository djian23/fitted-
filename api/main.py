import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

load_dotenv()

from routers import brands, creators, messages, pipeline, stats, webhooks

app = FastAPI(title="Fitted Prospection API", version="1.0.0")


@app.on_event("startup")
def apply_schema():
    from pathlib import Path
    from db import cursor
    sql = (Path(__file__).parent / "schema.sql").read_text()
    with cursor() as cur:
        cur.execute(sql)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(stats.router,    prefix="/api/stats",    tags=["stats"])
app.include_router(pipeline.router, prefix="/api/pipeline", tags=["pipeline"])
app.include_router(brands.router,   prefix="/api/brands",   tags=["brands"])
app.include_router(creators.router, prefix="/api/creators", tags=["creators"])
app.include_router(messages.router, prefix="/api/messages", tags=["messages"])
app.include_router(webhooks.router, prefix="/api/webhooks", tags=["webhooks"])

@app.get("/health")
def health():
    return {"status": "ok"}
