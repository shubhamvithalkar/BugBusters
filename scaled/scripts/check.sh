#!/usr/bin/env bash
# One command to check the whole scaled stack. Starts it if needed, loads data once, runs every check, prints PASS/FAIL.
set -uo pipefail
cd "$(dirname "$0")/.."
export PATH="$PATH:/c/Program Files/Docker/Docker/resources/bin"
B=localhost:8080; J='content-type: application/json'; FAIL=0
ok()  { echo "  PASS  $1"; }
bad() { echo "  FAIL  $1 ($2)"; FAIL=1; }
chk() { [ "$2" = "$3" ] && ok "$1" || bad "$1" "got $2, wanted $3"; }
docker info >/dev/null 2>&1 || { echo "Docker engine is not running. Open Docker Desktop and wait for 'Engine running'."; exit 2; }

echo "== Start and data"
docker compose up -d >/dev/null 2>&1
for i in $(seq 1 40); do curl -sf $B/health >/dev/null 2>&1 && break; sleep 2; done
N=$(curl -sf $B/health | python -c "import sys,json;print(json.load(sys.stdin)['customers'])" 2>/dev/null || echo 0)
if [ "$N" = "0" ]; then echo "  loading synthetic data (about 20 s)"; bash scripts/load_data.sh >/dev/null 2>&1; N=$(curl -sf $B/health | python -c "import sys,json;print(json.load(sys.stdin)['customers'])" 2>/dev/null || echo 0); fi
chk "customers loaded" "$N" "50000"
RUNNING=$(docker compose ps --format '{{.Service}} {{.State}}' | grep -c running); chk "containers running (8 expected)" "$RUNNING" "8"

echo "== Load balancer"
for i in $(seq 1 30); do   # right after a start, give every server time to come up
  [ "$(for j in 1 2 3 4 5 6; do curl -si $B/health | grep -i x-served-by; done | tr -d '\r' | sort -u | wc -l)" = "3" ] && break; sleep 2; done
S=$(for i in $(seq 1 9); do curl -si $B/health | grep -i x-served-by | tr -d '\r\n' | sed 's/x-served-by: //'; echo -n " "; done)
U=$(echo $S | tr ' ' '\n' | sort -u | wc -l); chk "all 3 servers answer (api1 api2 api3)" "$U" "3"; echo "        $S"

echo "== Consent gate and log"
U1=cust_00$(printf '%05d' $((RANDOM % 40000 + 5000)))
curl -s -o /dev/null -X POST $B/api/consent/$U1 -H "$J" -d '{"purpose":"marketing_sms","action":"withdraw"}'
chk "send after withdraw is blocked" "$(curl -s -o /dev/null -w '%{http_code}' -X POST $B/api/marketing/send/$U1)" "403"
curl -s -o /dev/null -X POST $B/api/consent/$U1 -H "$J" -d '{"purpose":"marketing_sms","action":"grant"}'
chk "send after grant works" "$(curl -s -o /dev/null -w '%{http_code}' -X POST $B/api/marketing/send/$U1)" "200"
chk "log chain intact" "$(curl -s $B/api/ledger/verify | python -c "import sys,json;print(json.load(sys.stdin)['ok'])")" "True"

echo "== Erasure through Kafka"
E=cust_00$(printf '%05d' $((RANDOM % 40000 + 5000)))
R=$(curl -s -X POST $B/api/erasure/$E); RID=$(echo "$R" | python -c "import sys,json;print(json.load(sys.stdin).get('request_id',''))" 2>/dev/null)
if [ -z "$RID" ]; then echo "        ($E was already erased in an earlier run; picking another)"; E=cust_00$(printf '%05d' $((RANDOM % 40000 + 5000))); R=$(curl -s -X POST $B/api/erasure/$E); RID=$(echo "$R" | python -c "import sys,json;print(json.load(sys.stdin).get('request_id',''))"); fi
ST=queued; for i in $(seq 1 15); do ST=$(curl -s $B/api/erasure/status/$RID | python -c "import sys,json;print(json.load(sys.stdin)['status'])"); [ "$ST" = "done" ] && break; sleep 1; done
chk "worker finished the queued erasure" "$ST" "done"
chk "name is erased in Postgres" "$(docker compose exec -T postgres psql -U cm -d shop -At -c "select name from customers where id='$E'")" "[erased]"
chk "same person again is refused" "$(curl -s -o /dev/null -w '%{http_code}' -X POST $B/api/erasure/$E)" "409"
chk "log chain still intact" "$(curl -s $B/api/ledger/verify | python -c "import sys,json;print(json.load(sys.stdin)['ok'])")" "True"

echo "== Failover (stops api2 for a few seconds, then restarts it)"
docker compose stop api2 >/dev/null 2>&1
BAD=0; for i in $(seq 1 12); do C=$(curl -s -o /dev/null -w '%{http_code}' $B/health); [ "$C" = "200" ] || BAD=$((BAD+1)); done
chk "every request still answered with api2 down" "$BAD" "0"
docker compose start api2 >/dev/null 2>&1; sleep 8
S=$(for i in $(seq 1 6); do curl -si $B/health | grep -i x-served-by | tr -d '\r\n' | sed 's/x-served-by: //'; echo -n " "; done)
[ "$(echo $S | tr ' ' '\n' | grep -c api2)" -ge 1 ] && ok "api2 is back in the rotation" || bad "api2 is back in the rotation" "not seen in 6 requests"

echo "== CDN stand-in"
chk "status page served" "$(curl -s -o /dev/null -w '%{http_code}' $B/)" "200"
chk "static file has cache header" "$(curl -sI $B/static/app.js | grep -ic 'x-edge: cdn-static')" "1"
chk "record endpoint works" "$(curl -s -o /dev/null -w '%{http_code}' $B/api/customer/cust_0000010)" "200"

echo; [ $FAIL = 0 ] && echo "ALL CHECKS PASSED" || echo "SOME CHECKS FAILED"; exit $FAIL
