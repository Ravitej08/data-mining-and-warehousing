from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from main import app


JWT_SECRET_FOR_TESTS = "unit-test-only-secret-value-long-enough-for-hmac"
ADMIN_ID = "e9465667-16ad-41bd-b16a-21bec5057a6a"


def _token(user_id: str) -> str:
    encode = lambda value: base64.urlsafe_b64encode(
        json.dumps(value, separators=(",", ":")).encode("utf-8")
    ).decode("ascii").rstrip("=")
    header = encode({"alg": "HS256", "typ": "JWT"})
    payload = encode({"sub": user_id, "exp": int(time.time()) + 300})
    signing_input = f"{header}.{payload}".encode("ascii")
    signature = hmac.new(JWT_SECRET_FOR_TESTS.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{base64.urlsafe_b64encode(signature).decode('ascii').rstrip('=')}"


class SessionEndpointTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_ingestion_refresh_rejects_anonymous_and_non_admin_users(self) -> None:
        with patch.dict("os.environ", {"JWT_SECRET": JWT_SECRET_FOR_TESTS}), patch(
            "main.run_batch_cycle"
        ) as run_batch:
            anonymous = self.client.post(
                "/ingestion/refresh",
                json={"include_external": False, "include_rss": False},
            )
            self.assertEqual(anonymous.status_code, 401)
            run_batch.assert_not_called()

            connection = Mock()
            connection.__enter__ = Mock(return_value=connection)
            connection.__exit__ = Mock(return_value=False)
            connection.execute.return_value.fetchone.return_value = ("student", True)
            with patch("main.connect_postgres", return_value=connection):
                forbidden = self.client.post(
                    "/ingestion/refresh",
                    headers={"cookie": f"chanakya_session={_token(ADMIN_ID)}"},
                    json={"include_external": False, "include_rss": False},
                )
            self.assertEqual(forbidden.status_code, 403)
            run_batch.assert_not_called()

            connection.execute.return_value.fetchone.return_value = ("admin", True)
            run_batch.return_value = {"status": "success"}
            with patch("main.connect_postgres", return_value=connection):
                allowed = self.client.post(
                    "/ingestion/refresh",
                    headers={"cookie": f"chanakya_session={_token(ADMIN_ID)}"},
                    json={"include_external": False, "include_rss": False},
                )
            self.assertEqual(allowed.status_code, 200)
            run_batch.assert_called_once_with(
                include_external=False,
                include_rss=False,
                limit_per_source=25,
            )

    def test_recommendations_use_the_authenticated_member(self) -> None:
        connection = Mock()
        connection.__enter__ = Mock(return_value=connection)
        connection.__exit__ = Mock(return_value=False)
        connection.execute.return_value.fetchone.return_value = ("student", True)

        with patch.dict("os.environ", {"JWT_SECRET": JWT_SECRET_FOR_TESTS}), patch(
            "main.connect_postgres", return_value=connection
        ), patch(
            "main.get_recommendations_for_user",
            return_value={"user_id": ADMIN_ID, "papers": [], "people": []},
        ) as recommend:
            anonymous = self.client.get("/recommendations")
            self.assertEqual(anonymous.status_code, 401)

            authorized = self.client.get(
                "/recommendations",
                headers={"cookie": f"chanakya_session={_token(ADMIN_ID)}"},
            )
            self.assertEqual(authorized.status_code, 200)
            recommend.assert_called_once_with(ADMIN_ID, limit=10)


if __name__ == "__main__":
    unittest.main()
