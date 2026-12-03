# Study Pass payment integrity

The $19 rehearsal is test mode only. An order, a Checkout return page, and a
notification received by our endpoint are not proof of a payment or a bank
payout. Never count test activity as real revenue.

Before access is granted, the server independently checks Stripe in the expected
account and mode. It matches the Checkout Session, PaymentIntent, captured charge,
price, amount, currency, and local order. A logged delivery with no verified
capture must leave Practice locked; duplicate delivery of a verified payment
must not grant more access. The namespaced regression covers no capture, partial
capture, a different provider account and provider outage, then confirms a
verified fixture unlocks exactly once. It also checks that repeated creation
attempts from the same learner make only one Stripe Session. These are offline
fixtures, not proof of a live payout or a global fraud limit.

## Gate before accepting real money

- Verify the live account, price, currency and signed fulfillment against an
  explicitly approved live design. Never repurpose the test adapter or remove
  account/mode checks.
- Keep distinct totals for verified captured payments, refunds/disputes, and
  processor payouts. Reconcile payment/order identifiers to the provider's
  balance transactions and payouts; alert on unmatched orders or unexplained
  differences. A payout delay is not proof that a card charge failed. Do not
  count pending, unmatched, or test orders as successful live sales.
- Set and verify a checkout velocity policy beyond the one-order-per-user
  safeguard. Use measured per-account and aggregate limits for order creation,
  alert on unusual volume, and support pausing new checkouts without blocking
  signed provider events for existing orders. Verify that a simulated burst
  cannot create unbounded sessions or grant access while payment is unverified.
  No special limits or monitoring are being enabled on the ordinary site by
  this rehearsal.
