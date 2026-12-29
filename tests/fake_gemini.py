"""A stand-in for the Gemini API, for tests only. It checks our plumbing, not the quality of answers.

It speaks the same web format as the real API, so the real google-genai library talks to it.
Tests set `replies` to say what the "model" should return for each step.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer


class FakeGemini:
    def __init__(self):
        self.replies, self.prompts, self.fail_next = {}, [], 0
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                fake.prompts.append(json.dumps(body, ensure_ascii=False))
                if fake.fail_next:
                    fake.fail_next -= 1
                    return self.answer(503, {"error": {"code": 503, "message": "busy", "status": "UNAVAILABLE"}})
                system = body["systemInstruction"]["parts"][0]["text"]
                step = "plan" if "plan the next step" in system else "profile" if "read a resume" in system else "answer"
                reply = fake.replies[step]
                if isinstance(reply, list):
                    reply = reply.pop(0)
                text = reply if isinstance(reply, str) else json.dumps(reply)
                self.answer(200, {
                    "candidates": [{"content": {"role": "model", "parts": [{"text": text}]}, "finishReason": "STOP"}],
                    "usageMetadata": {"promptTokenCount": 1000, "candidatesTokenCount": 80, "thoughtsTokenCount": 20, "totalTokenCount": 1100},
                })

            def answer(self, status, data):
                data = json.dumps(data).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *_):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
