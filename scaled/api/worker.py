"""Erasure worker: reads queued requests from Kafka and erases one customer at a time inside a single Postgres transaction.
All or nothing: if any step fails, nothing changes and the request is marked failed."""
import json, os, socket, time
import psycopg
from kafka import KafkaConsumer
from app import append_ledger

DSN, NAME = os.environ["DB_DSN"], "worker@" + socket.gethostname()
PLACEHOLDER = "[erased]"


def erase(cid):
    counts = {}
    with psycopg.connect(DSN) as c, c.cursor() as cur:
        cur.execute("UPDATE customers SET name=%s, email=%s, phone=%s, address=%s, dob=NULL WHERE id=%s", (PLACEHOLDER,) * 4 + (cid,)); counts["customers"] = cur.rowcount
        cur.execute("UPDATE orders SET delivery_address=%s, delivery_phone=%s WHERE customer_id=%s", (PLACEHOLDER, PLACEHOLDER, cid)); counts["orders"] = cur.rowcount   # amounts stay: tax records
        cur.execute("UPDATE tickets SET message=%s WHERE customer_id=%s", (PLACEHOLDER, cid)); counts["tickets"] = cur.rowcount
        cur.execute("DELETE FROM marketing_list WHERE customer_id=%s", (cid,)); counts["marketing_list"] = cur.rowcount
        left = cur.execute("SELECT (SELECT count(*) FROM customers WHERE id=%s AND name<>%s) + (SELECT count(*) FROM marketing_list WHERE customer_id=%s)", (cid, PLACEHOLDER, cid)).fetchone()[0]
        if left:
            raise RuntimeError("re-scan found %d personal rows left" % left)        # raises -> transaction rolls back
        append_ledger(cur, "erasure.done", cid, {"counts": counts})
        return counts


def main():
    consumer = KafkaConsumer("erasure-requests", bootstrap_servers=os.environ["KAFKA"], group_id="erasers", enable_auto_commit=False,
                             auto_offset_reset="earliest", value_deserializer=lambda b: json.loads(b.decode()))
    for msg in consumer:
        rid, cid = msg.value["request_id"], msg.value["customer_id"]
        try:
            counts = erase(cid); status, details = "done", counts
        except Exception as e:                                                         # noqa: BLE001
            status, details = "failed", {"error": str(e)}
        with psycopg.connect(DSN) as c:
            c.execute("UPDATE erasure_requests SET status=%s, done_at=now(), handled_by=%s, details=%s WHERE id=%s", (status, NAME, json.dumps(details), rid))
        consumer.commit()
        print(rid, cid, status, details, flush=True)


if __name__ == "__main__":
    for _ in range(30):
        try:
            main()
        except Exception as e:                                                         # noqa: BLE001
            print("worker retrying:", e, flush=True); time.sleep(3)
