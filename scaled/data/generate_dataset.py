#!/usr/bin/env python3
"""Synthetic shop dataset for the scaled-up ConsentMesh stack. Standard library only, seeded, no real people.

Nothing here comes from a real person:
  names   : combined from short lists of common first names and surnames
  emails  : name.surnameN@example.com  (example.com is reserved for documentation)
  phones  : +91 5xxxx xxxxx  (Indian mobile numbers start with 6 to 9, so these are not valid mobiles)
  addresses, tickets, orders : generated

Usage:  python generate_dataset.py --customers 50000 --out out
Files:  customers, orders, tickets, marketing_list, consent_events, access_log (CSV, UTF-8)
"""
import argparse
import csv
import random
from datetime import date, datetime, timedelta
from pathlib import Path

AS_OF = date(2026, 12, 20)
FIRST = ["Aarav", "Vivaan", "Aditya", "Arjun", "Rohan", "Karthik", "Sanjay", "Imran", "Rahul", "Vikram", "Manoj", "Suresh", "Naveen", "Deepak",
         "Ananya", "Diya", "Meera", "Priya", "Kavya", "Sneha", "Lakshmi", "Pooja", "Neha", "Fatima", "Divya", "Anjali", "Shruti", "Ritu", "Asha", "Bhavna"]
LAST = ["Sharma", "Patil", "Kulkarni", "Reddy", "Nair", "Iyer", "Gowda", "Hegde", "Shetty", "Singh", "Khan", "Das", "Mehta", "Joshi", "Rao",
        "Naik", "Desai", "Bhat", "Menon", "Pillai", "Verma", "Gupta", "Chavan", "Shah", "Banerjee"]
CITIES = [("Bengaluru", "5600"), ("Hubballi", "5800"), ("Mysuru", "5700"), ("Mumbai", "4000"), ("Pune", "4110"), ("Chennai", "6000"), ("Hyderabad", "5000"),
          ("Kochi", "6820"), ("Delhi", "1100"), ("Ahmedabad", "3800"), ("Kolkata", "7000"), ("Jaipur", "3020"), ("Belagavi", "5900"), ("Dharwad", "5800"),
          ("Mangaluru", "5750"), ("Nagpur", "4400"), ("Indore", "4520"), ("Lucknow", "2260"), ("Bhopal", "4620"), ("Coimbatore", "6410")]
STREETS = ["MG Road", "4th Cross", "Gandhi Nagar", "Temple Street", "Lake View Road", "Station Road", "Park Avenue", "Market Lane", "Nehru Colony", "Rose Garden"]
ITEMS = [("Cotton kurta", 899), ("Running shoes", 2499), ("Steel bottle", 399), ("Yoga mat", 749), ("Wireless earbuds", 1999), ("Backpack", 1299), ("Desk lamp", 649),
         ("Notebook set", 299), ("Coffee beans 1kg", 799), ("Bedsheet", 1099), ("Headphones", 2999), ("Water filter", 3499), ("Phone case", 349), ("Jeans", 1599),
         ("Sports watch", 4999), ("Cooking pan", 899), ("Tea sampler", 499), ("Table fan", 1899), ("Sunglasses", 1199), ("Smart plug", 599)]
SUBJECTS = ["Where is my order?", "Wrong size delivered", "Refund not received", "Change delivery address", "Item arrived damaged", "Invoice request", "Cancel my order", "Payment failed twice"]
STAFF = ["staff_%d" % i for i in range(1, 9)]
ENDPOINTS = ["/api/orders", "/api/users/{id}", "/api/tickets", "/api/support/lookup"]


def phone(rng, n):
    return "+91 5%04d %05d" % (n // 100000 % 10000, n % 100000)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--customers", type=int, default=50000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default="out")
    a = ap.parse_args()
    rng = random.Random(a.seed)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    def writer(name, header):
        fh = open(out / (name + ".csv"), "w", newline="", encoding="utf-8")
        w = csv.writer(fh)
        w.writerow(header)
        return fh, w

    f_c, w_c = writer("customers", ["id", "name", "email", "phone", "dob", "city", "pincode", "address", "signup_at", "last_active"])
    f_o, w_o = writer("orders", ["id", "customer_id", "item", "amount", "status", "created_at", "delivery_address", "delivery_phone"])
    f_t, w_t = writer("tickets", ["id", "customer_id", "subject", "message", "created_at", "status"])
    f_m, w_m = writer("marketing_list", ["customer_id", "name", "phone", "email", "added_at"])
    f_e, w_e = writer("consent_events", ["customer_id", "purpose", "state", "ts"])
    f_a, w_a = writer("access_log", ["ts", "actor", "endpoint", "rows"])
    counts = dict(customers=0, orders=0, tickets=0, marketing_list=0, consent_events=0, access_log=0, minors=0, inactive=0)
    oid = tid = 0
    for n in range(1, a.customers + 1):
        cid = "cust_%07d" % n
        first, last = rng.choice(FIRST), rng.choice(LAST)
        name = "%s %s" % (first, last)
        email = "%s.%s%d@example.com" % (first.lower(), last.lower(), n)
        ph = phone(rng, n)
        city, pin = rng.choice(CITIES)
        address = "%d, %s, %s" % (rng.randint(1, 240), rng.choice(STREETS), city)
        pincode = pin + "%02d" % rng.randint(0, 99)
        minor = rng.random() < 0.08
        born = AS_OF - timedelta(days=int(365.25 * (rng.uniform(8, 17.9) if minor else rng.triangular(18.5, 70, 30))))
        signup = AS_OF - timedelta(days=rng.randint(5, 1700))
        inactive = rng.random() < 0.15
        last_active = AS_OF - timedelta(days=rng.randint(400, 1300) if inactive else rng.randint(0, 300))
        if last_active < signup:
            last_active = signup
        counts["minors"] += minor
        counts["inactive"] += inactive
        w_c.writerow([cid, name, email, ph, born.isoformat(), city, pincode, address, signup.isoformat(), last_active.isoformat()])
        counts["customers"] += 1
        for _ in range(rng.choice([0, 0, 1, 1, 2, 3, 4, 6])):
            oid += 1
            item, price = rng.choice(ITEMS)
            span = max((last_active - signup).days, 1)
            when = signup + timedelta(days=rng.randint(0, span))
            status = rng.choices(["delivered", "cancelled", "pending"], [88, 8, 4])[0]
            w_o.writerow(["ord_%08d" % oid, cid, item, price + rng.choice([0, 0, 50, 100]), status, when.isoformat(), address, ph])
            counts["orders"] += 1
        if rng.random() < 0.10:
            for _ in range(rng.choice([1, 1, 2])):
                tid += 1
                body = rng.choice(["Please call me on %s about my order." % ph, "My email is %s, please reply there." % email, "Deliver to %s instead." % address, "No reply yet, please check."])
                w_t.writerow(["tkt_%07d" % tid, cid, rng.choice(SUBJECTS), body, (last_active - timedelta(days=rng.randint(0, 30))).isoformat(), rng.choice(["open", "closed", "closed"])])
                counts["tickets"] += 1
        r = rng.random()
        if r < 0.55:                                           # on the marketing list
            w_m.writerow([cid, name, ph, email, (signup + timedelta(days=rng.randint(0, 30))).isoformat()])
            counts["marketing_list"] += 1
        state = "granted" if r < 0.45 else ("withdrawn" if r < 0.55 else None)
        if state:
            ts = datetime.combine(signup, datetime.min.time()) + timedelta(hours=rng.randint(1, 500))
            w_e.writerow([cid, "marketing_sms", "granted", ts.isoformat(timespec="seconds")])
            counts["consent_events"] += 1
            if state == "withdrawn":
                w_e.writerow([cid, "marketing_sms", "withdrawn", (ts + timedelta(days=rng.randint(1, 200))).isoformat(timespec="seconds")])
                counts["consent_events"] += 1
    for i in range(max(2000, a.customers // 10)):             # normal staff activity, so a new actor stands out
        ts = datetime.combine(AS_OF, datetime.min.time()) - timedelta(days=rng.randint(1, 60), hours=-rng.randint(9, 17), minutes=-rng.randint(0, 59))
        w_a.writerow([ts.isoformat(timespec="seconds"), rng.choice(STAFF), rng.choice(ENDPOINTS), rng.randint(1, 12)])
        counts["access_log"] += 1
    for fh in (f_c, f_o, f_t, f_m, f_e, f_a):
        fh.close()
    print("wrote", out.resolve())
    for k, v in counts.items():
        print("  %-15s %d" % (k, v))


if __name__ == "__main__":
    main()
