# ConsentMesh, scaled-up version (first cut)

A separate stack that shows how the single-server demo would grow. Tested on one Windows PC with Docker Desktop (see "What was tested"). It is a first cut, not the submitted build.

```
browser -> cdn (nginx cache, :8080) -> lb (nginx, round robin) -> api1 | api2 | api3 -> Postgres
                                                                        \-> Kafka topic erasure-requests -> worker -> Postgres
```

| Part | What it is here | Honest label |
|---|---|---|
| 3 API servers | The same rules as the demo: no consent means blocked, every change in a hash-chained log | New code, not the submitted build |
| Load balancer | nginx, round robin, skips a dead server | Real |
| CDN | nginx in front of everything: serves a small status page (`web/`) with cache headers and passes API calls through | A local stand-in, not a real CDN |
| Kafka | One broker (KRaft). Erasure requests are queued; a worker erases in one transaction; the API answers 202 | Real Kafka, one node |
| Postgres | One instance holding the shop data, consent log and erasure requests | One node, no replicas |
| Data | 50,000 synthetic customers, about 106,000 orders (`data/generate_dataset.py`) | Synthetic, seeded, no real people |

Not here yet: the lineage map, certificates, breach rules, locked store and DPDP readiness tab (they live in the single-server build), per-server health checks beyond nginx's, backups.

## Check it (one command)

Open Docker Desktop, wait for "Engine running", then in Git Bash:

```
cd scaled
bash scripts/check.sh
```

It starts the stack if needed, loads the data once, and prints PASS or FAIL for 14 checks: containers, load balancer rotation, consent gate, log chain, Kafka erasure, failover with one server stopped, and the CDN stand-in. It ends with `ALL CHECKS PASSED`. Each run erases two random synthetic people, so it can be run again and again.

To look around by hand afterwards open <http://localhost:8080/>. The page shows which server answered, lets you allow, stop and try a send for a customer, erase a person through Kafka and see the record change, and check the log. (The full single-server dashboard is a separate app on port 8000; its lineage, readiness and incident screens need endpoints this stack does not have.) Stop everything with `docker compose stop` (data is kept) or `docker compose down -v` (wipes the data too).

## Run it step by step

1. Restart the PC once, then open Docker Desktop and wait for "Engine running".
2. `cd scaled`
3. `python data/generate_dataset.py --customers 50000 --out data/out` (2 seconds)
4. `docker compose up --build -d`
5. `bash scripts/load_data.sh`
6. Check: `curl -i localhost:8080/health` several times. The `X-Served-By` header should change between api1, api2 and api3.
7. Try a person with no consent record (about 45% of the synthetic people have a seeded "granted" record, so pick another if you get 200): `curl -X POST localhost:8080/api/marketing/send/cust_0000002`. Grant consent with `curl -X POST localhost:8080/api/consent/cust_0000002 -H 'content-type: application/json' -d '{"purpose":"marketing_sms","action":"grant"}'`, then send again (200), withdraw (403 again).
8. Erase: `curl -X POST localhost:8080/api/erasure/cust_0000003` returns 202 and a request id; `curl localhost:8080/api/erasure/status/<id>` shows `done` a moment later.
9. Kill a server: `docker compose stop api2`, then repeat step 6. The other two keep answering.
10. `curl localhost:8080/api/ledger/verify` checks the log chain.

## Synthetic data

`data/generate_dataset.py` writes six CSV files. Names come from short lists, emails end in `@example.com`, phone numbers start `+91 5` (not valid mobile numbers), about 8% of customers are under 18 and 15% inactive for over a year, so the minors and retention rules have something to find. Same seed gives the same data.

## What was tested (20 Dec 2026, one PC, 12 CPUs, 8 GB for Docker)

- All 8 containers start from `docker compose up --build -d`; 50,000 customers and 106,453 orders load in about 20 seconds.
- Load balancer: 12 requests went api1, api2, api3 in strict rotation.
- Consent gate: withdrawn consent returns 403 and the blocked attempt is in the log; the log chain verified OK after 5 entries from three different servers.
- Erasure: the request returned 202, the worker finished it through Kafka within 3 seconds, the person's name, email, phone and address became `[erased]`, their 6 orders kept the amounts (sum 6,094) and lost the delivery phone and address, and a second request returned 409.
- Failover: with one API server stopped, every request still returned 200 (a request that lands on the dead server takes about 1 extra second until nginx marks it down); the server rejoined the rotation after restart.
- CDN stand-in: the status page is served on :8080 and its static files carry a one-hour cache header. The page was also clicked through in a browser: 9 requests spread 3/3/3 over the servers, a blocked send and an allowed send, an erasure through Kafka with the record changing to [erased], a refused second erasure, and a log check.

Three problems found and fixed while testing: nginx kept a separate round-robin counter per worker process, so nearly all requests went to the first server (fixed with a shared-memory `zone`); and the first request after a server died returned 504 (fixed with a 1-second connect timeout and retry on the next server); and after stopping and starting the whole stack, Docker gave containers new addresses while nginx looks names up only once, so one server silently stopped getting traffic (fixed by giving the servers fixed addresses on their own network).

## Not tested / known gaps

- One request at a time only. No load test, so no throughput figure is claimed.
- One Kafka broker and one Postgres node: if either dies, the stack stops. Real scale-out needs replicas.
- The consent log uses a table lock to keep order across servers; that is correct but will become the bottleneck first.
- Passwords in `docker-compose.yml` are demo-only. The CDN is a local nginx cache, not a real CDN.
