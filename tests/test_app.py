"""The main promises of the app, each checked end to end where possible."""
import json

import pytest
from fastapi.testclient import TestClient

from app import agent, config, db, jobs, kb, main, portal, safety
from tests import make_resume

PLAN = {"tool": "knowledge", "question": "What is the fee for the AI FDE Accelerator?", "search_words": ["fee", "GST"],
        "question_type": "Programs and fees", "mood": "Neutral", "mood_reason": "plain question",
        "remember": [], "job_role": "", "job_city": "", "job_remote": False, "job_number": 0, "reply": ""}
NOT_FOUND = {"found": False, "answer": "", "sections": []}


def found(text):
    return {"found": True, "answer": text, "sections": ["S11"]}

PROFILE = {"skills": ["Python", "RAG", "LangGraph", "FastAPI", "Quantum Cooking"], "years_experience": 1,
           "target_roles": ["AI Engineer"], "city": "Hyderabad", "education": "B.Tech in Computer Science", "summary": "Builds AI agents."}


def say(web, text, chat=None):
    reply = web.post("/api/chat", json={"text": text, "conversation_id": chat})
    assert reply.status_code == 200, reply.text
    return reply.json()


# ---- Answers come from the document ----

def test_answer_with_tokens_and_cost(web, gemini):
    gemini.replies = {"plan": PLAN, "answer": found("It is **₹20,060** including GST.")}
    reply = say(web, "accelerator fee?")
    assert "20,060" in reply["text"]
    assert [u["stage"] for u in reply["usage"]] == ["Plan", "Answer"]
    # 1,000 in and 100 out (20 of them thinking tokens) at $0.30 and $2.50 per million
    assert reply["usage"][0]["output_tokens"] == 100
    assert reply["usage"][0]["cost_usd"] == pytest.approx(0.00055)


def test_reads_full_document_before_giving_up(web, gemini):
    gemini.replies = {"plan": PLAN, "answer": [NOT_FOUND, found("It is ₹20,060.")]}
    reply = say(web, "fee?")
    assert "20,060" in reply["text"]
    assert reply["usage"][-1]["stage"] == "Answer, full document"


def test_says_it_does_not_know(web, gemini):
    gemini.replies = {"plan": PLAN | {"question": "refund policy"}, "answer": NOT_FOUND}
    assert say(web, "refund policy?")["text"] == agent.DONT_KNOW


def test_made_up_number_is_never_sent(web, gemini):
    gemini.replies = {"plan": PLAN, "answer": found("It costs ₹14,999.")}
    assert say(web, "fee?")["text"] == agent.DONT_KNOW


@pytest.mark.parametrize("answer, bad", [
    ("Fee: ₹20,060 incl. GST", set()), ("Write to support@alumnx.com", set()), ("See alumnx.com", set()),
    ("1. Python\n2. RAG", set()), ("Write to help@alumnx.com", {"help@alumnx.com"}), ("It takes 8.5 weeks", {"8.5"}),
    ("Pay at alumnx-pay.com", {"alumnx-pay.com"}),
])
def test_fact_check(answer, bad):
    assert safety.unsupported_facts(answer, kb.FULL_TEXT) == bad


def test_the_knowledge_base_is_the_only_source():
    assert [f.name for f in kb.DOCUMENT.parent.iterdir()] == ["knowledge_base.md"]


# ---- When Gemini is down ----

def test_one_retry_then_success(web, gemini):
    gemini.fail_next = 1
    gemini.replies = {"plan": PLAN, "answer": found("₹20,060")}
    assert "20,060" in say(web, "fee?")["text"]


def test_fallback_without_key(web):
    assert "20,060" in say(web, "What is the fee for the AI FDE Accelerator?")["text"]
    assert say(web, "What is the wifi password?")["text"] == agent.CANT_CHECK


def test_fallback_on_broken_reply(web, gemini):
    gemini.replies = {"plan": "this is not JSON"}
    assert "20,060" in say(web, "What is the fee for the AI FDE Accelerator?")["text"]


def test_daily_budget_stops_model_calls(web, gemini, monkeypatch):
    monkeypatch.setattr(config, "DAILY_BUDGET_USD", 0.0)
    assert say(web, "What is the AI FDE Accelerator?")["usage"] == []
    assert gemini.prompts == []


# ---- Memory and privacy ----

def test_history_is_sent_and_kept(web, gemini):
    gemini.replies = {"plan": PLAN | {"remember": ["Has 3 years of Java experience"]}, "answer": found("₹20,060")}
    first = say(web, "I have 3 years of Java. What is the fee?")
    say(web, "and with placement?", first["conversation_id"])
    assert "I have 3 years of Java" in gemini.prompts[-2]
    assert len(web.get(f"/api/conversations/{first['conversation_id']}").json()) == 4
    say(web, "a new chat")  # memory follows the person into a new conversation
    assert "Has 3 years of Java experience" in gemini.prompts[-2]


def test_other_people_cannot_open_or_rate_my_chat(web):
    reply = say(web, "What is an FDE?")
    with TestClient(main.app) as stranger:
        assert stranger.get("/api/conversations").json() == []
        assert stranger.get(f"/api/conversations/{reply['conversation_id']}").status_code == 404
        assert stranger.post("/api/chat", json={"text": "hi", "conversation_id": reply["conversation_id"]}).status_code == 404
        assert stranger.post("/api/feedback", json={"message_id": reply["id"], "rating": "Happy"}).status_code == 404


def test_contact_details_are_hidden():
    hidden = safety.hide_contacts("Mail me at a.b@x.com or +91 98765 43210, linkedin.com/in/me. I paid 20,060 in 2026.")
    assert "x.com" not in hidden and "98765" not in hidden and "/in/me" not in hidden
    assert "20,060 in 2026" in hidden


def test_delete_everything(web):
    say(web, "What is an FDE?")
    web.delete("/api/me")
    assert web.get("/api/conversations").json() == []


def test_speed_limit(web, monkeypatch):
    monkeypatch.setattr(config, "MESSAGES_PER_MINUTE", 2)
    chat = say(web, "one")["conversation_id"]
    say(web, "two", chat)
    assert web.post("/api/chat", json={"text": "three"}).status_code == 429


# ---- Resume and jobs ----

@pytest.mark.parametrize("name, build", [("cv.pdf", make_resume.pdf), ("cv.docx", make_resume.word)])
def test_resume_to_jobs(web, gemini, jobs_portal, name, build):
    gemini.replies = {"profile": PROFILE}
    reply = web.post("/api/resume", files={"file": (name, build())}).json()
    shown = reply["extra"]["jobs"]
    assert shown[0]["title"] == "AI Engineer" and shown[0]["link"] == "https://jobs.example.com/1"
    assert len([j for j in shown if j["company"] == "Sample Mango Labs"]) == 1  # posted twice, shown once
    assert not any(word in j["title"] for j in shown for word in ("Senior", "Staff", "Principal"))
    # Contact details and the name never reach the model, and nothing of the file is stored.
    assert "98765" not in gemini.prompts[-1] and "asha" not in gemini.prompts[-1].lower()
    assert "Quantum Cooking" not in reply["text"]  # a skill the resume doesn't have
    assert "retrieval quality" not in json.dumps(db.rows(db.select(db.messages)) + db.rows(db.select(db.users)), default=str)


def test_resume_without_model(web, jobs_portal):
    reply = web.post("/api/resume", files={"file": ("cv.pdf", make_resume.pdf())}).json()
    assert "1 year of experience" in reply["text"] and reply["extra"]["jobs"][0]["title"] == "AI Engineer"


def test_follow_up_filters_and_details(web, gemini, jobs_portal):
    gemini.replies = {"profile": PROFILE, "plan": PLAN | {"tool": "jobs", "job_remote": True, "question_type": "Jobs and resume"}}
    chat = web.post("/api/resume", files={"file": ("cv.pdf", make_resume.pdf())}).json()["conversation_id"]
    remote = say(web, "only remote ones", chat)["extra"]["jobs"]
    assert remote and all("Remote" in j["location"] for j in remote)
    gemini.replies["plan"] = PLAN | {"tool": "job_details", "job_number": 1}
    assert remote[0]["title"] in say(web, "tell me about the first one", chat)["text"]


@pytest.mark.parametrize("data", [b"MZ not a resume", b"%PDF-1.4 broken", b"PK broken zip", b""])
def test_bad_files_get_a_clear_reply(web, data):
    reply = web.post("/api/resume", files={"file": ("cv.pdf", data)})
    assert reply.status_code == 200 and "please" in reply.json()["text"].lower()


def test_portal_down_is_said_plainly(web, gemini, monkeypatch):
    monkeypatch.setattr(config, "ALUMNX_MCP_URL", "http://127.0.0.1:9/mcp/secret-link")
    gemini.replies = {"profile": PROFILE}
    text = web.post("/api/resume", files={"file": ("cv.pdf", make_resume.pdf())}).json()["text"]
    assert "can't reach the Alumnx Jobs portal" in text and "secret-link" not in text


def test_post_job_is_blocked():
    class Portal:
        async def call_tool(self, *_):
            raise AssertionError("the portal was called")
    import asyncio
    with pytest.raises(PermissionError):
        asyncio.run(portal.call(Portal(), "post_job", {"title": "x"}))


@pytest.mark.parametrize("reply", [
    '[{"title": "AI Engineer", "company": "A", "url": "https://x.com/1"}]',
    '{"result": {"data": [{"job_title": "AI Engineer", "company_name": "A", "applyLink": "https://x.com/1"}]}}',
    "1. **AI Engineer**\nCompany: A\nLocation: Pune\nhttps://x.com/1\n\n2. **Data Analyst**\nCompany: B\nhttps://x.com/2",
])
def test_reads_different_reply_shapes(reply):
    job = jobs.read_job(portal.read_reply(reply)[0])
    assert (job.title, job.company, job.link) == ("AI Engineer", "A", "https://x.com/1")


@pytest.mark.parametrize("text, years", [
    ("Experience: 0 to 2 years", (0, 2)), ("built for 10+ years of applied AI", (10, None)), ("3-5 yrs", (3, 5)),
    ("Freshers can apply", (0, None)), ("Pay is not stated.", (None, None)),
])
def test_reads_years(text, years):
    assert jobs.read_years({}, text) == years


# ---- Dashboard ----

def test_dashboard_keeps_the_two_sources_apart(web, gemini):
    before = web.get("/api/analytics").json()
    gemini.replies = {"plan": PLAN | {"mood": "Not happy", "mood_reason": "asked twice"}, "answer": NOT_FOUND}
    reply = say(web, "Is there a refund? write to me at me@x.com")
    web.post("/api/feedback", json={"message_id": reply["id"], "rating": "Neutral"})
    after = web.get("/api/analytics").json()
    assert dict(after["human_feedback"])["Neutral"] == dict(before["human_feedback"])["Neutral"] + 1
    assert dict(after["ai_mood"])["Not happy"] == dict(before["ai_mood"])["Not happy"] + 1
    chat = after["conversations"][0]
    assert (chat["human_feedback"], chat["ai_mood"]) == ("Neutral", "Not happy")
    assert chat["input_tokens"] == sum(q["input_tokens"] for q in chat["questions"]) == 3000
    assert after["unanswered"][0]["question"] == "Is there a refund? write to me at [email hidden]"


def test_dashboard_password(web, monkeypatch):
    monkeypatch.setattr(config, "DASHBOARD_PASSWORD", "open-sesame")
    assert web.get("/dashboard").status_code == 401
    assert web.get("/api/analytics", auth=("team", "open-sesame")).status_code == 200


def test_health_never_shows_secrets(web, gemini, jobs_portal):
    assert web.get("/health").json() == {"ok": True, "model_connected": True, "jobs_connected": True}
