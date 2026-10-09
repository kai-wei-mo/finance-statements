"""Load finances2 ``statement.out.csv`` into the shape expected by graph / app code."""

from __future__ import annotations

from pathlib import Path

import pandas as pd


class DataLoader:
    """Load finances2 ``statement.out.csv`` into the shape expected by graph code."""

    def __init__(self, csv_path: str | Path):
        self.csv_path = Path(csv_path)

    def load(self) -> pd.DataFrame:
        if not self.csv_path.is_file():
            print(f"Statement file not found: {self.csv_path}")
            return pd.DataFrame()

        df = pd.read_csv(self.csv_path)
        if df.empty:
            print("Statement CSV is empty.")
            return pd.DataFrame()

        required = {"date", "price", "description", "category"}
        missing = required - set(c.lower() for c in df.columns)
        if missing:
            print(f"Missing columns in {self.csv_path.name}: {sorted(missing)}")
            return pd.DataFrame()

        # Normalize header names to lowercase keys
        df = df.rename(columns={c: c.lower() for c in df.columns})

        df["Date"] = pd.to_datetime(df["date"], format="%Y-%m-%d", errors="coerce")
        df["Amount"] = -pd.to_numeric(df["price"], errors="coerce")
        df["Category"] = df["category"].fillna("foo").astype(str)
        df["Description"] = df["description"].astype(str)
        df["Bank"] = "combined"

        df.dropna(subset=["Date", "Amount"], inplace=True)
        df.sort_values(["Date", "Description"], inplace=True)

        df["Month"] = df["Date"].dt.to_period("M")
        df["Month_Name"] = df["Date"].dt.strftime("%B %Y")

        print(f"Loaded {len(df)} rows from {self.csv_path}")
        return df
