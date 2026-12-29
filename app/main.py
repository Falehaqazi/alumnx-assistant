"""The web server: pages, chat, resume upload, feedback and dashboard numbers."""
import re
import secrets
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.formparsers import MultiPartParser

from . import agent, analytics, config, db

STATIC = Path(__file__).parent / "static"
MultiPartParser.spool_max_size = config.MAX_RESUME_BYTES + 1  # keep an uploaded resume in memory, off the disk


@asynccontextmanager
async def start(_):
    db.create_tables()
    yield


app = FastAPI(title="Alumnx Assistant", lifespan=start, docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.middleware("http")
async def safe_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def current_user(request: Request, response: Response) -> str:
    """There is no login. A long random id in a private cookie brings people back to their own chats."""
    user_id = request.cookies.get("uid", "")
    if not re.fullmatch(r"[0-9a-f]{32}", user_id):
        user_id = uuid.uuid4().hex
        https = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
        response.set_cookie("uid", user_id, max_age=180 * 86400, httponly=True, samesite="lax", secure=https)
    db.ensure_user(user_id)
    return user_id


def open_chat(user_id: str, chat_id: str | None, title: str) -> str:
    if not chat_id:
        return db.create_conversation(user_id, title)
    if not db.owns_conversation(user_id, chat_id):
        raise HTTPException(404, "Chat not found")
    return chat_id


def check_speed(user_id: str):
    if db.recent_message_count(user_id) >= config.MESSAGES_PER_MINUTE:
        raise HTTPException(429, "That's a lot of messages at once. Please wait a minute.")


# ---- Pages ----

@app.get("/")
def chat_page():
    return FileResponse(STATIC / "chat.html")


def dashboard_lock(login: HTTPBasicCredentials | None = Depends(HTTPBasic(auto_error=False))):
    """Set DASHBOARD_PASSWORD to lock the dashboard. Any user name works with it."""
    if config.DASHBOARD_PASSWORD and not (
        login and secrets.compare_digest(login.password.encode(), config.DASHBOARD_PASSWORD.encode())
    ):
        raise HTTPException(401, "Password needed", {"WWW-Authenticate": "Basic"})


@app.get("/dashboard", dependencies=[Depends(dashboard_lock)])
def dashboard_page():
    return FileResponse(STATIC / "dashboard.html")


@app.get("/api/analytics", dependencies=[Depends(dashboard_lock)])
def get_analytics():
    return analytics.report()


@app.get("/health")
def health():
    """Shows what is connected. It never shows the keys."""
    return {"ok": True, "model_connected": bool(config.GEMINI_API_KEY), "jobs_connected": bool(config.ALUMNX_MCP_URL)}


# ---- Chat ----

class NewMessage(BaseModel):
    text: str
    conversation_id: str | None = None


class Feedback(BaseModel):
    message_id: str
    rating: Literal["Happy", "Neutral", "Not happy"]


@app.post("/api/chat")
def send_message(body: NewMessage, user_id: str = Depends(current_user)):
    text = body.text.strip()
    if not text:
        raise HTTPException(422, "Please type a message.")
    if len(text) > config.MAX_MESSAGE_CHARS:
        raise HTTPException(422, f"Please keep messages under {config.MAX_MESSAGE_CHARS} characters.")
    check_speed(user_id)
    chat_id = open_chat(user_id, body.conversation_id, agent.hide_contacts(text)[:60])
    return agent.handle_message(user_id, chat_id, text)


@app.post("/api/resume")
def send_resume(file: UploadFile = File(...), conversation_id: str = Form(""), user_id: str = Depends(current_user)):
    check_speed(user_id)
    data = file.file.read(config.MAX_RESUME_BYTES + 1)
    chat_id = open_chat(user_id, conversation_id or None, "Resume and jobs")
    return agent.handle_resume(user_id, chat_id, data)


@app.get("/api/conversations")
def my_conversations(user_id: str = Depends(current_user)):
    return db.list_conversations(user_id)


@app.get("/api/conversations/{chat_id}")
def one_conversation(chat_id: str, user_id: str = Depends(current_user)):
    if not db.owns_conversation(user_id, chat_id):
        raise HTTPException(404, "Chat not found")
    return db.get_messages_with_usage(chat_id)


@app.post("/api/feedback")
def send_feedback(body: Feedback, user_id: str = Depends(current_user)):
    if not db.set_feedback(user_id, body.message_id, body.rating):
        raise HTTPException(404, "Message not found")
    return {"saved": True}


@app.get("/api/memory")
def my_memory(user_id: str = Depends(current_user)):
    memory = db.get_memory(user_id)
    profile = memory.get("profile") or {}
    return {"facts": memory.get("facts", []), "skills": profile.get("skills", []), "roles": profile.get("target_roles", [])}


@app.delete("/api/me")
def delete_everything(response: Response, user_id: str = Depends(current_user)):
    db.delete_user(user_id)
    response.delete_cookie("uid")
    return {"deleted": True}
