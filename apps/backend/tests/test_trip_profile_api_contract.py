"""UC-01 OpenAPI contract stays aligned with the locked DTOs."""

import unittest

from src.app import app


class TripProfileApiContractTests(unittest.TestCase):
    def test_create_and_update_expose_locked_dtos_and_jwt(self) -> None:
        schema = app.openapi()
        paths = schema["paths"]
        create = paths["/api/trips"]["post"]
        update = paths["/api/trips/{trip_id}/profile"]["patch"]
        for operation, request_name in (
            (create, "CreateTripProfileRequest"),
            (update, "UpdateTripProfileRequest"),
        ):
            request_ref = operation["requestBody"]["content"]["application/json"]["schema"]["$ref"]
            response_ref = operation["responses"]["200" if operation is update else "201"][
                "content"
            ]["application/json"]["schema"]["$ref"]
            self.assertEqual(request_ref.rsplit("/", 1)[-1], request_name)
            self.assertEqual(response_ref.rsplit("/", 1)[-1], "TripProfileResponse")
            self.assertTrue(operation["security"])
            self.assertNotIn("user_id", schema["components"]["schemas"][request_name]["properties"])
            for code in ("401", "404", "409", "422", "503"):
                self.assertIn(code, operation["responses"])
        response = schema["components"]["schemas"]["TripProfileResponse"]
        update_request = schema["components"]["schemas"]["UpdateTripProfileRequest"]
        self.assertIn("destination_id", update_request["required"])
        self.assertNotIn("user_id", response["properties"])
        for name in ("run_id", "trip_id", "destination_id", "status", "profile", "version"):
            self.assertIn(name, response["properties"])


if __name__ == "__main__":
    unittest.main()
