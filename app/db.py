"""Everything we store, in five small tables. Works with Postgres (server) and SQLite (laptop)."""
import json
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import (Boolean, Column, DateTime, Float, ForeignKey, Integer, MetaData, String, Table, Text,
                        create_engine, delete, func, insert, select, update)

from . import config

url = config.DATABASE_URL
if url.startswith(("postgres://", "postgresql://")):  # tell SQLAlchemy which Postgres driver we use
    url = "postgresql+psycopg://" + url.split("://", 1)[1]
engine = create_engine(url, pool_pre_ping=True)
meta = MetaData()


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def new_id():
    return uuid.uuid4().hex


users = Table("users", meta,
    Column("id", String(32), primary_key=True),
    Column("memory", Text, default="{}"),            # facts and resume profile, as JSON
    Column("created_at", DateTime, default=now))

conversations = Table("conversations", meta,
    Column("id", String(32), primary_key=True, default=new_id),
    Column("user_id", String(32), ForeignKey("users.id"), index=True),
    Column("title", String(80), default="New chat"),
    Column("ai_mood", String(12)),                   # judged by the model
    Column("ai_mood_reason", String(200)),
    Column("created_at", DateTime, default=now),
    Column("updated_at", DateTime, default=now))

messages = Table("messages", meta,
    Column("id", String(32), primary_key=True, default=new_id),
    Column("conversation_id", String(32), ForeignKey("conversations.id"), index=True),
    Column("role", String(10)),                      # "user" or "assistant"
    Column("text", Text),
    Column("extra", Text, default="{}"),             # job cards and sources, as JSON
    Column("question_type", String(40)),
    Column("answered", Boolean),                     # False when the agent said it doesn't know
    Column("feedback", String(12)),                  # given by the user
    Column("created_at", DateTime, default=now))

llm_calls = Table("llm_calls", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("message_id", String(32), ForeignKey("messages.id"), index=True),
    Column("conversation_id", String(32), ForeignKey("conversations.id"), index=True),
    Column("stage", String(40)), Column("model", String(60)),
    Column("input_tokens", Integer), Column("output_tokens", Integer), Column("cost_usd", Float),
    Column("created_at", DateTime, default=now))


def create_tables():
    meta.create_all(engine)


def rows(query) -> list[dict]:
    with engine.connect() as c:
        return [dict(r) for r in c.execute(query).mappings()]


def run(statement):
    with engine.begin() as c:
        c.execute(statement)


# ---- Users and their memory ----

def ensure_user(user_id: str):
    if not rows(select(users.c.id).where(users.c.id == user_id)):
        run(insert(users).values(id=user_id))


def get_memory(user_id: str) -> dict:
    found = rows(select(users.c.memory).where(users.c.id == user_id))
    return json.loads(found[0]["memory"]) if found else {}


def save_memory(user_id: str, memory: dict):
    run(update(users).where(users.c.id == user_id).values(memory=json.dumps(memory)))


def delete_user(user_id: str):
    """Remove a person and everything stored about them."""
    chats = select(conversations.c.id).where(conversations.c.user_id == user_id)
    with engine.begin() as c:
        c.execute(delete(llm_calls).where(llm_calls.c.conversation_id.in_(chats)))
        c.execute(delete(messages).where(messages.c.conversation_id.in_(chats)))
        c.execute(delete(conversations).where(conversations.c.user_id == user_id))
        c.execute(delete(users).where(users.c.id == user_id))


# ---- Conversations and messages ----

def create_conversation(user_id: str, title: str) -> str:
    chat_id = new_id()
    run(insert(conversations).values(id=chat_id, user_id=user_id, title=title[:80]))
    return chat_id


def owns_conversation(user_id: str, chat_id: str) -> bool:
    return bool(rows(select(conversations.c.id).where(conversations.c.id == chat_id, conversations.c.user_id == user_id)))


def list_conversations(user_id: str) -> list[dict]:
    return rows(select(conversations.c.id, conversations.c.title, conversations.c.updated_at)
                .where(conversations.c.user_id == user_id).order_by(conversations.c.updated_at.desc()).limit(50))


def get_messages(chat_id: str, last: int = 200) -> list[dict]:
    found = rows(select(messages).where(messages.c.conversation_id == chat_id)
                 .order_by(messages.c.created_at.desc()).limit(last))
    for m in found:
        m["extra"] = json.loads(m["extra"] or "{}")
    return found[::-1]


def get_messages_with_usage(chat_id: str) -> list[dict]:
    """A chat for the screen: every message with its tokens and cost."""
    found, calls = get_messages(chat_id), rows(select(llm_calls).where(llm_calls.c.conversation_id == chat_id))
    for m in found:
        m["usage"] = [{k: c[k] for k in ("stage", "input_tokens", "output_tokens", "cost_usd")}
                      for c in calls if c["message_id"] == m["id"]]
    return found


def add_message(chat_id: str, role: str, text: str, extra=None, question_type=None, answered=None) -> str:
    message_id = new_id()
    with engine.begin() as c:
        c.execute(insert(messages).values(id=message_id, conversation_id=chat_id, role=role, text=text, created_at=now(),
                                          extra=json.dumps(extra or {}), question_type=question_type, answered=answered))
        c.execute(update(conversations).where(conversations.c.id == chat_id).values(updated_at=now()))
    return message_id


def set_ai_mood(chat_id: str, mood: str, reason: str):
    run(update(conversations).where(conversations.c.id == chat_id).values(ai_mood=mood, ai_mood_reason=reason[:200]))


def set_feedback(user_id: str, message_id: str, rating: str) -> bool:
    """Save a user's rating, only on a reply in one of their own chats."""
    own = select(conversations.c.id).where(conversations.c.user_id == user_id)
    with engine.begin() as c:
        done = c.execute(update(messages).where(messages.c.id == message_id, messages.c.role == "assistant",
                                                messages.c.conversation_id.in_(own)).values(feedback=rating))
        return done.rowcount == 1


# ---- Tokens and limits ----

def add_calls(chat_id: str, message_id: str, calls):
    if calls:
        with engine.begin() as c:
            c.execute(insert(llm_calls), [dict(vars(u), conversation_id=chat_id, message_id=message_id) for u in calls])


def spent_today() -> float:
    start = now().replace(hour=0, minute=0, second=0, microsecond=0)
    return rows(select(func.coalesce(func.sum(llm_calls.c.cost_usd), 0.0).label("total"))
                .where(llm_calls.c.created_at >= start))[0]["total"]


def recent_message_count(user_id: str) -> int:
    since = now() - timedelta(minutes=1)
    return rows(select(func.count().label("n")).select_from(messages.join(conversations))
                .where(conversations.c.user_id == user_id, messages.c.role == "user", messages.c.created_at >= since))[0]["n"]
