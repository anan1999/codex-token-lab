import unittest
from budget_audit import audit


class TestBudget(unittest.TestCase):
    def setUp(self):
        self.api = dict(schema="agentctl.dispatch.v1", harness="openai-responses", source="api-grant",
                        id="a"*32, level="simple", status="completed", reason=None, reserved_cents=3,
                        remaining_cents=850, expires_at=1950000000, input_tokens=16, output_tokens=1)
        self.sub = dict(schema="agentctl.dispatch.v1", harness="codex", source="codex-subscription",
                        id="b"*32, level="complex", status="stopped", reason="quota_guard",
                        reserved_cents=0, input_tokens=None, output_tokens=None)

    def test_unknown_is_not_zero(self):
        result = audit([self.api, self.sub])
        self.assertTrue(result["stopped"])
        self.assertEqual(result["harnesses"]["openai-responses"]["reported_tokens"], 17)
        self.assertIsNone(result["harnesses"]["codex"]["reported_tokens"])
        self.assertEqual(result["harnesses"]["codex"]["reasons"], {"quota_guard": 1})

    def test_timeouts_keep_hold(self):
        other = dict(self.api, status="stopped", reason="api_unconfirmed", remaining_cents=847,
                     id="c"*32, input_tokens=None, output_tokens=None)
        group = audit([other, self.api])["harnesses"]["openai-responses"]
        self.assertEqual((group["reserved_cents"], group["reported_tokens"]), (6, 17))

    def test_reject_bad_evidence(self):
        for bad in ([], [self.api, self.api], [self.api, dict(self.api, id="d"*32)],
                    [dict(self.api, source="paid")], [dict(self.api, reserved_cents=True)],
                    [dict(self.sub, input_tokens=0)], [dict(self.sub, prompt="private")],
                    [dict(self.api, remaining_cents=0)], [dict(self.api, level="critical")]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                audit(bad)

    def test_protected_home_blocks_legacy_execution(self):
        import os
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from budget_report import require_unprotected
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, {"AGENTCTL_HOME": home}):
            require_unprotected()
            for marker in ("protected-v1", "grant-v1.json", "dispatch.lock"):
                path = Path(home) / marker
                path.touch()
                with self.assertRaises(ValueError):
                    require_unprotected()
                path.unlink()
