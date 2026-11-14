"""Generates a realistic sample dataset: retail + distribution network.

- 3 locations: two distribution warehouses and an online fulfilment channel
- 8 suppliers with different reliability, lead time and cost profiles
- 50 products across 5 categories, each with a primary and an alternate supplier
- 365 days of daily sales with trend, weekly and yearly seasonality and noise
- A year of purchase-order history (used to score suppliers) plus open orders

The data ends the day before `as_of` (default: today). The random numbers come from the date, so every day
produces a new dataset, and generating it twice on the same day gives the same one.
"""

import math
import random
import sqlite3
from datetime import date, timedelta

from ..database import init_schema

LOCATIONS = [
    (1, "East DC", "warehouse", "Newark, NJ", 1.0),
    (2, "West DC", "warehouse", "Reno, NV", 0.7),
    (3, "Online Store", "online", "Columbus, OH (e-com FC)", 1.25),
]

# name, country, quoted lead, actual lead mean, on-time prob, defect rate, cost multiplier, categories
SUPPLIERS = [
    (1, "Brightline Electronics", "Taiwan", 21, 23, 0.82, 0.012, 1.00, ["Electronics"]),
    (2, "Evergreen Home Goods", "Vietnam", 28, 34, 0.58, 0.020, 0.92, ["Home & Kitchen"]),
    (3, "Summit Outdoor Supply", "USA", 10, 10, 0.94, 0.008, 1.08, ["Outdoor"]),
    (4, "Atlas Apparel Co.", "Bangladesh", 35, 38, 0.71, 0.031, 0.85, ["Apparel"]),
    (5, "PureCare Labs", "USA", 7, 7, 0.96, 0.004, 1.05, ["Health & Beauty"]),
    (6, "Pacific Rim Trading", "China", 30, 31, 0.77, 0.025, 0.88, ["Electronics", "Home & Kitchen", "Outdoor"]),
    (7, "Northwind Components", "Mexico", 14, 16, 0.86, 0.015, 0.97, ["Electronics", "Apparel"]),
    (
        8,
        "Harbor Wholesale",
        "USA",
        5,
        5,
        0.97,
        0.006,
        1.18,
        ["Home & Kitchen", "Apparel", "Health & Beauty", "Outdoor"],
    ),
]

# category -> (products, price range, base daily units range, yearly-peak month, peak strength)
CATALOG = {
    "Electronics": (
        [
            "Wireless Earbuds",
            "USB-C Charger 65W",
            "Bluetooth Speaker",
            "Smart Plug 2-Pack",
            "Power Bank 20000mAh",
            "HDMI Cable 2m",
            "Webcam 1080p",
            "Mechanical Keyboard",
            "Wireless Mouse",
            "Phone Tripod",
        ],
        (12, 140),
        (2, 14),
        12,
        0.6,
    ),
    "Home & Kitchen": (
        [
            "Chef Knife 8in",
            "Nonstick Pan 10in",
            "French Press",
            "Glass Storage Set",
            "Bamboo Cutting Board",
            "Electric Kettle",
            "Throw Blanket",
            "Scented Candle",
            "Bath Towel Set",
            "Spice Rack",
        ],
        (9, 80),
        (2, 12),
        11,
        0.45,
    ),
    "Outdoor": (
        [
            "Camping Lantern",
            "Insulated Bottle 1L",
            "Trail Backpack 30L",
            "Hammock",
            "Folding Camp Chair",
            "Headlamp",
            "Picnic Cooler",
            "Sunscreen Tent",
            "Trekking Poles",
            "Dry Bag 20L",
        ],
        (14, 120),
        (1, 9),
        6,
        0.8,
    ),
    "Apparel": (
        [
            "Merino Socks 3-Pack",
            "Rain Jacket",
            "Fleece Pullover",
            "Running Cap",
            "Thermal Leggings",
            "Canvas Tote",
            "Wool Beanie",
            "Packable Vest",
            "Cotton Tee",
            "Leather Belt",
        ],
        (10, 110),
        (2, 11),
        11,
        0.5,
    ),
    "Health & Beauty": (
        [
            "Vitamin C Serum",
            "Electric Toothbrush",
            "Hand Cream",
            "Lip Balm 4-Pack",
            "Shampoo Bar",
            "Facial Cleanser",
            "Hair Dryer",
            "Body Lotion",
            "Sheet Mask 10-Pack",
            "Nail Care Kit",
        ],
        (6, 70),
        (3, 16),
        2,
        0.25,
    ),
}

CATEGORY_CODES = {
    "Electronics": "ELC",
    "Home & Kitchen": "HOM",
    "Outdoor": "OUT",
    "Apparel": "APP",
    "Health & Beauty": "HBC",
}

# Weekly demand multipliers, Monday..Sunday
WEEKLY = {"warehouse": [1.15, 1.1, 1.05, 1.05, 1.0, 0.85, 0.8], "online": [0.95, 0.95, 0.95, 1.0, 1.05, 1.1, 1.0]}


def poisson(rng: random.Random, lam: float) -> int:
    if lam <= 0:
        return 0
    if lam > 30:
        return max(0, round(rng.gauss(lam, math.sqrt(lam))))
    limit, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def load(conn: sqlite3.Connection, as_of: date | None = None, rng_seed: int | None = None) -> None:
    as_of = as_of or date.today()
    # Repeatable pseudo-random numbers are what we want for made-up sample data. Nothing secret is ever
    # generated with them: tokens, salts and IDs use the `secrets` module (see accounts/). SonarQube asks of
    # each draw from `rng` whether a predictable generator is safe there; it is, so those lines say NOSONAR.
    rng = random.Random(as_of.toordinal() if rng_seed is None else rng_seed)  # nosec B311

    # Start clean. Nothing of the previous data set stays behind: not its products and orders, and not
    # the watched places, signals, adjustments and check history that referred to them.
    conn.executescript("""
        DROP TABLE IF EXISTS po_lines; DROP TABLE IF EXISTS purchase_orders; DROP TABLE IF EXISTS sales;
        DROP TABLE IF EXISTS inventory; DROP TABLE IF EXISTS supplier_products; DROP TABLE IF EXISTS products;
        DROP TABLE IF EXISTS suppliers; DROP TABLE IF EXISTS locations; DROP TABLE IF EXISTS meta;
        DROP TABLE IF EXISTS adjustments; DROP TABLE IF EXISTS signals; DROP TABLE IF EXISTS signal_runs;
        DROP TABLE IF EXISTS location_places;
    """)
    init_schema(conn)  # creates every table again, empty
    conn.execute("INSERT INTO meta VALUES ('as_of', ?)", (as_of.isoformat(),))

    for lid, name, typ, city, _ in LOCATIONS:
        conn.execute("INSERT INTO locations VALUES (?,?,?,?)", (lid, name, typ, city))

    sup_profile = {}
    for sid, name, country, quoted, actual, on_time, defect, cost_mult, cats in SUPPLIERS:
        email = "orders@" + name.lower().replace(" ", "").replace(".", "").replace("&", "") + ".example"
        min_order = rng.choice([500, 1000, 1500, 2500])  # NOSONAR
        conn.execute("INSERT INTO suppliers VALUES (?,?,?,?,?,?)", (sid, name, country, email, quoted, min_order))
        sup_profile[sid] = dict(quoted=quoted, actual=actual, on_time=on_time, defect=defect, cost=cost_mult, cats=cats)

    # Products
    products = []
    pid = 0
    for cat, (names, (pmin, pmax), (dmin, dmax), peak_month, peak_amp) in CATALOG.items():
        cat_suppliers = [s for s, p in sup_profile.items() if cat in p["cats"]]
        primary_pool = [s for s in cat_suppliers if sup_profile[s]["cats"][0] == cat] or cat_suppliers
        for i, pname in enumerate(names):
            pid += 1
            price = round(rng.uniform(pmin, pmax), 0) - 0.01
            base_cost = price * rng.uniform(0.38, 0.55)
            case_pack = rng.choice([1, 4, 6, 12, 12, 24]) if price < 40 else rng.choice([1, 2, 4])  # NOSONAR
            primary = rng.choice(primary_pool)  # NOSONAR
            alternates = [s for s in cat_suppliers if s != primary]
            alternate = rng.choice(alternates) if alternates else None  # NOSONAR
            sku = f"{CATEGORY_CODES[cat]}-{1000 + i * 7 + pid}"
            conn.execute(
                "INSERT INTO products VALUES (?,?,?,?,?,?,?)", (pid, sku, pname, cat, price, case_pack, primary)
            )
            for s in filter(None, [primary, alternate]):
                cost = round(base_cost * sup_profile[s]["cost"] * rng.uniform(0.97, 1.03), 2)
                conn.execute("INSERT INTO supplier_products VALUES (?,?,?)", (s, pid, cost))
            products.append(
                dict(
                    id=pid,
                    category=cat,
                    primary=primary,
                    alternate=alternate,
                    case_pack=case_pack,
                    base=rng.uniform(dmin, dmax),
                    trend=rng.uniform(-0.25, 0.45),
                    peak_month=peak_month,
                    peak_amp=peak_amp * rng.uniform(0.6, 1.3),
                )
            )

    # Sales history
    start = as_of - timedelta(days=365)
    sales_rows = []
    recent_daily = {}  # (pid, lid) -> avg daily units over last 30 days
    for p in products:
        for lid, _, typ, _, loc_mult in LOCATIONS:
            mix = rng.uniform(0.6, 1.4)
            last30 = 0
            for d in range(365):
                day = start + timedelta(days=d)
                t = d / 365
                trend = 1 + p["trend"] * t
                # yearly seasonality peaking around peak_month
                phase = 2 * math.pi * ((day.timetuple().tm_yday - (p["peak_month"] - 0.5) * 30.4) / 365)
                yearly = 1 + p["peak_amp"] * math.cos(phase)
                weekly = WEEKLY[typ][day.weekday()]
                lam = max(0.05, p["base"] * loc_mult * mix * trend * yearly * weekly)
                qty = poisson(rng, lam)
                if qty:
                    sales_rows.append((day.isoformat(), p["id"], lid, qty))
                if d >= 335:
                    last30 += qty
            recent_daily[(p["id"], lid)] = last30 / 30
    conn.executemany("INSERT INTO sales VALUES (?,?,?,?)", sales_rows)

    # Inventory: a deliberate mix of healthy, low, stocked-out and overstocked positions
    for p in products:
        for lid, *_ in LOCATIONS:
            daily = max(0.2, recent_daily[(p["id"], lid)])
            r = rng.random()  # NOSONAR
            if r < 0.06:
                cover = 0
            elif r < 0.20:
                cover = rng.uniform(2, 12)
            elif r < 0.88:
                cover = rng.uniform(20, 75)
            else:
                cover = rng.uniform(130, 260)
            conn.execute("INSERT INTO inventory VALUES (?,?,?)", (p["id"], lid, int(daily * cover)))

    # Purchase-order history (received) for supplier scoring
    po_id = 0
    unit_costs = {
        (r["supplier_id"], r["product_id"]): r["unit_cost"]
        for r in map(dict, conn.execute("SELECT * FROM supplier_products"))
    }
    by_supplier = {}
    for p in products:
        by_supplier.setdefault(p["primary"], []).append(p)
        if p["alternate"] and rng.random() < 0.5:  # NOSONAR
            by_supplier.setdefault(p["alternate"], []).append(p)

    for sid, plist in by_supplier.items():
        prof = sup_profile[sid]
        n_orders = rng.randint(14, 24)  # NOSONAR
        for _ in range(n_orders):
            created = start + timedelta(days=rng.randint(0, 300))  # NOSONAR
            expected = created + timedelta(days=prof["quoted"])
            if rng.random() < prof["on_time"]:  # NOSONAR
                actual = created + timedelta(days=max(2, prof["quoted"] + rng.randint(-3, 0)))  # NOSONAR
            else:
                days_late = rng.randint(2, max(4, prof["actual"] - prof["quoted"] + 9))  # NOSONAR
                actual = expected + timedelta(days=days_late)
            if actual >= as_of:
                continue
            po_id += 1
            lid = rng.choice([1, 2])  # NOSONAR
            conn.execute(
                "INSERT INTO purchase_orders (id, supplier_id, location_id, status, created_date, ordered_date, expected_date, received_date, note) VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    po_id,
                    sid,
                    lid,
                    "received",
                    created.isoformat(),
                    created.isoformat(),
                    expected.isoformat(),
                    actual.isoformat(),
                    None,
                ),
            )
            for p in rng.sample(plist, k=min(len(plist), rng.randint(2, 5))):  # NOSONAR
                qty = p["case_pack"] * max(1, round(p["base"] * 30 / p["case_pack"]))
                short = rng.random() < (1 - prof["on_time"]) * 0.5  # NOSONAR
                received = qty if not short else int(qty * rng.uniform(0.7, 0.95))
                defects = sum(1 for _ in range(received) if rng.random() < prof["defect"])  # NOSONAR
                conn.execute(
                    "INSERT INTO po_lines (po_id, product_id, qty, unit_cost, received_qty, defect_qty)"
                    " VALUES (?,?,?,?,?,?)",
                    (po_id, p["id"], qty, unit_costs[(sid, p["id"])], received, defects),
                )

    # A few open orders, including some that are already overdue
    open_specs = [
        (2, 1, -40, "Overdue: supplier cited port congestion"),
        (4, 2, -45, None),
        (1, 1, -8, None),
        (3, 2, -3, None),
        (6, 1, -12, None),
    ]
    for sid, lid, created_offset, note in open_specs:
        plist = by_supplier.get(sid)
        if not plist:
            continue
        po_id += 1
        created = as_of + timedelta(days=created_offset)
        expected = created + timedelta(days=sup_profile[sid]["quoted"])
        conn.execute(
            "INSERT INTO purchase_orders (id, supplier_id, location_id, status, created_date, ordered_date, expected_date, received_date, note) VALUES (?,?,?,?,?,?,?,?,?)",
            (po_id, sid, lid, "ordered", created.isoformat(), created.isoformat(), expected.isoformat(), None, note),
        )
        for p in rng.sample(plist, k=min(len(plist), 3)):  # NOSONAR
            qty = p["case_pack"] * max(1, round(p["base"] * 25 / p["case_pack"]))
            conn.execute(
                "INSERT INTO po_lines (po_id, product_id, qty, unit_cost) VALUES (?,?,?,?)",
                (po_id, p["id"], qty, unit_costs[(sid, p["id"])]),
            )

    conn.commit()
