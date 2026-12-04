from __future__ import annotations

import contextlib
import importlib.util
import io
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "stepcode-credit-monitor.py"
SPEC = importlib.util.spec_from_file_location("claim_campaign", SCRIPT)
assert SPEC and SPEC.loader
campaign = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = campaign
SPEC.loader.exec_module(campaign)


def args(*items: str) -> SimpleNamespace:
    return campaign.build_parser().parse_args(list(items))


class FakeDashboard:
    def __init__(
        self,
        campaigns: dict,
        grants: dict | None = None,
        claim_result: dict | None = None,
        grant_after_claim: dict | None = None,
    ) -> None:
        self.campaigns = campaigns
        self.grants = grants or {"status": 1, "grants": []}
        self.claim_result = claim_result or {"status": 1}
        self.grant_after_claim = grant_after_claim
        self.claimed = False
        self.calls: list[str] = []
        self.ident = SimpleNamespace(source="test-login")
        self.base = "https://example.invalid"

    def ensure_fresh(self) -> None:
        pass

    def call(self, action: str, body: dict | None = None) -> dict:
        self.calls.append(action)
        if action == "GetCreditCampaigns":
            return self.campaigns
        if action == "ListMyCreditGrants":
            if self.claimed and self.grant_after_claim is not None:
                return self.grant_after_claim
            return self.grants
        if action == "ClaimCreditCampaign":
            self.claimed = True
            return self.claim_result
        raise AssertionError(f"unexpected action: {action}")


class UtilityTests(unittest.TestCase):
    def test_formatting_and_auth_detection(self) -> None:
        self.assertEqual(campaign.fmt_credits("200000000"), "200M")
        self.assertEqual(campaign.fmt_credits("1500"), "1.5K")
        self.assertEqual(campaign.fmt_credits(None), "-")
        self.assertTrue(campaign.is_auth_error(401, {}))
        self.assertTrue(campaign.is_auth_error(200, {"code": "unauthenticated"}))
        self.assertFalse(campaign.is_auth_error(200, {"status": 1, "desc": "ok"}))

    def test_retry_after_is_bounded(self) -> None:
        self.assertEqual(campaign.parse_retry_after("12"), 12)
        self.assertEqual(campaign.parse_retry_after("9999"), 300)
        self.assertEqual(campaign.parse_retry_after(None, 17), 17)

    def test_grant_matching(self) -> None:
        grant = {"series_code": "2026-1213"}
        self.assertTrue(campaign.grant_matches(grant, "2026-1213"))
        self.assertFalse(campaign.grant_matches(grant, "other"))
        self.assertFalse(campaign.grant_matches(grant, None))

    def test_notification_default_and_opt_out(self) -> None:
        self.assertTrue(args("watch").notify)
        self.assertFalse(args("watch", "--no-notify").notify)

    def test_notification_launches_hidden_powershell(self) -> None:
        completed = SimpleNamespace(returncode=0, stdout=b"toast\n", stderr=b"")
        with patch.object(
            campaign.shutil, "which", return_value="powershell.exe"
        ), patch.object(campaign.subprocess, "run", return_value=completed) as run:
            self.assertTrue(
                campaign.notify_claim("series-a", "200M", "2026-12-06 23:59")
            )
        run.assert_called_once()
        self.assertEqual(
            run.call_args.kwargs["creationflags"], campaign.CREATE_NO_WINDOW
        )
        self.assertEqual(run.call_args.kwargs["stdin"], campaign.subprocess.DEVNULL)
        self.assertEqual(run.call_args.kwargs["timeout"], 15)
        self.assertTrue(any("notify.ps1" in item for item in run.call_args.args[0]))

    def test_notification_failure_is_reported(self) -> None:
        completed = SimpleNamespace(returncode=1, stdout=b"", stderr=b"toast failed")
        with patch.object(
            campaign.shutil, "which", return_value="powershell.exe"
        ), patch.object(campaign.subprocess, "run", return_value=completed):
            self.assertFalse(
                campaign.notify_claim("series-a", "200M", "2026-12-06 23:59")
            )

    def test_notification_can_be_disabled(self) -> None:
        with patch.object(campaign.subprocess, "run") as run:
            self.assertFalse(campaign.notify_claim("series-a", "200M", "-", False))
        run.assert_not_called()


class CommandTests(unittest.TestCase):
    def run_quietly(self, function, *values):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            result = function(*values)
        return result, output.getvalue()

    def test_verify_grant_uses_list_my_credit_grants(self) -> None:
        grant_obj = {
            "status": 1,
            "grants": [
                {
                    "series_code": "series-a",
                    "status": 2,
                    "usable_now": True,
                    "credit_total": "200000000",
                }
            ],
        }
        db = FakeDashboard({"status": 1, "activities": []}, grant_obj)
        result, _ = self.run_quietly(
            campaign.verify_grant, db, "series-a", args("--verify-timeout", "0")
        )
        self.assertIs(result, grant_obj)
        self.assertEqual(db.calls, ["ListMyCreditGrants"])

    def test_rate_limited_claim_does_not_poll_grants(self) -> None:
        db = FakeDashboard(
            {"status": 1, "activities": []},
            claim_result={"status": 5, "retry_after": "8"},
        )
        result, _ = self.run_quietly(
            campaign.claim_once, db, args("--quiet"), "series-a"
        )
        outcome, retry, _ = result
        self.assertEqual(outcome, "rate_limited")
        self.assertEqual(retry, 8)
        self.assertEqual(db.calls, ["ClaimCreditCampaign"])

    def test_watch_once_claims_and_verifies(self) -> None:
        campaigns = {
            "status": 1,
            "has_available_activity": True,
            "activities": [{"series_code": "series-a", "state": 1, "wait_reason": 0}],
        }
        claim_result = {
            "status": 1,
            "grant": {"series_code": "series-a", "status": 2, "credit_total": "200000000"},
        }
        grant_after_claim = {
            "status": 1,
            "grants": [
                {
                    "series_code": "series-a",
                    "status": 2,
                    "usable_now": True,
                    "credit_total": "200000000",
                }
            ],
        }
        db = FakeDashboard(campaigns, claim_result=claim_result, grant_after_claim=grant_after_claim)
        with patch.object(campaign, "notify_claim", return_value=True) as notify, patch.object(
            campaign.time, "sleep", return_value=None
        ):
            result, output = self.run_quietly(
                campaign.cmd_watch,
                db,
                args("watch", "--once", "--quiet", "--verify-timeout", "0"),
            )
        self.assertEqual(result, 0)
        self.assertEqual(db.calls.count("ClaimCreditCampaign"), 1)
        self.assertEqual(db.calls.count("ListMyCreditGrants"), 2)
        self.assertIn("Grant verified for series-a", output)
        notify.assert_called_once_with("series-a", "200M", "-", True)

    def test_watch_no_claim_never_calls_claim(self) -> None:
        campaigns = {
            "status": 1,
            "has_available_activity": True,
            "activities": [{"series_code": "series-a", "state": 1, "wait_reason": 0}],
        }
        db = FakeDashboard(campaigns)
        with patch.object(campaign.time, "sleep", return_value=None):
            result, output = self.run_quietly(
                campaign.cmd_watch,
                db,
                args("watch", "--once", "--no-claim", "--quiet"),
            )
        self.assertEqual(result, 0)
        self.assertNotIn("ClaimCreditCampaign", db.calls)
        self.assertIn("auto-claim disabled", output)

    def test_watch_survives_transient_poll_failure(self) -> None:
        campaigns = {
            "status": 1,
            "has_available_activity": False,
            "activities": [{"series_code": "series-a", "state": 3, "wait_reason": 0}],
        }

        class FlakyDashboard(FakeDashboard):
            def __init__(self) -> None:
                super().__init__(campaigns)
                self.failed = False

            def call(self, action: str, body: dict | None = None) -> dict:
                if action == "GetCreditCampaigns" and not self.failed:
                    self.failed = True
                    raise campaign.Fail("temporary network error")
                return super().call(action, body)

        db = FlakyDashboard()
        with patch.object(campaign.time, "sleep", return_value=None):
            result, output = self.run_quietly(
                campaign.cmd_watch,
                db,
                args("watch", "--max-polls", "2", "--quiet"),
            )
        self.assertEqual(result, 0)
        self.assertIn("temporary network error", output)
        self.assertEqual(db.calls.count("GetCreditCampaigns"), 1)

    def test_claim_without_eligible_campaign_is_noop(self) -> None:
        campaigns = {
            "status": 1,
            "has_available_activity": False,
            "activities": [{"series_code": "series-a", "state": 3, "wait_reason": 0}],
        }
        db = FakeDashboard(campaigns)
        result, output = self.run_quietly(campaign.cmd_claim, db, args("claim", "--quiet"))
        self.assertEqual(result, 0)
        self.assertNotIn("ClaimCreditCampaign", db.calls)
        self.assertIn("No matching claimable campaign", output)

    def test_doctor_is_read_only_and_can_test_notification(self) -> None:
        campaigns = {"status": 1, "activities": []}
        db = FakeDashboard(campaigns)
        with patch.object(campaign, "notify_claim", return_value=True) as notify:
            result, output = self.run_quietly(
                campaign.cmd_doctor,
                db,
                args("doctor", "--test-notify", "--quiet"),
            )
        self.assertEqual(result, 0)
        self.assertEqual(db.calls, ["GetCreditCampaigns", "ListMyCreditGrants"])
        notify.assert_called_once()
        self.assertIn("Step Code Credit Monitor v", output)

    def test_watch_enforces_minimum_interval(self) -> None:
        campaigns = {
            "status": 1,
            "activities": [{"series_code": "series-a", "state": 3, "wait_reason": 0}],
        }
        db = FakeDashboard(campaigns)
        with patch.object(campaign.time, "sleep", return_value=None):
            result, output = self.run_quietly(
                campaign.cmd_watch,
                db,
                args("watch", "--once", "--interval", "1", "--quiet"),
            )
        self.assertEqual(result, 0)
        self.assertIn("every 5s", output)


if __name__ == "__main__":
    unittest.main()
