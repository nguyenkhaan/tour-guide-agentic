import unittest

from src.app import app


class AssistantChatOpenApiTests(unittest.TestCase):
    def test_assistant_routes_publish_dtos_and_public_error_envelopes(self) -> None:
        paths = app.openapi()["paths"]
        base = "/api/assistant-chat/sessions"
        for path, request, response, errors in (
            (base, "CreateAssistantChatSessionRequest", "AgentSessionResponse", (401, 422)),
            (
                base + "/{agent_session_id}/messages",
                "SendAssistantChatMessageRequest",
                "AssistantChatTurnResponse",
                (401, 404, 409, 422, 503),
            ),
        ):
            with self.subTest(path=path):
                post = paths[path]["post"]
                request_ref = post["requestBody"]["content"]["application/json"]["schema"]["$ref"]
                self.assertEqual(request_ref, f"#/components/schemas/{request}")
                for status, schema in [
                    (201, response),
                    *((code, "ErrorEnvelope") for code in errors),
                ]:
                    response_ref = post["responses"][str(status)]["content"]["application/json"][
                        "schema"
                    ]["$ref"]
                    self.assertEqual(response_ref, f"#/components/schemas/{schema}")
