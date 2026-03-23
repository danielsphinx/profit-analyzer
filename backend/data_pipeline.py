"""
Data Pipeline — core engine using only Python stdlib (csv, json, re).
Loads costs, prices, calculates profit matrix, parses order history.
Supports both CSV and XLSX files (via stdlib xlsx_reader).
"""
import csv
import re
import os
import ast
import operator
import logging
from pathlib import Path
from collections import defaultdict

from backend.config_loader import AppConfig
from backend.fee_calculator import calculate_fee, calculate_profit, calculate_break_even_price
from backend.xlsx_reader import read_xlsx_file

logger = logging.getLogger(__name__)


def read_csv_file(filepath):
    """Read a CSV file and return list of dicts."""
    rows = []
    try:
        with open(filepath, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                rows.append(row)
    except Exception as e:
        logger.warning(f"Error reading {filepath}: {e}")
    return rows


def read_data_file(filepath):
    """Read a CSV or XLSX file and return list of dicts."""
    filepath = str(filepath)
    if filepath.lower().endswith('.xlsx'):
        return read_xlsx_file(filepath)
    return read_csv_file(filepath)


class DataPipeline:
    """Main data pipeline: loads costs, prices, calculates profit, parses order history."""

    def __init__(self, config):
        self.config = config
        self.master_costs = {}       # sku -> {wholesaler, actual_cost, raw_cost, title, ...}
        self.channel_prices = {}     # channel_name -> {sku -> {price, fee, ...}}
        self.profit_matrix = []      # list of dicts (one per SKU)
        self.order_history = []      # list of dicts (one per order)
        self.channel_summaries = {}
        self.wholesaler_summaries = {}
        self.alerts = []
        self._all_channel_names = []

    def run_full_pipeline(self):
        """Execute the complete data pipeline."""
        logger.info("Starting full pipeline run...")
        self._load_wholesaler_costs()
        self._load_marketplace_prices()
        self._load_shopify_prices()
        self._all_channel_names = list(self.channel_prices.keys())
        self._calculate_profit_matrix()
        self._generate_summaries()
        self._load_order_history()
        self._export_calculated_orders_csv()
        logger.info(f"Pipeline complete. {len(self.master_costs)} SKUs across {len(self.channel_prices)} channels.")

    # ──────────────────────────────────────────
    # Load wholesaler costs
    # ──────────────────────────────────────────
    def _load_wholesaler_costs(self):
        self.master_costs = {}
        for ws_key, ws_cfg in self.config.wholesalers.items():
            bundles_lookup = {}

            # Load bundles file
            if ws_cfg.bundles_file:
                bp = self.config.resolve_path(ws_cfg.bundles_file)
                if bp.exists():
                    rows = read_csv_file(bp)
                    for r in rows:
                        sku = r.get(ws_cfg.sku_column, "").strip().upper()
                        try:
                            count = int(float(r.get(ws_cfg.bundle_count_column, "1")))
                        except (ValueError, TypeError):
                            count = 1
                        if sku:
                            bundles_lookup[sku] = count
                    logger.info(f"  {ws_cfg.name}: {len(bundles_lookup)} bundle entries")

            # Load feed CSVs
            count = 0
            for feed_path in ws_cfg.feed_paths:
                resolved = self.config.resolve_path(feed_path)
                if not resolved.exists():
                    continue
                csv_files = list(resolved.glob("*.csv")) if resolved.is_dir() else ([resolved] if resolved.suffix == ".csv" else [])

                for csv_file in csv_files:
                    rows = read_csv_file(csv_file)
                    for r in rows:
                        sku = r.get(ws_cfg.sku_column, "").strip().upper()
                        if not sku:
                            continue
                        try:
                            raw_cost = float(r.get(ws_cfg.cost_column, "0"))
                        except (ValueError, TypeError):
                            continue
                        if raw_cost <= 0:
                            continue

                        title = r.get(ws_cfg.title_column, "")
                        is_bundle = bool(ws_cfg.bundle_identifier and ws_cfg.bundle_identifier in sku)
                        bundle_units = bundles_lookup.get(sku, 1) if is_bundle else 1

                        # Cost calculation
                        if is_bundle and bundle_units > 1:
                            surcharge = (bundle_units - 1) * ws_cfg.bundle_surcharge_per_extra_unit
                            base = raw_cost - surcharge
                            actual_cost = (base * (1 - ws_cfg.discount_rate)) + surcharge
                        else:
                            actual_cost = raw_cost * (1 - ws_cfg.discount_rate)

                        if sku not in self.master_costs:
                            self.master_costs[sku] = {
                                "sku": sku,
                                "wholesaler": ws_cfg.name,
                                "wholesaler_key": ws_key,
                                "raw_cost": round(raw_cost, 2),
                                "actual_cost": round(actual_cost, 2),
                                "title": title,
                                "is_bundle": is_bundle,
                                "bundle_units": bundle_units,
                                "shipping_cost": ws_cfg.shipping_cost,
                            }
                            count += 1

            logger.info(f"  {ws_cfg.name}: {count} SKUs loaded")

    # ──────────────────────────────────────────
    # Load marketplace prices
    # ──────────────────────────────────────────
    def _load_marketplace_prices(self):
        for mp_key, mp_cfg in self.config.marketplaces.items():
            fp = self.config.resolve_path(mp_cfg.file_path)
            if not fp.exists():
                logger.warning(f"  {mp_cfg.name}: file not found at {fp}")
                continue

            prices = {}
            rows = read_data_file(fp)
            for r in rows:
                sku = r.get(mp_cfg.sku_column, "").strip().upper()
                if not sku:
                    continue
                try:
                    price = float(r.get(mp_cfg.price_column, "0"))
                except (ValueError, TypeError):
                    continue
                if price <= 0:
                    continue

                fee = calculate_fee(mp_cfg.fee_formula, price)
                
                qty = None
                if mp_cfg.quantity_column:
                    try:
                        qty = int(float(r.get(mp_cfg.quantity_column, "0")))
                    except (ValueError, TypeError):
                        qty = 0

                prices[sku] = {
                    "price": round(price, 2),
                    "revenue": round(price, 2),
                    "fee": round(fee, 2),
                    "fee_formula": mp_cfg.fee_formula,
                    "quantity": qty,
                }

            self.channel_prices[mp_cfg.name] = prices
            logger.info(f"  {mp_cfg.name}: {len(prices)} prices loaded")

    # ──────────────────────────────────────────
    # Load Shopify store prices
    # ──────────────────────────────────────────
    def _load_shopify_prices(self):
        for ss_key, ss_cfg in self.config.shopify_stores.items():
            fp = self.config.resolve_path(ss_cfg.export_file)
            if not fp.exists():
                logger.warning(f"  {ss_cfg.name}: file not found at {fp}")
                continue

            fee_formula = f"price * {ss_cfg.shopify_processing_fee}" if ss_cfg.shopify_processing_fee > 0 else "0"
            prices = {}
            rows = read_csv_file(fp)
            for r in rows:
                sku = r.get(ss_cfg.sku_column, "").strip().upper()
                if not sku:
                    continue
                try:
                    price = float(r.get(ss_cfg.price_column, "0"))
                except (ValueError, TypeError):
                    continue
                if price <= 0:
                    continue

                revenue = price if ss_cfg.free_shipping else price + ss_cfg.customer_shipping_charge
                fee = calculate_fee(fee_formula, revenue)

                prices[sku] = {
                    "price": round(price, 2),
                    "revenue": round(revenue, 2),
                    "fee": round(fee, 2),
                    "fee_formula": fee_formula,
                    "free_shipping": ss_cfg.free_shipping,
                    "customer_shipping": ss_cfg.customer_shipping_charge,
                }

            self.channel_prices[ss_cfg.name] = prices
            logger.info(f"  {ss_cfg.name}: {len(prices)} prices loaded")

    # ──────────────────────────────────────────
    # Calculate profit matrix
    # ──────────────────────────────────────────
    def _calculate_profit_matrix(self):
        self.profit_matrix = []

        for sku, cost_data in self.master_costs.items():
            row = {
                "sku": sku,
                "title": cost_data["title"],
                "wholesaler": cost_data["wholesaler"],
                "actual_cost": cost_data["actual_cost"],
                "raw_cost": cost_data["raw_cost"],
                "is_bundle": cost_data["is_bundle"],
                "bundle_units": cost_data["bundle_units"],
                "shipping_cost": cost_data["shipping_cost"],
            }

            best_channel = None
            best_profit = None

            for ch_name, ch_prices in self.channel_prices.items():
                ch_key = ch_name.lower().replace(" ", "_")

                if sku in ch_prices:
                    ch = ch_prices[sku]
                    p = calculate_profit(
                        revenue=ch["revenue"],
                        fee=ch["fee"],
                        cost=cost_data["actual_cost"],
                        shipping=cost_data["shipping_cost"],
                    )
                    row[f"{ch_key}_price"] = ch["price"]
                    row[f"{ch_key}_revenue"] = ch["revenue"]
                    row[f"{ch_key}_fee"] = p["fee"]
                    row[f"{ch_key}_profit"] = p["profit"]
                    row[f"{ch_key}_margin"] = p["margin_pct"]
                    row[f"{ch_key}_status"] = "Underpriced" if p["profit"] < 0 else "Profitable"
                    qty_val = ch.get("quantity")
                    if qty_val is not None:
                        row[f"{ch_key}_qty"] = qty_val
                    else:
                        row[f"{ch_key}_qty"] = 0
                    if p["profit"] < 0:
                        if qty_val is not None and qty_val > 0:
                            row[f"{ch_key}_status"] = "Underpriced (In Stock)"
                        else:
                            # 0 qty or unknown qty + unprofitable = treat as missing/undefined
                            row[f"{ch_key}_status"] = "Undefined"
                            row[f"{ch_key}_price"] = None
                            row[f"{ch_key}_revenue"] = None
                            row[f"{ch_key}_fee"] = None
                            row[f"{ch_key}_profit"] = None
                            row[f"{ch_key}_margin"] = None

                    if best_profit is None or p["profit"] > best_profit:
                        best_profit = p["profit"]
                        best_channel = ch_name
                else:
                    row[f"{ch_key}_price"] = None
                    row[f"{ch_key}_revenue"] = None
                    row[f"{ch_key}_fee"] = None
                    row[f"{ch_key}_profit"] = None
                    row[f"{ch_key}_margin"] = None
                    row[f"{ch_key}_status"] = "Undefined"

            row["best_channel"] = best_channel
            row["best_profit"] = best_profit
            self.profit_matrix.append(row)

        logger.info(f"Profit matrix: {len(self.profit_matrix)} SKUs × {len(self.channel_prices)} channels")

    # ──────────────────────────────────────────
    # Generate summaries
    # ──────────────────────────────────────────
    def _generate_summaries(self):
        self.channel_summaries = {}
        self.wholesaler_summaries = {}

        for ch_name in self.channel_prices.keys():
            ch_key = ch_name.lower().replace(" ", "_")
            defined = []
            undefined_count = 0

            for row in self.profit_matrix:
                status = row.get(f"{ch_key}_status")
                if status != "Undefined" and status is not None:
                    defined.append(row)
                elif status == "Undefined":
                    undefined_count += 1

            total = len(defined) + undefined_count
            profits = [r[f"{ch_key}_profit"] for r in defined if r[f"{ch_key}_profit"] is not None]
            margins = [r[f"{ch_key}_margin"] for r in defined if r[f"{ch_key}_margin"] is not None]
            prices = [r[f"{ch_key}_price"] for r in defined if r[f"{ch_key}_price"] is not None]

            self.channel_summaries[ch_name] = {
                "name": ch_name,
                "total_skus": total,
                "priced_skus": len(defined),
                "unpriced_skus": undefined_count,
                "coverage_pct": round(len(defined) / total * 100, 1) if total > 0 else 0,
                "total_profit": round(sum(profits), 2) if profits else 0,
                "avg_margin": round(sum(margins) / len(margins), 2) if margins else 0,
                "avg_price": round(sum(prices) / len(prices), 2) if prices else 0,
                "positive_profit_skus": sum(1 for p in profits if p > 0),
                "negative_profit_skus": sum(1 for p in profits if p <= 0),
                "min_profit": round(min(profits), 2) if profits else 0,
                "max_profit": round(max(profits), 2) if profits else 0,
            }

        # Wholesaler summaries
        ws_groups = defaultdict(list)
        for row in self.profit_matrix:
            ws_groups[row["wholesaler"]].append(row)

        for ws_name, ws_rows in ws_groups.items():
            costs = [r["actual_cost"] for r in ws_rows]
            total_profit = 0
            for ch_name in self.channel_prices.keys():
                ch_key = ch_name.lower().replace(" ", "_")
                for r in ws_rows:
                    p = r.get(f"{ch_key}_profit")
                    if p is not None:
                        total_profit += p

            ws_key = ws_name.lower()
            self.wholesaler_summaries[ws_name] = {
                "name": ws_name,
                "total_skus": len(ws_rows),
                "avg_cost": round(sum(costs) / len(costs), 2) if costs else 0,
                "total_profit_all_channels": round(total_profit, 2),
                "shipping_cost": self.config.wholesalers[ws_key].shipping_cost if ws_key in self.config.wholesalers else 0,
            }

    # ──────────────────────────────────────────
    # Load order history
    # ──────────────────────────────────────────
    def _load_order_history(self):
        self.order_history = []
        for oh_key, oh_cfg in self.config.order_history.items():
            fp = self.config.resolve_path(oh_cfg.file_path)
            if not fp.exists():
                logger.warning(f"  Order history not found: {fp}")
                continue

            ws_cfg = self.config.wholesalers.get(oh_key)
            shipping_flat = ws_cfg.shipping_cost if ws_cfg else 6.0

            rows = read_csv_file(fp)
            for r in rows:
                order_id = r.get(oh_cfg.order_id_column, "").strip()
                if not order_id:
                    continue

                channel = r.get(oh_cfg.channel_column, "").strip()
                # Normalize Shopify channel suffixes (e.g., "Book Delivered - Shopify Collective" → "Book Delivered")
                channel = self._normalize_order_channel(channel)
                date_str = r.get(oh_cfg.date_column, "").strip()

                # Revenue
                revenue = None
                for col in [oh_cfg.revenue_primary, oh_cfg.revenue_fallback, oh_cfg.revenue_checkout]:
                    if col and col in r:
                        try:
                            v = float(r[col])
                            if v > 0:
                                revenue = v
                                break
                        except (ValueError, TypeError):
                            pass

                # Cost
                try:
                    items_cost = float(r.get(oh_cfg.cost_column, "0"))
                except (ValueError, TypeError):
                    items_cost = 0

                # Estimated profit
                try:
                    est_profit = float(r.get(oh_cfg.estimated_profit_column, "0"))
                except (ValueError, TypeError):
                    est_profit = None

                # Parse stacked SKUs
                sku_str = r.get(oh_cfg.sku_column, "").strip()
                skus = self._parse_stacked_skus(sku_str, oh_cfg.sku_prefix)
                item_count = max(len(skus), 1)

                order_cost = items_cost + shipping_flat
                shipping_per_item = shipping_flat / item_count
                
                # Determine "Actual Profit" based on user's timeline rules
                is_2026 = "2026" in date_str
                actual_profit = None
                analyzer_calculated = False

                if is_2026:
                    # After Jan 1st 2026: user wants profit based on CURRENT pricing exports 
                    # (which have higher Walmart fees and better Temu margins).
                    total_current_revenue = 0
                    total_current_fee = 0
                    missing_sku = False
                    
                    for sku in skus:
                        if channel in self.channel_prices and sku in self.channel_prices[channel]:
                            p_info = self.channel_prices[channel][sku]
                            total_current_revenue += p_info["revenue"]
                            total_current_fee += p_info.get("fee", 0)
                        else:
                            missing_sku = True
                    
                    if not missing_sku and skus:
                        # Success: dynamically computed profit using current live prices/fees
                        actual_profit = total_current_revenue - total_current_fee - order_cost
                        analyzer_calculated = True
                
                if actual_profit is None:
                    # Pre-2026, or we couldn't resolve all SKUs for 2026+.
                    if ("Shopify" in channel or "Book Delivered" in channel) and not is_2026:
                        # Shopify before 2026 was about $4 per item
                        actual_profit = 4.0 * item_count
                    elif est_profit is not None:
                        # Standard fallback for older orders is the CSV 'Estimated Profit' column
                        actual_profit = est_profit
                    else:
                        # Last ditch: gross margin
                        actual_profit = (revenue - order_cost) if revenue else None

                # Item title from Products column
                item_title = r.get("Products", "").strip()

                self.order_history.append({
                    "order_id": order_id,
                    "channel": channel,
                    "date": date_str,
                    "skus": skus,
                    "item_title": item_title,
                    "item_count": item_count,
                    "revenue": round(revenue, 2) if revenue else None,
                    "items_cost": round(items_cost, 2),
                    "shipping_flat": shipping_flat,
                    "shipping_per_item": round(shipping_per_item, 2),
                    "order_cost": round(order_cost, 2),
                    "actual_profit": round(actual_profit, 2) if actual_profit is not None else None,
                    "estimated_profit": round(est_profit, 2) if est_profit is not None else None,
                    "wholesaler": oh_key,
                    "analyzer_calculated": analyzer_calculated,
                })

            logger.info(f"  {oh_key}: {len(self.order_history)} orders loaded")

    def _normalize_order_channel(self, raw_channel):
        """Normalize order channel names — strip Shopify suffixes and fix casing."""
        if not raw_channel:
            return raw_channel

        # Build lookup cache on first call
        if not hasattr(self, '_channel_name_cache'):
            self._channel_name_cache = {}
            # Known marketplace names
            self._channel_name_cache['ebay'] = 'eBay'
            # Build from Shopify store config
            for ss_cfg in self.config.shopify_stores.values():
                base = ss_cfg.name  # e.g., "Book Delivered"
                self._channel_name_cache[base.lower()] = base

        # Direct match (case-insensitive)
        lower = raw_channel.lower()
        if lower in self._channel_name_cache:
            return self._channel_name_cache[lower]

        # Check if it starts with a known store name + separator
        for base_lower, base_name in self._channel_name_cache.items():
            if lower.startswith(base_lower + ' - ') or lower.startswith(base_lower + ' -'):
                return base_name

        # Known marketplace normalization
        if lower in ('amazon', 'walmart', 'temu'):
            return raw_channel.title()

        return raw_channel

    @staticmethod
    def _parse_stacked_skus(sku_string, prefix):
        if not sku_string or sku_string.lower() == "nan":
            return []
        pattern = f"(?={re.escape(prefix)})"
        parts = re.split(pattern, sku_string)
        return [p.strip().upper() for p in parts if p.strip()]

    # ──────────────────────────────────────────
    # Public API methods
    # ──────────────────────────────────────────
    def get_dashboard_summary(self):
        best_ch = max(self.channel_summaries.items(), key=lambda x: x[1]["total_profit"])[0] if self.channel_summaries else None

        # Actual order-based totals
        actual_revenue = sum(o["revenue"] for o in self.order_history if o["revenue"])
        actual_profit = sum(o["actual_profit"] for o in self.order_history if o["actual_profit"] is not None)

        return {
            "total_skus": len(self.master_costs),
            "total_channels": len(self.channel_prices),
            "channel_summaries": self.channel_summaries,
            "wholesaler_summaries": self.wholesaler_summaries,
            "best_channel": best_ch,
            "total_orders": len(self.order_history),
            "actual_total_revenue": round(actual_revenue, 2),
            "actual_total_profit": round(actual_profit, 2),
            "actual_avg_profit_per_order": round(actual_profit / len(self.order_history), 2) if self.order_history else 0,
        }

    def get_sku_data(self, page=1, page_size=50, sort_by=None, sort_dir="desc",
                     search="", wholesaler="", channel="", status="",
                     min_profit=None, max_profit=None):
        data = list(self.profit_matrix)

        if search:
            su = search.upper()
            data = [r for r in data if su in r["sku"] or su in (r.get("title") or "").upper()]
        if wholesaler:
            data = [r for r in data if r["wholesaler"] == wholesaler]
        if channel and status:
            ch_key = channel.lower().replace(" ", "_")
            data = [r for r in data if r.get(f"{ch_key}_status") == status]
        if min_profit is not None:
            data = [r for r in data if (r.get("best_profit") or float("-inf")) >= min_profit]
        if max_profit is not None:
            data = [r for r in data if (r.get("best_profit") or float("inf")) <= max_profit]

        if sort_by:
            reverse = sort_dir != "asc"
            data.sort(key=lambda r: (r.get(sort_by) is None, r.get(sort_by, 0)), reverse=reverse)

        total = len(data)
        start = (page - 1) * page_size
        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": max((total + page_size - 1) // page_size, 1),
            "data": data[start:start + page_size],
        }

    def get_top_performers(self, n=20):
        defined = [r for r in self.profit_matrix if r.get("best_profit") is not None]
        defined.sort(key=lambda r: r["best_profit"], reverse=True)
        return {"top": defined[:n], "bottom": list(reversed(defined[-n:]))}

    def get_channel_comparison(self):
        wins = defaultdict(int)
        for r in self.profit_matrix:
            if r.get("best_channel"):
                wins[r["best_channel"]] += 1

        multi = []
        for r in self.profit_matrix:
            count = sum(1 for ch in self.channel_prices if r.get(f"{ch.lower().replace(' ', '_')}_status") not in (None, "Undefined"))
            if count >= 2:
                multi.append(r)

        return {
            "channel_wins": dict(wins),
            "total_multi_channel": len(multi),
            "data": multi[:100],
        }

    def get_order_history_summary(self):
        if not self.order_history:
            return {"total_orders": 0, "by_channel": {}, "avg_items_per_order": 0, "shipping_amortization": {}, "recent_orders": []}

        by_ch = defaultdict(lambda: {"orders": [], "revenue": 0, "profit": 0})
        for o in self.order_history:
            ch = o["channel"]
            by_ch[ch]["orders"].append(o)
            if o["revenue"]:
                by_ch[ch]["revenue"] += o["revenue"]
            if o["actual_profit"] is not None:
                by_ch[ch]["profit"] += o["actual_profit"]

        ch_summary = {}
        for ch, data in by_ch.items():
            orders = data["orders"]
            items = [o["item_count"] for o in orders]
            ship_per = [o["shipping_per_item"] for o in orders]
            profits = [o["actual_profit"] for o in orders if o["actual_profit"] is not None]
            ch_summary[ch] = {
                "order_count": len(orders),
                "total_revenue": round(data["revenue"], 2),
                "total_profit": round(data["profit"], 2),
                "avg_profit": round(sum(profits) / len(profits), 2) if profits else 0,
                "avg_items_per_order": round(sum(items) / len(items), 2),
                "avg_shipping_per_item": round(sum(ship_per) / len(ship_per), 2),
            }

        single = [o for o in self.order_history if o["item_count"] == 1]
        multi = [o for o in self.order_history if o["item_count"] > 1]
        all_items = [o["item_count"] for o in self.order_history]

        return {
            "total_orders": len(self.order_history),
            "by_channel": ch_summary,
            "avg_items_per_order": round(sum(all_items) / len(all_items), 2),
            "shipping_amortization": {
                "single_item_orders": len(single),
                "multi_item_orders": len(multi),
                "avg_items_multi": round(sum(o["item_count"] for o in multi) / len(multi), 2) if multi else 0,
                "avg_shipping_single": round(sum(o["shipping_flat"] for o in single) / len(single), 2) if single else 0,
                "avg_shipping_per_item_multi": round(sum(o["shipping_per_item"] for o in multi) / len(multi), 2) if multi else 0,
            },
            "recent_orders": sorted(self.order_history, key=lambda o: o["date"], reverse=True)[:20],
        }

    def get_all_orders(self):
        """Return the complete order history list for client-side filtering."""
        return self.order_history

    def get_validation_data(self):
        both = [o for o in self.order_history if o["actual_profit"] is not None and o["estimated_profit"] is not None]
        if not both:
            return {"mae": None, "bias": None, "comparisons": []}

        errors = [abs(o["actual_profit"] - o["estimated_profit"]) for o in both]
        biases = [o["estimated_profit"] - o["actual_profit"] for o in both]
        mae = round(sum(errors) / len(errors), 2)
        bias = round(sum(biases) / len(biases), 2)

        return {
            "mae": mae,
            "bias": bias,
            "within_1_dollar": round(sum(1 for e in errors if e <= 1) / len(errors) * 100, 1),
            "within_5_dollars": round(sum(1 for e in errors if e <= 5) / len(errors) * 100, 1),
            "total_compared": len(both),
            "comparisons": both[:50],
        }

    def get_break_even_data(self):
        results = []
        items = list(self.master_costs.values())[:100]
        for cost_data in items:
            item = {"sku": cost_data["sku"], "wholesaler": cost_data["wholesaler"], "cost": cost_data["actual_cost"]}
            for mp_cfg in self.config.marketplaces.values():
                be = calculate_break_even_price(cost_data["actual_cost"], cost_data["shipping_cost"], mp_cfg.fee_formula)
                item[f"{mp_cfg.name.lower()}_break_even"] = be
            results.append(item)
        return results

    def get_undefined_priority(self):
        result = {}
        for ch_name in self.channel_prices:
            ch_key = ch_name.lower().replace(" ", "_")
            undef = [r for r in self.profit_matrix if r.get(f"{ch_key}_status") == "Undefined"]
            undef.sort(key=lambda r: r["actual_cost"], reverse=True)
            result[ch_name] = {
                "count": len(undef),
                "top_by_cost": [{"sku": r["sku"], "title": r["title"], "wholesaler": r["wholesaler"], "actual_cost": r["actual_cost"]} for r in undef[:20]],
            }
        return {"by_channel": result}

    def export_data(self, export_type):
        if export_type == "full_snapshot":
            return self.profit_matrix
        elif export_type == "undefined":
            result = []
            for r in self.profit_matrix:
                for ch_name in self.channel_prices:
                    ch_key = ch_name.lower().replace(" ", "_")
                    if r.get(f"{ch_key}_status") == "Undefined":
                        result.append(r)
                        break
            return result
        elif export_type == "orders":
            return self.order_history
        return self.profit_matrix

    def _export_calculated_orders_csv(self):
        if not self.order_history:
            return
            
        import pathlib
        output_path = pathlib.Path.cwd() / "Profit_Analyzer_Calculated_Orders.csv"
        try:
            with open(output_path, "w", newline="", encoding="utf-8") as f:
                fieldnames = [
                    "order_id", "channel", "date", "skus_sold", "item_count", 
                    "revenue", "items_cost", "shipping_flat", "order_cost", 
                    "actual_profit", "estimated_profit_from_csv", 
                    "analyzer_calculated", "wholesaler"
                ]
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                for o in self.order_history:
                    writer.writerow({
                        "order_id": o.get("order_id", ""),
                        "channel": o.get("channel", ""),
                        "date": o.get("date", ""),
                        "skus_sold": " | ".join(o.get("skus", [])),
                        "item_count": o.get("item_count", 1),
                        "revenue": o.get("revenue", ""),
                        "items_cost": o.get("items_cost", ""),
                        "shipping_flat": o.get("shipping_flat", ""),
                        "order_cost": o.get("order_cost", ""),
                        "actual_profit": o.get("actual_profit", ""),
                        "estimated_profit_from_csv": o.get("estimated_profit", ""),
                        "analyzer_calculated": "Yes" if o.get("analyzer_calculated") else "No",
                        "wholesaler": o.get("wholesaler", ""),
                    })
            logger.info(f"Exported calculated orders to {output_path}")
        except Exception as e:
            logger.error(f"Failed to export calculated orders csv: {e}")
