#!/usr/bin/env python3
"""Unofficial Step Code desktop credit campaign monitor.

This community tool reads the local Step Code login state and calls the same
Dashboard RPC endpoints as the desktop web host. It is intended for a user's
own account only. Do not use it to bypass campaign rules or rate limits.

Credentials stay on the local machine and are never printed or sent to
third-party servers. They are used only to authenticate with official StepFun
endpoints.
"""

from __future__ import annotations

import argparse
import base64
import html.parser
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

ACTIVITY_STATE = {1: "claimable", 2: "waiting", 3: "claimed", 4: "not_verified"}
WAIT_REASON = {0: "-", 2: "not_open_yet"}
GRANT_STATUS = {1: "pending", 2: "active", 3: "used_up", 4: "expired"}
GRANT_ISSUED = (2, 3, 4)
ENVELOPE_OK = 1
CLAIM_RATE_LIMITED = 5

CLIENT_DEFAULT = os.environ.get("X_STEP_CLIENT", "stepcode-desktop")
CLIENT_VERSION_DEFAULT = os.environ.get("X_STEP_CLIENT_VERSION", "1.0.2")
VERSION = "1.0.0"
TIMEOUT = 20
MIN_POLL_SECONDS = 5
MIN_CLAIM_COOLDOWN_SECONDS = 5
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)


class Fail(Exception):
    """Fatal, user-facing error."""


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) and value.strip() else ""


def storage_root() -> Path:
    configured = os.environ.get("STEPCODE_STORAGE_ROOT_DIR")
    return Path(configured).expanduser() if configured else Path.home() / ".stepcode"


@dataclass
class Identity:
    access: str
    refresh: str
    app_id: str
    device: str
    profile: str
    source: str

    @property
    def token(self) -> str:
        return f"{self.access}...{self.refresh}"


def load_identity() -> Identity:
    root = storage_root()
    login_state = Path(
        os.environ.get("STEPCODE_LOGIN_STATE_PATH") or root / "step-login.json"
    )
    auth = Path(os.environ.get("STEPCODE_AUTH_PATH") or root / "auth.json")

    data = _load_json(login_state)
    if (
        isinstance(data, dict)
        and _text(data.get("accessToken"))
        and _text(data.get("refreshToken"))
    ):
        ident = Identity(
            access=_text(data["accessToken"]),
            refresh=_text(data["refreshToken"]),
            app_id=_text(data.get("appId")),
            device=_text(data.get("deviceId")),
            profile=_text(data.get("profile")) or "cn",
            source=f"{login_state} (desktop)",
        )
    else:
        data = _load_json(auth)
        step = data.get("step") if isinstance(data, dict) else None
        if (
            not isinstance(step, dict)
            or not _text(step.get("access"))
            or not _text(step.get("refresh"))
        ):
            raise Fail(
                f"No usable login state found. Tried:\n  {login_state}\n  {auth}\n"
                "Log in once in the desktop app, run `step login`, or set "
                "STEPCODE_LOGIN_STATE_PATH / STEPCODE_AUTH_PATH."
            )
        ident = Identity(
            access=_text(step["access"]),
            refresh=_text(step["refresh"]),
            app_id=_text(step.get("appId")),
            device=_text(step.get("deviceId")),
            profile=_text(step.get("profile")) or "cn",
            source=f"{auth} (cli/step profile)",
        )
        if not ident.app_id and login_state.is_file():
            desktop = _load_json(login_state)
            if isinstance(desktop, dict):
                ident.app_id = _text(desktop.get("appId"))

    if not ident.device:
        device_file = root / "device-id"
        if device_file.is_file():
            ident.device = _text(
                device_file.read_text(encoding="utf-8", errors="replace")
            )
    if not ident.device:
        raise Fail(f"Missing deviceId; also not found at {root / 'device-id'}.")
    if not ident.app_id:
        print(
            "Warning: appId is missing; Oasis-appID will be empty.",
            file=sys.stderr,
            flush=True,
        )
    return ident


def token_expiry(access: str) -> int | None:
    try:
        payload = access.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        claims = json.loads(base64.urlsafe_b64decode(payload))
        exp = claims.get("exp")
        return int(exp) if isinstance(exp, (int, float)) else None
    except Exception:
        return None


def base_url(profile: str) -> str:
    override = os.environ.get("STEP_DEVCENTER_BASE", "").strip()
    if override:
        return override.rstrip("/")
    if profile in {"oversea", "global", "ai", "intl"}:
        return "https://platform.stepfun.ai"
    return "https://platform.stepfun.com"


def make_request(url: str, body: dict, headers: dict) -> urllib.request.Request:
    req = urllib.request.Request(
        url,
        data=json.dumps(body, separators=(",", ":")).encode("utf-8"),
        method="POST",
    )
    req.headers = {
        "content-type": "application/json",
        "connect-protocol-version": "1",
        "accept": "application/json",
        "user-agent": "stepcode-credit-monitor/1.0",
        **{key: value for key, value in headers.items() if value is not None},
    }
    return req


def http_post(url: str, body: dict, headers: dict) -> tuple[int, Any, str]:
    req = make_request(url, body, headers)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            code, raw = resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        code, raw = exc.code, exc.read().decode("utf-8", "replace")
    except (urllib.error.URLError, OSError) as exc:
        raise Fail(f"Network request failed: {url}\n  {exc}") from exc
    try:
        return code, json.loads(raw), raw
    except ValueError:
        return code, None, raw


def is_auth_error(code: int, obj: Any) -> bool:
    if code in (401, 403):
        return True
    if not isinstance(obj, dict):
        return False
    if obj.get("code") == "unauthenticated":
        return True
    message = f"{obj.get('code', '')} {obj.get('desc', '')} {obj.get('message', '')}".lower()
    return "unauthenticated" in message or "token expired" in message


class Dashboard:
    def __init__(self, ident: Identity, client: str, client_version: str):
        self.ident = ident
        self.base = base_url(ident.profile)
        self.headers = {
            "Oasis-Token": ident.token,
            "Cookie": f"Oasis-Token={ident.token}",
            "Oasis-appID": ident.app_id,
            "Oasis-Platform": "web",
            "Oasis-Webid": ident.device,
            "x-step-client": client,
            "x-step-client-version": client_version,
            "x-step-device-id": ident.device,
        }

    def raw_call(self, action: str, body: dict | None = None) -> tuple[int, Any, str]:
        url = f"{self.base}/api/step.openapi.devcenter.Dashboard/{action}"
        return http_post(url, {} if body is None else body, self.headers)

    def call(self, action: str, body: dict | None = None) -> dict:
        code, obj, raw = self.raw_call(action, body)
        if is_auth_error(code, obj):
            self.refresh()
            code, obj, raw = self.raw_call(action, body)
        if not isinstance(obj, dict):
            raise Fail(
                f"{action}: HTTP {code}, response was not JSON: {raw[:200]!r}"
            )
        return obj

    def ensure_fresh(self, skew_seconds: int = 120) -> None:
        exp = token_expiry(self.ident.access)
        if exp is not None and exp - int(time.time()) < skew_seconds:
            self.refresh()

    def refresh(self) -> None:
        headers = {
            key: self.headers[key]
            for key in ("Oasis-appID", "Oasis-Platform", "Oasis-Webid")
        }
        headers["Cookie"] = f"Oasis-Token={self.ident.token}"
        url = f"{self.base}/passport/proto.api.passport.v1.PassportService/RefreshToken"
        code, obj, raw = http_post(url, {}, headers)
        access_obj = obj.get("accessToken") if isinstance(obj, dict) else None
        access = _text(access_obj.get("raw")) if isinstance(access_obj, dict) else ""
        if not access:
            detail = raw[:200]
            if isinstance(obj, dict):
                detail = _text(obj.get("message")) or _text(obj.get("desc")) or detail
            raise Fail(
                f"Token refresh failed (HTTP {code}): {detail}\n"
                "Log in again in the desktop app or with `step login`."
            )
        self.ident.access = access
        refresh_obj = obj.get("refreshToken") if isinstance(obj, dict) else None
        refresh = _text(refresh_obj.get("raw")) if isinstance(refresh_obj, dict) else ""
        if refresh:
            self.ident.refresh = refresh
        self.headers["Oasis-Token"] = self.ident.token
        self.headers["Cookie"] = f"Oasis-Token={self.ident.token}"
        print("(access token refreshed)", file=sys.stderr, flush=True)


# ----------------------------- presentation -----------------------------

def fmt_credits(value: Any) -> str:
    try:
        number = int(str(value))
    except (TypeError, ValueError):
        return "-"
    for unit, divisor in (("B", 10**9), ("M", 10**6), ("K", 10**3)):
        if abs(number) >= divisor:
            return f"{number / divisor:g}{unit}"
    return str(number)


def fmt_when(value: Any) -> str:
    try:
        timestamp = int(str(value))
    except (TypeError, ValueError):
        return "-"
    if timestamp <= 0:
        return "-"
    if timestamp > 10**11:
        timestamp //= 1000
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M")


def dump(obj: Any) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2), flush=True)


def activities(obj: dict) -> list[dict]:
    value = obj.get("activities")
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def grants(obj: dict) -> list[dict]:
    value = obj.get("grants")
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def grant_matches(grant: dict, series: str | None) -> bool:
    return bool(series) and _text(grant.get("series_code")) == series


def show_campaigns(obj: dict) -> list[dict]:
    acts = activities(obj)
    print(
        f"  available={obj.get('has_available_activity')} activities={len(acts)}",
        flush=True,
    )
    for activity in acts:
        state = activity.get("state")
        templates = ",".join(
            f"{item.get('page_type')}:{item.get('page_template_id')}"
            for item in (activity.get("page_templates") or [])
            if isinstance(item, dict)
        )
        print(
            f"  - {activity.get('series_code')} type={activity.get('activity_type')} "
            f"state={state}({ACTIVITY_STATE.get(state, '?')}) "
            f"wait={activity.get('wait_reason')}({WAIT_REASON.get(activity.get('wait_reason'), '?')}) "
            f"ineligible={activity.get('ineligible_reason')} templates={templates}",
            flush=True,
        )
        if activity.get("verify_url"):
            print(f"    verification required: {activity['verify_url']}", flush=True)
    return acts


def show_grants(obj: dict, verbose: bool = True) -> None:
    items = grants(obj)
    active = [grant for grant in items if grant.get("status") in (2, 3)]
    print(f"  grants={len(items)} (counted={len(active)})", flush=True)
    for grant in items:
        state = grant.get("status")
        if verbose:
            print(
                f"  - {grant.get('series_code')} {grant.get('name')!r} "
                f"status={state}({GRANT_STATUS.get(state, '?')}) "
                f"total={fmt_credits(grant.get('credit_total'))} "
                f"used={fmt_credits(grant.get('credit_used'))} "
                f"remaining={fmt_credits(grant.get('credit_residual'))} "
                f"expires={fmt_when(grant.get('expire_at'))} "
                f"usable_now={grant.get('usable_now')}",
                flush=True,
            )
    total = obj.get("total") or {}
    if isinstance(total, dict) and total:
        print(
            f"  total: total={fmt_credits(total.get('credit_total'))} "
            f"used={fmt_credits(total.get('credit_used'))} "
            f"remaining={fmt_credits(total.get('credit_residual'))}",
            flush=True,
        )


def compact_state(obj: dict) -> str:
    parts = []
    for activity in activities(obj):
        parts.append(
            f"{activity.get('series_code')}=state{activity.get('state')}"
            f"({ACTIVITY_STATE.get(activity.get('state'), '?')})"
            f"/wait{activity.get('wait_reason')}"
        )
    return " ".join(parts) or "no activities"


def log(message: str, quiet: bool = False, force: bool = False) -> None:
    if quiet and not force:
        return
    print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {message}", flush=True)


def notify_claim(
    series: str,
    amount: str,
    expires: str,
    enabled: bool = True,
    title: str = "Step Code 额度领取成功",
) -> bool:
    """Show a Windows toast, falling back to a tray balloon on failure."""
    if not enabled:
        return False
    if os.name != "nt":
        log("Desktop feedback is only supported on Windows.", force=True)
        return False

    powershell = shutil.which("powershell.exe")
    if not powershell:
        root = Path(os.environ.get("SystemRoot", r"C:\Windows"))
        candidate = root / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
        powershell = str(candidate) if candidate.is_file() else ""
    if not powershell:
        log("Could not find powershell.exe; desktop feedback unavailable.", force=True)
        return False

    script = Path(__file__).with_name("notify.ps1")
    if not script.is_file():
        log(f"Notification script not found: {script}", force=True)
        return False

    text = f"{series}\n额度: {amount}\n到期: {expires}"
    try:
        completed = subprocess.run(
            [
                powershell,
                "-NoProfile",
                "-NonInteractive",
                "-WindowStyle",
                "Hidden",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script),
                "-Title",
                title,
                "-Text",
                text,
            ],
            creationflags=CREATE_NO_WINDOW,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        log(f"Desktop feedback failed: {exc}", force=True)
        return False

    if completed.returncode != 0:
        detail = completed.stderr.decode("utf-8", "replace").strip()
        if not detail:
            detail = completed.stdout.decode("utf-8", "replace").strip()
        log(
            f"Desktop feedback failed (exit {completed.returncode}): {detail[:500]}",
            force=True,
        )
        return False

    channel = completed.stdout.decode("utf-8", "replace").strip() or "unknown"
    log(f"Desktop feedback shown via {channel}.", force=True)
    return True


class TextOnly(html.parser.HTMLParser):
    SKIP = {"script", "style"}

    def __init__(self) -> None:
        super().__init__()
        self._skip = 0
        self.out: list[str] = []

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in self.SKIP:
            self._skip += 1
        elif tag in {"p", "br", "div", "li", "h1", "h2", "h3", "tr", "section"}:
            self.out.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP and self._skip:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if not self._skip and data.strip():
            self.out.append(" ".join(data.split()) + " ")


def page_text(html_src: str) -> str:
    parser = TextOnly()
    parser.feed(html_src)
    lines = [line.strip() for line in "".join(parser.out).splitlines()]
    return "\n".join(line for line in lines if line)


AMOUNT_RE = re.compile(
    r"\d[\d,._]{0,15}\s*(?:[Mm](?=[\s\"',)}<]|$)|万|亿|tokens?)"
)
BIGINT_RE = re.compile(r"\d{9,}")
DATE_RE = re.compile(r"20\d{2}[-/]\d{1,2}[-/]\d{1,2}(?:[ T]\d{1,2}:\d{2}(?::\d{2})?)?")
KEY_WORDS = (
    "400", "额度", "掉落", "惊喜", "限量", "开抢", "场次", "库存", "补发",
    "下一批", "seriesCode", "series_code", "soldOut", "quota",
)
SNIPPET_MAX = 220
MERGE_MAX = 150


def hunt_html(html_src: str, limit: int = 25) -> list[str]:
    plain = " ".join(re.sub(r"<[^>]+>", " ", html_src).split())
    regions: list[list] = []

    def add(match: re.Match, pad: int, kind: str) -> None:
        regions.append([max(0, match.start() - pad), min(len(plain), match.end() + pad), {kind}])

    for match in AMOUNT_RE.finditer(plain):
        add(match, 40, "amount")
    for match in BIGINT_RE.finditer(plain):
        add(match, 40, "number")
    for match in DATE_RE.finditer(plain):
        add(match, 25, "time")
    for word in KEY_WORDS:
        for match in re.finditer(re.escape(word), plain, re.IGNORECASE):
            add(match, 45, "keyword")

    regions.sort(key=lambda region: (region[0], -region[1]))
    merged: list[list] = []
    for low, high, kinds in regions:
        if merged and low <= merged[-1][1] and high - merged[-1][0] <= MERGE_MAX:
            merged[-1][1] = max(merged[-1][1], high)
            merged[-1][2] |= kinds
        else:
            merged.append([low, high, kinds])

    out = []
    for low, high, kinds in merged[:limit]:
        snippet = plain[low:high].strip()
        if len(snippet) > SNIPPET_MAX:
            snippet = snippet[:SNIPPET_MAX] + "..."
        out.append(f"[{'/'.join(sorted(kinds))}] {snippet}")
    if len(merged) > limit:
        out.append(f"... {len(merged) - limit} more regions")
    return out


# ------------------------------- commands -------------------------------

def rpc_ok(obj: dict) -> bool:
    return obj.get("status") == ENVELOPE_OK


def rpc_detail(obj: dict) -> str:
    return _text(obj.get("desc")) or _text(obj.get("message")) or "unknown error"


def require_ok(action: str, obj: dict) -> None:
    if not rpc_ok(obj):
        raise Fail(f"{action} failed: status={obj.get('status')} desc={rpc_detail(obj)}")


def parse_retry_after(value: Any, default: int = 30) -> int:
    try:
        seconds = int(str(value))
    except (TypeError, ValueError):
        return default
    return max(1, min(seconds, 300))


def verify_grant(
    db: Dashboard,
    series: str | None,
    args: argparse.Namespace,
) -> dict | None:
    """Poll ListMyCreditGrants until the claimed series is visible and issued."""
    timeout = max(0, int(args.verify_timeout))
    interval = max(1, int(args.verify_interval))
    deadline = time.monotonic() + timeout
    last: dict | None = None

    while True:
        grant_obj = db.call("ListMyCreditGrants")
        last = grant_obj
        if args.json:
            dump(grant_obj)
        require_ok("ListMyCreditGrants", grant_obj)
        if not series:
            return grant_obj
        matches = [grant for grant in grants(grant_obj) if grant_matches(grant, series)]
        if matches:
            show_grants({"grants": matches})
            if any(
                grant.get("status") in GRANT_ISSUED or grant.get("usable_now") is True
                for grant in matches
            ):
                return grant_obj
            if time.monotonic() >= deadline:
                log(f"Grant {series} is visible but still pending.", args.quiet)
                return grant_obj
            log(f"Grant {series} is pending; waiting for issuance...", args.quiet)
        else:
            if time.monotonic() >= deadline:
                log(f"Grant {series} was not visible before verification timeout.", args.quiet, force=True)
                return grant_obj
            log(f"Waiting for ListMyCreditGrants to show {series}...", args.quiet)

        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return last
        time.sleep(min(interval, remaining))


def claim_once(
    db: Dashboard,
    args: argparse.Namespace,
    target_series: str | None,
) -> tuple[str, int, dict]:
    """Claim once and verify through ListMyCreditGrants.

    Returns (outcome, retry_after, response). Outcome is one of:
    granted, pending, unconfirmed, rate_limited, failed.
    """
    result = db.call("ClaimCreditCampaign")
    if args.json:
        dump(result)
    if result.get("status") == CLAIM_RATE_LIMITED:
        retry_after = parse_retry_after(result.get("retry_after"))
        log(f"Claim rate limited; retry after {retry_after}s.", args.quiet, force=True)
        return "rate_limited", retry_after, result
    if not rpc_ok(result):
        log(
            f"Claim failed: status={result.get('status')} desc={rpc_detail(result)}",
            args.quiet,
            force=True,
        )
        return "failed", 0, result

    grant = result.get("grant") or {}
    activity = result.get("activity") or {}
    grant = grant if isinstance(grant, dict) else {}
    activity = activity if isinstance(activity, dict) else {}
    series = _text(grant.get("series_code")) or _text(activity.get("series_code")) or target_series

    if grant:
        print(
            f"  claim response: {grant.get('series_code')} {grant.get('name')!r} "
            f"total={fmt_credits(grant.get('credit_total'))} "
            f"status={grant.get('status')}({GRANT_STATUS.get(grant.get('status'), '?')}) "
            f"expires={fmt_when(grant.get('expire_at'))} "
            f"usable_now={grant.get('usable_now')}",
            flush=True,
        )
    if activity:
        state = activity.get("state")
        print(
            f"  activity state={state}({ACTIVITY_STATE.get(state, '?')})",
            flush=True,
        )

    verified = verify_grant(db, series, args)
    if verified is None:
        return "unconfirmed", 0, result
    matches = [item for item in grants(verified) if grant_matches(item, series)]
    if any(
        item.get("status") in GRANT_ISSUED or item.get("usable_now") is True
        for item in matches
    ):
        verified_grant = next(
            (
                item
                for item in matches
                if item.get("status") in GRANT_ISSUED or item.get("usable_now") is True
            ),
            matches[0],
        )
        amount = fmt_credits(verified_grant.get("credit_total"))
        expires = fmt_when(verified_grant.get("expire_at"))
        log(f"Grant verified for {series}.", args.quiet, force=True)
        notify_claim(series or "unknown", amount, expires, args.notify)
        log(
            f"Claim success feedback: {series} +{amount}, expires {expires}.",
            args.quiet,
            force=True,
        )
        return "granted", 0, result
    if matches:
        return "pending", 0, result
    return "unconfirmed", 0, result


def cmd_status(db: Dashboard, args: argparse.Namespace) -> int:
    print("== campaigns ==", flush=True)
    campaign_obj = db.call("GetCreditCampaigns")
    if args.json:
        dump(campaign_obj)
    require_ok("GetCreditCampaigns", campaign_obj)
    show_campaigns(campaign_obj)

    print("== grants ==", flush=True)
    grant_obj = db.call("ListMyCreditGrants")
    if args.json:
        dump(grant_obj)
    require_ok("ListMyCreditGrants", grant_obj)
    show_grants(grant_obj)

    claimable = [item for item in activities(campaign_obj) if item.get("state") == 1]
    if claimable:
        names = ",".join(str(item.get("series_code")) for item in claimable)
        print(f"\nClaimable: {names}. Run `claim` or `watch` to claim.", flush=True)
    return 0


def cmd_claim(db: Dashboard, args: argparse.Namespace) -> int:
    db.ensure_fresh()
    campaign_obj = db.call("GetCreditCampaigns")
    if args.json:
        dump(campaign_obj)
    require_ok("GetCreditCampaigns", campaign_obj)
    print("== campaigns ==", flush=True)
    show_campaigns(campaign_obj)

    claimable = [item for item in activities(campaign_obj) if item.get("state") == 1]
    if args.series:
        claimable = [
            item for item in claimable if _text(item.get("series_code")) == args.series
        ]
    if not claimable:
        print("No matching claimable campaign; nothing to do.", flush=True)
        grant_obj = db.call("ListMyCreditGrants")
        if args.json:
            dump(grant_obj)
        require_ok("ListMyCreditGrants", grant_obj)
        show_grants(grant_obj)
        return 0
    if args.no_claim or args.dry_run:
        log(
            f"Dry run: would claim {claimable[0].get('series_code')}.",
            args.quiet,
            force=True,
        )
        return 0

    outcome, _, _ = claim_once(db, args, _text(claimable[0].get("series_code")))
    if outcome == "rate_limited":
        return 1
    if outcome == "failed":
        return 1
    if outcome == "unconfirmed":
        log(
            "Claim response was accepted, but grant issuance was not confirmed. "
            "Run `status` before retrying.",
            args.quiet,
            force=True,
        )
        return 1
    return 0


def watch_poll(
    db: Dashboard,
    args: argparse.Namespace,
    poll: int,
    next_claim_at: dict[str, float],
    claim_cooldown: int,
) -> int:
    db.ensure_fresh()
    campaign_obj = db.call("GetCreditCampaigns")
    if args.json:
        dump(campaign_obj)
    require_ok("GetCreditCampaigns", campaign_obj)
    log(f"poll={poll} {compact_state(campaign_obj)}", args.quiet, force=True)

    grant_obj = db.call("ListMyCreditGrants")
    if args.json:
        dump(grant_obj)
    require_ok("ListMyCreditGrants", grant_obj)
    if not args.quiet:
        show_grants(grant_obj, verbose=False)

    claimable = [item for item in activities(campaign_obj) if item.get("state") == 1]
    if args.series:
        claimable = [
            item for item in claimable if _text(item.get("series_code")) == args.series
        ]

    delay = max(1, int(args.interval))
    if claimable:
        target = _text(claimable[0].get("series_code")) or "unknown"
        now = time.monotonic()
        if now < next_claim_at.get(target, 0):
            wait = max(1, int(next_claim_at[target] - now + 0.999))
            log(f"Claim cooldown for {target}: {wait}s.", args.quiet, force=True)
            delay = max(delay, wait)
        elif args.no_claim:
            log(f"Claimable {target}; auto-claim disabled.", args.quiet, force=True)
        elif args.dry_run:
            log(f"Dry run: would claim {target}.", args.quiet, force=True)
        else:
            next_claim_at[target] = time.monotonic() + claim_cooldown
            outcome, retry_after, _ = claim_once(db, args, target)
            if outcome == "rate_limited":
                next_claim_at[target] = time.monotonic() + retry_after
                delay = max(delay, retry_after)
            elif outcome in {"failed", "unconfirmed"}:
                delay = max(delay, claim_cooldown)
    else:
        log("No claimable campaign.", args.quiet)
    return delay


def cmd_watch(db: Dashboard, args: argparse.Namespace) -> int:
    interval = max(MIN_POLL_SECONDS, int(args.interval))
    max_polls = max(0, int(args.max_polls))
    max_seconds = max(0, int(args.max_seconds))
    claim_cooldown = max(MIN_CLAIM_COOLDOWN_SECONDS, int(args.claim_cooldown))
    started = time.monotonic()
    next_claim_at: dict[str, float] = {}
    poll = 0

    log(
        f"Watching campaigns every {interval}s; Ctrl-C to stop. "
        f"auto_claim={not (args.no_claim or args.dry_run)}",
        args.quiet,
        force=True,
    )
    if interval < 5:
        log("Warning: intervals below 5s may trigger server rate limits.", args.quiet, force=True)

    while True:
        elapsed = time.monotonic() - started
        if max_seconds and elapsed >= max_seconds:
            log(f"Stopped after {elapsed:.0f}s.", args.quiet, force=True)
            return 0
        poll += 1
        try:
            delay = watch_poll(db, args, poll, next_claim_at, claim_cooldown)
        except Fail as exc:
            log(f"poll={poll} failed: {exc}", args.quiet, force=True)
            if args.once or (max_polls and poll >= max_polls):
                return 1
            delay = max(interval, 5)

        if args.once or (max_polls and poll >= max_polls):
            return 0
        if max_seconds:
            remaining = max_seconds - (time.monotonic() - started)
            if remaining <= 0:
                return 0
            delay = min(delay, max(1, int(remaining)))
        time.sleep(delay)


def cmd_doctor(db: Dashboard, args: argparse.Namespace) -> int:
    db.ensure_fresh()
    print(f"Step Code Credit Monitor v{VERSION}", flush=True)
    print(f"source: {db.ident.source}", flush=True)
    print(f"base: {db.base}", flush=True)
    print(f"client: {args.client}@{args.client_version}", flush=True)
    print("device_id: present", flush=True)
    print(
        f"notification_script: {Path(__file__).with_name('notify.ps1').is_file()}",
        flush=True,
    )

    print("== campaigns ==", flush=True)
    campaign_obj = db.call("GetCreditCampaigns")
    require_ok("GetCreditCampaigns", campaign_obj)
    show_campaigns(campaign_obj)

    print("== grants ==", flush=True)
    grant_obj = db.call("ListMyCreditGrants")
    require_ok("ListMyCreditGrants", grant_obj)
    show_grants(grant_obj)

    if args.test_notify:
        ok = notify_claim(
            "通知通道测试",
            "-",
            "这不是真实领取",
            title="Step Code Credit Monitor 测试",
        )
        return 0 if ok else 1
    return 0


def cmd_plan(db: Dashboard, args: argparse.Namespace) -> int:
    for action in ("QueryAccountBalance", "GetStepPlanStatus", "ListStepPlanResetCards"):
        print(f"== {action} ==", flush=True)
        obj = db.call(action)
        dump(obj)
    return 0


def cmd_page(db: Dashboard, args: argparse.Namespace) -> int:
    obj = db.call("GetCampaignPageTemplate", {"pageTemplateId": args.template_id})
    page = obj.get("page") or {}
    html_src = page.get("html") or ""
    print(
        f"== page {args.template_id} == type={page.get('page_type')} bytes={len(html_src)}",
        flush=True,
    )
    if args.json:
        dump(obj)
    if not html_src:
        if not args.json:
            dump(obj)
        print("(server returned no page.html)", flush=True)
        return 0
    print("--- text ---", flush=True)
    print(page_text(html_src), flush=True)
    if not args.no_hunt:
        print("--- clues (includes script JSON) ---", flush=True)
        hits = hunt_html(html_src)
        for snippet in hits:
            print(f"  - {snippet}", flush=True)
        if not hits:
            print("  (no amount/time-like snippets found)", flush=True)
    if args.out:
        Path(args.out).write_text(html_src, encoding="utf-8")
        print(f"(raw HTML saved to {args.out})", flush=True)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Unofficial Step Code desktop credit campaign monitor."
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    parser.add_argument(
        "mode",
        choices=["status", "claim", "watch", "doctor", "plan", "page"],
        nargs="?",
        default="status",
    )
    parser.add_argument("template_id", nargs="?", help="page mode: cpt_xxx")
    parser.add_argument("--json", action="store_true", help="print raw RPC responses")
    parser.add_argument("--out", help="page mode: save raw HTML to this path")
    parser.add_argument("--no-hunt", action="store_true", help="page mode: skip clue scan")
    parser.add_argument("--client", default=CLIENT_DEFAULT, help="x-step-client")
    parser.add_argument(
        "--client-version", default=CLIENT_VERSION_DEFAULT, help="x-step-client-version"
    )
    parser.add_argument("--quiet", action="store_true", help="reduce routine output")
    parser.add_argument(
        "--test-notify",
        action="store_true",
        help="doctor mode: send a clearly marked test notification",
    )
    parser.add_argument(
        "--notify",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="show a Windows tray notification after a verified claim (default: on)",
    )
    parser.add_argument("--series", help="only act on this campaign series_code")
    parser.add_argument(
        "--interval",
        type=int,
        default=30,
        help=f"watch poll interval in seconds, minimum {MIN_POLL_SECONDS} (default: 30)",
    )
    parser.add_argument(
        "--once", action="store_true", help="watch mode: perform one poll and exit"
    )
    parser.add_argument(
        "--max-polls", type=int, default=0, help="watch mode: stop after N polls (0: unlimited)"
    )
    parser.add_argument(
        "--max-seconds", type=int, default=0, help="watch mode: stop after N seconds (0: unlimited)"
    )
    claim_mode = parser.add_mutually_exclusive_group()
    claim_mode.add_argument(
        "--no-claim", action="store_true", help="monitor only; never call ClaimCreditCampaign"
    )
    claim_mode.add_argument(
        "--dry-run", action="store_true", help="log eligible campaigns but never claim"
    )
    parser.add_argument(
        "--claim-cooldown",
        type=int,
        default=30,
        help=(
            "minimum seconds between claim attempts for one series "
            f"(minimum {MIN_CLAIM_COOLDOWN_SECONDS}, default: 30)"
        ),
    )
    parser.add_argument(
        "--verify-timeout",
        type=int,
        default=120,
        help="seconds to wait for ListMyCreditGrants after a claim (default: 120)",
    )
    parser.add_argument(
        "--verify-interval",
        type=int,
        default=5,
        help="seconds between grant verification polls (default: 5)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    handlers = {
        "status": cmd_status,
        "claim": cmd_claim,
        "watch": cmd_watch,
        "doctor": cmd_doctor,
        "plan": cmd_plan,
        "page": cmd_page,
    }
    try:
        ident = load_identity()
        db = Dashboard(ident, args.client, args.client_version)
        if not args.quiet:
            print(
                f"source: {ident.source}  base={db.base}  "
                f"client={args.client}@{args.client_version}",
                flush=True,
            )
            expiry = token_expiry(ident.access)
            if expiry is not None:
                left = expiry - int(time.time())
                if left > 0:
                    print(f"access token remaining: {left / 86400:.1f} days", flush=True)
                else:
                    print("access token expired; it will be refreshed on demand", flush=True)

        if args.mode == "page" and not args.template_id:
            campaign_obj = db.call("GetCreditCampaigns")
            print("Available template IDs:", flush=True)
            for activity in activities(campaign_obj):
                templates = " ".join(
                    f"{item.get('page_type')}:{item.get('page_template_id')}"
                    for item in (activity.get("page_templates") or [])
                    if isinstance(item, dict)
                )
                print(f"  {activity.get('series_code')}: {templates}", flush=True)
            return 1
        return handlers[args.mode](db, args)
    except KeyboardInterrupt:
        print("\n(cancelled)", file=sys.stderr, flush=True)
        return 130
    except Fail as exc:
        print(f"error: {exc}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
