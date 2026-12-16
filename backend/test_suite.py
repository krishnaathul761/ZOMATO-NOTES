# -*- coding: utf-8 -*-
"""
test_suite.py -- Comprehensive Automated Test Suite for ZOMATO-NOTES
=====================================================================
Covers:
  - Unit Tests: Algorithms (Sort, Binary Search, Linear Search)
  - Unit Tests: AI Service & Mock Categorization Fallbacks
  - Unit Tests: Semantic Vector Math & Cosine Stability
  - Unit Tests: Pydantic Validation Schemas
  - Integration Tests: FastAPI Endpoints (Users, Notes CRUD, Login, Reports)
  - Integration Tests: Search & Ranking (Keyword, Exact Title Lookup, Quick Find, Smart Search)
  - Edge Cases & Security Boundaries: Missing Tokens, 404s, 422s, SQL Injections, Unicode

Safety:
  - Uses an isolated in-memory SQLite database (sqlite:///:memory:)
  - Overrides FastAPI dependency get_db
  - Prevents external Supabase calls by setting DATABASE_URL before imports
"""

import os
import unittest
import numpy as np
from datetime import datetime
from pydantic import ValidationError

# Set environment BEFORE loading application modules to isolate from external cloud
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["MOCK_AI"] = "1"
os.environ["X_TOKEN"] = "supersecret"

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main
from main import app
from database import Base, get_db
import models
import schemas
import crud
import algorithms
import ai_service
import semantic_search

# Mock background indexing sleep to ensure rapid test execution
async def mock_fake_index_task(note_id: int):
    pass

main.fake_index_task = mock_fake_index_task

# Setup in-memory test database
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"

engine_test = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine_test)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


class TestAlgorithms(unittest.TestCase):
    """Unit tests for custom algorithms in backend/algorithms.py"""

    def test_insertion_sort_empty_and_single(self):
        self.assertEqual(algorithms.insertion_sort_by_key([], "score"), [])
        single = [{"id": 1, "score": 10}]
        self.assertEqual(algorithms.insertion_sort_by_key(single, "score"), single)

    def test_insertion_sort_descending_order(self):
        items = [
            {"id": 1, "score": 3},
            {"id": 2, "score": 10},
            {"id": 3, "score": 1},
            {"id": 4, "score": 7},
        ]
        sorted_items = algorithms.insertion_sort_by_key(items, "score")
        scores = [item["score"] for item in sorted_items]
        self.assertEqual(scores, [10, 7, 3, 1])

    def test_insertion_sort_duplicate_keys(self):
        items = [
            {"id": 1, "score": 5},
            {"id": 2, "score": 10},
            {"id": 3, "score": 5},
            {"id": 4, "score": 2},
        ]
        sorted_items = algorithms.insertion_sort_by_key(items, "score")
        scores = [item["score"] for item in sorted_items]
        self.assertEqual(scores, [10, 5, 5, 2])

    def test_binary_search_iterative_found(self):
        titles = ["Alpha", "Beta", "Gamma", "Delta", "Omega"]
        titles.sort()  # ["Alpha", "Beta", "Delta", "Gamma", "Omega"]
        self.assertEqual(algorithms.binary_search_iterative(titles, "Alpha"), 0)
        self.assertEqual(algorithms.binary_search_iterative(titles, "Delta"), 2)
        self.assertEqual(algorithms.binary_search_iterative(titles, "Omega"), 4)

    def test_binary_search_iterative_not_found(self):
        titles = ["Alpha", "Beta", "Gamma"]
        self.assertEqual(algorithms.binary_search_iterative(titles, "Zeta"), -1)
        self.assertEqual(algorithms.binary_search_iterative([], "Alpha"), -1)

    def test_binary_search_recursive_found_and_not_found(self):
        titles = ["A", "B", "C", "D", "E"]
        self.assertEqual(algorithms.binary_search_recursive(titles, "C", 0, len(titles) - 1), 2)
        self.assertEqual(algorithms.binary_search_recursive(titles, "A", 0, len(titles) - 1), 0)
        self.assertEqual(algorithms.binary_search_recursive(titles, "E", 0, len(titles) - 1), 4)
        self.assertEqual(algorithms.binary_search_recursive(titles, "Z", 0, len(titles) - 1), -1)
        self.assertEqual(algorithms.binary_search_recursive(titles, "A", 3, 2), -1)

    def test_linear_search(self):
        items = [
            {"id": 1, "tag": "work"},
            {"id": 2, "tag": "health"},
            {"id": 3, "tag": "work"},
        ]
        match = algorithms.linear_search(items, "tag", "health")
        self.assertIsNotNone(match)
        self.assertEqual(match["id"], 2)

        first_work = algorithms.linear_search(items, "tag", "work")
        self.assertEqual(first_work["id"], 1)

        none_match = algorithms.linear_search(items, "tag", "nonexistent")
        self.assertIsNone(none_match)


class TestAIService(unittest.TestCase):
    """Unit tests for AI service and deterministic mock fallback in backend/ai_service.py"""

    def test_mock_response_structure(self):
        import json
        msg = "Kafka broker crashed due to out of memory error in production."
        res_str = ai_service._mock_response(msg)
        res = json.loads(res_str)
        self.assertIn("tags", res)
        self.assertIn("summary", res)
        self.assertIsInstance(res["tags"], list)
        self.assertIsInstance(res["summary"], str)
        self.assertLessEqual(len(res["tags"]), 3)
        self.assertLessEqual(len(res["summary"].split()), 20)

    def test_mock_response_filters_stopwords(self):
        import json
        msg = "The is at on with database latency spike"
        res = json.loads(ai_service._mock_response(msg))
        for sw in ["the", "is", "at", "on", "with"]:
            self.assertNotIn(sw, res["tags"])

    def test_get_ai_response_mock_mode(self):
        import json
        res_str = ai_service.get_ai_response("Redis cache connection failed", ai_service.AUTOTAG_SYSTEM_PROMPT)
        res = json.loads(res_str)
        self.assertTrue(len(res["tags"]) > 0)


class TestSemanticSearch(unittest.TestCase):
    """Unit tests for cosine similarity math and stability guards in backend/semantic_search.py"""

    def test_cosine_similarity_identical_vectors(self):
        q = np.array([1.0, 2.0, 3.0], dtype=np.float32)
        corpus = np.array([[1.0, 2.0, 3.0]], dtype=np.float32)
        scores = semantic_search.cosine_similarity_scores(q, corpus)
        self.assertAlmostEqual(scores[0], 1.0, places=4)

    def test_cosine_similarity_orthogonal_vectors(self):
        q = np.array([1.0, 0.0], dtype=np.float32)
        corpus = np.array([[0.0, 1.0]], dtype=np.float32)
        scores = semantic_search.cosine_similarity_scores(q, corpus)
        self.assertAlmostEqual(scores[0], 0.0, places=4)

    def test_cosine_similarity_zero_division_guard(self):
        # Zero vector should not raise ZeroDivisionError due to +1e-10 epsilon
        q = np.array([0.0, 0.0, 0.0], dtype=np.float32)
        corpus = np.array([[0.0, 0.0, 0.0]], dtype=np.float32)
        try:
            scores = semantic_search.cosine_similarity_scores(q, corpus)
            self.assertFalse(np.isnan(scores[0]))
        except ZeroDivisionError:
            self.fail("ZeroDivisionError raised despite numerical stability guard")

    def test_semantic_search_empty_notes(self):
        res = semantic_search.semantic_search("test query", [])
        self.assertEqual(res, [])


class TestSchemas(unittest.TestCase):
    """Unit tests for Pydantic input validation in backend/schemas.py"""

    def test_valid_user_create(self):
        u = schemas.UserCreate(name="Dev Tester", email="dev@zomato.com", password="securepassword123")
        self.assertEqual(u.name, "Dev Tester")
        self.assertEqual(u.email, "dev@zomato.com")

    def test_user_create_blank_name_rejected(self):
        with self.assertRaises(ValidationError):
            schemas.UserCreate(name="   ", email="dev@zomato.com", password="securepassword123")

    def test_user_create_invalid_email_rejected(self):
        with self.assertRaises(ValidationError):
            schemas.UserCreate(name="Dev", email="invalid-email-format", password="securepassword123")

    def test_user_create_short_password_rejected(self):
        with self.assertRaises(ValidationError):
            schemas.UserCreate(name="Dev", email="dev@zomato.com", password="short")

    def test_valid_note_create(self):
        n = schemas.NoteCreate(title="Database Outage", content="Replica lag reached 45s", owner_id=1, severity="P0")
        self.assertEqual(n.title, "Database Outage")
        self.assertEqual(n.severity, "P0")

    def test_note_create_empty_title_rejected(self):
        with self.assertRaises(ValidationError):
            schemas.NoteCreate(title="", content="Content exists", owner_id=1)

    def test_note_create_title_too_long_rejected(self):
        with self.assertRaises(ValidationError):
            schemas.NoteCreate(title="A" * 121, content="Content exists", owner_id=1)


class TestAPIIntegration(unittest.TestCase):
    """Integration tests for FastAPI endpoints with isolated in-memory DB"""

    @classmethod
    def setUpClass(cls):
        Base.metadata.create_all(bind=engine_test)
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        Base.metadata.drop_all(bind=engine_test)

    def setUp(self):
        Base.metadata.drop_all(bind=engine_test)
        Base.metadata.create_all(bind=engine_test)
        self.client.post("/users", json={
            "name": "Test User",
            "email": "tester@zomato.com",
            "password": "password123"
        })

    def test_process_time_header_present(self):
        resp = self.client.get("/notes")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("x-process-time", resp.headers)

    def test_user_crud_and_login(self):
        resp = self.client.post("/users", json={
            "name": "Alice Engineer",
            "email": "alice@zomato.com",
            "password": "secretpassword"
        })
        self.assertEqual(resp.status_code, 201)
        data = resp.json()
        self.assertEqual(data["name"], "Alice Engineer")
        self.assertEqual(data["email"], "alice@zomato.com")
        self.assertNotIn("password", data)

        list_resp = self.client.get("/users")
        self.assertEqual(list_resp.status_code, 200)
        self.assertEqual(len(list_resp.json()), 2)

        login_resp = self.client.post("/login", json={
            "email": "alice@zomato.com",
            "password": "secretpassword"
        })
        self.assertEqual(login_resp.status_code, 200)
        self.assertEqual(login_resp.json()["email"], "alice@zomato.com")

        bad_login = self.client.post("/login", json={
            "email": "alice@zomato.com",
            "password": "wrongpassword"
        })
        self.assertEqual(bad_login.status_code, 401)

    def test_note_lifecycle_crud(self):
        # 1. Create Note
        create_resp = self.client.post("/notes", json={
            "title": "Gateway 504 Timeout",
            "content": "NGINX timed out upstream after 60 seconds",
            "tag": "Incident",
            "severity": "P0",
            "owner_id": 1
        })
        self.assertEqual(create_resp.status_code, 201)
        note_data = create_resp.json()
        note_id = note_data["id"]
        self.assertEqual(note_data["title"], "Gateway 504 Timeout")
        self.assertEqual(note_data["severity"], "P0")

        # 2. Read Note by ID
        get_resp = self.client.get(f"/notes/{note_id}")
        self.assertEqual(get_resp.status_code, 200)
        self.assertEqual(get_resp.json()["id"], note_id)

        # 3. Update Note
        put_resp = self.client.put(f"/notes/{note_id}", json={
            "title": "Gateway 504 Timeout (Resolved)",
            "severity": "P2"
        })
        self.assertEqual(put_resp.status_code, 200)
        self.assertEqual(put_resp.json()["title"], "Gateway 504 Timeout (Resolved)")
        self.assertEqual(put_resp.json()["severity"], "P2")

        # 4. Delete Note without token -> 401
        del_unauth = self.client.delete(f"/notes/{note_id}")
        self.assertEqual(del_unauth.status_code, 401)

        # 5. Delete Note with valid token -> 200
        del_auth = self.client.delete(f"/notes/{note_id}", headers={"x-token": "supersecret"})
        self.assertEqual(del_auth.status_code, 200)

        # 6. Verify Note is deleted -> 404
        get_deleted = self.client.get(f"/notes/{note_id}")
        self.assertEqual(get_deleted.status_code, 404)

    def test_search_and_ranking_routes(self):
        self.client.post("/notes", json={
            "title": "Redis Memory Spike",
            "content": "Redis memory consumption spiked during flash sale redis redis",
            "tag": "Database",
            "owner_id": 1
        })
        self.client.post("/notes", json={
            "title": "Kafka Consumer Lag",
            "content": "Kafka partition 3 lagging behind by 10000 records redis",
            "tag": "Incident",
            "owner_id": 1
        })

        search_resp = self.client.get("/notes/search?keyword=redis")
        self.assertEqual(search_resp.status_code, 200)
        results = search_resp.json()
        self.assertGreaterEqual(len(results), 2)
        self.assertGreaterEqual(results[0]["score"], results[1]["score"])

        date_resp = self.client.get("/notes/search?sort_by=date")
        self.assertEqual(date_resp.status_code, 200)

        bad_search = self.client.get("/notes/search")
        self.assertEqual(bad_search.status_code, 400)

        lookup_resp = self.client.get("/notes/lookup?title=Redis Memory Spike")
        self.assertEqual(lookup_resp.status_code, 200)
        self.assertTrue(lookup_resp.json()["found"])

        lookup_ci_resp = self.client.get("/notes/lookup?title=redis memory spike&algo=recursive")
        self.assertEqual(lookup_ci_resp.status_code, 200)
        self.assertTrue(lookup_ci_resp.json()["found"])

        missing_lookup = self.client.get("/notes/lookup?title=NonExistentTitle")
        self.assertEqual(missing_lookup.status_code, 200)
        self.assertFalse(missing_lookup.json()["found"])

        quick_resp = self.client.get("/notes/quick-find?tag=Database")
        self.assertEqual(quick_resp.status_code, 200)
        self.assertTrue(quick_resp.json()["found"])

    def test_raw_sql_reporting_queries(self):
        self.client.post("/notes", json={"title": "Bug 1", "content": "Short content", "tag": "Bug", "owner_id": 1})
        self.client.post("/notes", json={"title": "Bug 2", "content": "Another short bug note", "tag": "Bug", "owner_id": 1})
        self.client.post("/notes", json={"title": "Long Note", "content": "A" * 300, "tag": "Docs", "owner_id": 1})

        tag_resp = self.client.get("/reports/tag-summary")
        self.assertEqual(tag_resp.status_code, 200)
        tags = tag_resp.json()
        self.assertTrue(any(t["tag"] == "Bug" and t["count"] >= 2 for t in tags))

        long_resp = self.client.get("/reports/long-notes")
        self.assertEqual(long_resp.status_code, 200)
        self.assertGreaterEqual(len(long_resp.json()), 1)

        user_notes_resp = self.client.get("/reports/user-notes")
        self.assertEqual(user_notes_resp.status_code, 200)
        self.assertGreaterEqual(len(user_notes_resp.json()), 1)


class TestEdgeCasesAndSecurity(unittest.TestCase):
    """Test boundary conditions, malformed payloads, security guards, and Unicode"""

    @classmethod
    def setUpClass(cls):
        Base.metadata.create_all(bind=engine_test)
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        Base.metadata.drop_all(bind=engine_test)

    def setUp(self):
        Base.metadata.drop_all(bind=engine_test)
        Base.metadata.create_all(bind=engine_test)
        self.client.post("/users", json={"name": "Owner", "email": "owner@zomato.com", "password": "password123"})

    def test_missing_resource_returns_404(self):
        resp = self.client.get("/notes/999999")
        self.assertEqual(resp.status_code, 404)
        self.assertIn("not found", resp.json()["detail"].lower())

    def test_empty_json_payload_returns_422(self):
        resp = self.client.post("/notes", json={})
        self.assertEqual(resp.status_code, 422)

    def test_sql_injection_resilience(self):
        injection_str = "'; DROP TABLE notes; --"
        resp = self.client.post("/notes", json={
            "title": injection_str,
            "content": injection_str,
            "owner_id": 1
        })
        self.assertEqual(resp.status_code, 201)
        list_resp = self.client.get("/notes")
        self.assertEqual(list_resp.status_code, 200)
        self.assertEqual(list_resp.json()[0]["title"], injection_str)

    def test_unicode_and_emoji_handling(self):
        unicode_title = "Postmortem: DB Latency"
        unicode_content = "High CPU load during diwali orders. Reseau sature."
        resp = self.client.post("/notes", json={
            "title": unicode_title,
            "content": unicode_content,
            "owner_id": 1
        })
        self.assertEqual(resp.status_code, 201)
        note_id = resp.json()["id"]
        fetched = self.client.get(f"/notes/{note_id}").json()
        self.assertEqual(fetched["title"], unicode_title)
        self.assertEqual(fetched["content"], unicode_content)




class TestAuthenticationSecurity(unittest.TestCase):
    """Unit tests for bcrypt password hashing and verification in auth_utils.py"""

    def test_bcrypt_hashing_and_verification(self):
        from auth_utils import hash_password, verify_password
        plain = "MySuperSecretPassword123"
        hashed = hash_password(plain)
        self.assertTrue(hashed.startswith("$2b$12$") or hashed.startswith("$2a$12$"))
        self.assertNotEqual(plain, hashed)
        self.assertTrue(verify_password(plain, hashed))
        self.assertFalse(verify_password("WrongPassword123", hashed))

    def test_legacy_plaintext_fallback(self):
        from auth_utils import verify_password
        legacy = "legacyDemoPass"
        self.assertTrue(verify_password(legacy, legacy))
        self.assertFalse(verify_password("wrong", legacy))


if __name__ == "__main__":
    unittest.main(verbosity=2)
