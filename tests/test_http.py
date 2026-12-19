import importlib.util
import unittest

from .test_product import Fixture, RUN


@unittest.skipUnless(importlib.util.find_spec("fastapi") and importlib.util.find_spec("httpx"),
                     "Install .[server,test] to run the ASGI suite")
class HttpTests(Fixture):
    def setUp(self):
        super().setUp()
        from fastapi.testclient import TestClient
        from verbhelm.api import create_app
        self.client = TestClient(create_app(self.engine))
        self.addCleanup(self.client.close)
        self.headers = {"Authorization": "Bearer " + self.tokens["author"]}

    def test_health_identity_and_browser_policies(self):
        self.assertEqual(self.client.get("/healthz").json()["status"], "ok")
        self.assertEqual(self.client.get("/readyz").status_code, 200)
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.headers["cache-control"], "no-store")
        self.assertIn("script-src 'nonce-", page.headers["content-security-policy"])
        self.assertIn("Verbhelm Studio", page.text)
        self.assertNotIn(self.tokens["author"], page.text)
        self.assertIn("/api/v1/activate", self.client.get("/openapi.json").json()["paths"])
        self.keys.write_text("[]")
        self.assertEqual(self.client.get("/readyz").status_code, 503)
        self.assertEqual(self.client.get("/healthz").status_code, 200)

    def test_bearer_required_and_repeatable(self):
        url = "/api/v1/run"
        self.assertEqual(self.client.post(url, json=RUN).status_code, 401)
        duplicated = list(self.headers.items()) * 2
        self.assertEqual(self.client.post(url, json=RUN, headers=duplicated).status_code, 401)
        a, b = [self.client.post(url, json=RUN, headers=self.headers) for _ in range(2)]
        self.assertEqual(a.status_code, 200, a.text)
        self.assertEqual(a.json(), b.json())
        self.assertNotEqual(a.headers["x-request-id"], b.headers["x-request-id"])
        different = dict(RUN, input={"kpi": "order count"})
        self.assertEqual(self.client.post(url, json=different, headers=self.headers).status_code, 409)

    def test_strict_transport_limits(self):
        headers = dict(self.headers, **{"Content-Type": "application/json"})
        url = "/api/v1/resolve"
        self.assertEqual(self.client.post(url, content=b"{}").status_code, 415)
        for body, code in [(b'{"x":1,"x":2}', 400), (b'{"v":NaN}', 400), (b"x"*65537, 413),
                           (bytes([255]), 400), (b'[1,2]', 400)]:
            self.assertEqual(self.client.post(url, content=body, headers=headers).status_code, code)
        result = self.client.post(url, headers=headers, json={"goal": "Suggest sourced tables for a KPI"})
        self.assertEqual(result.json()["field"], "max_age_h")
