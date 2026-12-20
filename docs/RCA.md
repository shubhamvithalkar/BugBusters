# Root-cause analysis of the QA findings

Five agents tested the merged runtime on Windows (consent and ledger, erasure, breach and retention,
security audit, dashboard and API contract). This file lists every finding, why it happened, what changed
and which test now guards it. The tests are in `governance/tests/e2e/test_e2e_fixes.py` unless noted.
Guidance only; none of this is legal advice.

**Result after the fixes:** 37 unit tests and 23 end-to-end tests pass (the original 6 plus 17 new).

## Why so many findings? Four underlying causes

1. **Developed and tested on Linux paths only.** One path check and one shell script assumed `/` and `python3`.
2. **A check proved less than its name said.** The ledger "verify" hashed the payload but not the columns that were served and indexed; "rollback" assumed restoring files could not fail.
3. **Demo-grade stand-ins were trusted by the code.** The demo PIN, the actor and the guardian flag came from the caller, and the dangerous bulk operations had no scope guard.
4. **Claims were written before the behaviour existed.** Text said alerts were stored in three languages, that the actor was flagged, and that a notice always came 48 hours before erasure.

## Blockers

| # | Symptom | Root cause | Fix | Guarded by |
|---|---|---|---|---|
| B1 | `/gov/`, `/gov/app.js` return 404 on Windows; one e2e test failed | `api._serve_file` tested `str(path).startswith(base + "/")`; Windows paths use `\` so it was never true | `Path.is_relative_to(base)` (portable and still blocks `..`) | `test_dashboard_served_and_traversal_refused` |
| B2 | Editing the `actor`, `type` or `subject_ref` column left `ledger/verify` at `ok: true` | The hash covers `payload_json` only; the columns are copies that the API serves and nothing compared them | `ledger.verify` now compares `ts`, `sim_ts`, `type`, `subject_ref`, `actor` with the hashed payload | `test_column_tamper_is_detected` |
| B3 | One retention run sent the notice and erased in the same call; the notice promised a past date | `scheduler.run` checked `now >= erase_at` independently of whether a notice had been served | Erase only if a notice was sent at least `notice_hours` earlier. A late notice moves the promised date out (`max(erase_at, now + 48 h)`). The queue's `due_erasures` follows the same rule | `test_notice_then_48_hours_then_erasure` |
| B4 | If restoring a file failed during rollback, the request stayed `in_progress`, no `erasure.failed` was logged, and temp copies with personal data were left | The restore loop ran inside `except` with no handling, so the first error escaped before the failure was recorded | Each restore step is tried on its own; the failure is always recorded (with `ROLLBACK INCOMPLETE` and what failed); `.restore.tmp` files are always removed; the snapshot folder is kept only when a manual restore is needed | `test_failed_rollback_is_still_recorded_and_leaves_no_temp_copy` |
| B5 | `demo.sh` exited at step 2 on Windows | `python3` is the Microsoft Store stub; the script also used `/tmp` | Pick `python3` if it runs, else `python`; use `$TMPDIR`/`$TEMP`; send the PIN where it is now required | Run on Windows (see below) |

## Should fix

| # | Symptom | Root cause | Fix | Guarded by |
|---|---|---|---|---|
| S1 | A minor's guardian check could be bypassed with `"guardian_verified": true` | The route passed the caller's body value straight to the store | Body value ignored. Guardian is set only with a separate `guardian_pin` | `test_guardian_cannot_be_self_declared_and_actor_is_fixed` |
| S2 | Anyone could write a consent event as `staff_1`; `retention_expiry` could be requested over the API | `actor` and `trigger` came from the body or header | Consent and erasure actor fixed to `data_principal`; API trigger must be `on_demand` | same test; `test_oversize_body_and_bad_trigger_rejected` |
| S3 | Raw user ID stored in ledger details of every blocked send | The hook stored the request path | Store a path template, no ID (the subject is already the HMAC) | `test_blocked_send_does_not_store_raw_user_id` |
| S4 | `?limit=abc` dropped the connection | Unguarded `int()` | One validating helper, `400` with a message, range 1 to 10000 | `test_bad_query_params_return_400...` |
| S5 | Guidance notice missing from several responses | Added by hand per route and forgotten | Added to consent, ledger, lineage, incidents, alerts summary | `test_guidance_notice_on_data_responses` |
| S6 | Drafted alerts ("Hello <first name>") survived erasure | Erasure never touched `outbox` | Outbox rows for the subject are deleted in the same transaction that issues the certificate | `test_erasure_removes_drafted_alerts_for_the_person` |
| S7 | A second erasure issued a second, empty certificate; a scan error closed the socket | No idempotency check; no error handling around `erase` | `409 already_erased` with the existing certificate; guard also inside the orchestrator; failures return `500` JSON with `rolled_back: true` | `test_second_erasure_is_refused...`, `test_scan_failure_returns_json_500...` |
| S8 | Unscoped `retention/run` erased about 460 people; clock and retention had no PIN; no body cap | The route ran for everyone by default and skipped the PIN check | PIN required; needs `user_id` or `all: true` (else `400 scope_required` with counts); 64 KB body cap; one failed erasure no longer stops the others | `test_unscoped_run_and_unpinned_clock_are_refused` |
| S9 | Incident with 0 people; 10 incidents for one scraper; 500 new alert rows per repeated export | No row check; one incident per read once the score crossed 50 | No incident when no rows were returned; one incident per actor and table per velocity window. Export blocking still applies on repeats | `test_empty_read_is_not_an_incident...`, `test_repeat_export_still_blocked_when_enforced` |
| S10 | Regulator draft said alerts were drafted in three languages and the actor was flagged; alerts reply did not match the fixture; no 72 h countdown | Text written ahead of the code | Text now says what is true; alerts return `en`, `hi`, `kn`; draft has `countdown`; ledger records `stored_langs` | `test_alert_and_draft_claims_are_true` |
| S11 | Server listened on all interfaces; on Windows a second server could share a port | Default `0.0.0.0`; `SO_REUSEADDR` is unsafe on Windows | Default `127.0.0.1`; address reuse off on Windows | `test_default_bind_is_loopback` |
| S12 | Dashboard overflowed on narrow screens; erase failures were silent | Tables had no scroll container; the button ignored errors | Scrolling tables; API errors shown; erase button reports failure | Manual check in the browser pane |

## Nits fixed

Dashboard shows readable action labels and timestamps; tab panel and `aria-controls` added; `verify_cert.py` accepts `--fingerprint` so the check does not trust only the server being checked; the word "guarantees" removed from a docstring; fixtures regenerated.

## Team-reported bugs (20 Dec 2026)

Reported from the live dashboard. Both reproduced on `origin/main` (4b5fecd) and fixed on `fix/footprint-buttons-orders-summary`.

### 1. "The buttons are not working" in Data Footprint → At-Rest Export Monitor

- **Symptom.** The `ship_address` and `ship_phone` pills under "Detected PII fields in remaining rows" did nothing when clicked.
- **Root cause.** They were never buttons. `Data.jsx` rendered them as `<span className="chip">`, and `.chip` has a border, rounded corners and a tinted background, so they look exactly like the small buttons around them. They also showed raw column names (`ship_address`), unlike every other chip in the app, which goes through `fieldLabel`. Every real button on the page (re-scan, deletion check, clock controls, erase, verify) was checked against a live server and works; the POSTs return 200.
- **Fix.** The pills are now real buttons (`.chip-btn`: pointer cursor, hover and focus styles, `aria-expanded`). Clicking one opens a short explanation: these rows belong to customers who have not asked for deletion, and the field is blanked in an erased customer's rows. Labels use `fieldLabel`, and the two new sentences are in `i18nDict.js` (HI/KN first drafts).
- **Why "1032 rows hold PII" and "0%" are not a bug.** Only `user_402` was erased, so only that person's 5 export rows are blank. The other rows belong to people who did not ask.
- **Guard.** Checked in the browser on a live server: both chips open and close, and the text switches language.

### 2. Erasure summary listed "Orders (delivery address and phone)" under "What we deleted"

- **Symptom.** The plain-words message to the customer listed orders as deleted, then said under "What we kept" that order records are kept for accounting and tax.
- **Root cause.** `notices.render_erasure_summary` put every place that changed (anything but `retain`) under "What we deleted". The orders action is `null_fields`: the delivery address and phone are blanked, but the order row stays. "Changed" was treated as "deleted", so the same records appeared in both sections. The counts at the top were inflated by the same 5 rows.
- **Fix.** `KEPT_IN_SUMMARY = {"shop.db:orders"}` keeps orders out of the deleted list and its counts. The "What we kept" line already says the order records no longer hold the name, phone or address, so the person is still told the details were removed. Applies to EN, HI and KN. The hand-made static fixture `fixtures/erasure_summary.json` (used by GitHub Pages) was regenerated from the fixed renderer.
- **Not changed on purpose.** The November orders export still counts as deleted: it is a copy, and its personal fields are blanked, not kept for a legal reason. The signed certificate still records every place touched, orders included, because it is the audit record.
- **Guard.** `governance/tests/unit/test_erasure_summary.py`: orders are absent from the deleted block in all three languages, and the counts cover only deleted places.

## Not fixed, and why (now written in `LIMITATIONS.md`)

- **Whole-chain rewrite by someone with host access.** Needs an external anchor; the head hash on each certificate only narrows it.
- **The seed app logs name and phone on every send, and hard-codes `staff_1`/`staff_9` in `access.log`.** We may not edit the seed. The demo counts those log lines, so we only redact new lines for already-erased people.
- **The demo PIN and `X-Actor` are constants any caller can send.** Real authentication was out of scope for the 9 hours; it is labelled everywhere.
- **A single off-hours read by an unknown actor still opens an incident** (R-NEWACTOR 30 + R-OFFHOURS 20 = 50). That is what the rules say; whether it is too sensitive is a product decision. It now needs at least one row returned and is raised once per window.
- **Retention "all" after a large clock jump erases many people** because the seed has old users. It needs an explicit `all: true`, and the demo uses one person.
- **Key-file permission mode has no effect on Windows.**

## How to re-check

```powershell
python -m unittest discover governance/tests/unit
python -m unittest discover governance/tests/e2e
```
