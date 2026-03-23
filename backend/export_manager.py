"""
Export Manager — generates CSV and Excel exports from pipeline data.
"""
import io
import logging
from typing import Optional
import pandas as pd

logger = logging.getLogger(__name__)


class ExportManager:
    """Handles exporting data to CSV and Excel formats."""

    @staticmethod
    def to_csv(df: pd.DataFrame) -> str:
        """Export DataFrame to CSV string."""
        return df.to_csv(index=False)

    @staticmethod
    def to_csv_bytes(df: pd.DataFrame) -> bytes:
        """Export DataFrame to CSV bytes."""
        return df.to_csv(index=False).encode("utf-8")

    @staticmethod
    def to_excel_bytes(df: pd.DataFrame, sheet_name: str = "Data") -> bytes:
        """Export DataFrame to Excel bytes."""
        buffer = io.BytesIO()
        with pd.ExcelWriter(buffer, engine="xlsxwriter") as writer:
            df.to_excel(writer, sheet_name=sheet_name, index=False)
            # Auto-fit column widths
            worksheet = writer.sheets[sheet_name]
            for idx, col in enumerate(df.columns):
                max_len = max(
                    df[col].astype(str).map(len).max() if not df[col].empty else 0,
                    len(str(col))
                ) + 2
                worksheet.set_column(idx, idx, min(max_len, 50))
        return buffer.getvalue()

    @staticmethod
    def generate_channel_report(profit_matrix: pd.DataFrame, channel_name: str) -> pd.DataFrame:
        """Generate a per-channel report."""
        ch_key = channel_name.lower().replace(" ", "_")
        cols = ["sku", "title", "wholesaler", "actual_cost", "shipping_cost"]
        channel_cols = [c for c in profit_matrix.columns if c.startswith(f"{ch_key}_")]
        return profit_matrix[cols + channel_cols].copy()
