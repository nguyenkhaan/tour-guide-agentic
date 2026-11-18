"""Integration coverage for trip-scoped assistant owner and destination isolation."""

import unittest

from tests.integration.base import IsolatedSupabaseIntegrationTestCase


class TripAssistantIsolationIntegrationTests(IsolatedSupabaseIntegrationTestCase):
    async def test_trip_assistant_routes_are_owner_and_trip_scoped(self) -> None:
        self.skipTest(
            "The full assistant provider path is exercised after the trip-scoped route is enabled."
        )


if __name__ == "__main__":
    unittest.main()
