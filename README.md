# Alumnx Assistant

A WhatsApp-style chat for Alumnx AI Labs. It answers questions from the Alumnx Knowledge Base, finds jobs that fit a resume, and shows the team what people ask and what each answer costs.

Built by Faleha Qazi for the FDE Talent Hunt, December 2026.

## What it does

**For visitors**
- Answers questions about programs, fees, dates and the Talent Hunt, using only the Knowledge Base.
- Says "I don't have that" when the document has no answer, and gives the Alumnx contact.
- Reads a PDF or Word resume in the chat and shows the jobs that fit, with a reason and the portal's link.
- Keeps chats and memory, so people can close the page and come back.

**For the Alumnx team** (`/dashboard`)
- Question types, tokens and cost per step, per question and per conversation.
- Feedback people gave, next to the mood the AI judged. The two are never added together.
- A list of questions the document couldn't answer, so the team knows what to add to it.

## How it works

![Architecture](docs/architecture.svg)

1. **Safety check.** Code checks the file and hides emails, links and phone numbers.
2. **Plan.** Gemini reads the last messages, rewrites the question so it stands alone, and picks a tool.
3. **Tool.** Either search the Knowledge Base and write an answer from it, or search the jobs portal and rank the results.
4. **Check and save.** Every number, email and link in an answer must be in the document, or the answer is not sent. Then the reply, tokens and cost are saved.

## Run it on your computer

You need Python 3.13.

```bash
git clone https://github.com/Falehaqazi/alumnx-assistant.git
cd alumnx-assistant
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # Windows: copy .env.example .env
uvicorn app.main:app
```

Open http://127.0.0.1:8000. The dashboard is at http://127.0.0.1:8000/dashboard.

Fill in `.env` first for the full app:

| Variable | What it is |
| --- | --- |
| `GEMINI_API_KEY` | Your Gemini API key |
| `ALUMNX_MCP_URL` | Your personal link from alumnx.com/jobs, under "Connect through MCP" |
| `DASHBOARD_PASSWORD` | Optional. Locks the dashboard |
| `DAILY_BUDGET_USD` | Optional. Model spending stops at this amount each day. The default is 1.00 |

Without a Gemini key the app runs in test mode and answers with lines copied from the document. To try the job search without a portal link, run `python -m tests.sample_portal` in a second window and set `ALUMNX_MCP_URL=http://127.0.0.1:8101/mcp`. Those jobs are made up.

## Put it online

`render.yaml` sets up the app and a Postgres database on Render's free plan. In Render, choose New, then Blueprint, pick this repository, and paste the two keys when it asks. A free app sleeps after 15 quiet minutes and takes about a minute to wake.

## Why I built it this way

| Choice | Reason |
| --- | --- |
| No vector database | The document has about 5,000 words in 44 sections. Keyword ranking (BM25) finds the right section, costs nothing, and is easy to debug. The planner adds related words, such as "fee" for "how much". |
| A second look at the full document | If the best sections don't hold the answer, the model reads the whole document once before it says "I don't have that". A missed search should not become a wrong "no". |
| Fact check in code | A prompt can ask a model not to invent a fee. Code can stop it. |
| Job scores in plain code | The same resume always gets the same list, it costs no tokens, and each job can say why it is there. Jobs that ask for over a year more experience than the person has are left out. |
| One small model, Gemini 3.5 Flash-Lite | It costs $0.30 in and $2.50 out per million tokens. The work is reading and picking, not hard reasoning. |
| No agent framework | There are two tools and one decision. Plain Python is shorter and easier to follow. |

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest                 # 42 tests, no keys needed
python -m eval.run_eval search   # does search find the right section?
python -m eval.run_eval jobs     # are the jobs shown good ones?
python -m eval.run_eval chat http://127.0.0.1:8000   # ask a running app 58 questions
```

| Test | Result |
| --- | --- |
| Right facts in the top 6 sections, before the planner adds words | 34 of 36 questions |
| Jobs marked "Strong fit" that are good ones | 10 of 10 |
| The same people with a plain word search, top 5 | 13 of 30 |
| Full answers with Gemini, 40 answerable and 18 unanswerable questions | Not run yet |

The job test is small: 6 made-up people and 24 made-up jobs, with the good jobs for each person marked in `eval/people.json`. The score cut-offs were chosen on the same set, so read it as a check of the logic, not a promise about every resume.

## Privacy and security

- Keys and the MCP link are read from environment variables. They are never in the code, the logs or the browser.
- The resume file is read in memory and never saved. Contact details and the name line at the top are removed before Gemini or the portal sees the text. Only skills, roles, experience, city, education and a one-line summary are kept.
- Only `search_jobs_by_resume` and `search_jobs_by_keyword` can run. `post_job` is blocked in code.
- People see only their own chats, and can delete everything with one button.
- There is a limit on messages per minute and on spending per day.

## Limits

- Chats belong to one browser. There is no login, so they don't follow a person to another device.
- The app follows the Knowledge Base alone, so it is only as current as that document. For example, the document says the Talent Hunt started on 28 December and the Participant Guide says 29 December. The app gives the 28th until the document is updated.
- Scanned resumes without real text can't be read.

## Where things are

| File | What it does |
| --- | --- |
| `app/agent.py` | The agent. Start here |
| `app/kb.py` | Searches the Knowledge Base |
| `app/safety.py` | Hides contact details and checks facts |
| `app/llm.py` | Calls Gemini and counts tokens |
| `app/resume.py`, `app/skills.py` | Read a resume |
| `app/portal.py`, `app/jobs.py` | Search the portal, then rank jobs |
| `app/db.py`, `app/analytics.py` | Save everything, then sum it up |
| `app/main.py`, `app/static/` | The web server and the two pages |
