"""ConsentMesh scaled API (first cut). Same rules as the single-server build, state in Postgres, erasure through Kafka."""
import hashlib, json, os, uuid
import psycopg
from fastapi import FastAPI, HTTPException, Response
from kafka import KafkaProducer

INSTANCE = os.environ.get("INSTANCE", "api")
DSN = os.environ["DB_DSN"]
app = FastAPI(title="ConsentMesh (scaled)")
_producer = None


def db():
    return psycopg.connect(DSN, autocommit=False)


def producer():
    global _producer
    if _producer is None:
        _producer = KafkaProducer(bootstrap_servers=os.environ["KAFKA"], value_serializer=lambda v: json.dumps(v).encode())
    return _producer


def append_ledger(cur, kind, subject, detail):
    cur.execute("LOCK TABLE ledger IN SHARE ROW EXCLUSIVE MODE")           # one writer at a time keeps the chain in order across 3 servers
    cur.execute("SELECT hash FROM ledger ORDER BY seq DESC LIMIT 1")
    prev = (cur.fetchone() or ["genesis"])[0]
    body = json.dumps({"kind": kind, "subject": subject, "detail": detail, "prev": prev}, sort_keys=True)
    h = hashlib.sha256(body.encode()).hexdigest()
    cur.execute("INSERT INTO ledger(kind, subject, detail, prev_hash, hash) VALUES (%s,%s,%s,%s,%s)", (kind, subject, json.dumps(detail), prev, h))
    return h


@app.get("/health")
def health(response: Response):
    response.headers["X-Served-By"] = INSTANCE          # the load balancer demo: refresh and watch this change
    with db() as c:
        n = c.execute("SELECT count(*) FROM customers").fetchone()[0]
    return {"ok": True, "instance": INSTANCE, "customers": n}


def current_state(cur, cid, purpose):
    cur.execute("SELECT state FROM consent_events WHERE customer_id=%s AND purpose=%s ORDER BY ts DESC LIMIT 1", (cid, purpose))
    row = cur.fetchone()
    return row[0] if row else None


@app.post("/api/consent/{cid}")
def set_consent(cid: str, body: dict, response: Response):
    purpose, action = body.get("purpose", "marketing_sms"), body.get("action")
    if action not in ("grant", "withdraw"):
        raise HTTPException(400, "action must be grant or withdraw")
    state = "granted" if action == "grant" else "withdrawn"
    with db() as c, c.cursor() as cur:
        cur.execute("INSERT INTO consent_events(customer_id, purpose, state, ts) VALUES (%s,%s,%s, now())", (cid, purpose, state))
        h = append_ledger(cur, "consent." + action, cid, {"purpose": purpose})
    response.headers["X-Served-By"] = INSTANCE
    return {"customer": cid, "purpose": purpose, "state": state, "ledger_hash": h, "served_by": INSTANCE}


@app.post("/api/marketing/send/{cid}")
def send(cid: str, response: Response):
    response.headers["X-Served-By"] = INSTANCE
    with db() as c, c.cursor() as cur:
        state = current_state(cur, cid, "marketing_sms")
        if state != "granted":
            append_ledger(cur, "send.blocked", cid, {"state": state or "not_recorded"})
    if state != "granted":                      # raised after the with-block so the log entry is committed, not rolled back
        raise HTTPException(403, {"error": "no_consent", "state": state or "not_recorded", "served_by": INSTANCE})
    return {"sent": True, "served_by": INSTANCE}


@app.post("/api/erasure/{cid}", status_code=202)
def erase(cid: str, response: Response):
    """Queue the request. The worker does the work; the answer is 202, not 'done'."""
    rid = "er_" + uuid.uuid4().hex[:10]
    with db() as c, c.cursor() as cur:
        cur.execute("SELECT 1 FROM customers WHERE id=%s", (cid,))
        if not cur.fetchone():
            raise HTTPException(404, "unknown customer")
        cur.execute("SELECT id FROM erasure_requests WHERE customer_id=%s AND status IN ('queued','done') LIMIT 1", (cid,))
        if cur.fetchone():
            raise HTTPException(409, "already requested")
        cur.execute("INSERT INTO erasure_requests(id, customer_id, status) VALUES (%s,%s,'queued')", (rid, cid))
        append_ledger(cur, "erasure.queued", cid, {"request": rid})
    producer().send("erasure-requests", {"request_id": rid, "customer_id": cid}).get(timeout=10)
    response.headers["X-Served-By"] = INSTANCE
    return {"request_id": rid, "status": "queued", "served_by": INSTANCE}


@app.get("/api/erasure/status/{rid}")
def status(rid: str):
    with db() as c:
        row = c.execute("SELECT status, handled_by, details FROM erasure_requests WHERE id=%s", (rid,)).fetchone()
    if not row:
        raise HTTPException(404, "unknown request")
    return {"request_id": rid, "status": row[0], "handled_by": row[1], "details": row[2]}


@app.get("/api/customer/{cid}")
def customer(cid: str):
    """Synthetic demo data only: shows a record so an erasure is visible."""
    with db() as c:
        row = c.execute("SELECT name, email, phone, address FROM customers WHERE id=%s", (cid,)).fetchone()
        if not row:
            raise HTTPException(404, "unknown customer")
        o = c.execute("SELECT count(*), coalesce(sum(amount),0), count(*) FILTER (WHERE delivery_phone <> '[erased]') FROM orders WHERE customer_id=%s", (cid,)).fetchone()
    return {"id": cid, "name": row[0], "email": row[1], "phone": row[2], "address": row[3], "orders": o[0], "order_total": int(o[1]), "orders_with_details": o[2]}


@app.get("/api/ledger/verify")
def verify():
    with db() as c:
        rows = c.execute("SELECT kind, subject, detail, prev_hash, hash FROM ledger ORDER BY seq").fetchall()
    prev = "genesis"
    for i, (kind, subject, detail, prev_hash, h) in enumerate(rows):
        body = json.dumps({"kind": kind, "subject": subject, "detail": detail, "prev": prev}, sort_keys=True)
        if prev_hash != prev or hashlib.sha256(body.encode()).hexdigest() != h:
            return {"ok": False, "broken_at": i + 1, "entries": len(rows)}
        prev = h
    return {"ok": True, "entries": len(rows)}
