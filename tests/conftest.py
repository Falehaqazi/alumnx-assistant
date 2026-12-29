import os
import socket
import subprocess
import sys
import tempfile
import time

os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL") or f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ["GEMINI_API_KEY"] = os.environ["ALUMNX_MCP_URL"] = ""  # tests never use the real ones

import pytest
from fastapi.testclient import TestClient
from google import genai

from app import config, llm, main
from tests.fake_gemini import FakeGemini


@pytest.fixture
def web():
    with TestClient(main.app) as client:
        yield client


@pytest.fixture
def gemini(monkeypatch):
    fake = FakeGemini()
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(llm, "_client", genai.Client(api_key="test-key", http_options={"base_url": fake.url}))
    monkeypatch.setattr(llm.time, "sleep", lambda _: None)
    return fake


@pytest.fixture(scope="session")
def portal_url():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    process = subprocess.Popen([sys.executable, "-m", "tests.sample_portal", str(port)], stderr=subprocess.DEVNULL)
    for _ in range(100):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                break
        time.sleep(0.1)
    yield f"http://127.0.0.1:{port}/mcp"
    process.terminate()


@pytest.fixture
def jobs_portal(monkeypatch, portal_url):
    monkeypatch.setattr(config, "ALUMNX_MCP_URL", portal_url)
