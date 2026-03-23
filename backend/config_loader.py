"""
Config Loader — loads and validates config.json using pure stdlib.
Supports cross-platform path resolution (macOS TrueNAS mount / Windows G: drive).
"""
import json
import sys
import os
from pathlib import Path
from typing import Optional


class WholesalerConfig:
    def __init__(self, key, data):
        self.key = key
        self.name = data["name"]
        self.feed_paths = data.get("feed_paths", [])  # stored as strings, resolved later
        self.bundles_file = data.get("bundles_file")   # stored as string, resolved later
        self.cost_column = data["cost_column"]
        self.sku_column = data["sku_column"]
        self.title_column = data.get("title_column", "Title")
        self.shopify_price_free_shipping = data.get("shopify_price_free_shipping")
        self.shopify_price_paid_shipping = data.get("shopify_price_paid_shipping")
        self.shipping_cost = float(data["shipping_cost"])
        self.discount_rate = float(data.get("discount_rate", 0.0))
        self.bundle_identifier = data.get("bundle_identifier")
        self.bundle_count_column = data.get("bundle_count_column")
        self.bundle_surcharge_per_extra_unit = float(data.get("bundle_surcharge_per_extra_unit", 0.0))
        self.sku_prefix = data.get("sku_prefix", "")


class MarketplaceConfig:
    def __init__(self, key, data):
        self.key = key
        self.name = data["name"]
        self.file_path = data["file_path"]  # stored as string, resolved later
        self.sku_column = data["sku_column"]
        self.price_column = data["price_column"]
        self.quantity_column = data.get("quantity_column")
        self.fee_formula = data["fee_formula"]
        self.file_type = data.get("file_type", "csv")


class ShopifyStoreConfig:
    def __init__(self, key, data):
        self.key = key
        self.name = data["name"]
        self.export_file = data["export_file"]  # stored as string, resolved later
        self.sku_column = data["sku_column"]
        self.price_column = data["price_column"]
        self.free_shipping = data.get("free_shipping", False)
        self.customer_shipping_charge = float(data.get("customer_shipping_charge", 0.0))
        self.shopify_processing_fee = float(data.get("shopify_processing_fee", 0.0))


class OrderHistoryConfig:
    def __init__(self, key, data):
        self.key = key
        self.file_path = data["file_path"]  # stored as string, resolved later
        self.sku_column = data["sku_column"]
        self.sku_prefix = data["sku_prefix"]
        self.channel_column = data["channel_column"]
        self.date_column = data["date_column"]
        self.datetime_column = data.get("datetime_column")
        rev = data.get("revenue_columns", {})
        self.revenue_primary = rev.get("primary", "Order Earnings")
        self.revenue_fallback = rev.get("fallback", "Price")
        self.revenue_checkout = rev.get("checkout", "Actual Checkout Cost")
        self.cost_column = data["cost_column"]
        self.estimated_profit_column = data.get("estimated_profit_column")
        self.shipping_charge_column = data.get("shipping_charge_column")
        self.order_id_column = data["order_id_column"]
        self.status_column = data.get("status_column")


class HistoricalConfig:
    def __init__(self, data):
        self.db_path = Path(data.get("db_path", "data/history.db"))
        self.snapshot_retention_days = int(data.get("snapshot_retention_days", 365))
        self.margin_alert_threshold_pct = float(data.get("margin_alert_threshold_pct", 5))
        self.margin_alert_window_days = int(data.get("margin_alert_window_days", 7))


class AppConfig:
    """Application configuration loaded from config.json.
    Supports cross-platform path resolution via base_path_map:
      - On macOS: resolves to TrueNAS SMB mount path
      - On Windows: resolves to G: drive path
    """

    def __init__(self, config_path="config.json"):
        self.config_path = Path(config_path)
        with open(self.config_path, "r") as f:
            raw = json.load(f)

        self.use_sample_data = raw.get("use_sample_data", False)
        self.data_dir = Path(raw.get("data_dir", "."))

        # Cross-platform base path
        path_map = raw.get("base_path_map", {})
        if sys.platform == "darwin":
            self._base_path = Path(path_map.get("macos", "."))
        elif sys.platform == "win32":
            self._base_path = Path(path_map.get("windows", "."))
        else:
            self._base_path = Path(path_map.get("linux", path_map.get("macos", ".")))

        self.wholesalers = {}
        for key, val in raw.get("wholesalers", {}).items():
            self.wholesalers[key] = WholesalerConfig(key, val)

        self.marketplaces = {}
        for key, val in raw.get("marketplaces", {}).items():
            self.marketplaces[key] = MarketplaceConfig(key, val)

        self.shopify_stores = {}
        for key, val in raw.get("shopify_stores", {}).items():
            self.shopify_stores[key] = ShopifyStoreConfig(key, val)

        self.order_history = {}
        oh = raw.get("order_history", {})
        for key, val in oh.get("wholesalers", {}).items():
            self.order_history[key] = OrderHistoryConfig(key, val)

        self.historical = HistoricalConfig(raw.get("historical", {}))

    def resolve_path(self, path_str):
        """Resolve a relative path to an absolute path.
        
        In sample-data mode: resolves under data_dir.
        In production mode: resolves under the OS-specific base path.
        """
        if isinstance(path_str, Path):
            path_str = str(path_str)

        if self.use_sample_data:
            # Strip any drive letter or absolute prefix
            clean = path_str.replace("\\", "/")
            if ":/" in clean:
                clean = clean.split(":/", 1)[1]
            return self.data_dir / Path(clean)

        # Production: join with OS-specific base
        clean = path_str.replace("\\", "/")
        return self._base_path / Path(clean)

    def get_all_channel_names(self):
        names = [mp.name for mp in self.marketplaces.values()]
        names += [ss.name for ss in self.shopify_stores.values()]
        return names
