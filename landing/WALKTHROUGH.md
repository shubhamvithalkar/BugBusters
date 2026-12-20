# ConsentMesh walkthrough (about 6 minutes)

Team Bug Busters, CodeBharat 2026, problem statement 6, "The Consent Paradox".
Guidance only: this does not make any organisation legally compliant and is not legal advice. All data is synthetic.

## Before you start (2 minutes of setup)

1. Open a terminal in the repo and run `bash governance/scripts/start_demo.sh` (resets the sample data and starts the app on port 8000).
2. Open `landing/index.html` by double-click. This is page 1, the story.
3. Page 2 opens from the blue button on page 1, or directly at `http://127.0.0.1:8000/gov/`.
4. Speak in English or Hindi: the language button (top right of page 1) or the `L` key switches the page.

One rule for the demo: one person can be erased once per fresh start. After any rehearsal, run `start_demo.sh` again.

---

## Page 1: the story (about 2 minutes)

**Open on the "off" state.** Do not touch anything yet.

> "This is how consent works in most small shops today. One 'Accept all' button. The customer says yes to everything, for everyone, forever."

Point at the right-hand panel: red dots wandering, yellow dashed lines going to question marks.

> "Our shop app keeps a customer's data in ten places: four database tables, two log files, an export file, a backup, a cache and an analytics table. Nobody has a map. Some copies leave the building, those yellow question marks."

Point at the ticket card with the clock running.

> "A customer writes: delete my data. A developer opens the databases one by one, then the logs, then the backups. Our problem statement puts this at two to four days, and even then nobody can prove it is finished."

Point at the three stat tiles: **2–4 days, places we can name: ?, proof: None.**

**Now click the switch, top right (or press Space).** Let the animation play for a second without talking.

> "Same shop. Same code. We have not changed a line of it. We put one layer around it."

Read the three tiles that flipped: **under 60 seconds, 10 of 10 places, signed receipt.**

Then, as the left side shows each card:

1. **Consent, one purpose at a time.** Click Stop on Analytics, then Allow again. "Each purpose has its own switch, and every click is locked into a tamper-evident log. You can see the log entry number and its fingerprint appear."
2. **Erase a customer.** Watch the five groups tick off: database, logs, exports and backups, cache, analytics. "Ten places, grouped into five kinds, cleared one after another. The stamp at the end is a signed certificate with no personal data in it. Anyone can verify it."
3. **The leak card (appears after a few seconds).** "At 7:11 in the morning a staff account exports 500 customers. We spot it from the access log, draft a plain-words message for each person in English, Hindi and Kannada, and start the clock for the report to the Data Protection Board."

Close page 1 with the blue card:

> "That was the idea. Now let me show you that it is real, and how the databases are handled."

Click **Open page 2: 3D database tour**.

---

## Page 2: the 3D database tour (about 3 minutes)

The page opens on a landing screen. Click **Explore 3D Before vs After** (or scroll to it).

### Before (the red view)

> "Each cylinder is a real storage place in the unmodified shop app. Users, orders, tickets, the marketing list. The slabs are log files. The boxes are exports, a cache and a backup. The red lines are data flowing from the app into every one of them."

Click **Simulate Manual Deletion**.

> "This is what a developer does today. They delete the user from the main table. Look at the numbers on the labels: the copies in orders, tickets, logs, exports and backups are still there. Orphaned copies. That is exactly the gap."

### After (the blue and green view)

Click **AFTER: With ConsentMesh**.

> "Now there is a sidecar between the app and the data: a policy gate, a ledger and a signing key. The app still talks to its databases, but every send, every export and every erasure goes through the gate."

Click **Test Consent Gate (403)**.

> "The customer has withdrawn marketing consent. The app tries to send an SMS anyway. The gate answers 403, blocked, and the blocked attempt is itself written to the ledger."

Click **Run 1-Click Atomic Erasure**.

> "One click. Stage one: scan all ten places. Stage two: purge them in one transaction. Stage three: verify. Stage four: sign the certificate. Every cylinder turns green and the receipt appears."

Tick **Inject Fault (Rollback)** and run it again.

> "And if something fails halfway, say a log file is locked? Nothing is half-deleted. The whole batch rolls back, and the person stays protected until it is fixed."

Click any cylinder to show what is inside and what rule applies to it.

> "Tax records are the exception. The law makes us keep invoices, so order amounts stay, but the name, phone and address are removed. The certificate says what was kept and why."

---

## The live console (optional, 1 minute)

Click **Open Live Console**, then **Instant Judge Demo (user_402)**.

- **Consent tab:** per-purpose switches, a "send test message" button that shows the 403 live.
- **Data tab:** the lineage map, and erasure with the one-time-code step (the code is shown on screen for the demo).
- **Incidents tab:** run `bash governance/scripts/breach_demo.sh`, and a leak incident appears with its plain-language alerts.
- **Readiness tab:** a countdown to 13 May 2027, when the shop-side duties of India's DPDP Rules 2025 start, with each rule marked built, partly built or gap.

---

## Why we built it this way (answers to likely questions)

**Why a sidecar and not a library inside the app?** The shop app is the customer's code and we are told not to change it. Our check proves we did not: its fingerprint (SHA-256) is the same before and after.

**Why not tokenization and per-user encryption keys?** We designed them but did not build them. The seed app stores names and phones as plain text, so destroying a key would not make anything unreadable. Faking it would be dishonest. It is the next step for a new build, not a retrofit.

**What are the third-party libraries for?** Ed25519 and AES-256-GCM (Python `cryptography`) for the signed certificates and the sealed one-year store; React, Vite and three.js for the dashboard and the 3D page; the server itself is plain Python with SQLite, so it runs offline with no cloud service and no AI model at run time.

**Is it legally compliant?** No tool can promise that, and ours does not. It helps a shop do the work and keeps the evidence. Every page says "guidance only".

**What is a mock?** The SMS provider in the demo, the one-time code, the sign-in gate (local demo accounts) and the Hindi and Kannada drafts (they need a fluent reviewer). All are labelled on screen.

**What does the scaled-up version add?** Postgres, Kafka, three API servers behind a load balancer and a cache standing in for a CDN, tested on 50,000 synthetic customers (`scaled/`, separate pull request). It shows the same consent gate and erasure working when the shop is bigger. It does not yet have the 3D page or the lineage map.

---

## If something goes wrong

| Problem | Fix |
|---|---|
| Page 2 shows nothing or errors | Run `bash governance/scripts/start_demo.sh` again and refresh. |
| Server died mid-demo | Open `http://127.0.0.1:8000/gov/?fixtures=1` for sample data. |
| "Already erased" message | Expected: one erasure per fresh start. Run `start_demo.sh`. |
| Page 1 button opens the wrong place | It points to `127.0.0.1:8000`. The demo server must be running. |
