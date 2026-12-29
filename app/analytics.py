"""Numbers for the dashboard. User feedback and AI-judged mood are always kept in separate fields."""
from collections import Counter, defaultdict

from sqlalchemy import select

from . import config, db

RATINGS = ["Happy", "Neutral", "Not happy"]


def report() -> dict:
    chats = db.rows(select(db.conversations).order_by(db.conversations.c.updated_at.desc()))
    messages = db.rows(select(db.messages).order_by(db.messages.c.created_at))
    calls = db.rows(select(db.llm_calls).order_by(db.llm_calls.c.id))

    by_chat, calls_of = defaultdict(list), defaultdict(list)
    for m in messages:
        by_chat[m["conversation_id"]].append(m)
    for c in calls:
        calls_of[c["message_id"]].append(c)

    replies = [m for m in messages if m["role"] == "assistant"]
    questions = [m for m in replies if m["question_type"] != "Greeting or thanks"]
    judged = [m for m in questions if m["answered"] is not None]  # None: the model was down, so we can't say
    unanswered = [m for m in questions if m["answered"] is False]
    total_cost = sum(c["cost_usd"] for c in calls)

    return {
        "totals": {
            "conversations": len(chats),
            "questions": len(questions),
            "answered_share": 1 - len(unanswered) / len(judged) if judged else None,
            "input_tokens": sum(c["input_tokens"] for c in calls),
            "output_tokens": sum(c["output_tokens"] for c in calls),
            "cost_usd": total_cost,
            "cost_per_question": total_cost / len(replies) if replies else 0,
        },
        "question_types": Counter(m["question_type"] for m in replies).most_common(),
        # Two sources, never added together.
        "human_feedback": [[r, sum(m["feedback"] == r for m in replies)] for r in RATINGS],
        "ai_mood": [[r, sum(c["ai_mood"] == r for c in chats)] for r in RATINGS],
        "agreement": agreement(chats, by_chat),
        "stages": stages(calls),
        "days": days(calls, replies),
        "conversations": [describe_chat(c, by_chat[c["id"]], calls_of) for c in chats[:100]],
        "unanswered": [question_before(m, by_chat[m["conversation_id"]]) for m in reversed(unanswered)][:25],
        "model": config.GEMINI_MODEL,
        "prices": config.PRICES.get(config.GEMINI_MODEL),
    }


def last_feedback(messages: list[dict]) -> str | None:
    return next((m["feedback"] for m in reversed(messages) if m["feedback"]), None)


def agreement(chats, by_chat) -> dict:
    """In chats that have both, how often the AI's guess matched what the user said."""
    both = [(last_feedback(by_chat[c["id"]]), c["ai_mood"]) for c in chats]
    both = [(human, ai) for human, ai in both if human and ai]
    return {"chats_with_both": len(both), "same": sum(human == ai for human, ai in both)}


def stages(calls) -> list[dict]:
    result = {}
    for c in calls:
        s = result.setdefault(c["stage"], {"stage": c["stage"], "calls": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0})
        s["calls"] += 1
        for key in ("input_tokens", "output_tokens", "cost_usd"):
            s[key] += c[key]
    return sorted(result.values(), key=lambda s: -s["cost_usd"])


def days(calls, replies) -> list[dict]:
    result = defaultdict(lambda: {"questions": 0, "cost_usd": 0.0})
    for m in replies:
        result[m["created_at"].date().isoformat()]["questions"] += 1
    for c in calls:
        result[c["created_at"].date().isoformat()]["cost_usd"] += c["cost_usd"]
    return [{"day": day, **result[day]} for day in sorted(result)][-14:]


def describe_chat(chat: dict, messages: list[dict], calls_of) -> dict:
    """One conversation without its words: types, mood, tokens and cost for the chat and for each question."""
    questions = []
    for m in messages:
        if m["role"] == "assistant":
            used = calls_of[m["id"]]
            questions.append({
                "type": m["question_type"], "answered": m["answered"], "feedback": m["feedback"],
                "input_tokens": sum(c["input_tokens"] for c in used), "output_tokens": sum(c["output_tokens"] for c in used),
                "cost_usd": sum(c["cost_usd"] for c in used),
                "stages": [{k: c[k] for k in ("stage", "input_tokens", "output_tokens", "cost_usd")} for c in used],
            })
    types = Counter(q["type"] for q in questions)
    return {
        "id": chat["id"][:6], "started": chat["created_at"].isoformat() + "Z", "questions": questions,
        "main_type": types.most_common(1)[0][0] if types else None,
        "human_feedback": last_feedback(messages), "ai_mood": chat["ai_mood"], "ai_mood_reason": chat["ai_mood_reason"],
        "input_tokens": sum(q["input_tokens"] for q in questions), "output_tokens": sum(q["output_tokens"] for q in questions),
        "cost_usd": sum(q["cost_usd"] for q in questions),
    }


def question_before(reply: dict, messages: list[dict]) -> dict:
    """The question that got no answer. Contact details were already removed when it was saved."""
    asked = ""
    for m in messages:
        if m["id"] == reply["id"]:
            break
        if m["role"] == "user":
            asked = m["text"]
    return {"question": asked[:200], "type": reply["question_type"], "when": reply["created_at"].isoformat() + "Z"}
