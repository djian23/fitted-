import base64
from fastapi import APIRouter, Request

router = APIRouter()

@router.post("/gmail")
async def gmail_webhook(request: Request):
    body = await request.json()
    message = body.get("message", {})
    data = message.get("data", "")
    if data:
        base64.b64decode(data).decode("utf-8")
    return {"ok": True}
