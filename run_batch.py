import csv
import argparse
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from engine.inference_engine import inference_engine as InferenceEngine


def run_batch(input_path: str, output_path: str, rules_path: str):
    engine = InferenceEngine(rulebase_path=rules_path)

    with open(input_path, newline="", encoding="utf-8") as fin:
        reader = csv.DictReader(fin)
        rows = list(reader)

    results = []
    errors = []

    for row in rows:
        sid = row.get("student_id", "?")
        try:
            # Build optional skill gap data if columns exist
            def skill_dict(prefix):
                c = row.get(f"{prefix}_correct", "")
                t = row.get(f"{prefix}_total", "")
                if c and t:
                    return {"correct": int(c), "total": int(t)}
                return {}

            student_data = {
                "gst_score": int(row["gst_score"]),
                "word_reading_pct": float(row["word_reading_pct"]),
                "comprehension_pct": float(row["comprehension_pct"]),
                "literal": skill_dict("literal"),
                "inferential": skill_dict("inferential"),
                "critical": skill_dict("critical"),
            }

            diagnosis = engine.full_diagnosis(student_data)

            results.append(
                {
                    "student_id": sid,
                    "section": row.get("section", ""),
                    "gst_score": row["gst_score"],
                    "word_reading_pct": row["word_reading_pct"],
                    "comprehension_pct": row["comprehension_pct"],
                    "teacher_pre_label": row.get("teacher_pre_label", ""),
                    "engine_reading_level": diagnosis["reading_level"],
                    "priority": diagnosis["priority"],
                    "gst_needs_testing": diagnosis["gst_result"][
                        "needs_further_testing"
                    ],
                    "gst_message": diagnosis["gst_result"]["message"],
                    "skill_gaps": "; ".join(
                        f"{g['skill']} ({g['percentage']}%)"
                        for g in diagnosis["skill_gaps"]
                    )
                    or "None",
                }
            )

        except Exception as e:
            errors.append({"student_id": sid, "error": str(e)})

    # Write results
    if results:
        with open(output_path, "w", newline="", encoding="utf-8") as fout:
            writer = csv.DictWriter(fout, fieldnames=results[0].keys())
            writer.writeheader()
            writer.writerows(results)

    # Summary
    from collections import Counter

    level_dist = Counter(r["engine_reading_level"] for r in results)
    priority_dist = Counter(r["priority"] for r in results)

    print("\n" + "=" * 50)
    print("  Phil-IRI Inference Engine - Batch Results")
    print("=" * 50)
    print("  Total processed : {}".format(len(results)))
    print("  Errors          : {}".format(len(errors)))
    print("\n  Reading Level Distribution:")
    for lvl, count in sorted(level_dist.items()):
        pct = count / len(results) * 100
        print("    {:<15} {:>3}  ({:.1f}%)".format(lvl, count, pct))
    print("\n  Priority Flags:")
    for p, count in sorted(priority_dist.items()):
        print("    {:<10} {:>3}".format(p, count))
    print("\n  Output saved to: {}".format(output_path))
    if errors:
        print("\n  Errors:")
        for e in errors:
            print("    {}: {}".format(e["student_id"], e["error"]))

    return results, errors


# ── Entry point ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Phil-IRI batch inference runner")
    parser.add_argument("--input", required=True, help="Path to input CSV")
    parser.add_argument("--output", default="results.csv", help="Path to output CSV")
    parser.add_argument(
        "--rules", default="rules_config.json", help="Path to rules JSON"
    )
    args = parser.parse_args()

    run_batch(args.input, args.output, args.rules)
