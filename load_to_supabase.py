import csv
import argparse
import sys
import os

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from engine.db import get_client  # reuse your existing db.py


def load_results(input_path: str):
    supabase = get_client()

    with open(input_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    success = 0
    errors = 0

    for row in rows:
        try:
            record = {
                "student_info": {
                    "student_id": row["student_id"],
                    "section": row["section"],
                    "school": row.get("school", "Luzon NHS"),
                    "grade": 8,
                },
                "scores": {
                    "gst_score": int(row["gst_score"]),
                    "word_reading_pct": float(row["word_reading_pct"]),
                    "comprehension_pct": float(row["comprehension_pct"]),
                    "gst_needs_testing": row["gst_needs_testing"] == "True",
                },
                "diagnosis": row["engine_reading_level"],
                "skill_gaps": [
                    {
                        "skill": s.split(" (")[0],
                        "percentage": s.split("(")[1].replace("%)", ""),
                    }
                    for s in row["skill_gaps"].split("; ")
                    if row["skill_gaps"] != "None" and s
                ],
                "recommended_actions": [row["gst_message"]],
            }

            supabase.table("reading_diagnostics").insert(record).execute()
            success += 1

        except Exception as e:
            errors += 1
            print(f"Error on {row.get('student_id', '?')}: {e}")

    print("\n" + "=" * 50)
    print("  Supabase Load Complete")
    print("=" * 50)
    print("  Successfully inserted : {}".format(success))
    print("  Errors                : {}".format(errors))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, help="Path to results CSV")
    args = parser.parse_args()
    load_results(args.input)
