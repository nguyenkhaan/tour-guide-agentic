import json
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread
from typing import Any


class AssistantChatProvider:
    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.answer = "A deterministic travel assistant reply."
        self.tool_calls: list[list[dict[str, Any]]] = []
        self.fault: str | None = None
        self.release = Event()

    @contextmanager
    def serve(self):
        provider = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:
                return

            def do_POST(self) -> None:
                if self.path != "/v1/chat/completions":
                    self.send_error(404)
                    return

                request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                provider.requests.append(request)
                if provider.fault == "timeout":
                    provider.release.wait(timeout=15)
                if provider.fault == "provider_error":
                    self.respond(
                        400,
                        {
                            "error": {
                                "message": "Synthetic provider error",
                                "type": "invalid_request_error",
                            }
                        },
                    )
                    return

                answer = "   " if provider.fault == "empty" else provider.answer
                tool_calls = provider.tool_calls.pop(0) if provider.tool_calls else None
                message: dict[str, Any] = {"role": "assistant", "content": answer}
                finish_reason = "stop"
                if tool_calls:
                    message = {"role": "assistant", "content": None, "tool_calls": tool_calls}
                    finish_reason = "tool_calls"
                self.respond(
                    200,
                    {
                        "id": "chatcmpl-synthetic",
                        "object": "chat.completion",
                        "created": 1,
                        "model": request["model"],
                        "choices": [
                            {
                                "index": 0,
                                "message": message,
                                "finish_reason": finish_reason,
                            }
                        ],
                        "usage": {"prompt_tokens": 9, "completion_tokens": 6, "total_tokens": 15},
                    },
                )

            def respond(self, status: int, body: dict[str, Any]) -> None:
                payload = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                try:
                    self.wfile.write(payload)
                except (BrokenPipeError, ConnectionResetError):
                    return

        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
            thread.start()
            try:
                yield f"http://127.0.0.1:{server.server_port}/v1"
            finally:
                self.release.set()
                server.shutdown()
                thread.join()
