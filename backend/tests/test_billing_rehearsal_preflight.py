"""Use the real clean-process entry point without contacting a database or Stripe."""
import os
from pathlib import Path
import subprocess
import sys

import pytest

BACKEND = Path(__file__).resolve().parents[1]
FIXTURE = """
import importlib.abc
import os
import sys
import httpx

class NoApplicationOrDB(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname in {"app.main", "app.database"}:
            raise AssertionError("Preflight may not import " + fullname)

sys.meta_path.insert(0, NoApplicationOrDB())
from app import billing_rehearsal_preflight as preflight

case = sys.argv.pop()
calls = []
def respond(request):
    assert request.method == "GET" and not request.content
    assert request.url.host == "api.stripe.com" and request.url.scheme == "https"
    assert request.headers["Authorization"] == "Bearer sk_test_fixture_key"
    assert request.headers["Stripe-Version"] == "2026-10-28.endive"
    path = request.url.path
    calls.append(path)
    if path == "/v1/account":
        return httpx.Response(200, json={"object": "account",
                                       "id": "acct_wrong" if case == "account" else "acct_fixture"})
    assert path == "/v1/prices/price_fixture"
    assert request.url.params.multi_items() == [("expand[]", "product")]
    if case == "network":
        raise httpx.ConnectError("PRIVATE_PROVIDER_BODY_FOR_TEST", request=request)
    if case == "status":
        return httpx.Response(404, json={"error": "PRIVATE_PROVIDER_BODY_FOR_TEST"})
    return httpx.Response(200, json={
        "id": "price_fixture", "object": "price", "active": True, "livemode": case == "live",
        "type": "one_time", "billing_scheme": "per_unit", "currency": "usd",
        "unit_amount": 2900 if case == "price" else 1900,
        "product": {"id": "prod_fixture", "name": "IELTS 30-Day Study Pass",
                    "object": "product", "active": True, "livemode": False},
    })

original = preflight._check
with httpx.Client(transport=httpx.MockTransport(respond)) as client:
    preflight._check = lambda: original(http_client=client)
    result = preflight.main()
if case in {"flags", "bad_db", "dotenv", "live_key", "args", "bad_sku"}:
    assert not calls
elif case == "account":
    assert calls == ["/v1/account"]
else:
    assert calls == ["/v1/account", "/v1/prices/price_fixture"]
assert "app.database" not in sys.modules and "app.main" not in sys.modules
sys.exit(result)
"""


@pytest.mark.parametrize(("case", "message"), [
    ("ok", "PASS:"),
    ("account", "did not match"),
    ("price", "did not match"),
    ("live", "did not match"),
    ("network", "reads failed"),
    ("status", "reads failed"),
    ("flags", "enabled rehearsal"),
    ("bad_db", "dedicated loopback database"),
    ("dotenv", "without dotenv"),
    ("live_key", "test-only Stripe settings"),
    ("args", "accepts no arguments"),
    ("bad_sku", "fixed USD19"),
])
def test_operator_preflight_cli_reads_only(tmp_path, case, message):
    env = {
        "PATH": os.environ.get("PATH", os.defpath),
        "PYTHONPATH": str(BACKEND),
        "SITE_URL": "https://annababy.cc", "STRIPE_TEST_RETURN_ORIGIN": "https://annababy.cc",
        "SECRET_KEY": "synthetic_disposable_test_secret_only",
        "DATABASE_URL": "postgresql://ielts_billing_test:fixture@127.0.0.1:55432/ielts_billing_test?connect_timeout=3",
        "DAILY_GENERATION_ENABLED": "false",
        "STUDY_PASS_ENABLED": "true", "STRIPE_TEST_CHECKOUT_ENABLED": "true",
        "STRIPE_TEST_SECRET_KEY": "sk_test_fixture_key", "STRIPE_TEST_WEBHOOK_SECRET": "whsec_fixture",
        "STRIPE_TEST_ACCOUNT_ID": "acct_fixture", "STRIPE_TEST_PRICE_ID": "price_fixture",
        "STRIPE_TEST_AMOUNT_MINOR": "1900", "STRIPE_TEST_CURRENCY": "USD",
        "STRIPE_TEST_WRITING_REVIEWS": "5", "STRIPE_TEST_OFFER_SKU": "fixture",
    }
    if case == "flags":
        env.update(STUDY_PASS_ENABLED="false", STRIPE_TEST_CHECKOUT_ENABLED="false")
    if case == "bad_db":
        env["DATABASE_URL"] = "sqlite:///wrong.db"
    if case == "dotenv":
        (tmp_path / ".env").write_text("SECRET_KEY=private_fixture")
    if case == "live_key":
        env["STRIPE_TEST_SECRET_KEY"] = "sk_live_fixture_only"
    if case == "bad_sku":
        env["STRIPE_TEST_OFFER_SKU"] = "x" * 101
    args = [sys.executable, "-c", FIXTURE, *(["--wrong"] if case == "args" else []), case]
    result = subprocess.run(args, env=env, cwd=tmp_path, capture_output=True, text=True, timeout=10)
    assert result.returncode == (0 if case == "ok" else 1), result.stderr
    assert message in (result.stdout if case == "ok" else result.stderr)
    assert (not result.stderr if case == "ok" else not result.stdout)
    for hidden in ("sk_test_fixture_key", "whsec_fixture", "acct_fixture", "price_fixture",
                   "PRIVATE_PROVIDER_BODY_FOR_TEST", "Traceback"):
        assert hidden not in result.stdout + result.stderr
    assert not (tmp_path / "wrong.db").exists()
