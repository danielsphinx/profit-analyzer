"""
Snapshot Manager — SQLite database for daily snapshots, trend tracking, and alerts.
"""
import sqlite3
import json
import logging
from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional

logger = logging.getLogger(__name__)


class SnapshotManager:
    """Manages SQLite database for historical snapshots and trend analysis."""

    def __init__(self, db_path: str, retention_days: int = 365,
                 alert_threshold_pct: float = 5.0, alert_window_days: int = 7):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.retention_days = retention_days
        self.alert_threshold_pct = alert_threshold_pct
        self.alert_window_days = alert_window_days
        self._init_db()

    def _init_db(self):
        """Initialize database schema."""
        conn = sqlite3.connect(str(self.db_path))
        c = conn.cursor()

        c.execute("""
            CREATE TABLE IF NOT EXISTS daily_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                channel TEXT NOT NULL,
                total_skus INTEGER,
                priced_skus INTEGER,
                unpriced_skus INTEGER,
                total_profit REAL,
                avg_margin REAL,
                avg_price REAL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(date, channel)
            )
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS sku_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                sku TEXT NOT NULL,
                channel TEXT NOT NULL,
                price REAL,
                cost REAL,
                profit REAL,
                margin REAL,
                status TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS price_changes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                sku TEXT NOT NULL,
                channel TEXT NOT NULL,
                old_price REAL,
                new_price REAL,
                price_change REAL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                alert_type TEXT NOT NULL,
                channel TEXT,
                message TEXT,
                severity TEXT DEFAULT 'warning',
                data TEXT,
                acknowledged INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS order_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id TEXT NOT NULL UNIQUE,
                date TEXT,
                channel TEXT,
                item_count INTEGER,
                revenue REAL,
                cost REAL,
                actual_profit REAL,
                estimated_profit REAL,
                wholesaler TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        c.execute("CREATE INDEX IF NOT EXISTS idx_daily_date ON daily_snapshots(date)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_sku_date ON sku_snapshots(date, sku)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_price_date ON price_changes(date)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_alerts_date ON alerts(date)")

        conn.commit()
        conn.close()

    def save_daily_snapshot(self, channel_summaries: dict, profit_matrix=None):
        """Save today's channel summaries and optionally per-SKU data."""
        today = datetime.now().strftime("%Y-%m-%d")
        conn = sqlite3.connect(str(self.db_path))
        c = conn.cursor()

        for channel_name, summary in channel_summaries.items():
            try:
                c.execute("""
                    INSERT OR REPLACE INTO daily_snapshots
                    (date, channel, total_skus, priced_skus, unpriced_skus,
                     total_profit, avg_margin, avg_price)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    today, channel_name,
                    summary.get("total_skus", 0),
                    summary.get("priced_skus", 0),
                    summary.get("unpriced_skus", 0),
                    summary.get("total_profit", 0),
                    summary.get("avg_margin", 0),
                    summary.get("avg_price", 0),
                ))
            except Exception as e:
                logger.warning(f"Error saving snapshot for {channel_name}: {e}")

        conn.commit()
        conn.close()

        # Check for margin alerts
        self._check_margin_alerts(channel_summaries)

    def save_order_history(self, orders_df):
        """Save order history records (dedup by order_id)."""
        if orders_df is None or orders_df.empty:
            return

        conn = sqlite3.connect(str(self.db_path))
        for _, row in orders_df.iterrows():
            try:
                conn.execute("""
                    INSERT OR IGNORE INTO order_snapshots
                    (order_id, date, channel, item_count, revenue, cost,
                     actual_profit, estimated_profit, wholesaler)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    row.get("order_id"),
                    row.get("date"),
                    row.get("channel"),
                    row.get("item_count"),
                    row.get("revenue"),
                    row.get("order_cost"),
                    row.get("actual_profit"),
                    row.get("estimated_profit"),
                    row.get("wholesaler"),
                ))
            except Exception as e:
                logger.warning(f"Error saving order {row.get('order_id')}: {e}")

        conn.commit()
        conn.close()

    def _check_margin_alerts(self, current_summaries: dict):
        """Check if any channel's margin dropped significantly."""
        conn = sqlite3.connect(str(self.db_path))
        c = conn.cursor()
        today = datetime.now()
        window_start = (today - timedelta(days=self.alert_window_days)).strftime("%Y-%m-%d")

        for channel_name, current in current_summaries.items():
            c.execute("""
                SELECT avg_margin FROM daily_snapshots
                WHERE channel = ? AND date >= ?
                ORDER BY date ASC LIMIT 1
            """, (channel_name, window_start))
            row = c.fetchone()
            if row:
                old_margin = row[0]
                new_margin = current.get("avg_margin", 0)
                drop = old_margin - new_margin
                if drop >= self.alert_threshold_pct:
                    self._save_alert(
                        alert_type="margin_erosion",
                        channel=channel_name,
                        message=f"{channel_name} margin dropped {drop:.1f}% (from {old_margin:.1f}% to {new_margin:.1f}%) over {self.alert_window_days} days",
                        severity="warning",
                        data=json.dumps({"old_margin": old_margin, "new_margin": new_margin, "drop": drop}),
                    )

        conn.close()

    def _save_alert(self, alert_type: str, channel: str, message: str,
                    severity: str = "warning", data: str = None):
        """Save an alert to the database."""
        today = datetime.now().strftime("%Y-%m-%d")
        conn = sqlite3.connect(str(self.db_path))
        conn.execute("""
            INSERT INTO alerts (date, alert_type, channel, message, severity, data)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (today, alert_type, channel, message, severity, data))
        conn.commit()
        conn.close()

    def get_historical_data(self, days: int = 30) -> list[dict]:
        """Get daily snapshots for the last N days."""
        conn = sqlite3.connect(str(self.db_path))
        start_date = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
        c = conn.cursor()
        c.execute("""
            SELECT date, channel, total_skus, priced_skus, unpriced_skus,
                   total_profit, avg_margin, avg_price
            FROM daily_snapshots
            WHERE date >= ?
            ORDER BY date ASC, channel
        """, (start_date,))

        results = []
        for row in c.fetchall():
            results.append({
                "date": row[0],
                "channel": row[1],
                "total_skus": row[2],
                "priced_skus": row[3],
                "unpriced_skus": row[4],
                "total_profit": row[5],
                "avg_margin": row[6],
                "avg_price": row[7],
            })

        conn.close()
        return results

    def get_alerts(self, days: int = 30, unacknowledged_only: bool = False) -> list[dict]:
        """Get recent alerts."""
        conn = sqlite3.connect(str(self.db_path))
        start_date = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
        c = conn.cursor()

        query = "SELECT id, date, alert_type, channel, message, severity, acknowledged FROM alerts WHERE date >= ?"
        params = [start_date]
        if unacknowledged_only:
            query += " AND acknowledged = 0"
        query += " ORDER BY date DESC"

        c.execute(query, params)
        results = []
        for row in c.fetchall():
            results.append({
                "id": row[0],
                "date": row[1],
                "alert_type": row[2],
                "channel": row[3],
                "message": row[4],
                "severity": row[5],
                "acknowledged": bool(row[6]),
            })

        conn.close()
        return results

    def cleanup_old_data(self):
        """Remove snapshots older than retention period."""
        cutoff = (datetime.now() - timedelta(days=self.retention_days)).strftime("%Y-%m-%d")
        conn = sqlite3.connect(str(self.db_path))
        conn.execute("DELETE FROM daily_snapshots WHERE date < ?", (cutoff,))
        conn.execute("DELETE FROM sku_snapshots WHERE date < ?", (cutoff,))
        conn.execute("DELETE FROM price_changes WHERE date < ?", (cutoff,))
        conn.commit()
        conn.close()
        logger.info(f"Cleaned up data older than {cutoff}")
