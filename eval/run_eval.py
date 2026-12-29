"""Measure the assistant.

    python -m eval.run_eval search                     how often the right section is found (no key needed)
    python -m eval.run_eval jobs                       job ranking against the portal's own order (no key needed)
    python -m eval.run_eval chat http://127.0.0.1:8000  ask a running app every question and score the answers
"""
import json
import re
import sys
import time
from pathlib import Path

import httpx

HERE = Path(__file__).parent
DATA = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))
NO_ANSWER = ("so I won't guess", "simple search didn't find that")


def flat(text):
    return re.sub(r"[\s*,]+", " ", text.replace("–", "-")).lower()


def has(text, needs):
    text = flat(text)
    return all(any(flat(o) in text for o in (n if isinstance(n, list) else [n])) for n in needs)


def search_test():
    """Do the sections we would send to the model hold the facts the answer needs?"""
    from app import kb
    cases = [(q["ask"], q["needs"]) for q in DATA["answerable"]]
    for top in (1, 3, 6):
        hits = [has(" ".join(s.title + " " + s.text for s, _ in kb.search(ask, top)), needs) for ask, needs in cases]
        print(f"Right facts in the top {top}: {sum(hits)} of {len(hits)}")
    print("Missed in the top 6:", [ask for (ask, _), hit in zip(cases, hits) if not hit])


def chat_test(url):
    print("Testing", url)
    results = {"answerable": [], "chats": [], "unanswerable": []}

    def ask(client, text, chat=None):
        while True:
            reply = client.post("/api/chat", json={"text": text, "conversation_id": chat})
            if reply.status_code != 429:
                reply.raise_for_status()
                return reply.json()
            time.sleep(10)

    cases = [("answerable", [q["ask"]], q["needs"]) for q in DATA["answerable"]]
    cases += [("chats", q["ask"], q["needs"]) for q in DATA["chats"]]
    cases += [("unanswerable", [q], None) for q in DATA["unanswerable"]]
    tokens = cost = seconds = turns = 0
    for group, questions, needs in cases:
        with httpx.Client(base_url=url, timeout=90) as client:  # a new visitor each time
            chat = None
            for q in questions:
                began = time.time()
                reply = ask(client, q, chat)
                seconds, turns, chat = seconds + time.time() - began, turns + 1, reply["conversation_id"]
                tokens += sum(u["input_tokens"] + u["output_tokens"] for u in reply["usage"])
                cost += sum(u["cost_usd"] for u in reply["usage"])
            # A refusal is right when the answer doesn't exist and wrong when it does.
            said_no = any(phrase in reply["text"] for phrase in NO_ANSWER)
            good = said_no if needs is None else (not said_no and has(reply["text"], needs))
            results[group].append(good)
            if not good:
                print(f"\nCHECK [{group}] {' / '.join(questions)}\n  {reply['text'][:400]}")
    print()
    for group, goods in results.items():
        print(f"{group}: {sum(goods)} of {len(goods)}")
    print(f"per message: {tokens / turns:.0f} tokens, ${cost / turns:.5f}, {seconds / turns:.1f} seconds")


def jobs_test():
    """Made-up people and made-up jobs, labelled by hand: which jobs should each person see?"""
    from app import jobs
    from app.resume import Profile
    from tests.sample_jobs import JOBS
    from tests.sample_portal import search_jobs_by_resume
    people = json.loads((HERE / "people.json").read_text(encoding="utf-8"))
    totals = {"strong": [0, 0], "possible": [0, 0], "plain": [0, 0]}
    for person in people:
        profile, good = Profile(**person["profile"]), set(person["good_jobs"])
        raw = json.loads(search_jobs_by_resume(f"{' '.join(profile.skills)} {' '.join(profile.target_roles)}", limit=24))["jobs"]
        ranked, _ = jobs.rank([jobs.read_job(j) for j in raw], profile)
        number = {j["job_link"]: j["id"] for j in JOBS}
        top = jobs.shortlist(ranked)
        shown = {"strong": [number[j.link] for j in top if j.score >= jobs.STRONG],
                 "possible": [number[j.link] for j in top if j.score < jobs.STRONG], "plain": [j["id"] for j in raw[:5]]}
        for name, ids in shown.items():
            totals[name][0] += sum(i in good for i in ids)
            totals[name][1] += len(ids)
        print(f"{person['who']}: strong {shown['strong']}, possible {shown['possible']}, plain search {shown['plain']}, good {sorted(good)}")
    print()
    for name, (right, count) in totals.items():
        print(f"{name}: {right} of {count} shown are good jobs")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "search":
        search_test()
    elif mode == "jobs":
        jobs_test()
    elif mode == "chat" and len(sys.argv) > 2:
        chat_test(sys.argv[2].rstrip("/"))
    else:
        print(__doc__)
