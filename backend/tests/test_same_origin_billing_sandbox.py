"""Edge/launcher regressions: no proxy, production data or external Stripe traffic."""
import json
from types import SimpleNamespace
from urllib.parse import parse_qs
from unittest.mock import Mock

import httpx
import pytest
from fastapi import Request
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url

from app.config import settings
from app.main import app
from app.models.models import CheckoutEvent, CheckoutOrder, StudyPassGrant
from app.routers import checkout
from app.same_origin_route import ORIGIN, PREFIX
from app.same_origin_sandbox import _build_app, _validate
from app.services.checkout import CheckoutSession, GatewayScope
from app.services.stripe_test import StripeTestAdapter
from app.staging import StagingPreflightError
from tests.test_stripe_precreated_price import DashboardPriceFixture, PRICE_ID
from tests.test_stripe_test_adapter import NOW, SECRET, signed


def configuration():
    return SimpleNamespace(SITE_URL=ORIGIN, STRIPE_TEST_RETURN_ORIGIN=ORIGIN, API_PREFIX="/api",
                           STUDY_PASS_ENABLED=False, STRIPE_TEST_CHECKOUT_ENABLED=False,
                           DAILY_GENERATION_ENABLED=False), {
        "SITE_URL": ORIGIN, "SECRET_KEY": "x" * 32,
        "DATABASE_URL": "postgresql://ielts_billing_test:fixture@127.0.0.1:55432/ielts_billing_test?connect_timeout=5",
    }


@pytest.mark.parametrize("bad", [None, "sqlite", "prod", "pg_env", "provider", "origin", "key", "flags", "tick", "api", "live"])
def test_preflight_never_accepts_unisolated_runtime(bad):
    config, env = configuration()
    if bad == "sqlite":
        env["DATABASE_URL"] = "sqlite:///test.db"
    if bad == "prod":
        env["DATABASE_URL"] = "postgresql://postgres:fixture@127.0.0.1:5432/ielts_assist?connect_timeout=5"
    if bad == "pg_env":
        env["PGHOSTADDR"] = "127.0.0.1"
    if bad == "provider":
        env["OPENAI_API_KEY"] = "fixture"
    if bad == "origin":
        config.SITE_URL += "/"
    if bad == "key":
        env.pop("SECRET_KEY")
    if bad == "flags":
        config.STUDY_PASS_ENABLED = True
    if bad == "tick":
        config.DAILY_GENERATION_ENABLED = True
    if bad == "api":
        config.API_PREFIX = "/other"
    if bad == "live":
        config.STRIPE_TEST_SECRET_KEY = "sk_live_fixture"
    if bad:
        with pytest.raises(StagingPreflightError):
            _validate(config, env, make_url)
    else:
        assert _validate(config, env, make_url) is None


@pytest.fixture
def flags(monkeypatch):
    for k, v in {
        "STRIPE_TEST_RETURN_ORIGIN": ORIGIN, "STUDY_PASS_ENABLED": True,
        "STRIPE_TEST_CHECKOUT_ENABLED": True, "STRIPE_TEST_SECRET_KEY": "sk_test_fixture",
        "STRIPE_TEST_WEBHOOK_SECRET": "whsec_fixture", "STRIPE_TEST_ACCOUNT_ID": "acct_fixture",
        "STRIPE_TEST_OFFER_SKU": "fixture", "STRIPE_TEST_AMOUNT_MINOR": 1900,
        "STRIPE_TEST_CURRENCY": "USD", "STRIPE_TEST_WRITING_REVIEWS": 5, "STRIPE_TEST_PRICE_ID": PRICE_ID,
    }.items():
        monkeypatch.setattr(settings, k, v)


def test_normal_app_does_not_accept_production_host_even_with_flags(client, auth_token, flags, monkeypatch):
    factory = Mock()
    monkeypatch.setattr(checkout, "_adapter_factory", factory)
    headers = {"Authorization": f"Bearer {auth_token}", "Host": "annababy.cc", "Origin": ORIGIN, "X-Forwarded-Prefix": PREFIX}
    assert client.get("/api/checkout/offer", headers=headers).json()["enabled"] is False
    assert client.post("/api/checkout/webhook", headers=headers).status_code == 503
    factory.assert_not_called()


def test_fixed_router_only_allows_namespaced_surface(client, auth_token, flags, monkeypatch, tmp_path):
    monkeypatch.setattr(app, "state", type(app.state)())
    app.state.same_origin_rehearsal = True
    tmp_path.joinpath("assets").mkdir()
    tmp_path.joinpath("assets", "index.js").write_text("// fixture")
    tmp_path.joinpath("index.html").write_text("fixture page")
    adapter = Mock(scope=GatewayScope("stripe", "acct_fixture", "test"),
                   verify=Mock(side_effect=ValueError("fixture invalid signature")))
    factory = Mock(return_value=adapter)
    monkeypatch.setattr(checkout, "_adapter_factory", factory)
    auth = {"Authorization": f"Bearer {auth_token}"}
    with TestClient(_build_app(app, tmp_path), base_url=ORIGIN) as edge:
        for path in ("", "/", "/login", "/practice", "/checkout/return?order_id=synthetic", "/assets/index.js"):
            page = edge.get(PREFIX + path)
            assert page.status_code == 200, path
            assert page.headers["cache-control"] == "private, no-store"
        offer = edge.get(PREFIX + "/api/checkout/offer", headers={**auth, "Cookie": "production=secret"})
        assert offer.status_code == 200 and offer.json()["enabled"] is True
        args = factory.call_args.kwargs
        assert args["success_url"] == ORIGIN + PREFIX + "/checkout/return?order_id={ORDER_ID}"
        assert args["cancel_url"] == ORIGIN + PREFIX + "/checkout/cancel?order_id={ORDER_ID}"
        assert edge.get(PREFIX + "/api/checkout/offer", headers={"Cookie": "production=secret"}).status_code == 401
        endpoint = PREFIX + "/api/checkout/webhook"
        assert edge.post(endpoint, content=b"fixture").status_code == 400
        adapter.verify.assert_called_once()
        for method, path, headers in (
            ("GET", endpoint, {}), ("HEAD", endpoint, {}), ("POST", endpoint + "/", {}), ("POST", endpoint + "?unexpected=1", {}),
            ("POST", endpoint.replace("/api/", "//api/"), {}),
            ("POST", endpoint.replace("/checkout/", "/%63heckout/"), {}),
            ("POST", "/api/checkout/webhook", {}), ("GET", "/practice", {}),
            ("GET", PREFIX + "/api/docs", {}), ("GET", PREFIX + "/api/checkout/offer", {"Host": "www.annababy.cc"}),
            ("POST", PREFIX + "/api/checkout/orders", auth),
            ("POST", PREFIX + "/api/checkout/orders", {**auth, "Origin": "https://other.example"}),
            ("POST", PREFIX + "/api/auth/register", {"Origin": ORIGIN}),
            ("POST", PREFIX + "/api/generate/submit-ai-writing", {**auth, "Origin": ORIGIN}),
        ):
            assert edge.request(method, path, headers=headers, follow_redirects=False).status_code == 404, path
        assert edge.post(PREFIX + "/api/checkout/orders", json={}, headers={**auth, "Origin": ORIGIN}).status_code == 422
        current = PREFIX + "/api/checkout/orders/current"
        assert edge.get(current, headers={"Cookie": "production=secret"}).status_code == 401
        assert edge.post(current, headers={**auth, "Origin": ORIGIN}).status_code == 404
        assert edge.get(current, headers=auth).status_code == 404
        adapter.create_checkout.side_effect = lambda order: CheckoutSession(
            "cs_test_fixture", "https://checkout.stripe.com/c/pay/cs_test_fixture",
            order.provider_price_id, "prod_fixture" if order.provider_price_id else None,
        )
        original = edge.post(PREFIX + "/api/checkout/orders",
                             json={"idempotency_key": "first-tab"}, headers={**auth, "Origin": ORIGIN})
        assert original.status_code == 200
        recovered = edge.get(current, headers=auth)
        assert recovered.json() == {"id": original.json()["id"], "test_mode": True}
        assert recovered.headers["cache-control"] == "private, no-store"
        adapter.create_checkout.assert_called_once()
        assert edge.get(PREFIX + "/api/checkout/orders/11111111-1111-1111-1111-111111111111", headers=auth).status_code == 404


@pytest.mark.parametrize(("enabled", "status", "detail"), [
    (False, 503, "Sandbox checkout is unavailable"),
    (True, 400, "Invalid sandbox payment notification"),
])
def test_public_webhook_reachability_is_not_settlement(
        client, test_db, flags, monkeypatch, tmp_path, enabled, status, detail):
    monkeypatch.setattr(app.state, "same_origin_rehearsal", True, raising=False)
    monkeypatch.setattr(settings, "STUDY_PASS_ENABLED", enabled)
    monkeypatch.setattr(settings, "STRIPE_TEST_CHECKOUT_ENABLED", enabled)
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("Rehearsal fixture")
    request = Mock(side_effect=AssertionError("Unsigned webhook must not reach Stripe"))
    tables = (CheckoutEvent, CheckoutOrder, StudyPassGrant)
    before = [test_db.query(t).count() for t in tables]
    with httpx.Client(transport=httpx.MockTransport(request)) as provider:
        factory = Mock(side_effect=lambda **kw: StripeTestAdapter(**kw, http_client=provider))
        monkeypatch.setattr(checkout, "_adapter_factory", factory)
        endpoint = PREFIX + "/api/checkout/webhook"
        with TestClient(_build_app(app, tmp_path), base_url=ORIGIN) as edge:
            # From outside the learner gate: no cookies, signature, or Origin.
            response = edge.post(endpoint, json={}, follow_redirects=False)
            assert response.status_code == status
            assert response.json() == {"detail": detail}
            assert response.headers["cache-control"] == "private, no-store"
            assert "set-cookie" not in response.headers
            if enabled:
                factory.assert_called_once()
            else:
                factory.assert_not_called()
            factory.reset_mock()
            assert edge.get(endpoint, follow_redirects=False).status_code == 404
            assert edge.post(endpoint + "?probe=1", json={}, follow_redirects=False).status_code == 404
            factory.assert_not_called()
    request.assert_not_called()
    assert [test_db.query(t).count() for t in tables] == before


def test_inner_checkout_requires_factory_marker_and_root_path(flags, monkeypatch):
    monkeypatch.setattr(app, "state", type(app.state)())
    request = Request({"type": "http", "app": app, "root_path": PREFIX})
    with pytest.raises(ValueError):
        checkout._sandbox(request)
    app.state.same_origin_rehearsal = True
    request.scope["root_path"] = PREFIX + "other"
    with pytest.raises(ValueError):
        checkout._sandbox(request)


def test_seed_preflight_refuses_billing_flags_or_stripe_configuration():
    config, env = configuration()
    _validate(config, env, make_url, seed_only=True)
    config.STRIPE_TEST_SECRET_KEY = "sk_test_synthetic"
    _validate(config, env, make_url)
    with pytest.raises(StagingPreflightError, match="both billing flags off"):
        _validate(config, env, make_url, seed_only=True)
    config.STRIPE_TEST_SECRET_KEY = ""
    config.STUDY_PASS_ENABLED = config.STRIPE_TEST_CHECKOUT_ENABLED = True
    with pytest.raises(StagingPreflightError, match="both billing flags off"):
        _validate(config, env, make_url, seed_only=True)


def test_synthetic_learner_can_sign_in_to_guarded_practice_without_unearned_mock(
        client, test_db, monkeypatch, tmp_path):
    from app.billing_rehearsal_seed import EMAIL, _seed_fixture
    from app.services.auth import get_password_hash, verify_password

    password = "synthetic gated fixture password"
    _seed_fixture(test_db, password, get_password_hash, verify_password)
    test_db.commit()
    monkeypatch.setattr(settings, "STUDY_PASS_ENABLED", False)
    monkeypatch.setattr(settings, "STRIPE_TEST_CHECKOUT_ENABLED", False)
    monkeypatch.setattr(app.state, "practice_auto_replenishment_enabled", False, raising=False)
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("Rehearsal practice fixture")
    with TestClient(_build_app(app, tmp_path), base_url=ORIGIN) as edge:
        login = edge.post(PREFIX + "/api/auth/login", headers={"Origin": ORIGIN},
                          data={"username": EMAIL, "password": password})
        assert login.status_code == 200
        assert "set-cookie" not in login.headers
        auth = {"Authorization": "Bearer " + login.json()["access_token"]}
        assert edge.get(PREFIX + "/practice").status_code == 200
        assert edge.get(PREFIX + "/api/auth/me", headers=auth).json()["role"] == "free"
        assert edge.get(PREFIX + "/api/study-pass", headers=auth).json()["full_mock_access"] is False
        assert edge.get(PREFIX + "/api/generate/daily-reading", headers=auth).json()["practices"] == []
        assert edge.post(PREFIX + "/api/auth/register", headers={"Origin": ORIGIN}).status_code == 404



@pytest.mark.parametrize(("payment_evidence", "expected_status", "observations"), [
    ("captured", None, 0),
    ("not_captured", 200, 1),
    ("partial_capture", 200, 1),
    ("wrong_account", 400, 0),
    ("provider_unavailable", 503, 0),
])
def test_seeded_learner_settles_selected_price_through_rehearsal_namespace(
        client, test_db, flags, monkeypatch, tmp_path, payment_evidence, expected_status, observations):
    from app.billing_rehearsal_seed import EMAIL, _seed_fixture
    from app.services.auth import get_password_hash, verify_password

    password = "synthetic namespaced checkout password"
    user_id, practice_id = _seed_fixture(test_db, password, get_password_hash, verify_password)
    test_db.commit()
    monkeypatch.setattr(app.state, "same_origin_rehearsal", True, raising=False)
    monkeypatch.setattr(app.state, "practice_auto_replenishment_enabled", False, raising=False)
    monkeypatch.setattr(settings, "STRIPE_TEST_SECRET_KEY", "sk_test_not_a_real_key")
    monkeypatch.setattr(settings, "STRIPE_TEST_WEBHOOK_SECRET", SECRET)
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("Rehearsal fixture")
    provider = DashboardPriceFixture()
    provider.session.update(status="open", payment_status="unpaid", payment_intent=None)
    api = PREFIX + "/api"

    def respond(request):
        if request.method == "POST":
            fields = parse_qs(request.content.decode())
            assert fields["line_items[0][price]"] == [PRICE_ID]
            assert fields["success_url"][0].startswith(ORIGIN + PREFIX + "/checkout/return?order_id=")
            assert fields["cancel_url"][0].startswith(ORIGIN + PREFIX + "/checkout/cancel?order_id=")
            metadata = {name: fields[f"metadata[{name}]"][0] for name in provider.session["metadata"]}
            assert metadata["user_id"] == str(user_id)
            provider.session.update(metadata=metadata, client_reference_id=metadata["order_id"])
            provider.payment["metadata"] = metadata.copy()
        return provider.respond(request)

    with httpx.Client(transport=httpx.MockTransport(respond)) as transport:
        monkeypatch.setattr(checkout, "_adapter_factory", lambda **kwargs: StripeTestAdapter(
            **kwargs, http_client=transport, clock=lambda: NOW))
        with TestClient(_build_app(app, tmp_path), base_url=ORIGIN) as edge:
            origin = {"Origin": ORIGIN}
            login = edge.post(api + "/auth/login", headers=origin,
                              data={"username": EMAIL, "password": password})
            assert login.status_code == 200 and "set-cookie" not in login.headers
            auth = {"Authorization": "Bearer " + login.json()["access_token"]}
            assert edge.get(PREFIX + "/practice").status_code == 200
            assert edge.get(api + "/checkout/offer", headers=auth).json()["amount_minor"] == 1900
            assert edge.get(api + "/study-pass", headers=auth).json()["full_mock_access"] is False
            daily = api + "/generate/daily-reading"
            assert edge.get(daily, headers=auth).json() == {"practices": []}

            created = edge.post(api + "/checkout/orders", headers={**origin, **auth},
                                json={"idempotency_key": "fixture-first-checkout"})
            assert created.status_code == 200, created.text
            order_id = created.json()["id"]
            receipt = api + "/checkout/orders/" + order_id
            assert edge.get(PREFIX + "/checkout/return", params={"order_id": order_id}).status_code == 200
            assert edge.get(receipt, headers=auth).json()["state"] == "pending"
            assert edge.get(receipt).status_code == 401
            assert test_db.query(StudyPassGrant).count() == 0

            # Neither multiple attempts nor a receipt-page visit may count as a sale.
            for n in range(8):
                duplicate = edge.post(api + "/checkout/orders", headers={**origin, **auth},
                                      json={"idempotency_key": f"fixture-other-attempt-{n}"})
                assert duplicate.status_code == 409
            assert test_db.query(CheckoutOrder).count() == 1
            assert sum(r.method == "POST" for r in provider.calls) == 1

            # A valid completion event and a Session labeled paid are insufficient
            # if the configured account cannot confirm the full capture.
            provider.session.update(status="complete", payment_status="paid", payment_intent="pi_fixture")
            if expected_status is not None:
                if payment_evidence == "not_captured":
                    provider.charge["captured"] = False
                elif payment_evidence == "partial_capture":
                    provider.charge["amount_captured"] = 1000
                elif payment_evidence == "wrong_account":
                    provider.account = "acct_other_fixture"
                elif payment_evidence == "provider_unavailable":
                    provider.status_code = 503
                body, proof = signed()
                reply = edge.post(api + "/checkout/webhook", content=body, headers=proof)
                assert reply.status_code == expected_status, reply.text
                assert edge.get(receipt, headers=auth).json()["state"] == "pending"
                assert edge.get(api + "/study-pass", headers=auth).json()["full_mock_access"] is False
                assert edge.get(daily, headers=auth).json() == {"practices": []}
                assert test_db.query(CheckoutOrder).one().fulfilled_at is None
                assert test_db.query(StudyPassGrant).count() == 0
                events = test_db.query(CheckoutEvent).all()
                assert [event.outcome for event in events] == ["observed"] * observations

                provider.charge.update(captured=True, amount_captured=1900)
                provider.account = "acct_fixture"
                provider.status_code = 200
                # Failures before an event was processed must allow delivery retry.
                # A separately delivered event supplies new evidence after a valid pending observation.
                if observations:
                    event = json.loads(body)
                    event.update(id="evt_new_payment_evidence", type="checkout.session.async_payment_succeeded")
                    body, proof = signed(event)
            else:
                body, proof = signed()
            for _ in range(2):
                settled = edge.post(api + "/checkout/webhook", content=body, headers=proof)
                assert settled.status_code == 200, settled.text
                assert settled.json() == {"received": True}
            assert edge.get(receipt, headers=auth).json()["state"] == "fulfilled"
            assert edge.get(api + "/study-pass", headers=auth).json()["full_mock_access"] is True
            assert [p["practice_db_id"] for p in edge.get(daily, headers=auth).json()["practices"]] == [practice_id]
            assert test_db.query(CheckoutOrder).count() == 1
            assert test_db.query(CheckoutEvent).count() == 1 + observations
            assert test_db.query(CheckoutEvent).filter_by(outcome="granted").count() == 1
            assert test_db.query(StudyPassGrant).count() == 1
            assert sum(r.method == "POST" for r in provider.calls) == 1
