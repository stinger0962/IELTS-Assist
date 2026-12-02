# Same-origin IELTS billing rehearsal

This is an isolated **test-mode** checkout rehearsal, not a deployment or
change to the ordinary learner app. Use only the fixed path on the existing
origin. Never use live Stripe keys, a real card, a production account or a
production database backup. Use a dedicated clean browser profile. Same-origin
storage keys and server cookies are separated by convention and safeguards,
not by browser URL-path isolation.

## Offline build and runtime contract

- Build the frontend with `npm run build -- --mode billing-test`. Use a separate
  artifact from the ordinary production build. It mounts under
  `/__ielts-billing-test/`, uses the matching API path, and persists a separate
  browser token, preferences and checkout attempts. Do not put it in the
  production document root. If exercising Listening, copy only a synthetic
  fixture audio file to the test artifact's `audio/` directory.
- To produce the transport archive from a green, exact Git commit, run
  `python ops/package-staging.py --same-origin-billing-test --revision FULL_SHA --output ielts-billing-test.tar.gz`.
  Verify its SHA-256 before transport and check the per-file hashes in its
  manifest. This mode builds and checks the namespaced static entry point and
  excludes secrets, databases, and unrelated local files. It does not deploy.
- Launch with `python -m app.same_origin_sandbox` from a clean directory without
  dotenv files. Provide the draft backend via `PYTHONPATH` and the absolute test
  artifact path via `IELTS_BILLING_TEST_DIST`. It listens at `127.0.0.1:8011`.
  The launcher checks the dedicated loopback PostgreSQL instance at
  `127.0.0.1:55432`, database and role both `ielts_billing_test`, explicit
  `DATABASE_URL` with password and bounded `connect_timeout`, and an independent
  random secret of at least 32 characters. Verify independent ownership and
  pins before any schema writes.
- With the guarded service stopped, both billing flags off and no Stripe keys
  loaded, run the packaged `python -m app.billing_rehearsal_seed` from that
  same clean directory with the same validated database and dist settings.
  At the private terminal prompt, enter a new disposable password twice
  (20–72 UTF-8 bytes). Do not put it in a command, file, chat, or logs.
  The command seeds one ordinary learner, `billing-rehearsal@example.invalid`,
  and one unassigned synthetic Reading mock. It does not grant access, sign
  in, or call Stripe. On an exact unused fixture a repeat with the same
  password is harmless; activity, a different password or unexpected
  rows cause refusal without replacing data. Never use it to reset a paid
  test or run it against the ordinary website database.
- Set `SITE_URL` and `STRIPE_TEST_RETURN_ORIGIN` to exactly
  `https://annababy.cc`, and `DAILY_GENERATION_ENABLED=false`. Start with both
  `STUDY_PASS_ENABLED` and `STRIPE_TEST_CHECKOUT_ENABLED` false. Only enable both
  in this runtime after the isolation checks. Enabled startup needs the selected
  $19 one-time sandbox Price, account, test secret and destination signing
  secret, supplied by secure operator entry, never chat, source or logs.
- The protected UI starts on Practice. The surface excludes registration/reset,
  deliberate review/generation, speech, email, and generic production APIs. Any
  unneeded interactive feature is outside this rehearsal.

## Live site change gate

Nothing here installs or reloads Nginx. Before any change to the real site, an
operator with existing access must inspect the actual running TLS vhost, verify
its client-IP trust boundary and location precedence, reserve the loopback
ports, and separately approve the exact reversible configuration change.

The test namespace needs an operator-only edge gate. The **only** public
exception is the raw request URI
`POST /__ielts-billing-test/api/checkout/webhook`, without a query or aliases;
it still requires Stripe's test signature and matching provider state to
fulfill. Preserve the original request URI to the dedicated loopback service,
pin its upstream Host to `annababy.cc`, and do not forward cookies or XSRF
headers. No test path may rewrite or fall back to production; no ordinary
production path should resolve to this service. If the real operator access
gate cannot be verified, do not expose any test namespace.

With flags off, verify the actual TLS site from both allowed and denied client
contexts, including malformed methods/paths and unchanged production home/API
health. From an unapproved network run
`python ops/check-billing-rehearsal.py /path/to/build-manifest.json --public-only`.
This refuses redirects and identifies a misleading HTTP 200 ordinary homepage
fallback. From the rehearsal host, use `--loopback-only` instead to check the
exact bundle hashes for the loopback UI and assets, healthy JSON, no cookies or
caching, and rejection of the wrong Host and root. If the approved operator
network can access the test path without sending credentials, run the same
command with `--allowed-only` from that network. It checks the bundle hashes
for Practice, return, cancel and the assets over the real HTTPS site, plus
the rehearsal health endpoint and the ordinary home and API. If the edge
requires an authenticated browser session, check there instead; the command
doesn't accept passwords, tokens or cookies. Do not change the gate to make
the command pass. A successful allowed check is not a substitute for the
separate denied-source check or a completed Stripe checkout.

Before enabling billing, verify the public exception once from outside the
learner gate, after the isolated upstream is confirmed. Use only the canonical
no-query `POST /__ielts-billing-test/api/checkout/webhook` on the existing HTTPS
site. Send a small empty JSON object without a cookie, authorization, Origin or
Stripe signature; do not follow redirects. With both flags off, the exact
expected fingerprint is HTTP 503 with JSON `{"detail":"Sandbox checkout is unavailable"}`,
`Cache-Control: private, no-store` and no `Set-Cookie`. A generic proxy error,
HTML, redirect or 2xx is not evidence. Verify GET and a nonempty-query POST do
not reach the checkout handler. Never send probes to the ordinary site's
checkout path or put this in recurring public polling.

Stop the isolated service and, from its clean directory, run
`python -m app.billing_rehearsal_preflight` as the operator using **exactly**
the enabled config intended for the isolated service. Confirm the selected Price
ID against the intended Dashboard entry before loading it. The command reads
the test account and expanded Price/Product only; it does not contact PostgreSQL,
create a session or test the webhook signing secret. Do not start the enabled
service or click checkout until it reports PASS; repeat the check after any
Stripe account, key or Price change. A wrong configured Price on the first
click can otherwise leave the learner with a pending order tied to that old ID,
even if the provider created no session. Do not reset an existing order or
reuse credentials to work around a failed check.

Then start only this isolated runtime. The same canonical unsigned request
must now return HTTP 400 with JSON `{"detail":"Invalid sandbox payment notification"}`,
the same no-store header and no cookie. Neither unsigned result proves that
Stripe can deliver an authentic event. Exercise $19 test checkout and signed
completion next. Capture status only, not
credentials, Checkout URLs or account/learner details. Start as a fresh seeded
learner without an active pass and verify a seeded full mock is locked. After
Stripe returns to the rehearsal origin and the signed event settles, verify
both the owned order's **Test order fulfilled** receipt and the server-backed
**Pass active** display, then open one previously locked seeded full
mock. A fulfilled receipt alone is not a pass read. If access is unavailable,
use **Check again** without starting another checkout. If Practice was already
open, switch back to that tab without reloading it: the scoped Reading and
Listening inventory should refresh after access is confirmed. In Exam mode,
a pending response should show **Loading full tests**, a failed response should
offer a retry, and only a successful empty read should show no tests.
The offline history check covers expired and refund-revoked access: new mocks
remain locked, but the learner can still reopen their own completed Reading
and Listening results from Recent Exams without starting or submitting another
attempt. If entitlement verification fails, retry the check before deciding
whether the learner has access; their saved results remain available.

The offline app-shell fixture also checks a temporary profile outage on the
Stripe return: the existing receipt stays available and no new checkout starts.
An actually expired sign-in must ask the learner to sign in and return to that
same receipt, not back to the offer.

Use a second tab on the
same sandbox learner to check recovery: an order conflict offers **Find existing
test order**, which opens the owned status page in the rehearsal namespace. It
must not start another Stripe session. A lost or unverified lookup must not
offer to start over. A pending order with no resumable session still requires
operator reconciliation.

For a separate expiry test, subscribe the sandbox destination to
`checkout.session.expired`. An owned, attached test Session is released only
when Stripe still confirms expired, unpaid, and explicitly no PaymentIntent.
The old receipt remains readable with no resume link; a matching stored tab
attempt can be cleared and the learner must explicitly start again from
Practice. This is not a timer and does not retry a payment automatically.
Also simulate a lost create response before the tab stores the order ID. After
confirmed expiry, its original request key can be matched read-only to the
authorized test receipt and bound before visiting it. Only that authenticated
expired receipt may clear the bound attempt. A generic lookup can open another
owned receipt but cannot bind or clear an unmatched attempt. Leave ambiguous
provider state, known payment history, and unverified keys for operator review. Check sibling tabs cannot create overlapping
replacement orders. Do not enable Stripe's automatic expired-session recovery
links. A contradictory late payment is flagged in the old order's event audit
and does not grant access or affect a replacement.

The offline day-31 regression separately covers a paid pass that naturally
expires while its browser tab remains open. Only an owned receipt that the
server confirms is eligible for a restart can clear its bound attempt. The old
receipt stays fulfilled; returning to Practice does not create a new order
until the learner explicitly chooses checkout again. An active or revoked
pass, failed status read, and unrelated tab records do not clear the attempt.
Do not change the clock or a grant on the live site to run this regression.

Set a hard end time for the rehearsal. Before withdrawing it, stop creating
sessions. In the Stripe sandbox, reconcile only the exact Checkout Session IDs
created by the rehearsal. Verify test mode and fixture ownership, and expire
any still open (Stripe's default lifetime is 24 hours). Confirm the terminal
states and any expected webhook deliveries before removing the test location,
service, database, learner and destination. Never touch unrelated sessions.
Do not merge or deploy the ordinary app for this test.
