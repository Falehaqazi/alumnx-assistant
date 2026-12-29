"""Tool 2: turn raw portal results into the five jobs that really fit the person.

The score is plain code, not a model, so the same resume always gets the same
answer, it costs nothing, and we can say exactly why each job was picked.

    skills 50 + role 25 + experience 15 + location 10 = 100
"""
import re
from dataclasses import dataclass, field

from . import portal
from .kb import stem
from .portal import get
from .resume import CITIES, Profile
from .skills import find_skills, standard_name, with_implied

STRONG, POSSIBLE = 55, 35  # out of 100. Anything under POSSIBLE is not shown.

SENIOR = re.compile(r"\b(senior|sr|staff|principal|lead|head|director|manager|architect|vp|chief)\b", re.I)
ABROAD = re.compile(
    r"\b(united states|usa|us-based only|us only|uk|united kingdom|dubai|united arab emirates|uae|singapore|canada|"
    r"germany|australia|netherlands|london|new york|san francisco)\b", re.I)
SOFT_TAGS = {"problem solving", "communication", "teamwork", "leadership", "ownership", "efficiency", "ai", "software engineering",
             "software development"}
# Words in so many job titles that sharing them means nothing.
COMMON_TITLE_WORDS = {"engineer", "developer", "development", "intern", "associate", "junior", "executive", "specialist", "and", "of", "the", "for", "in", "a", "to", "with", "ii", "iii", "i"}


@dataclass
class Job:
    title: str
    company: str
    location: str
    link: str
    description: str
    skills: list[str]
    min_years: float | None   # None means the post does not say
    max_years: float | None
    score: int = 0
    matched: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    reason: str = ""


def read_job(raw: dict) -> Job:
    """One portal job in one standard shape."""
    description = _text(get(raw, "description", "job_description", "details", "summary", "about"))
    tags = get(raw, "skills", "required_skills", "skills_required", "key_skills", "tags", "tech_stack") or []
    if isinstance(tags, str):
        tags = [t for t in re.split(r"[,;|•]", tags)]
    tags = [standard_name(_text(t)) for t in tags if _text(t).strip() and _text(t).strip().lower() not in SOFT_TAGS]
    title = _text(get(raw, "title", "job_title", "role", "position", "name"))
    low, high = read_years(raw, description)
    return Job(
        title=title,
        company=_text(get(raw, "company", "company_name", "organization", "organisation", "employer")),
        location=_text(get(raw, "location", "job_location", "city", "locations")),
        link=_link(raw),
        description=description,
        skills=list(dict.fromkeys(tags + find_skills(f"{title}. {description}")))[:12],
        min_years=low, max_years=high,
    )


def _text(value) -> str:
    if isinstance(value, list):
        return ", ".join(_text(v) for v in value)
    if isinstance(value, dict):
        return _text(get(value, "name", "title", "label", "city") or "")
    return "" if value is None else str(value)


def _link(raw: dict) -> str:
    """The job link exactly as the portal gave it."""
    first = get(raw, "job_link", "job_url", "portal_url", "url", "link", "apply_link", "apply_url", "application_url")
    for value in [first, *raw.values()]:
        if isinstance(value, str) and re.match(r"https?://\S+$", value.strip()):
            return value.strip()
    return ""


def read_years(raw: dict, description: str) -> tuple[float | None, float | None]:
    """Years of experience asked for, from fields such as min_experience or from the words in the post."""
    low, high = get(raw, "min_experience", "experience_min", "min_years"), get(raw, "max_experience", "experience_max", "max_years")
    if isinstance(low, (int, float)):
        return low, high if isinstance(high, (int, float)) else None
    text = f"{_text(get(raw, 'experience', 'experience_required', 'years_of_experience', 'experience_level'))}\n{description}"
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:to|-|–)\s*(\d+(?:\.\d+)?)\s*\+?\s*(?:years|yrs)", text, re.I)
    if m:
        return float(m.group(1)), float(m.group(2))
    m = re.search(r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years|yrs)(?!\s*(?:old|ago))", text, re.I)
    if m:
        return float(m.group(1)), None
    if re.search(r"\b(freshers?|recent graduates?|students|entry[- ]level|experience is no bar|intern(ship)?)\b", text, re.I):
        return 0, None
    return None, None


def find(profile: Profile, resume_text: str, role: str = "", city: str = "", remote: bool = False) -> tuple[list[Job], int]:
    """Search the portal, then clean, score and sort. Returns the jobs and how many were too senior."""
    keywords = [role] if role else profile.target_roles
    raw = portal.search(resume_text, profile.skills, profile.years_experience, keywords)
    return rank([read_job(r) for r in raw], profile, role, city, remote)


def rank(jobs: list[Job], profile: Profile, role="", city="", remote=False) -> tuple[list[Job], int]:
    unique = {}
    for job in jobs:
        key = (_plain(job.title), _plain(job.company))
        if job.title and (key not in unique or (job.link and not unique[key].link)):
            unique[key] = job
    fits, too_senior = [], 0
    for job in unique.values():
        if city and city.lower() not in f"{job.location} {job.description}".lower() and not is_remote(job):
            continue
        if remote and not is_remote(job):
            continue
        if re.search(r"\bintern(ship)?\b", job.title, re.I) and profile.years_experience >= 2 and "intern" not in role.lower():
            continue  # two years in, an internship is a step back
        if needs_more_experience(job, profile.years_experience):
            too_senior += 1
            continue
        score_job(job, profile, role, city)
        fits.append(job)
    fits.sort(key=lambda j: -j.score)
    return fits, too_senior


def shortlist(ranked: list[Job]) -> list[Job]:
    """Up to five strong fits. With fewer than three, fill up to three with possible ones."""
    strong = [j for j in ranked if j.score >= STRONG][:5]
    possible = [j for j in ranked if POSSIBLE <= j.score < STRONG]
    return strong + possible[: max(0, 3 - len(strong))]


def needs_more_experience(job: Job, years: float) -> bool:
    """True when the job asks for over a year more than the person has."""
    if job.min_years is not None:
        return job.min_years > years + 1
    return bool(SENIOR.search(job.title)) and years < 4


def is_remote(job: Job) -> bool:
    text = f"{job.location} {job.description}"
    return bool(re.search(r"\b(fully remote|remote|work from home|wfh)\b", text, re.I)) and not re.search(
        r"\b(not|no|isn't) (a )?remote\b", text, re.I)


def score_job(job: Job, profile: Profile, role: str = "", city: str = "") -> None:
    has = with_implied(profile.skills)
    job.matched = [s for s in job.skills if s.lower() in has]
    job.missing = [s for s in job.skills if s.lower() not in has]
    # Posts that name one or two skills should not win on a lucky match, so we divide by at least 3.
    # A post that names no skills gets 15, because we can't tell either way.
    skills = 50 * len(job.matched) / max(len(job.skills), 3) if job.skills else 15

    title = _title_words(job.title)
    wanted = [_title_words(r) for r in ([role] if role else profile.target_roles)]
    role_points = 25 * max((len(title & w) / len(w) for w in wanted if w), default=0)

    years = profile.years_experience
    if job.min_years is None:
        experience = 8
    elif years < job.min_years:
        experience = 5
    elif job.max_years is not None and years > job.max_years + 3:
        experience = 5
    else:
        experience = 15

    home = (city or profile.city).lower()
    place = f"{job.location} {job.description[:300]}"
    if ABROAD.search(place):
        location = 0
    elif is_remote(job) or (home and _same_city(home, place)):
        location = 10
    else:
        location = 5
    job.score = round(skills + role_points + experience + location)
    job.reason = explain(job)


def explain(job: Job) -> str:
    """One or two short sentences made from the facts used in the score."""
    if job.matched:
        parts = [f"Good match on {_list(job.matched[:4])}."]
    else:
        parts = ["No skill in the post is in your resume." if job.skills else "The post names no specific skills."]
    if job.min_years is None:
        parts.append("The post doesn't state years of experience.")
    elif job.min_years == 0 and not job.max_years:
        parts.append("Open to freshers.")
    elif job.max_years is not None:
        parts.append(f"Asks for {job.min_years:g} to {job.max_years:g} years.")
    else:
        parts.append(f"Asks for {job.min_years:g}+ years.")
    if job.missing:
        parts.append(f"Not in your resume: {_list(job.missing[:3])}.")
    return " ".join(parts)


def _list(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _plain(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _title_words(text: str) -> set[str]:
    text = SENIOR.sub(" ", text.lower().replace("ai/ml", "ai ml").replace("machine learning", "ml"))
    return {stem(w) for w in re.findall(r"[a-z0-9+#]+", text) if w not in COMMON_TITLE_WORDS}


def _same_city(home: str, place: str) -> bool:
    home = CITIES.get(home, home).lower()
    return any(CITIES.get(w, w).lower() == home for w in re.findall(r"[a-z]+", place.lower()))
