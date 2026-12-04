import hmac
import os
import time
from collections import defaultdict
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

load_dotenv()

import demo
from db import DEMO, cursor, is_demo
from routers import jobs, matching, messages, pipeline, prospects, searches, sequences, settings, stats, tasks
from routers import contacts, contracts, sign, suppressions
from routers import form_public, forms
from routers import conversations
from routers import mailbox
from routers import unipile as unipile_router
from routers import logs

app = FastAPI(title="Fitted CRM API", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)
# Exceptions non gérées → journal d'erreurs, puis relancées (réponse 500 inchangée). Sous DemoSwitch : une erreur en
# mode démo va dans le journal de la démo.
app.add_middleware(logs.ErrorCapture)


class DemoSwitch:
    """En-tête x-demo: 1 → la requête travaille sur le schéma « demo » (données fictives)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and (dict(scope.get("headers") or []).get(b"x-demo") == b"1"):
            token = DEMO.set(True)
            try:
                await self.app(scope, receive, send)
            finally:
                DEMO.reset(token)
        else:
            await self.app(scope, receive, send)


app.add_middleware(DemoSwitch)


@app.on_event("startup")
def apply_schema():
    sql = (Path(__file__).parent / "schema.sql").read_text()
    with cursor() as cur:
        cur.execute(sql)


# Essais ratés par adresse : la clé d'accès peut être un simple mot de passe,
# on bloque donc une adresse après trop d'erreurs.
MAX_FAILURES, WINDOW = 10, 15 * 60
_failures: dict[str, list[float]] = defaultdict(list)


def _client(request: Request) -> str:
    # Derrière Railway : X-Real-IP, sinon la dernière adresse ajoutée par le proxy (la première est falsifiable).
    real = request.headers.get("x-real-ip", "").strip()
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[-1].strip()
    return real or forwarded or (request.client.host if request.client else "?")


def require_admin(request: Request, x_api_key: str = Header(default="")):
    expected = os.environ.get("API_SECRET_KEY", "")
    if not expected:
        raise HTTPException(503, "API_SECRET_KEY non configurée")
    ip, now = _client(request), time.time()
    recent = [t for t in _failures[ip] if now - t < WINDOW]
    if len(recent) >= MAX_FAILURES:
        _failures[ip] = recent
        raise HTTPException(429, "Trop d'essais ratés. Réessaie dans 15 minutes.")
    if not hmac.compare_digest(x_api_key.encode(), expected.encode()):
        _failures[ip] = recent + [now]
        raise HTTPException(401, "Clé admin invalide")
    _failures.pop(ip, None)
    if is_demo():
        path = request.url.path
        if (request.method != "GET" and path.startswith(("/api/settings", "/api/jobs"))) or path.startswith("/api/settings/google"):
            raise HTTPException(403, "Indisponible en mode démo : rien n'est enregistré ni envoyé.")
        demo.prepare()


admin = [Depends(require_admin)]
for prefix, router in [
    ("stats", stats.router), ("pipeline", pipeline.router),
    ("brands", prospects.make_router("brand")), ("creators", prospects.make_router("creator")),
    ("searches", searches.router), ("sequences", sequences.router), ("messages", messages.router),
    ("tasks", tasks.router), ("matching", matching.router), ("settings", settings.router), ("jobs", jobs.router),
    ("demo", demo.router), ("contracts", contracts.router), ("suppressions", suppressions.router),
    ("contacts", contacts.router), ("forms", forms.router), ("logs", logs.router),
]:
    app.include_router(router, prefix=f"/api/{prefix}", tags=[prefix], dependencies=admin)
app.include_router(conversations.router, prefix="/api/conversations", tags=["conversations"], dependencies=admin)
app.include_router(mailbox.router, prefix="/api/mailbox", tags=["mailbox"], dependencies=admin)
app.include_router(unipile_router.router, prefix="/api/unipile", tags=["unipile"], dependencies=admin)
app.include_router(unipile_router.public_router)    # webhook et retour de connexion Unipile : en-tête ou secret vérifié

app.include_router(settings.public_router)
app.include_router(sign.router)          # page publique de signature : le lien personnel tient lieu d'accès
app.include_router(form_public.router)   # pages publiques des formulaires (lien personnel ou lien public)


@app.get("/health")
def health():
    return {"status": "ok"}
