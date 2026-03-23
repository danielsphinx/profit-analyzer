"""
Sample Data Generator — creates realistic sample CSVs for development/testing.
Pure stdlib — no external dependencies.
"""
import csv
import os
import random
from pathlib import Path
from datetime import datetime, timedelta

ARTISTS = [
    "The Beatles", "Taylor Swift", "Pink Floyd", "Drake", "Adele",
    "Led Zeppelin", "Beyonce", "Queen", "Kanye West", "Fleetwood Mac",
    "Radiohead", "Rolling Stones", "David Bowie", "Nirvana", "Arctic Monkeys",
    "Tame Impala", "Kendrick Lamar", "Bob Dylan", "Billie Eilish", "Daft Punk",
    "Miles Davis", "John Coltrane", "Talking Heads", "The Cure", "Joy Division",
    "Depeche Mode", "R.E.M.", "Pixies", "Sonic Youth", "My Bloody Valentine",
]
ALBUMS = ["Greatest Hits", "Live Sessions", "Deluxe Ed.", "Remastered", "Anniversary",
           "Studio Album", "Vinyl Collection", "Box Set", "Limited Ed.", "Complete Works"]
FORMATS = ["Vinyl LP", "CD", "Cassette", "Box Set", "7\" Single"]


def gen_title():
    return f"{random.choice(ARTISTS)} - {random.choice(ALBUMS)} ({random.choice(FORMATS)})"


def generate_sample_data(base_dir="sample_data"):
    base = Path(base_dir)
    random.seed(42)

    # AMS SKUs
    ams_skus = []
    for i in range(350):
        is_bundle = random.random() < 0.15
        if is_bundle:
            sku = f"AMS-B-{random.choice(['DP','JB','T6','MX','KL'])}-{random.randint(10000,99999)}-{random.randint(2,5)}"
        else:
            sku = f"AMS-{random.randint(10**12, 10**13-1)}"
        cost = round(random.uniform(3.0, 45.0), 2)
        mult = random.uniform(1.3, 3.5)
        price = round(cost * mult, 2)
        ams_skus.append({
            "sku": sku, "cost": cost, "title": gen_title(),
            "is_bundle": is_bundle, "bundle_count": random.randint(2, 5) if is_bundle else 1,
            "price": price, "price_ws": round(price + 6.0, 2),
        })

    # Vast SKUs
    vast_skus = []
    for i in range(150):
        sku = f"VAST-{random.randint(10**12, 10**13-1)}"
        cost = round(random.uniform(4.0, 50.0), 2)
        price = round(cost * random.uniform(1.3, 3.0), 2)
        vast_skus.append({
            "sku": sku, "cost": cost, "title": gen_title(),
            "is_bundle": False, "bundle_count": 1,
            "price": price, "price_ws": round(price + 7.0, 2),
        })

    all_skus = ams_skus + vast_skus

    def write_csv(path, headers, rows):
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(headers)
            for r in rows:
                w.writerow(r)

    # AMS Feed
    write_csv(
        base / "Automation Google Drive/Wholesale UI CSVs/AMS/Feed Version/All AMS Products Shopify For Converting.csv",
        ["Title", "Variant SKU", "Metafield: my_fields.variant_cost_plus_fees [single_line_text_field]", "Variant Price", "Variant Price With Shipping Included"],
        [[s["title"], s["sku"], s["cost"], s["price"], s["price_ws"]] for s in ams_skus],
    )

    # AMS Non Music (empty dir)
    (base / "Automation Google Drive/Wholesale UI CSVs/AMS/Feed Version Non Music").mkdir(parents=True, exist_ok=True)

    # AMS Bundles
    bundles = [s for s in ams_skus if s["is_bundle"]]
    write_csv(
        base / "Automation Google Drive/Wholesale UI CSVs/DUPS AND BUNDLES/AMS/All DUPS AND BUNDLES Products Shopify For Converting.csv",
        ["Title", "Variant SKU", "Bundle Item Count"],
        [[s["title"], s["sku"], s["bundle_count"]] for s in bundles],
    )

    # Vast Feed
    write_csv(
        base / "Automation Google Drive/Wholesale UI CSVs/Vast/Merged Data/All Vast Products Merged.csv",
        ["Title", "Variant SKU", "Metafield: my_fields.variant_cost_plus_fees [single_line_text_field]", "Variant Price", "Variant Price With Shipping Included"],
        [[s["title"], s["sku"], s["cost"], s["price"], s["price_ws"]] for s in vast_skus],
    )

    # Amazon (60%)
    amazon = random.sample(all_skus, int(len(all_skus) * 0.6))
    write_csv(
        base / "Automation Google Drive/Marketplace Exported Inventory/Amazon Full Inventory Export/Amazon Inventory Export.csv",
        ["seller-sku", "asin1", "price", "quantity"],
        [[s["sku"], f"B0{random.randint(10**7,10**8-1)}", round(s["price"]*random.uniform(0.95,1.15),2), random.randint(1,50)] for s in amazon],
    )

    # eBay (55%)
    ebay = random.sample(all_skus, int(len(all_skus) * 0.55))
    write_csv(
        base / "Automation Google Drive/Marketplace Exported Inventory/Ebay Full Inventory Export/Ebay Inventory Export.csv",
        ["Custom label (SKU)", "Start price", "Quantity Available"],
        [[s["sku"], round(s["price"]*random.uniform(0.90,1.20),2), random.randint(1,30)] for s in ebay],
    )

    # Temu (30%) - CSV for stdlib compat
    temu = random.sample(all_skus, int(len(all_skus) * 0.30))
    write_csv(
        base / "Automation Google Drive/Marketplace Exported Inventory/Temu Full Inventory Export/Temu Merged Inventory Export/Merged_Temu_Inventory.csv",
        ["SKU", "Base price", "Quantity"],
        [[s["sku"], round(s["price"]*random.uniform(0.80,1.10),2), random.randint(1,20)] for s in temu],
    )

    # Walmart (45%)
    walmart = random.sample(all_skus, int(len(all_skus) * 0.45))
    write_csv(
        base / "Automation Google Drive/Marketplace Exported Inventory/Walmart Full Inventory Exports/API Python Generated Merged Exports/Merged Price And Quantity Walmart Export.csv",
        ["WalmartExportSku", "Amount", "Quantity"],
        [[s["sku"], round(s["price"]*random.uniform(0.90,1.15),2), random.randint(1,40)] for s in walmart],
    )

    # Shopify - Book Delivered (70%)
    shopify = random.sample(all_skus, int(len(all_skus) * 0.70))
    write_csv(
        base / "Automation Google Drive/Shopify Inventory Exports/All Products Exports/Book Delivered All Products Export.csv",
        ["Title", "Variant SKU", "Variant Price", "Variant Inventory Qty"],
        [[s["title"], s["sku"], round(s["price"]*random.uniform(0.95,1.10),2), random.randint(0,25)] for s in shopify],
    )

    # Order History (200 orders)
    channels = ["Amazon", "eBay", "Book Delivered", "Walmart", "Temu"]
    start = datetime.now() - timedelta(days=90)
    orders = []
    for i in range(200):
        dt = start + timedelta(days=random.randint(0, 90))
        ch = random.choice(channels)
        n_items = random.choices([1,2,3,4,5], weights=[50,25,15,7,3])[0]
        items = random.sample(ams_skus, min(n_items, len(ams_skus)))
        sku_str = "".join(it["sku"] for it in items)
        total_cost = sum(it["cost"] for it in items)
        rev = round(sum(it["price"] for it in items) * random.uniform(0.9, 1.1), 2)
        est_profit = round(rev - total_cost - 6.0, 2)
        orders.append([
            f"ORD-{10000+i}", dt.strftime("%m/%d/%Y"), dt.strftime("%m/%d/%Y %I:%M %p"),
            ch, sku_str, round(rev,2), round(rev*0.08,2),
            random.choice([0, 5.99, 6.99]), round(rev,2), round(total_cost,2),
            est_profit, round(rev*1.08,2), " | ".join(it["title"] for it in items),
            n_items, f"Customer {random.randint(100,999)}", "Completed", "No", "No",
        ])

    write_csv(
        base / "Automation Google Drive/Order Exports/Completed Orders/AMS/Completed Orders With Profit.csv",
        ["Order ID", "Date", "Date Time Ordered", "Sales Channel", "Order SKU",
         "Price", "Tax", "Shipping", "Order Earnings",
         "Full Items Cost Without Base Shipping For Profit Calculation",
         "Estimated Profit", "Actual Checkout Cost", "Products",
         "Original ISBN Quantity", "Buyer", "Order Status",
         "Buyer Requested Cancel", "Is Replacement Order"],
        orders,
    )

    print(f"\n✅ Sample data generated in '{base_dir}/'")
    print(f"   AMS: {len(ams_skus)} SKUs ({len(bundles)} bundles)")
    print(f"   Vast: {len(vast_skus)} SKUs")
    print(f"   Amazon: {len(amazon)} | eBay: {len(ebay)} | Temu: {len(temu)}")
    print(f"   Walmart: {len(walmart)} | Shopify: {len(shopify)}")
    print(f"   Orders: {len(orders)}")


if __name__ == "__main__":
    generate_sample_data()
