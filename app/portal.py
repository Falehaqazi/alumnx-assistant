"""Talks to the Alumnx Jobs portal through MCP. It can only search."""
import asyncio
import json
import logging
import re

from mcp import Client

from . import config

# The portal also offers post_job, which creates a real posting. It is not on this list, so it can never run.
ALLOWED_TOOLS = {"search_jobs_by_resume", "search_jobs_by_keyword"}


log = logging.getLogger("uvicorn.error")  # shows in the server's log


class PortalUnavailable(Exception):
    pass


def search(resume_text: str, skills: list[str], years: float, keywords: list[str]) -> list[dict]:
    """Search by resume (when there is one) and by each keyword. Returns raw jobs, repeats included."""
    if not config.ALUMNX_MCP_URL:
        raise PortalUnavailable("ALUMNX_MCP_URL is not set")
    try:
        return asyncio.run(asyncio.wait_for(_search(resume_text, skills, years, keywords), timeout=45))
    except Exception as error:
        # The error text can contain the private MCP link, so only its type is logged.
        log.warning("Jobs portal failed: %s", type(error).__name__)
        raise PortalUnavailable(type(error).__name__) from None


async def _search(resume_text, skills, years, keywords) -> list[dict]:
    async with Client(config.ALUMNX_MCP_URL, read_timeout_seconds=30) as portal:
        inputs = {t.name: t.input_schema for t in (await portal.list_tools()).tools}
        calls = []
        if resume_text and "search_jobs_by_resume" in inputs:
            calls.append(("search_jobs_by_resume", resume_text))
        if "search_jobs_by_keyword" in inputs:
            calls += [("search_jobs_by_keyword", k) for k in keywords[:4]]
        jobs, failures = [], 0
        for tool, text in calls:
            try:
                jobs += await call(portal, tool, fill_inputs(inputs[tool], text, skills, years))
            except Exception as error:  # one failed search should not lose the others
                log.warning("%s failed: %s. It takes these inputs: %s", tool, type(error).__name__, list(inputs[tool].get("properties", {})))
                failures += 1
        if calls and failures == len(calls):
            raise PortalUnavailable("every search failed")
        return jobs


async def call(portal, tool: str, arguments: dict) -> list[dict]:
    if tool not in ALLOWED_TOOLS:
        raise PermissionError(f"{tool} is not allowed")
    result = await portal.call_tool(tool, arguments)
    if result.is_error:
        raise PortalUnavailable("the portal returned an error")
    if result.structured_content:
        jobs = find_jobs(result.structured_content)
        if jobs:
            return jobs
    text = "\n".join(getattr(part, "text", "") or "" for part in result.content)
    jobs = read_reply(text)
    if not jobs:
        log.warning("%s: no jobs read from a reply that starts: %.200s", tool, text)
    return jobs


def fill_inputs(schema: dict, text: str, skills: list[str], years: float) -> dict:
    """The portal says which inputs each tool takes. Fill the ones we understand."""
    fields, needed = schema.get("properties", {}), schema.get("required", [])
    filled = {}
    for name, info in fields.items():
        kind, low = info.get("type"), name.lower()
        if "skill" in low:
            filled[name] = skills if kind == "array" else ", ".join(skills)
        elif "year" in low or "experience" in low:
            if kind in ("number", "integer"):
                filled[name] = int(years) if kind == "integer" else years
        elif low in ("limit", "top_k", "max_results", "count", "page_size") and kind in ("integer", "number"):
            filled[name] = min(20, info.get("maximum", 20))
        elif any(w in low for w in ("resume", "text", "keyword", "query", "search", "content")) and kind in ("string", None):
            filled[name] = text
    if text not in filled.values():  # no name we know: use the first text input the tool requires
        for name in needed or fields:
            if name not in filled and fields.get(name, {}).get("type", "string") == "string":
                filled[name] = text
                break
    return filled


def find_jobs(value) -> list[dict]:
    """Find the list of jobs inside whatever shape the portal returns."""
    if isinstance(value, list):
        jobs = [v for v in value if isinstance(v, dict) and get(v, "title", "job_title", "role", "position", "name")]
        return jobs or [j for v in value for j in find_jobs(v)]
    if isinstance(value, dict):
        for inner in value.values():
            if isinstance(inner, str) and inner.lstrip()[:1] in ("[", "{"):
                inner = _json(inner)
            jobs = find_jobs(inner) if isinstance(inner, (list, dict)) else []
            if jobs:
                return jobs
        if get(value, "title", "job_title", "role", "position"):
            return [value]
    return []


def read_reply(text: str) -> list[dict]:
    """Jobs from a text reply: JSON if it is JSON, otherwise one job per block that has a link."""
    data = _json(text)
    if data is not None:
        return find_jobs(data)
    jobs = []
    for block in re.split(r"\n\s*\n|\n(?=\s*(?:\d+[.)]|#{1,4})\s)", text):
        link = re.search(r"https?://[^\s)\]>\"']+", block)
        if not link:
            continue
        lines = [re.sub(r"[*#_`\[\]]", "", line).strip(" -•") for line in block.splitlines() if line.strip()]
        job = {"title": re.sub(r"^\d+[.)]\s*|\(?https?://\S+", "", lines[0]).strip(), "description": "\n".join(lines[1:]),
               "url": link.group(0).rstrip(".,")}
        for line in lines[1:]:
            label = re.match(r"(?i)(company|location|skills|experience)\s*:\s*(.+)", line)
            if label:
                job[label.group(1).lower()] = label.group(2)
        jobs.append(job)
    return jobs


def _json(text: str):
    try:
        return json.loads(text)
    except ValueError:
        return None


def get(job: dict, *names):
    """The first of these fields that has a value, whatever its capital letters or underscores."""
    plain = {k.lower().replace("_", "").replace("-", "").replace(" ", ""): v for k, v in job.items()}
    for name in names:
        value = plain.get(name.replace("_", ""))
        if value not in (None, "", [], {}):
            return value
    return None
