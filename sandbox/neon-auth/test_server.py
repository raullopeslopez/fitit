import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

from server import build


ORIGIN = "https://sandbox.example"
RESOURCE = ORIGIN + "/mcp"
ISSUER = "https://issuer.example/sandbox/auth"


class IdentityTests(unittest.TestCase):
    def setUp(self):
        self.key = Ed25519PrivateKey.generate()
        jwk = jwt.algorithms.OKPAlgorithm.to_jwk(self.key.public_key(), as_dict=True)
        jwk.update(kid="test", use="sig", alg="EdDSA")
        keys = patch.object(jwt.PyJWKClient, "fetch_data", return_value={"keys": [jwk]})
        keys.start()
        self.addCleanup(keys.stop)
        self.client = TestClient(build(ISSUER, RESOURCE), base_url=ORIGIN)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def issue(self, **overrides):
        claims = dict(iss=ISSUER, aud=[RESOURCE, ISSUER + "/oauth2/userinfo"], sub="usuario-a",
                      exp=int(time.time()) + 600, client_id="claude-test", scope="openid")
        return jwt.encode(claims | overrides, self.key, algorithm="EdDSA", headers={"kid":"test"})

    def rpc(self, token=None, method="tools/call"):
        headers = {"Accept":"application/json, text/event-stream"}
        if token:
            headers["Authorization"] = "Bearer " + token
        params = {"name":"get_current_user","arguments":{}} if method == "tools/call" else {}
        return self.client.post("/mcp", headers=headers, json={
            "jsonrpc":"2.0", "id":1, "method":method, "params":params,
        })

    def test_discovery(self):
        challenge = self.rpc()
        self.assertEqual(challenge.status_code, 401)
        metadata_url = ORIGIN + "/.well-known/oauth-protected-resource/mcp"
        self.assertIn(metadata_url, challenge.headers["www-authenticate"])
        metadata = self.client.get(metadata_url).json()
        self.assertEqual(metadata["authorization_servers"], [ISSUER])
        self.assertEqual(metadata["resource"], RESOURCE)
        self.assertEqual(metadata["scopes_supported"], ["openid"])
        listed = self.rpc(self.issue(), "tools/list").json()["result"]["tools"]
        self.assertEqual([tool["name"] for tool in listed], ["get_current_user"])
        self.assertEqual(listed[0]["inputSchema"]["properties"], {})

    def test_invalid_credentials(self):
        tokens = [self.issue(aud="https://another.example/mcp"), self.issue(exp=int(time.time())-5),
                  self.issue(iss=ISSUER + "-other"), self.issue(sub=""), "opaque"]
        self.key = Ed25519PrivateKey.generate()
        tokens.append(self.issue())
        for token in tokens:
            with self.subTest():
                self.assertEqual(self.rpc(token).status_code, 401)

    def test_scope(self):
        self.assertEqual(self.rpc(self.issue(scope="profile")).status_code, 403)

    def test_concurrent_identities(self):
        subjects = ["usuario-a", "usuario-b"] * 3

        def identify(sub):
            result = self.rpc(self.issue(sub=sub)).json()["result"]
            self.assertFalse(result["isError"])
            return result["structuredContent"]["sub"]

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(list(pool.map(identify, subjects)), subjects)
