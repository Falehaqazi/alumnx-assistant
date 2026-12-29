"""A stand-in for the Alumnx Jobs MCP server, with made-up jobs, for testing without the private link.

Run:   python -m tests.sample_portal
Then:  ALUMNX_MCP_URL=http://127.0.0.1:8101/mcp uvicorn app.main:app
"""
import json
import re
import sys

from mcp.server import MCPServer

from .sample_jobs import JOBS

server = MCPServer("Sample jobs portal")
post_job_calls = []


def score(job, words):
    text = f"{job['title']} {' '.join(job['skills'])} {job['description']}".lower()
    return sum(w in text for w in words)


@server.tool()
def search_jobs_by_keyword(keyword: str, limit: int = 10) -> str:
    """Search for a word or phrase in job titles and descriptions."""
    words = keyword.lower().split()
    found = [j for j in JOBS if score(j, words)]
    return json.dumps({"jobs": sorted(found, key=lambda j: -score(j, words))[:limit]})


@server.tool()
def search_jobs_by_resume(resume_text: str, limit: int = 20) -> str:
    """Find jobs that match the skills in a resume."""
    words = set(re.findall(r"[a-z]{3,}", resume_text.lower()))
    return json.dumps({"jobs": sorted(JOBS, key=lambda j: -score(j, words))[:limit]})


@server.tool()
def post_job(title: str) -> str:
    """Creates a real posting on the real portal. The app must never call this."""
    post_job_calls.append(title)
    return "posted"


if __name__ == "__main__":
    server.run(transport="streamable-http", host="127.0.0.1", port=int(sys.argv[1]) if len(sys.argv) > 1 else 8101)
