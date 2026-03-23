# Profit Analyzer Per Sales Channel — Full Build Specification

## Who You Are & What You're Building

You are an expert full-stack developer who also understands e-commerce unit economics, margin analysis, and data pipeline design for scaling a multi-channel retail business. You are building a **Per-SKU, Per-Channel Profit Estimation Dashboard** with exportable reports and daily automated refresh.

The business owner runs multiple Shopify stores and sells on Amazon, eBay, Walmart, and Temu. Inventory is sourced from two wholesalers (AMS and Vast), each with different cost structures. The tool must estimate profit per SKU per sales channel using current pricing and cost data, flag items with missing price data, and track historical margin trends over time.

---

## Architecture Requirements

### Stack & Environment
- **Runs on:** Windows PC with a `G:\` drive always accessible (local or mapped drive)
- **Daily automation:** Windows Task Scheduler or equivalent to trigger a daily refresh
- **Output:** Interactive web dashboard (localhost or simple server) + exportable CSV/Excel reports
- **Language:** Python preferred for data pipeline; dashboard can be Python (Dash/Streamlit) or a lightweight React frontend — coder's choice based on what produces the best analytics UX
- **Historical tracking:** Each daily run should snapshot key metrics to a local database (SQLite or similar) for trend analysis

### Modularity is Critical
The entire system must be designed so that **adding a new wholesaler or a new marketplace is trivial**. This means:
- **Wholesaler configs** are defined in a single config file (YAML, JSON, or Python dict), not hardcoded
- **Marketplace configs** (fee structures, column mappings, file paths) are also in a single config file
- **Shopify store configs** (name, file path, shipping charged to customer, free shipping or not) are in a config file
- **Column mapping** for each data source is configurable, not hardcoded
- **Fee calculation** for each marketplace is a pluggable function or formula in config
- A new wholesaler = add a new config block + drop their CSV in the expected path
- A new marketplace = add a new config block with fee formula + column mapping

---

## Data Sources & File Locations

### Wholesaler Product Feeds (Cost Data)

#### AMS (Wholesaler 1)
| Property | Value |
|----------|-------|
| **Feed Paths** | `G:\Automation Google Drive\Wholesale UI CSVs\AMS\Feed Version\` |
|                | `G:\Automation Google Drive\Wholesale UI CSVs\AMS\Feed Version Non Music\` |
| **Bundles File** | `G:\Automation Google Drive\Wholesale UI CSVs\DUPS AND BUNDLES\AMS\All DUPS AND BUNDLES Products Shopify For Converting.csv` |
| **Cost Column** | `Metafield: my_fields.variant_cost_plus_fees [single_line_text_field]` |
| **SKU Column** | `Variant SKU` |
| **Discount** | 1% on all items (applied to base cost only, NOT to bundle surcharge) |
| **Bundle Surcharge** | $1 per unit over 1 (AMS charges this). Bundles identified by `-B-` in SKU. `Bundle Item Count` column in bundles file gives unit count. |
| **Shipping Cost (to customer)** | $6 flat per order from AMS |
| **Shopify Price Columns** | `Variant Price With Shipping Included` = price for free-shipping stores; `Variant Price` = price for paid-shipping stores |

**AMS Cost Calculation:**
```
For non-bundle items:
  actual_cost = cost_from_column * (1 - 0.01)

For bundle items (has "-B-" in SKU):
  bundle_units = Bundle Item Count (from bundles file)
  bundle_surcharge = (bundle_units - 1) * $1.00
  base_cost = cost_from_column - bundle_surcharge
  actual_cost = (base_cost * 0.99) + bundle_surcharge
```

#### Vast (Wholesaler 2)
| Property | Value |
|----------|-------|
| **Feed Path** | `G:\Automation Google Drive\Wholesale UI CSVs\Vast\Merged Data\` |
| **Cost Column** | Same as AMS: `Metafield: my_fields.variant_cost_plus_fees [single_line_text_field]` |
| **SKU Column** | `Variant SKU` |
| **Discount** | None |
| **Bundle Surcharge** | None (or same structure — confirm with owner) |
| **Shipping Cost (to customer)** | $7 estimated flat per order |

**Vast Cost Calculation:**
```
actual_cost = cost_from_column  (no discount)
```

**IMPORTANT:** Each SKU belongs to exactly one wholesaler. There is no overlap. The system must determine which wholesaler a SKU belongs to based on which feed file it appears in.

---

### Marketplace Price Exports (Revenue Data)

Each marketplace export contains the actual price the owner charges customers. The SKU is the join key across all data.

#### Amazon
| Property | Value |
|----------|-------|
| **File** | `G:\Automation Google Drive\Marketplace Exported Inventory\Amazon Full Inventory Export\Amazon Inventory Export.csv` |
| **SKU Column** | `seller-sku` (matches `Variant SKU`) |
| **Price Column** | `price` (what customer pays, before fees) |
| **Fee Structure** | 15% referral fee + $1.80 per item (media category surcharge) |
| **Columns in file** | `seller-sku`, `asin1`, `price`, `quantity` |

**Amazon Profit Formula:**
```
revenue = price
fees = (price * 0.15) + $1.80
shipping_cost = $6 (AMS) or $7 (Vast) depending on wholesaler
profit = revenue - fees - actual_cost - shipping_cost
```

#### eBay
| Property | Value |
|----------|-------|
| **File** | `G:\Automation Google Drive\Marketplace Exported Inventory\Ebay Full Inventory Export\Ebay Inventory Export.csv` |
| **SKU Column** | `Custom label (SKU)` |
| **Price Column** | `Start price` |
| **Fee Structure** | ~15.7% (estimate, could be slightly lower — make this configurable) |

**eBay Profit Formula:**
```
revenue = start_price
fees = revenue * 0.157
shipping_cost = $6 or $7 (by wholesaler)
profit = revenue - fees - actual_cost - shipping_cost
```

#### Temu
| Property | Value |
|----------|-------|
| **File** | `G:\Automation Google Drive\Marketplace Exported Inventory\Temu Full Inventory Export\Temu Merged Inventory Export\Merged_Temu_Inventory.xlsx` |
| **SKU Column** | `SKU` |
| **Price Column** | `Base price` |
| **Fee Structure** | 0% — Temu pays 100% of base price |
| **Note** | Owner still ships these orders, so shipping cost applies |

**Temu Profit Formula:**
```
revenue = base_price
fees = $0
shipping_cost = $6 or $7 (by wholesaler)
profit = revenue - $0 - actual_cost - shipping_cost
```

#### Walmart
| Property | Value |
|----------|-------|
| **File** | `G:\Automation Google Drive\Marketplace Exported Inventory\Walmart Full Inventory Exports\API Python Generated Merged Exports\Merged Price And Quantity Walmart Export.csv` |
| **SKU Column** | `WalmartExportSku` |
| **Price Column** | `Amount` |
| **Fee Structure** | 15% |

**Walmart Profit Formula:**
```
revenue = amount
fees = amount * 0.15
shipping_cost = $6 or $7 (by wholesaler)
profit = revenue - fees - actual_cost - shipping_cost
```

#### Shopify Stores
| Property | Value |
|----------|-------|
| **Inventory Export Path** | `G:\Automation Google Drive\Shopify Inventory Exports\All Products Exports\` |
| **Example File** | `Book Delivered All Products Export.csv` |
| **SKU Column** | `Variant SKU` |
| **Price Column** | `Variant Price` |

**Shopify stores will be provided as a list by the owner.** Each store config needs:
- Store name
- Export file path/name pattern
- Whether the store offers **free shipping** (price includes shipping) or **paid shipping** (customer pays separately)
- If paid shipping: what the customer pays (e.g., $5.99 + $1/item for Book Delivered)
- The owner's actual shipping cost is always $6 (AMS) or $7 (Vast) regardless

**Shopify Profit Formula (free shipping store):**
```
revenue = variant_price  (shipping is baked in, customer pays nothing extra)
fees = 0  (or Shopify payment processing if owner wants to include — make configurable)
shipping_cost = $6 or $7
profit = revenue - fees - actual_cost - shipping_cost
```

**Shopify Profit Formula (paid shipping store, e.g., Book Delivered):**
```
revenue = variant_price + customer_shipping_charge  (e.g., $5.99 + $1/item)
fees = 0  (or configurable Shopify processing fee)
shipping_cost = $6 or $7
profit = revenue - fees - actual_cost - shipping_cost
```

**Note:** The wholesaler feed files also contain Shopify pricing in `Variant Price` and `Variant Price With Shipping Included` columns. Use the Shopify Inventory Exports as the primary price source (since they reflect actual current store pricing), but the feed columns can serve as a fallback or validation.

---

## Order History Data (Actuals for Validation & Reporting)

### Overview
In addition to estimating profit from current pricing, the system has access to **actual completed order data** with real costs. This enables two critical functions:
1. **Validation:** Compare estimated profit (from current pricing) against actual order profit to measure estimator accuracy
2. **Historical Reporting:** Real P&L reporting based on orders that actually shipped

### Completed Orders File

#### AMS Orders (Vast will follow the same structure when available)
| Property | Value |
|----------|-------|
| **File** | `G:\Automation Google Drive\Order Exports\Completed Orders\AMS\Completed Orders With Profit.csv` |
| **Future Vast File** | Same path pattern, under `\Vast\` — structure TBD but will mirror AMS |

**Key Columns:**
| Column | Description |
|--------|-------------|
| `Sales Channel` | Channel name — exact match like `Amazon`, `eBay`, `Book Delivered`, etc. |
| `Order ID` | Unique order identifier |
| `Date` | Order date |
| `Date Time Ordered` | Full timestamp |
| `Price` | What the customer paid (hit or miss — may not always be populated) |
| `Tax` | Tax amount |
| `Shipping` | Shipping charged to customer |
| `Order Earnings` | Revenue from the order (use as primary revenue when `Price` is missing) |
| `Full Items Cost Without Base Shipping For Profit Calculation` | Sum of `Metafield: my_fields.variant_cost_plus_fees` for all items in the order. Does NOT include the $6 base shipping cost. |
| `Estimated Profit` | Pre-calculated profit estimate (can be compared against this tool's calculations) |
| `Actual Checkout Cost` | What was actually charged at checkout |
| `Order SKU` | **Stacked SKU string** — all SKUs in the order concatenated with NO delimiter |
| `Long skus` | May contain expanded SKU info |
| `Combined SKUS X Quantity + Add Ons` | SKUs with quantity notation |
| `Products` | Product names/descriptions |
| `Original ISBN Quantity` | Quantity info |
| `Buyer` | Customer name |
| `Merchant Order Reference` | External order reference |
| `Order Status` | Completion status |
| `Buyer Requested Cancel` | Cancellation flag |
| `Is Replacement Order` | Replacement flag |

### Stacked SKU Parsing Logic

The `Order SKU` field concatenates all SKUs in an order with **no delimiter**. Each SKU starts with the wholesaler prefix (e.g., `AMS-`). The parser must split on this prefix pattern.

**Example:**
```
Input:  "AMS-B-DP-DTRH-11902-4AMS-B-JB-2M-63432-2AMS-B-T6-LEM-40114-3"
Split on "AMS-" prefix:
  → "AMS-B-DP-DTRH-11902-4"
  → "AMS-B-JB-2M-63432-2"
  → "AMS-B-T6-LEM-40114-3"
```

**Single-item order:**
```
Input:  "AMS-5060525436680"
Result: → "AMS-5060525436680"
```

**Parsing rules:**
- Split using regex on the wholesaler prefix pattern (e.g., `(?=AMS-)` for lookahead split)
- For Vast orders, the prefix will be whatever Vast SKUs start with (e.g., `VAST-` — confirm with owner)
- Each order can contain a MIX of bundle SKUs (containing `-B-`) and non-bundle SKUs
- The config should define the SKU prefix per wholesaler so new wholesalers are automatically supported

### Shipping Cost for Multi-Item Orders

**Critical economics insight:** Shipping is $6 per ORDER, not per item. For multi-item orders, the shipping cost is amortized:

```
For a single-item order:
  shipping_per_item = $6.00

For a 5-item order:
  shipping_per_item = $6.00 / 5 = $1.20

The "Full Items Cost Without Base Shipping For Profit Calculation" column already sums
up all item costs (including per-unit bundle surcharges) WITHOUT the $6 base shipping.

So for order-level profit:
  order_cost = Full Items Cost Without Base Shipping + $6 (one flat shipping charge)
  order_profit = order_revenue - order_fees - order_cost
```

This means the **per-item estimator** (which assumes $6 shipping per SKU) will OVERESTIMATE costs for multi-item orders. The order history data reveals the TRUE shipping-amortized profit. This discrepancy should be tracked and displayed.

### How to Use Order History in the Dashboard

#### 1. Estimate Validation Module
- For each completed order, calculate what the estimator WOULD have predicted using current pricing/fees
- Compare against the actual `Estimated Profit` and `Full Items Cost Without Base Shipping For Profit Calculation`
- Show: Estimator Accuracy % (how close estimates are to actuals), systematic bias (does the estimator consistently over/underestimate?), and the primary source of discrepancy (usually shipping amortization on multi-item orders)
- This helps the owner understand how trustworthy the estimates are

#### 2. Actual Profit Reporting
- Real P&L by channel, by time period (daily/weekly/monthly)
- Average order size (items per order) by channel — directly impacts true margin due to shipping amortization
- Revenue and profit trends from actual sales, not estimates
- Channel performance based on real orders, not just pricing potential

#### 3. Shipping Amortization Insights
- Average items per order by channel
- Effective shipping cost per item (actual $6 / avg items per order)
- Show how multi-item orders improve margins vs single-item orders
- This data can inform the estimator: instead of assuming $6/item, use the channel's historical average items-per-order to estimate a more realistic shipping cost per item

#### 4. Estimator Improvement Loop
- After enough order history, the tool should offer an "adjusted estimate" mode that uses:
  - Historical average items-per-order by channel for more realistic shipping allocation
  - Actual fee rates observed (in case Amazon/eBay fees differ from the configured flat rates)
- Show both "conservative estimate" ($6/item) and "adjusted estimate" (historical shipping amortization)

### Order History Config Addition
```yaml
order_history:
  wholesalers:
    ams:
      file_path: "G:\\Automation Google Drive\\Order Exports\\Completed Orders\\AMS\\Completed Orders With Profit.csv"
      sku_column: "Order SKU"
      sku_prefix: "AMS-"
      channel_column: "Sales Channel"
      date_column: "Date"
      datetime_column: "Date Time Ordered"
      revenue_columns:
        primary: "Order Earnings"
        fallback: "Price"
        checkout: "Actual Checkout Cost"
      cost_column: "Full Items Cost Without Base Shipping For Profit Calculation"
      estimated_profit_column: "Estimated Profit"
      shipping_charge_column: "Shipping"
      order_id_column: "Order ID"
      status_column: "Order Status"
      cancel_flag_column: "Buyer Requested Cancel"
      replacement_flag_column: "Is Replacement Order"
    # vast:  (add when available, same structure)
```

---

## "Undefined Profit" Handling

Not every SKU in the wholesaler feeds will have a matching price in every marketplace export. This is expected — not all products are listed everywhere.

**Requirements:**
1. If a SKU has cost data but NO price in a given marketplace export → mark it as **"Undefined Profit"** for that channel
2. Track undefined items both **inline** (a status column in the per-SKU data showing "Defined" vs "Undefined" per channel) and in a **summary section** (count and percentage of SKUs with missing prices per channel)
3. All aggregate profit calculations should clearly separate: "Estimated Profit (on priced items)" vs "Items with undefined profit"
4. When a price appears in a future export, the item automatically moves to "Defined" status — no manual intervention
5. The summary should show: total SKU count, priced SKU count, unpriced SKU count, and estimated profit coverage percentage per channel

---

## Dashboard Requirements

### Current Snapshot View
- **Per-Channel Summary:** Total estimated profit, average margin %, total SKUs, priced vs unpriced count — for each marketplace and each Shopify store
- **Per-Wholesaler Summary:** Same metrics rolled up by AMS vs Vast
- **Per-SKU Detail Table:** Sortable, filterable table with: SKU, Title (if available), Wholesaler, Cost, and then for EACH channel: Price, Fees, Shipping, Profit, Margin %, Status (Defined/Undefined)
- **Top/Bottom Performers:** Top 20 most profitable SKUs and bottom 20 (lowest or negative margin) across all channels
- **Channel Comparison:** For each SKU, show which channel yields the highest profit — helps identify where to prioritize listings
- **Filters:** By wholesaler, by channel, by profit range, by defined/undefined status, by product path/category

### Historical Trend View
- **Daily snapshots** stored in local DB (SQLite recommended)
- **Trend charts:** Overall profit estimate over time, per-channel profit over time, average margin % over time
- **Margin erosion alerts:** Flag if a channel's average margin drops by more than X% over Y days (configurable thresholds)
- **Price change detection:** Log when a SKU's price changes on any channel between snapshots

### Export Capabilities
- Export current snapshot to CSV or Excel
- Export per-channel breakdown
- Export undefined-profit SKU list (useful for pricing action items)
- Export historical data for custom analysis

---

## Config File Structure (Suggested)

```yaml
wholesalers:
  ams:
    name: "AMS"
    feed_paths:
      - "G:\\Automation Google Drive\\Wholesale UI CSVs\\AMS\\Feed Version\\"
      - "G:\\Automation Google Drive\\Wholesale UI CSVs\\AMS\\Feed Version Non Music\\"
    bundles_file: "G:\\Automation Google Drive\\Wholesale UI CSVs\\DUPS AND BUNDLES\\AMS\\All DUPS AND BUNDLES Products Shopify For Converting.csv"
    cost_column: "Metafield: my_fields.variant_cost_plus_fees [single_line_text_field]"
    sku_column: "Variant SKU"
    shipping_cost: 6.00
    discount_rate: 0.01  # 1% on base cost
    bundle_identifier: "-B-"  # substring in SKU
    bundle_count_column: "Bundle Item Count"
    bundle_surcharge_per_extra_unit: 1.00  # $1 per unit over 1

  vast:
    name: "Vast"
    feed_paths:
      - "G:\\Automation Google Drive\\Wholesale UI CSVs\\Vast\\Merged Data\\"
    bundles_file: null
    cost_column: "Metafield: my_fields.variant_cost_plus_fees [single_line_text_field]"
    sku_column: "Variant SKU"
    shipping_cost: 7.00
    discount_rate: 0.0
    bundle_identifier: null
    bundle_count_column: null
    bundle_surcharge_per_extra_unit: 0.0

marketplaces:
  amazon:
    name: "Amazon"
    file_path: "G:\\Automation Google Drive\\Marketplace Exported Inventory\\Amazon Full Inventory Export\\Amazon Inventory Export.csv"
    sku_column: "seller-sku"
    price_column: "price"
    fee_formula: "(price * 0.15) + 1.80"  # percentage + flat per item
    file_type: "csv"

  ebay:
    name: "eBay"
    file_path: "G:\\Automation Google Drive\\Marketplace Exported Inventory\\Ebay Full Inventory Export\\Ebay Inventory Export.csv"
    sku_column: "Custom label (SKU)"
    price_column: "Start price"
    fee_formula: "price * 0.157"
    file_type: "csv"

  temu:
    name: "Temu"
    file_path: "G:\\Automation Google Drive\\Marketplace Exported Inventory\\Temu Full Inventory Export\\Temu Merged Inventory Export\\Merged_Temu_Inventory.xlsx"
    sku_column: "SKU"
    price_column: "Base price"
    fee_formula: "0"
    file_type: "xlsx"

  walmart:
    name: "Walmart"
    file_path: "G:\\Automation Google Drive\\Marketplace Exported Inventory\\Walmart Full Inventory Exports\\API Python Generated Merged Exports\\Merged Price And Quantity Walmart Export.csv"
    sku_column: "WalmartExportSku"
    price_column: "Amount"
    fee_formula: "price * 0.15"
    file_type: "csv"

shopify_stores:
  # OWNER TO FILL IN — example entry:
  book_delivered:
    name: "Book Delivered"
    export_file: "G:\\Automation Google Drive\\Shopify Inventory Exports\\All Products Exports\\Book Delivered All Products Export.csv"
    sku_column: "Variant SKU"
    price_column: "Variant Price"
    free_shipping: false
    customer_shipping_charge: 6.99  # $5.99 + $1/item (simplify or make per-item calc)
    shopify_processing_fee: 0.0  # optional: set to e.g. 0.029 for 2.9% + $0.30 if desired
  # Add more stores here...

historical:
  db_path: "G:\\Automation Google Drive\\Profit Analyzer\\history.db"
  snapshot_retention_days: 365
  margin_alert_threshold_pct: 5  # alert if margin drops 5%+ over 7 days
  margin_alert_window_days: 7
```

---

## Data Pipeline Logic (Pseudocode)

```
1. LOAD CONFIG (wholesalers, marketplaces, shopify stores)

2. LOAD WHOLESALER COSTS
   For each wholesaler in config:
     For each feed_path:
       Load all CSV files in that path
       Extract: SKU, cost, title (if available)
       Tag each row with wholesaler name
     If bundles_file exists:
       Load bundles file
       Build lookup: SKU → bundle_unit_count
     Apply cost adjustments:
       If SKU has "-B-" and bundle data exists:
         bundle_surcharge = (bundle_units - 1) * surcharge_per_extra_unit
         base_cost = raw_cost - bundle_surcharge
         actual_cost = (base_cost * (1 - discount_rate)) + bundle_surcharge
       Else:
         actual_cost = raw_cost * (1 - discount_rate)
   → Result: master_costs = {SKU: {wholesaler, actual_cost, raw_cost, title, is_bundle, ...}}

3. LOAD MARKETPLACE PRICES
   For each marketplace in config:
     Load file (CSV or XLSX)
     Extract: SKU (mapped column), price (mapped column)
     Calculate fees using fee_formula
   → Result: marketplace_prices = {marketplace: {SKU: {price, fees}}}

4. LOAD SHOPIFY PRICES
   For each store in config:
     Load export CSV
     Extract: SKU, price
     Calculate effective revenue (price + customer shipping if applicable)
   → Result: shopify_prices = {store: {SKU: {price, revenue, fees}}}

5. JOIN & CALCULATE PROFIT
   For each SKU in master_costs:
     For each channel (marketplace + shopify store):
       If SKU exists in channel prices:
         profit = revenue - fees - actual_cost - shipping_cost
         margin_pct = profit / revenue * 100
         status = "Defined"
       Else:
         profit = null
         status = "Undefined"
   → Result: profit_matrix = {SKU: {channel1: {...}, channel2: {...}, ...}}

6. GENERATE SUMMARIES
   Per-channel: total profit, avg margin, SKU counts, coverage %
   Per-wholesaler: same, rolled up
   Top/bottom performers
   Best channel per SKU

7. SAVE DAILY SNAPSHOT
   Insert today's summary + per-SKU data into SQLite
   Detect price changes from yesterday's snapshot
   Check margin alert thresholds

8. LOAD ORDER HISTORY (Actuals)
   For each wholesaler with order history:
     Load completed orders CSV
     For each order:
       Parse stacked SKU string using regex lookahead: (?=AMS-) or (?=VAST-) etc.
       Split into individual SKUs
       Count items per order
       Look up per-item cost from master_costs
       Calculate actual shipping per item: wholesaler_shipping / item_count
       Calculate actual order profit:
         order_revenue = Order Earnings (or fallback to Price, then Actual Checkout Cost)
         order_cost = Full Items Cost Without Base Shipping + wholesaler_shipping_flat
         order_fees = apply channel fee formula based on Sales Channel value
         order_profit = order_revenue - order_fees - order_cost
       Compare against Estimated Profit column for validation
   → Result: order_history = [{order_id, date, channel, skus[], item_count,
              revenue, cost, fees, actual_profit, estimated_profit, ...}]

9. ESTIMATE VALIDATION
   Compare estimated profits (from step 5, using current pricing) against
   actual order profits (from step 8)
   Calculate: accuracy %, systematic bias, shipping amortization impact
   Feed historical avg items-per-order back into estimator for "adjusted" mode

10. SAVE DAILY SNAPSHOT
    Insert today's summary + per-SKU data into SQLite
    Append new order history records (dedup by Order ID)
    Detect price changes from yesterday's snapshot
    Check margin alert thresholds

11. SERVE DASHBOARD + GENERATE EXPORTS
```

---

## Key Business Intelligence Features

Beyond basic profit calculation, these features will help scale the business:

1. **Channel Optimization Matrix:** For every SKU listed on multiple channels, highlight which channel gives the best margin. This helps prioritize where to list new products.

2. **Pricing Opportunity Finder:** SKUs where the margin is significantly higher on one channel suggest the price could be raised on lower-margin channels (or that fees make a channel not worth it).

3. **Wholesaler Comparison:** If both AMS and Vast carry similar product types, compare overall profitability by wholesaler to inform purchasing decisions.

4. **Break-Even Analysis:** For each channel, what's the minimum price needed to break even? Useful when setting prices for new listings.

5. **Undefined Profit Prioritization:** Among undefined-profit SKUs, rank them by cost (higher cost items = bigger potential profit impact if priced correctly). This helps prioritize which items to list/price first.

6. **Margin Erosion Dashboard:** Historical view showing if certain channels or categories are becoming less profitable over time — early warning system.

7. **Estimate vs Actual Accuracy Report:** Show how closely the per-SKU estimates match actual completed order profits. Highlight the main sources of discrepancy (shipping amortization on multi-item orders is expected to be the biggest factor). Over time, this builds confidence in the estimates for channels/SKUs that haven't had orders yet.

8. **Multi-Item Order Insights:** Average items per order by channel, effective shipping cost per item after amortization, and how multi-item orders improve real margins vs the conservative per-item estimate. This can inform pricing strategy — channels with more multi-item orders are more profitable than the estimator suggests.

9. **Dual Estimate Mode:** Show both a "Conservative Estimate" (assumes $6 shipping per item — worst case for single-item orders) and an "Adjusted Estimate" (uses historical average items-per-order by channel to amortize shipping more realistically). Let the owner toggle between them on the dashboard.

---

## Owner's TODO Before Coding Begins

The owner needs to provide:

1. **Complete list of Shopify stores** with:
   - Store name
   - Export file path
   - Free shipping (yes/no)
   - If paid shipping: exact customer charge formula
   - Whether to include Shopify payment processing fees (and rate if so)

2. **Confirm Vast bundle handling** — does Vast also have bundles with surcharges, or is that AMS-only?

3. **Vast SKU prefix** — what do Vast SKUs start with? (e.g., `VAST-`, `VST-`, or something else?) Needed for parsing stacked order SKUs when Vast order history is added.

4. **Confirm the feed path file pattern** — are there multiple CSVs per feed path, or one main file like `All AMS Products Shopify For Converting.csv`? Should the tool load ALL CSVs in the directory, or specific named files?

4. **Review the eBay fee estimate** — 15.7% is approximate. Provide exact rate if known, or confirm this is close enough.

5. **Shopify payment processing** — do you want to factor in Shopify's ~2.9% + $0.30 payment processing fee? This affects true profit.

---

## Technical Notes for the Developer

- All file paths use Windows `G:\` drive notation. Use `pathlib` or `os.path` for cross-compatible handling.
- The `.xlsx` Temu file requires `openpyxl` or `pandas` with the openpyxl engine. All other files are CSVs.
- Column names with spaces and special characters (like `Metafield: my_fields.variant_cost_plus_fees [single_line_text_field]`) must be handled carefully — use exact string matching, not fuzzy.
- The feed paths may contain multiple CSV files. Clarify with owner whether to load all or specific files.
- For the fee_formula in config, consider using a safe expression evaluator (not raw `eval`) — e.g., `numexpr` or a simple parser that supports `price * rate + flat_fee` patterns.
- SKU matching should be case-insensitive and strip whitespace to avoid mismatches.
- The daily automation should: run the pipeline, update the DB, generate exports, and optionally start the dashboard server.
- Error handling: if a file is missing or a column doesn't exist, log a clear warning and continue processing other sources. Never crash the entire pipeline because one export is missing.
- Consider adding a simple health check / data freshness indicator on the dashboard showing when each source file was last modified.
