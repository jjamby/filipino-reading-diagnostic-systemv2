"""
load_historical_data.py
Loads reading_diagnostics_seed.csv into Supabase as historical records.

Requirements:
    pip install supabase pandas

Usage:
    Set your SUPABASE_URL and SUPABASE_KEY below, then run:
    python load_historical_data.py
"""

import json
import pandas as pd
from db import get_client

# ── CONFIG ────────────────────────────────────────────────────────────────────
CSV_PATH   = "reading_diagnostics_seed.csv"
BATCH_SIZE = 50
# ─────────────────────────────────────────────────────────────────────────────


def load_csv(path: str) -> list[dict]:
    df = pd.read_csv(path)

    # Rename source_label_mapped → reading_level if CSV still has old name
    if "source_label_mapped" in df.columns and "reading_level" not in df.columns:
        df.rename(columns={"source_label_mapped": "reading_level"}, inplace=True)

    # Parse miscue_types from JSON string → dict (Supabase expects a dict for jsonb)
    df["miscue_types"] = df["miscue_types"].apply(json.loads)

    # Tag every row as historical
    df["is_historical"] = True

    # Drop columns not in reading_diagnostics schema
    drop_cols = [c for c in ["school", "teacher_pre_label", "teacher_post_label",
                              "score_type", "source_label_mapped"] if c in df.columns]
    df.drop(columns=drop_cols, inplace=True)

    return df.to_dict(orient="records")


def insert_batches(rows: list[dict]) -> None:
    client = get_client()
    total   = len(rows)
    success = 0
    errors  = []

    for start in range(0, total, BATCH_SIZE):
        batch = rows[start : start + BATCH_SIZE]
        try:
            client.table("reading_diagnostics").insert(batch).execute()
            success += len(batch)
            print(f"  Inserted rows {start + 1}–{start + len(batch)} of {total}")
        except Exception as e:
            print(f"  ERROR on batch {start}–{start + len(batch)}: {e}")
            errors.append((start, str(e)))

    print(f"\nDone. {success}/{total} rows inserted.")
    if errors:
        print(f"{len(errors)} batch(es) failed:")
        for start, msg in errors:
            print(f"  Batch starting at row {start}: {msg}")


def main():
    print("Connecting to Supabase via db.py...")
    print(f"Loading CSV: {CSV_PATH}")
    rows = load_csv(CSV_PATH)
    print(f"  {len(rows)} rows ready.")
    print("Inserting historical records...")
    insert_batches(rows)


if __name__ == "__main__":
    main()