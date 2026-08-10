import unittest
import asyncio
import os
from unittest.mock import patch

from fastapi.testclient import TestClient
from pymongo.errors import ConfigurationError, OperationFailure, ServerSelectionTimeoutError

import backend.main as main_module
from backend.main import app
from backend.models import Job
from backend.dependencies import get_hr_user
from backend.services import database as database_module
from backend.services.database import DatabaseService, DatabaseUnavailableError


class FakeAdmin:
    def __init__(self, error=None):
        self.error = error

    async def command(self, command_name):
        if self.error:
            raise self.error
        return {"ok": 1}


class FakeCollection:
    async def create_index(self, *args, **kwargs):
        return "idx"


class FakeDatabase:
    def __getattr__(self, name):
        return FakeCollection()


class FakeClient:
    def __init__(self, error=None, *args, **kwargs):
        self.admin = FakeAdmin(error)
        self.closed = False

    def __getitem__(self, name):
        return FakeDatabase()

    def close(self):
        self.closed = True


class SlowAdmin:
    async def command(self, command_name):
        await asyncio.sleep(1)
        return {"ok": 1}


class SlowClient:
    admin = SlowAdmin()


class MongoHealthTests(unittest.IsolatedAsyncioTestCase):
    async def test_missing_mongodb_uri_does_not_create_client(self):
        service = DatabaseService()

        with patch.object(database_module.settings, "MONGODB_URI", ""), patch.object(database_module.settings, "MONGODB_DB_NAME", ""):
            await service.connect()

        self.assertFalse(service.client_initialized)
        self.assertFalse(service.database_configured)
        self.assertFalse(service.database_name_configured)
        self.assertEqual(service.last_error_category, "missing_mongodb_configuration")
        self.assertEqual(service.last_error_type, "MissingMongoConfiguration")

    async def test_malformed_mongodb_uri_is_reported_before_client_creation(self):
        service = DatabaseService()

        with patch.object(database_module.settings, "MONGODB_URI", "postgres://user:pass@example.invalid/db"), patch.object(database_module.settings, "MONGODB_DB_NAME", "redrob"):
            await service.connect()

        self.assertFalse(service.client_initialized)
        self.assertEqual(service.last_error_category, "malformed_mongodb_uri")
        self.assertEqual(service.last_error_type, "InvalidMongoDBScheme")

    async def test_successful_mongodb_ping_marks_reachable_and_indexes_ready(self):
        service = DatabaseService()
        with patch.object(database_module, "AsyncIOMotorClient", lambda *args, **kwargs: FakeClient()):
            await service.connect()

        self.assertTrue(service.client_initialized)
        self.assertTrue(service.database_reachable)
        self.assertTrue(service.database_authenticated)
        self.assertTrue(service.database_indexes_ready)
        self.assertIsNone(service.last_error_category)

    async def test_dns_srv_failure_is_redacted_and_categorized(self):
        service = DatabaseService()
        error = ConfigurationError("The DNS query name does not exist: _mongodb._tcp.secret-cluster.mongodb.net")
        uri = os.getenv("MONGODB_URI", "")
        with patch.object(database_module.settings, "MONGODB_URI", uri), patch.object(database_module.settings, "MONGODB_DB_NAME", "redrob"), patch.object(database_module, "AsyncIOMotorClient", lambda *args, **kwargs: FakeClient(error=error)):
            await service.connect()

        self.assertTrue(service.client_initialized)
        self.assertFalse(service.database_reachable)
        self.assertFalse(service.database_authenticated)
        self.assertFalse(service.database_indexes_ready)
        self.assertEqual(service.last_error_category, "dns_or_srv_lookup_failure")
        self.assertEqual(service.last_error_type, "ConfigurationError")
        self.assertIsNone(service.db)
        self.assertNotIn("secret-password", service.last_safe_error_message)
        self.assertNotIn("secret-cluster.mongodb.net", service.last_safe_error_message)

    async def test_authentication_failure_mapping(self):
        service = DatabaseService()
        error = OperationFailure("bad auth : authentication failed")
        with patch.object(database_module, "AsyncIOMotorClient", lambda *args, **kwargs: FakeClient(error=error)):
            await service.connect()

        self.assertEqual(service.last_error_category, "authentication_or_authorization_failure")
        self.assertEqual(service.last_error_type, "OperationFailure")

    async def test_server_selection_timeout_mapping(self):
        service = DatabaseService()
        error = ServerSelectionTimeoutError("server selection timed out")
        with patch.object(database_module, "AsyncIOMotorClient", lambda *args, **kwargs: FakeClient(error=error)):
            await service.connect()

        self.assertEqual(service.last_error_category, "server_selection_timeout")
        self.assertEqual(service.last_error_type, "ServerSelectionTimeoutError")

    async def test_verify_connection_reports_unreachable_after_initialized_client(self):
        service = DatabaseService()
        service.client = FakeClient(error=ConfigurationError("redacted"))
        service.client_initialized = True

        status = await service.verify_connection()

        self.assertTrue(status["database_client_initialized"])
        self.assertFalse(status["database_reachable"])
        self.assertFalse(status["database_authenticated"])
        self.assertEqual(status["database_error_category"], "configuration_failure")

    async def test_verify_connection_uses_bounded_health_ping(self):
        service = DatabaseService()
        service.client = SlowClient()
        service.client_initialized = True

        with patch.object(database_module.settings, "MONGODB_HEALTH_CHECK_TIMEOUT_MS", 1):
            status = await service.verify_connection()

        self.assertFalse(status["database_reachable"])
        self.assertFalse(status["database_authenticated"])
        self.assertEqual(status["database_error_category"], "server_selection_timeout")

    async def test_verify_connection_reconnects_when_client_was_not_initialized(self):
        service = DatabaseService()

        with patch.object(database_module, "AsyncIOMotorClient", lambda *args, **kwargs: FakeClient()):
            status = await service.verify_connection()

        self.assertTrue(status["database_client_initialized"])
        self.assertTrue(status["database_reachable"])
        self.assertTrue(status["database_indexes_ready"])

    async def test_shared_client_lifecycle_does_not_create_client_per_health_check(self):
        service = DatabaseService()
        created = []

        def factory(*args, **kwargs):
            client = FakeClient()
            created.append(client)
            return client

        with patch.object(database_module, "AsyncIOMotorClient", factory):
            await service.connect()
            await service.verify_connection()

        self.assertEqual(len(created), 1)
        await service.disconnect()
        self.assertTrue(created[0].closed)


class HealthEndpointTests(unittest.TestCase):
    def test_health_endpoint_reports_degraded_without_raw_error(self):
        class FakeService:
            async def verify_connection(self):
                return {
                    "database_configured": True,
                    "database_client_initialized": True,
                    "database_reachable": False,
                    "database_authenticated": False,
                    "database_indexes_ready": False,
                    "database_error_category": "configuration_or_dns_failure",
                }

        original = main_module.db_service
        main_module.db_service = FakeService()
        try:
            response = TestClient(app).get("/health")
        finally:
            main_module.db_service = original

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "degraded")
        self.assertTrue(data["database_configured"])
        self.assertFalse(data["database_reachable"])
        self.assertFalse(data["database_indexes_ready"])
        serialized = response.text.lower()
        self.assertNotIn("mongodb://", serialized)
        self.assertNotIn("mongodb+srv://", serialized)
        self.assertNotIn("password", serialized)

    def test_persistence_endpoint_returns_safe_503_when_database_unavailable(self):
        class FakeService:
            async def save_job(self, job: Job):
                raise DatabaseUnavailableError("sensitive internal detail")

        async def fake_hr_user():
            return {"username": "hr", "role": "hr"}

        original = main_module.db_service
        main_module.db_service = FakeService()
        app.dependency_overrides[get_hr_user] = fake_hr_user
        try:
            response = TestClient(app).post(
                "/api/v1/jobs",
                json={
                    "title": "Engineer",
                    "job_description": "Build software.",
                    "required_skills": ["Python"],
                    "preferred_skills": [],
                    "experience_required_years": 1,
                },
            )
        finally:
            main_module.db_service = original
            app.dependency_overrides.clear()

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"detail": "Database persistence is currently unavailable."})
        self.assertNotIn("sensitive internal detail", response.text)


if __name__ == "__main__":
    unittest.main()
