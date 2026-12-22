#!/usr/bin/env bash
# Load the synthetic dataset into the running Postgres (about 20 seconds for 50,000 customers).
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f data/out/customers.csv ] || python data/generate_dataset.py --customers 50000 --out data/out
for t in customers orders tickets marketing_list consent_events access_log; do
  docker compose exec -T postgres psql -U cm -d shop -c "\copy $t FROM '/seed/$t.csv' CSV HEADER" >/dev/null
  echo "loaded $t"
done
docker compose exec -T postgres psql -U cm -d shop -c "select 'customers' t, count(*) from customers union all select 'orders', count(*) from orders"
