"""
API Server — stdlib http.server serving JSON API + static frontend.
Zero external dependencies.
"""
import sys
import os
import json
import csv
import io
import logging
from pathlib import Path
from http.server import HTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from backend.config_loader import AppConfig
from backend.data_pipeline import DataPipeline
from backend.snapshot_manager import SnapshotManager

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger(__name__)

# Global state
pipeline = None
snapshot_mgr = None
config = None


def init_app():
    """Initialize the application: load config, generate sample data, run pipeline."""
    global pipeline, snapshot_mgr, config

    config_path = PROJECT_ROOT / "config.json"
    logger.info(f"Loading config from: {config_path}")
    config = AppConfig(str(config_path))

    # Generate sample data if needed
    if config.use_sample_data:
        sample_dir = config.data_dir
        if not (sample_dir / "Automation Google Drive").exists():
            logger.info("Generating sample data...")
            from backend.generate_sample_data import generate_sample_data
            generate_sample_data(str(sample_dir))

    # Run pipeline
    pipeline = DataPipeline(config)
    pipeline.run_full_pipeline()

    # Initialize snapshot manager
    db_dir = PROJECT_ROOT / "data"
    db_dir.mkdir(parents=True, exist_ok=True)
    db_path = str(db_dir / "profit_history.db")
    snapshot_mgr = SnapshotManager(
        db_path=db_path,
        retention_days=config.historical.snapshot_retention_days,
        alert_threshold_pct=config.historical.margin_alert_threshold_pct,
        alert_window_days=config.historical.margin_alert_window_days,
    )
    snapshot_mgr.save_daily_snapshot(pipeline.channel_summaries)
    logger.info("✅ Application initialized!")


def export_to_csv_string(data_list):
    """Convert a list of dicts to CSV string."""
    if not data_list:
        return ""
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=data_list[0].keys())
    writer.writeheader()
    for row in data_list:
        # Handle nested lists/dicts
        clean = {}
        for k, v in row.items():
            if isinstance(v, (list, dict)):
                clean[k] = json.dumps(v)
            else:
                clean[k] = v
        writer.writerow(clean)
    return output.getvalue()


class ProfitAnalyzerHandler(SimpleHTTPRequestHandler):
    """HTTP handler for the Profit Analyzer API + static files."""

    def __init__(self, *args, **kwargs):
        # Serve frontend from the frontend directory
        super().__init__(*args, directory=str(PROJECT_ROOT / "frontend"), **kwargs)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        params = {k: v[0] for k, v in parse_qs(parsed.query).items()}

        # API routes
        if path.startswith("/api/"):
            self._handle_api(path, params)
        else:
            # Serve static files; default to index.html for SPA
            if path == "/" or not Path(str(PROJECT_ROOT / "frontend") + path).exists():
                self.path = "/index.html"
            super().do_GET()

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/refresh":
            pipeline.run_full_pipeline()
            snapshot_mgr.save_daily_snapshot(pipeline.channel_summaries)
            self._json_response({"status": "refreshed", "total_skus": len(pipeline.master_costs)})
        else:
            self._json_response({"error": "Not found"}, 404)

    def _handle_api(self, path, params):
        try:
            if path == "/api/summary":
                self._json_response(pipeline.get_dashboard_summary())

            elif path == "/api/skus":
                self._json_response(pipeline.get_sku_data(
                    page=int(params.get("page", 1)),
                    page_size=int(params.get("page_size", 50)),
                    sort_by=params.get("sort_by"),
                    sort_dir=params.get("sort_dir", "desc"),
                    search=params.get("search", ""),
                    wholesaler=params.get("wholesaler", ""),
                    channel=params.get("channel", ""),
                    status=params.get("status", ""),
                    min_profit=float(params["min_profit"]) if "min_profit" in params else None,
                    max_profit=float(params["max_profit"]) if "max_profit" in params else None,
                ))

            elif path == "/api/top-performers":
                n = int(params.get("n", 20))
                self._json_response(pipeline.get_top_performers(n))

            elif path == "/api/channel-comparison":
                self._json_response(pipeline.get_channel_comparison())

            elif path == "/api/orders":
                self._json_response(pipeline.get_order_history_summary())

            elif path == "/api/all_orders":
                self._json_response(pipeline.get_all_orders())

            elif path == "/api/all_skus":
                self._json_response(pipeline.profit_matrix)

            elif path == "/api/validation":
                self._json_response(pipeline.get_validation_data())

            elif path == "/api/break-even":
                self._json_response(pipeline.get_break_even_data())

            elif path == "/api/undefined-priority":
                self._json_response(pipeline.get_undefined_priority())

            elif path == "/api/history":
                days = int(params.get("days", 30))
                self._json_response(snapshot_mgr.get_historical_data(days))

            elif path == "/api/alerts":
                days = int(params.get("days", 30))
                self._json_response(snapshot_mgr.get_alerts(days))

            elif path == "/api/health":
                self._json_response({
                    "status": "healthy",
                    "total_skus": len(pipeline.master_costs),
                    "total_channels": len(pipeline.channel_prices),
                    "total_orders": len(pipeline.order_history),
                    "using_sample_data": config.use_sample_data,
                })

            elif path.startswith("/api/export/"):
                export_type = path.replace("/api/export/", "")
                fmt = params.get("format", "csv")
                data = pipeline.export_data(export_type)
                csv_str = export_to_csv_string(data)
                self._csv_response(csv_str, f"profit_analyzer_{export_type}.csv")

            else:
                self._json_response({"error": "Endpoint not found"}, 404)

        except Exception as e:
            logger.error(f"API error on {path}: {e}", exc_info=True)
            self._json_response({"error": str(e)}, 500)

    def _json_response(self, data, status=200):
        body = json.dumps(data, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _csv_response(self, csv_str, filename):
        body = csv_str.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/csv")
        self.send_header("Content-Disposition", f"attachment; filename={filename}")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        """Suppress default request logging for cleaner output."""
        if "/api/" in str(args[0]):
            logger.debug(f"API: {args[0]}")


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    init_app()

    server = HTTPServer(("127.0.0.1", port), ProfitAnalyzerHandler)
    logger.info(f"🚀 Profit Analyzer running at http://localhost:{port}")
    logger.info(f"   Dashboard: http://localhost:{port}/")
    logger.info(f"   API:       http://localhost:{port}/api/health")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        logger.info("Shutting down...")
        server.shutdown()


if __name__ == "__main__":
    main()
