"""Operator-only Stripe sandbox configuration check. No orders or DB connections."""
import sys

from app.same_origin_route import ORIGIN, PREFIX
from app.same_origin_sandbox import StagingPreflightError, _validated_config


def _check(*, http_client=None):
    settings = _validated_config()
    if not settings.STUDY_PASS_ENABLED:
        raise StagingPreflightError("Load the exact enabled rehearsal settings before checking Stripe")

    # Import only after the clean-process/configuration checks. Neither this
    # adapter nor its model definitions initialize app.database or app.main.
    from app.services.stripe_test import StripeProviderError, StripeTestAdapter

    base = ORIGIN + PREFIX + "/checkout/"
    try:
        adapter = StripeTestAdapter(
            settings.STRIPE_TEST_SECRET_KEY, settings.STRIPE_TEST_WEBHOOK_SECRET,
            settings.STRIPE_TEST_ACCOUNT_ID, base + "return?order_id={ORDER_ID}",
            base + "cancel?order_id={ORDER_ID}", http_client=http_client,
        )
        adapter.verify_selected_offer(
            settings.STRIPE_TEST_PRICE_ID, settings.STRIPE_TEST_AMOUNT_MINOR,
            settings.STRIPE_TEST_CURRENCY,
        )
    except StripeProviderError:
        raise StagingPreflightError("Stripe sandbox reads failed; check test access and connectivity") from None
    except ValueError:
        raise StagingPreflightError("Stripe sandbox account or active USD19 one-time Price did not match") from None


def main():
    try:
        if len(sys.argv) != 1:
            raise StagingPreflightError("This check accepts no arguments or credential overrides")
        _check()
    except StagingPreflightError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    print("PASS: Stripe sandbox account and active USD19 one-time Price verified (read-only).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
