from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request


API_BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")
WEB_BASE_URL = os.getenv("WEB_BASE_URL", "http://127.0.0.1:3000")
READINESS_TIMEOUT_SECONDS = float(os.getenv("STACK_READINESS_TIMEOUT_SECONDS", "75"))
READINESS_POLL_SECONDS = float(os.getenv("STACK_READINESS_POLL_SECONDS", "1.5"))
HTTP_TIMEOUT_SECONDS = float(os.getenv("STACK_HTTP_TIMEOUT_SECONDS", "10"))


def request_json(path: str, *, base_url: str, method: str = "GET", payload=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(
        f"{base_url}{path}",
        data=data,
        headers={"Content-Type": "application/json"},
        method=method,
    )
    with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_SECONDS) as response:
        return response.status, json.load(response)


def request_text(path: str, *, base_url: str):
    with urllib.request.urlopen(
        f"{base_url}{path}",
        timeout=HTTP_TIMEOUT_SECONDS,
    ) as response:
        return response.status, response.read().decode("utf-8")


def wait_for_stack() -> None:
    deadline = time.monotonic() + READINESS_TIMEOUT_SECONDS
    last_error: Exception | None = None

    while time.monotonic() < deadline:
        try:
            web_status, _ = request_text("/", base_url=WEB_BASE_URL)
            api_status, health = request_json("/health", base_url=API_BASE_URL)
            if web_status == 200 and api_status == 200 and health.get("status") == "ok":
                return
            last_error = RuntimeError(
                f"unexpected readiness status web={web_status} api={api_status}"
            )
        except (urllib.error.URLError, json.JSONDecodeError, TimeoutError) as error:
            last_error = error
        time.sleep(READINESS_POLL_SECONDS)

    raise SystemExit(f"stack smoke failed: readiness timeout ({last_error})")


def main() -> None:
    wait_for_stack()

    for path in ["/", "/onboarding", "/dashboard"]:
        status, html = request_text(path, base_url=WEB_BASE_URL)
        if status != 200:
            raise SystemExit(f"stack smoke failed: {path} returned {status}")
        if "Adaptive Portfolio Intelligence Engine" not in html:
            raise SystemExit(f"stack smoke failed: {path} missing application wordmark")

    status, health = request_json("/health", base_url=API_BASE_URL)
    if status != 200 or health.get("status") != "ok":
        raise SystemExit("stack smoke failed: backend health check did not succeed")

    status, personas = request_json("/api/demo/personas", base_url=WEB_BASE_URL)
    if status != 200 or len(personas.get("personas", [])) != 3:
        raise SystemExit("stack smoke failed: same-origin API proxy did not return personas")

    status, provider_payload = request_json("/api/banks/providers", base_url=WEB_BASE_URL)
    if status != 200 or not provider_payload.get("providers"):
        raise SystemExit("stack smoke failed: bank providers did not load")

    provider_names = {
        provider["provider_name"] for provider in provider_payload.get("providers", [])
    }
    selected_provider = "plaid" if "plaid" in provider_names else "demo"

    if selected_provider == "plaid":
        status, created = request_json(
            "/api/onboarding/sessions",
            base_url=WEB_BASE_URL,
            method="POST",
            payload={
                "goal_name": "Live Plaid household",
                "goal_target_amount": 950000,
                "goal_target_date": "2042-12-31",
                "provider_name": "plaid",
            },
        )
        if status != 200:
            raise SystemExit("stack smoke failed: Plaid session creation did not succeed")

        session_id = created["session"]["session_id"]

        status, connected = request_json(
            f"/api/onboarding/sessions/{session_id}/connect-bank",
            base_url=WEB_BASE_URL,
            method="POST",
            payload={"provider_name": "plaid"},
        )
        if status != 200:
            raise SystemExit("stack smoke failed: Plaid connect-bank did not succeed")

        status, confirmed = request_json(
            f"/api/onboarding/sessions/{session_id}/confirm",
            base_url=WEB_BASE_URL,
            method="POST",
        )
        if status != 200:
            raise SystemExit("stack smoke failed: Plaid onboarding confirmation did not succeed")

        household_id = confirmed["snapshot"]["household_id"]
        if confirmed["snapshot"].get("bank_provider") != "plaid":
            raise SystemExit("stack smoke failed: Plaid household did not persist provider state")
    else:
        status, started = request_json(
            "/api/onboarding/start",
            base_url=WEB_BASE_URL,
            method="POST",
            payload={"persona": "stable_saver"},
        )
        if status != 200:
            raise SystemExit("stack smoke failed: onboarding did not succeed")
        household_id = started["snapshot"]["household_id"]

    status, preview = request_json(
        f"/api/rebalances/{household_id}/evaluate",
        base_url=WEB_BASE_URL,
        method="POST",
        payload={"quote_state": "fresh"},
    )
    if status != 200 or "preview" not in preview:
        raise SystemExit("stack smoke failed: preview did not succeed")

    status, households = request_json("/api/households", base_url=WEB_BASE_URL)
    if status != 200:
        raise SystemExit("stack smoke failed: household list did not load")

    matching_household = next(
        (
            household
            for household in households["households"]
            if household["household_id"] == household_id
        ),
        None,
    )
    if matching_household is None:
        raise SystemExit("stack smoke failed: household did not persist")
    if matching_household.get("bank_provider") != selected_provider:
        raise SystemExit("stack smoke failed: persisted bank provider did not match onboarding path")

    status, history = request_json(
        f"/api/rebalances/{household_id}/history",
        base_url=WEB_BASE_URL,
    )
    if status != 200 or not history["runs"]:
        raise SystemExit("stack smoke failed: history did not persist")

    print("http_smoke: ok")
    print(
        {
            "web_base_url": WEB_BASE_URL,
            "api_base_url": API_BASE_URL,
            "bank_provider": selected_provider,
            "household_id": household_id,
            "history_runs": len(history["runs"]),
        }
    )


if __name__ == "__main__":
    try:
        main()
    except urllib.error.URLError as error:
        raise SystemExit(f"stack smoke failed: {error}") from error
