"""Generate db/init/03_seed.sql: a reproducible e-commerce dataset with real dates
(Jan 2025 - Nov 2026), so questions like "last quarter" have real answers.

Run:  python scripts/generate_seed.py
"""
import random
from datetime import date, timedelta
from pathlib import Path

random.seed(42)
OUT = Path(__file__).resolve().parent.parent / "db" / "init" / "03_seed.sql"

START, END = date(2025, 1, 1), date(2026, 11, 30)

CITIES = [
    ("Chennai", "Tamil Nadu"), ("Coimbatore", "Tamil Nadu"), ("Madurai", "Tamil Nadu"),
    ("Bengaluru", "Karnataka"), ("Mysuru", "Karnataka"), ("Hyderabad", "Telangana"),
    ("Kochi", "Kerala"), ("Thiruvananthapuram", "Kerala"), ("Mumbai", "Maharashtra"),
    ("Pune", "Maharashtra"), ("Delhi", "Delhi"), ("Kolkata", "West Bengal"),
]
FIRST = ["Aarav", "Diya", "Karthik", "Meera", "Arjun", "Ananya", "Rahul", "Fathima", "Vikram",
         "Lakshmi", "Rohan", "Sneha", "Imran", "Priya", "Nikhil", "Kavya", "Siddharth", "Ayesha",
         "Varun", "Nandhini", "Joseph", "Divya", "Harish", "Sana"]
LAST = ["Kumar", "Iyer", "Nair", "Reddy", "Sharma", "Menon", "Khan", "Pillai", "Rao", "Das",
        "Patel", "Joseph", "Krishnan", "Varghese", "Gupta", "Shetty"]
PRODUCTS = {
    "Electronics": [("Wireless Earbuds", 1999), ("Bluetooth Speaker", 2499), ("Smart Watch", 4999),
                    ("Power Bank 20000mAh", 1499), ("USB-C Charger", 899), ("Mechanical Keyboard", 3499),
                    ("Wireless Mouse", 799), ("27-inch Monitor", 14999)],
    "Home & Kitchen": [("Non-stick Pan", 1199), ("Pressure Cooker", 2299), ("Mixer Grinder", 3999),
                       ("Steel Water Bottle", 499), ("Dinner Set", 2799), ("Air Fryer", 6499),
                       ("Bedsheet Set", 1299), ("LED Desk Lamp", 999)],
    "Books": [("Python Crash Course", 699), ("Atomic Habits", 499), ("Deep Learning Basics", 899),
              ("Ponniyin Selvan Box Set", 1599), ("Data Science Handbook", 799), ("The Alchemist", 299),
              ("Clean Code", 649), ("Wings of Fire", 249)],
    "Fashion": [("Cotton Kurta", 1299), ("Denim Jeans", 1799), ("Running Shoes", 2999),
                ("Silk Saree", 5499), ("Leather Wallet", 899), ("Sunglasses", 1199),
                ("Formal Shirt", 1399), ("Backpack", 1899)],
    "Sports": [("Yoga Mat", 799), ("Cricket Bat", 2499), ("Football", 999), ("Dumbbell Set 10kg", 1999),
               ("Badminton Racket", 1499), ("Cycling Helmet", 1299), ("Skipping Rope", 299),
               ("Resistance Bands", 599)],
}
STATUSES = ["delivered"] * 78 + ["shipped"] * 6 + ["cancelled"] * 9 + ["returned"] * 7


def rand_date(a: date, b: date) -> date:
    return a + timedelta(days=random.randint(0, (b - a).days))


def q(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


lines = ["USE shop;", "SET autocommit=0;"]

# Products
products, pid = [], 0
for category, items in PRODUCTS.items():
    for name, price in items:
        pid += 1
        products.append((pid, name, category, price))
lines.append("INSERT INTO products (product_id, name, category, unit_price) VALUES")
lines.append(",\n".join(f"({p},{q(n)},{q(c)},{pr:.2f})" for p, n, c, pr in products) + ";")

# Customers (signups from mid-2024; ~10% never order)
customers = []
for cid in range(1, 301):
    city, state = random.choice(CITIES)
    signup = rand_date(date(2024, 6, 1), date(2026, 10, 31))
    customers.append((cid, f"{random.choice(FIRST)} {random.choice(LAST)}", city, state, signup))
lines.append("INSERT INTO customers (customer_id, name, city, state, signup_date) VALUES")
lines.append(",\n".join(f"({c},{q(n)},{q(ci)},{q(s)},'{d}')" for c, n, ci, s, d in customers) + ";")

# Orders + items (volume grows over time; festive spike in Oct-Nov)
buyers = random.sample(customers, 270)
orders, items, oid, iid = [], [], 0, 0
day = START
while day <= END:
    base = 4 + (day - START).days / 120          # gentle growth
    if day.month in (10, 11):
        base *= 1.6                              # Diwali season
    for _ in range(max(1, int(random.gauss(base, 1.5)))):
        eligible = [c for c in buyers if c[4] <= day]
        if not eligible:
            continue
        cust = random.choice(eligible)
        oid += 1
        orders.append((oid, cust[0], day, random.choice(STATUSES)))
        for prod in random.sample(products, random.choice([1, 1, 1, 2, 2, 3])):
            iid += 1
            qty = random.choice([1, 1, 1, 2, 2, 3])
            price = round(prod[3] * random.choice([1, 1, 0.9, 0.85]), 2)   # occasional discounts
            items.append((iid, oid, prod[0], qty, price))
    day += timedelta(days=1)


def batched(rows, size=500):
    for i in range(0, len(rows), size):
        yield rows[i:i + size]


for chunk in batched(orders):
    lines.append("INSERT INTO orders (order_id, customer_id, order_date, status) VALUES")
    lines.append(",\n".join(f"({o},{c},'{d}',{q(s)})" for o, c, d, s in chunk) + ";")
for chunk in batched(items):
    lines.append("INSERT INTO order_items (order_item_id, order_id, product_id, quantity, unit_price) VALUES")
    lines.append(",\n".join(f"({i},{o},{p},{qt},{pr:.2f})" for i, o, p, qt, pr in chunk) + ";")

lines.append("COMMIT;")
OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
print(f"Wrote {OUT.name}: {len(products)} products, {len(customers)} customers, "
      f"{len(orders)} orders, {len(items)} order items")
