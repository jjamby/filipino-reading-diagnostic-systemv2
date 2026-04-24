import math, os, json
from datetime import datetime
import pandas as pd
from flask import Flask, send_from_directory, jsonify, request
from flask_cors import CORS
from dotenv import load_dotenv
from supabase import Client
from engine.inference_engine import PhilIRIEngine
from engine.db import get_client
from engine.auth import (
    hash_password,
    verify_password,
    generate_token,
    login_required,
    role_required,
)

load_dotenv()

app_dir = os.path.join(os.path.dirname(__file__), "app")
app = Flask(__name__, static_folder=app_dir, static_url_path="")
CORS(app)

supabase: Client = get_client()
print("Supabase connected.")
inference = PhilIRIEngine(supabase)
print("Inference engine ready.")

CSV_PATH = os.path.join(
    os.path.dirname(__file__), "data", "reading_diagnostics_seed.csv"
)

students_df = pd.DataFrame()
try:
    students_df = pd.read_csv(CSV_PATH)
    if (
        "reading_level" in students_df.columns
        and "source_label_mapped" not in students_df.columns
    ):
        students_df["source_label_mapped"] = students_df["reading_level"]
    students_df["source"] = "historical"
    print(f"Loaded {len(students_df)} historical records from CSV.")
except FileNotFoundError:
    print(f"CSV not found at {CSV_PATH}.")


# ── Helpers ───────────────────────────────────────────────────────────────────
_validation_cache = None
_validation_loading = False


def get_cached_validation():
    global _validation_cache, _validation_loading
    if _validation_cache is None and not _validation_loading:
        print("Starting background validation calculation...")
        _validation_loading = True
        import threading

        t = threading.Thread(target=_compute_validation_async)
        t.daemon = True
        t.start()
    return (
        _validation_cache
        if _validation_cache
        else {"total": 0, "accuracy": 0, "loading": True}
    )


def _compute_validation_async():
    global _validation_cache, _validation_loading
    try:
        print("Computing validation stats (background)...")
        _validation_cache = calculate_validation_stats()
        print(f"Validation complete: {_validation_cache}")
    except Exception as e:
        print(f"Validation error: {e}")
    finally:
        _validation_loading = False


def invalidate_validation_cache():
    global _validation_cache
    _validation_cache = None


def clean_record(r):
    return {
        k: (None if isinstance(v, float) and math.isnan(v) else v) for k, v in r.items()
    }


def map_level(val):
    if pd.isna(val) if not isinstance(val, str) else not val:
        return None
    v = str(val).lower()
    if "independent" in v:
        return "Independent"
    if "instructional" in v:
        return "Instructional"
    if "frustration" in v:
        return "Frustration"
    return None


def parse_json_list(val):
    """Safely parse a value that may be a list, a JSON string, or empty."""
    if isinstance(val, list):
        return val
    if isinstance(val, str) and val.strip():
        try:
            return json.loads(val)
        except Exception:
            return [val]
    return []


def get_unified_data(section=None):
    csv_records = []
    if not students_df.empty:
        csv_records = students_df.fillna("").to_dict("records")

    unified = {}
    for i, r in enumerate(csv_records):
        name = r.get("student_name", "")
        if (
            not name
            or (isinstance(name, float) and math.isnan(name))
            or str(name).strip().lower() in ("nan", "")
        ):
            r["student_name"] = str(r.get("student_id", f"Student_{i}"))
        sid = str(r.get("student_id", f"hist_{i}"))
        unified[sid] = r

    try:
        response = supabase.table("reading_diagnostics").select("*").execute()
        for record in response.data or []:
            sid = str(record.get("student_id", ""))
            record["source"] = (
                "engine-diagnosed" if not record.get("is_historical") else "historical"
            )
            # Use a unique key with created_at to avoid deduplication
            created = record.get("created_at", "")
            unique_key = f"{sid}_{created}" if created else f"{sid}_{id(record)}"
            unified[unique_key] = record
    except Exception as e:
        print(f"WARNING: Supabase query failed in get_unified_data(): {e}")
        print("Returning CSV data only (Supabase unavailable or query error)")

    all_records = list(unified.values())

    # CRITICAL FIX: This filters the data before sending to Dashboard
    if section and section.strip() != "":
        all_records = [r for r in all_records if str(r.get("section")) == str(section)]

    return all_records


def get_class_statistics(section=None, unified=None):
    if unified is None:
        unified = get_unified_data(section)
    if not unified:
        return {
            "total_students": 0,
            "independent": 0,
            "instructional": 0,
            "frustration": 0,
            "avg_word_reading": 0,
            "avg_comprehension": 0,
            "historical_count": 0,
            "live_count": 0,
        }
    df = pd.DataFrame(unified)
    df["reading_level_m"] = df["reading_level"].apply(map_level)
    levels = df["reading_level_m"].value_counts()
    return {
        "total_students": len(df),
        "independent": int(levels.get("Independent", 0)),
        "instructional": int(levels.get("Instructional", 0)),
        "frustration": int(levels.get("Frustration", 0)),
        "avg_word_reading": round(
            pd.to_numeric(df["word_reading_pct"], errors="coerce").mean() or 0, 2
        ),
        "avg_comprehension": round(
            pd.to_numeric(df["comprehension_pct"], errors="coerce").mean() or 0, 2
        ),
        "historical_count": int(len(df[df["source"] == "historical"])),
        "live_count": int(len(df[df["source"] == "engine-diagnosed"])),
    }


def get_competency_profile(section=None, unified=None):
    if unified is None:
        unified = get_unified_data(section)
    if not unified:
        return {"literal_comprehension": 0, "word_recognition": 0, "fluency": 0}
    df = pd.DataFrame(unified)
    comp_avg = pd.to_numeric(df["comprehension_pct"], errors="coerce").mean() or 0
    word_avg = pd.to_numeric(df["word_reading_pct"], errors="coerce").mean() or 0
    return {
        "literal_comprehension": round(comp_avg, 1),
        "word_recognition": round(word_avg, 1),
        "fluency": round(min(word_avg / 130 * 100, 100), 1),
    }


def calculate_validation_stats():
    if students_df.empty:
        return {"total": 0, "accuracy": 0}
    total, agreements = 0, 0
    for _, row in students_df.iterrows():
        original = str(row.get("source_label_mapped", "")).lower()
        if not any(
            x in original for x in ["independent", "instructional", "frustration"]
        ):
            continue
        total += 1
        eng = inference.full_diagnosis(
            {
                "word_reading_pct": float(row.get("word_reading_pct", 0)),
                "comprehension_pct": float(row.get("comprehension_pct", 0)),
                "reading_type": row.get("reading_type", "Oral"),
                "reading_behaviors": [],
            }
        )
        el = str(eng.get("reading_level", "")).lower()
        if (
            ("independent" in original and "independent" in el)
            or ("instructional" in original and "instructional" in el)
            or ("frustration" in original and "frustration" in el)
        ):
            agreements += 1
    return {
        "total": total,
        "accuracy": round(agreements / total * 100, 1) if total > 0 else 0,
    }


# Validation is computed in the background on first dashboard request.
# Do NOT block server startup with a synchronous call here.


def get_recent_assessments(limit=5, section=None):
    try:
        # We query the database for live (is_historical=False) records
        query = (
            supabase.table("reading_diagnostics").select("*").eq("is_historical", False)
        )

        if section and section.strip() != "":
            query = query.eq("section", section)

        response = query.order("created_at", desc=True).limit(limit).execute()

        # Clean the records (handle NaNs and ensure student_id has a value)
        data = []
        for r in response.data or []:
            # Fallback if student_name is empty
            if not r.get("student_name"):
                r["student_name"] = r.get("student_id", "Unknown")
            data.append(r)

        return response.data or []
    except Exception as e:
        print(f"Error in get_recent_assessments: {e}")
        return []


def map_level(val):
    if not val or pd.isna(val):
        return "Frustration"  # Safety default
    v = str(val).strip().capitalize()
    if v in ["Independent", "Instructional", "Frustration"]:
        return v
    return "Frustration"


# ── Routes ────────────────────────────────────────────────────────────────────


@app.route("/")
def index():
    return send_from_directory(app_dir, "login.html")


@app.route("/favicon.ico")
def favicon():
    return "", 204


@app.route("/api/logout", methods=["POST"])
def logout():
    # JWT is stateless; invalidation is handled client-side.
    # This endpoint exists so the JS fetch doesn't 404.
    return jsonify({"success": True})


@app.route("/api/login", methods=["POST"])
def login():
    data = request.get_json()
    res = (
        supabase.table("users")
        .select("*")
        .eq("username", data.get("username"))
        .execute()
    )
    if not res.data or not verify_password(
        data.get("password"), res.data[0]["password_hash"]
    ):
        return jsonify({"error": "Invalid credentials"}), 401
    user = res.data[0]
    token = generate_token(user["id"], user["role"], user["username"])
    return jsonify(
        {"token": token, "user": {"username": user["username"], "role": user["role"]}}
    )


@app.route("/api/register", methods=["POST"])
def register():
    data = request.get_json()
    username = data.get("username")
    email = data.get("email")
    password = data.get("password")
    role = data.get("role", "teacher")
    first_name = data.get("first_name", "")
    last_name = data.get("last_name", "")

    if not username or not email or not password:
        return jsonify({"error": "Username, email, and password are required"}), 400

    existing = supabase.table("users").select("*").eq("username", username).execute()
    if existing.data:
        return jsonify({"error": "Username already exists"}), 400

    password_hash = hash_password(password)
    new_user = {
        "username": username,
        "email": email,
        "password_hash": password_hash,
        "role": role,
        "first_name": first_name,
        "last_name": last_name,
    }

    result = supabase.table("users").insert(new_user).execute()
    if result.data:
        return jsonify({"success": True, "user": {"username": username, "role": role}})
    return jsonify({"error": "Failed to create user"}), 500


@app.route("/api/assess", methods=["POST"])
@login_required
def assess():
    try:
        data = request.get_json()
        print(f"Assess request data: {data}")
        save = request.args.get("save", "false").lower() == "true"
        diagnosis = inference.full_diagnosis(data)
        print(f"Diagnosis result: {diagnosis}")

        if save:
            user = request.current_user
            print(f"DATA RECEIVED FOR SAVE: vocab_score={data.get('vocab_score')}, literal_score={data.get('literal_score')}, infer_score={data.get('infer_score')}, main_idea_score={data.get('main_idea_score')}")
            record = {
                "student_id": data.get("student_name"),
                "student_name": data.get("student_name"),
                "section": data.get("section"),
                "reading_type": data.get("reading_type") or "Oral",
                "word_reading_pct": float(diagnosis["word_reading_pct"]),
                "comprehension_pct": float(diagnosis["comprehension_pct"]),
                "gst_score": int(data.get("gst_score", 0)),
                "vocab_score": int(data.get("vocab_score", 0)),
                "literal_score": int(data.get("literal_score", 0)),
                "infer_score": int(data.get("infer_score", 0)),
                "main_idea_score": int(data.get("main_idea_score", 0)),
                "speed_wpm": int(data.get("speed_wpm", 0)),
                "reading_level": diagnosis["reading_level"],
                "action_plan": list(diagnosis.get("all_recommendations", [])),
                "explanation": list(diagnosis.get("explanation", [])),
                "teacher_comments": data.get("teacher_comments"),
                "reading_behaviors": list(data.get("reading_behaviors") or []),
                "logged_by_user_id": str(user.get("sub")),
                "logged_by_username": user.get("username"),
                "is_historical": False,
            }
            print(f"Inserting record: {record}")
            supabase.table("reading_diagnostics").insert(record).execute()

        return jsonify({"success": True, "diagnosis": diagnosis, "saved": save})
    except Exception as e:
        import traceback

        print(f"Save Error: {e}")
        print(traceback.format_exc())
        error_msg = str(e)
        return jsonify({"success": False, "error": error_msg}), 400


@app.route("/api/results", methods=["GET"])
@login_required
def get_results():
    section = request.args.get("section")
    source = request.args.get("source")
    user = request.current_user
    is_admin = user.get("role") == "admin"

    try:
        unified = get_unified_data(section)
    except Exception as e:
        import traceback
        print(f"Error in get_results get_unified_data: {e}")
        print(traceback.format_exc())
        unified = {}
    if not unified:
        return jsonify({"results": [], "summary": {}})

    try:
        df = pd.DataFrame(unified)
    except Exception as e:
        import traceback
        print(f"Error creating DataFrame: {e}")
        print(traceback.format_exc())
        return jsonify({"results": [], "summary": {}})

    results = []
    for _, row in df.iterrows():
        try:
            src = str(row.get("source", "historical"))

            if source and src != source:
                continue

            if not is_admin and src == "engine-diagnosed":
                row_user_id = row.get("logged_by_user_id")
                if str(row_user_id) != str(user.get("sub")):
                    continue

            def safe_int(val, default=0):
                if val is None or pd.isna(val):
                    return default
                try:
                    return int(float(val))
                except (ValueError, TypeError):
                    return default

            def safe_float(val, default=0.0):
                if val is None or pd.isna(val):
                    return default
                try:
                    return float(val)
                except (ValueError, TypeError):
                    return default

            word_pct = safe_float(row.get("word_reading_pct"), 0)
            comp_pct = safe_float(row.get("comprehension_pct"), 0)
            gst = safe_int(row.get("gst_score"), 0)
            level = map_level(row.get("reading_level")) or "Unknown"
            r_type = str(row.get("reading_type", "Oral"))

            engine_explanation = inference.generate_explanation(
                {"reading_level": level}, round(word_pct, 1), round(comp_pct, 1), r_type
            )

            raw_details = row.get("explanation") or row.get("diagnosis_details")
            explanation_to_show = engine_explanation

            if raw_details:
                if isinstance(raw_details, str) and raw_details.strip():
                    try:
                        explanation_to_show = json.loads(raw_details)
                    except Exception:
                        explanation_to_show = [raw_details]
                elif isinstance(raw_details, list):
                    explanation_to_show = raw_details

            action_plan_raw = row.get("action_plan")
            action_plan_parsed = []
            if action_plan_raw:
                if isinstance(action_plan_raw, str):
                    try:
                        action_plan_parsed = json.loads(action_plan_raw)
                    except Exception:
                        action_plan_parsed = [action_plan_raw]
                elif isinstance(action_plan_raw, list):
                    action_plan_parsed = action_plan_raw

            def _safe_name(r):
                for key in ("student_name", "student_id"):
                    val = r.get(key)
                    if (
                        val
                        and not (isinstance(val, float) and math.isnan(val))
                        and str(val).strip().lower() not in ("nan", "none", "")
                    ):
                        return str(val).strip()
                return "Unknown"

            record = {
                "student_id": _safe_name(row),
                "section": str(row.get("section", "Unknown")),
                "gst_score": gst,
                "vocab_score": safe_int(row.get("vocab_score")),
                "literal_score": safe_int(row.get("literal_score")),
                "infer_score": safe_int(row.get("infer_score")),
                "main_idea_score": safe_int(row.get("main_idea_score")),
                "word_reading_pct": round(word_pct, 1),
                "comprehension_pct": round(comp_pct, 1),
                "reading_level": level,
                "reading_type": r_type if r_type else "—",
                "teacher_comments": row.get(
                    "teacher_comments", "No observations recorded."
                ),
                "speed_wpm": safe_int(row.get("speed_wpm")),
                "engine_recommendation": str(row.get("engine_recommendation", "")),
                "action_plan": action_plan_parsed,
                "explanation": explanation_to_show,
                "source": src,
                "created_at": str(row.get("created_at", "")),
                "miscue_substitutions": safe_int(row.get("miscue_substitutions")),
                "miscue_omissions": safe_int(row.get("miscue_omissions")),
                "miscue_insertions": safe_int(row.get("miscue_insertions")),
                "miscue_repetitions": safe_int(row.get("miscue_repetitions")),
                "miscue_self_corrections": safe_int(row.get("miscue_self_corrections")),
                "miscue_mispronunciations": safe_int(row.get("miscue_mispronunciations")),
                "miscue_transpositions": safe_int(row.get("miscue_transpositions")),
                "miscue_reversals": safe_int(row.get("miscue_reversals")),
                "reading_behaviors": row.get("reading_behaviors", []),
            }
            print(f"DEBUG RESULT RECORD: vocab={record.get('vocab_score')}, literal={record.get('literal_score')}, infer={record.get('infer_score')}, main_idea={record.get('main_idea_score')}")

            if is_admin:
                record["logged_by"] = str(row.get("logged_by_username", "—") or "—")

            results.append(record)
        except Exception as e:
            print(f"Error processing row: {e}")
            continue

    df2 = pd.DataFrame(results) if results else pd.DataFrame()
    summary = {}
    if not df2.empty:
        lv = df2["reading_level"].value_counts()
        summary = {
            "total": len(df2),
            "independent": int(lv.get("Independent", 0)),
            "instructional": int(lv.get("Instructional", 0)),
            "frustration": int(lv.get("Frustration", 0)),
            "avg_word": round(df2["word_reading_pct"].mean(), 1),
            "avg_comp": round(df2["comprehension_pct"].mean(), 1),
        }

    return jsonify(
        {
            "results": [clean_record(r) for r in results],
            "summary": summary,
            "is_admin": is_admin,
            "debug_count": len(results),
        }
    )


@app.route("/api/dashboard", methods=["GET"])
@login_required
def dashboard():
    section = request.args.get("section")
    user = request.current_user

    # Check role: If not admin, we only want THIS teacher's data for the 'Recent' list
    user_id_filter = str(user.get("sub")) if user.get("role") != "admin" else None

    # If a teacher is logged in, they should only see their own "Recent" students
    # If Admin is logged in, they see all "Recent" students
    try:
        unified = get_unified_data(section)
    except Exception as e:
        print(f"Error in get_unified_data: {e}")
        unified = {}

    validation = get_cached_validation()

    recent = get_recent_assessments(5, section)
    if user.get("role") != "admin":
        user_id = str(user.get("sub"))
        recent = [r for r in recent if str(r.get("logged_by_user_id")) == user_id]

    return jsonify(
        {
            "stats": get_class_statistics(section, unified),
            "competencies": get_competency_profile(section, unified),
            "validation": validation,
            "recent_assessments": recent,
        }
    )


@app.route("/api/section-profile", methods=["GET"])
@login_required
def section_profile():
    section = request.args.get("section")
    unified = get_unified_data(section)
    if not unified:
        return jsonify({"error": "No data for this section. Please select a valid section with existing records."}), 404

    df = pd.DataFrame(unified)
    if df.empty:
        return jsonify({"error": "No records found for this section."}), 404
        
    total = len(df)

    # 1. Calculate the Distribution
    df["reading_level"] = df["reading_level"].fillna("Unknown")
    df["level_m"] = df["reading_level"].apply(map_level)
    counts = df["level_m"].value_counts()

    fru_count = int(counts.get("Frustration", 0))
    ins_count = int(counts.get("Instructional", 0))
    ind_count = int(counts.get("Independent", 0))

    fru_pct = (fru_count / total) * 100
    ins_pct = (ins_count / total) * 100

    # 2. COLLECTIVE RECOMMENDATION ENGINE
    # This logic is based on the "Tiered Intervention" model in the Phil-IRI Manual
    if fru_pct > 50:
        title = "Tier 3: Intensive Whole-Class Remediation"
        recos = [
            "CRITICAL: More than half the class is at Frustration level. Use 'High-Interest, Low-Vocabulary' materials for all subjects.",
            "Implement a 'Buddy Reading' system pairing this section with a higher grade level.",
            "Devote the first 15 minutes of every lesson to 'Phonemic Awareness' drills.",
            "Reduce the complexity of classroom assessments to focus on Literal Comprehension first.",
        ]
    elif (fru_pct + ins_pct) > 60:
        title = "Tier 2: Guided Group Instruction"
        recos = [
            "The majority of the class needs teacher support. Use 'Small Group Instruction' targeting specific miscue types.",
            "Introduce 'Graphic Organizers' for every reading passage to help map story structures.",
            "Conduct 'Echo Reading' sessions where the teacher models prosody and students repeat.",
            "Focus on 'Vocabulary Mapping' before introducing new texts.",
        ]
    else:
        title = "Tier 1: Enrichment and Independent Reading"
        recos = [
            "The class shows strong performance. Implement 'Literature Circles' to encourage peer discussion.",
            "Allow for 'Self-Selected Reading' periods where students choose their own texts.",
            "Introduce 'Critical Thinking' tasks like writing alternative endings to stories.",
            "Maintain a 'Reading Log' to track independent reading progress.",
        ]

    return jsonify(
        {
            "section": section,
            "total": total,
            "summary_title": title,
            "distribution": {
                "Independent": ind_count,
                "Instructional": ins_count,
                "Frustration": fru_count,
            },
            "avg_word_reading": round(pd.to_numeric(df["word_reading_pct"], errors='coerce').mean(), 1) if len(df) > 0 else 0,
            "avg_comprehension": round(
                pd.to_numeric(df["comprehension_pct"], errors='coerce').mean(), 1
            ) if len(df) > 0 else 0,
            "collective_recommendations": recos,
            "miscue_totals": {
                "substitutions": int(pd.to_numeric(df.get("miscue_substitutions", pd.Series([0])), errors='coerce').fillna(0).sum()),
                "omissions": int(pd.to_numeric(df.get("miscue_omissions", pd.Series([0])), errors='coerce').fillna(0).sum()),
                "insertions": int(pd.to_numeric(df.get("miscue_insertions", pd.Series([0])), errors='coerce').fillna(0).sum()),
                "repetitions": int(pd.to_numeric(df.get("miscue_repetitions", pd.Series([0])), errors='coerce').fillna(0).sum()),
                "self_corrections": int(pd.to_numeric(df.get("miscue_self_corrections", pd.Series([0])), errors='coerce').fillna(0).sum()),
                "mispronunciations": int(pd.to_numeric(df.get("miscue_mispronunciations", pd.Series([0])), errors='coerce').fillna(0).sum()),
                "transpositions": int(pd.to_numeric(df.get("miscue_transpositions", pd.Series([0])), errors='coerce').fillna(0).sum()),
                "reversals": int(pd.to_numeric(df.get("miscue_reversals", pd.Series([0])), errors='coerce').fillna(0).sum()),
            },
            "behavior_counts": {
                "word_by_word": int(df["reading_behaviors"].apply(lambda x: "word_by_word" in str(x) if isinstance(x, (list, str)) else False).sum()) if "reading_behaviors" in df.columns else 0,
                "finger_pointing": int(df["reading_behaviors"].apply(lambda x: "finger_pointing" in str(x) if isinstance(x, (list, str)) else False).sum()) if "reading_behaviors" in df.columns else 0,
                "monotonous": int(df["reading_behaviors"].apply(lambda x: "monotonous" in str(x) if isinstance(x, (list, str)) else False).sum()) if "reading_behaviors" in df.columns else 0,
                "disregards_punctuation": int(df["reading_behaviors"].apply(lambda x: "disregards_punctuation" in str(x) if isinstance(x, (list, str)) else False).sum()) if "reading_behaviors" in df.columns else 0,
                "inaudible": int(df["reading_behaviors"].apply(lambda x: "inaudible" in str(x) if isinstance(x, (list, str)) else False).sum()) if "reading_behaviors" in df.columns else 0,
                "tension": int(df["reading_behaviors"].apply(lambda x: "tension" in str(x) if isinstance(x, (list, str)) else False).sum()) if "reading_behaviors" in df.columns else 0,
                "repetition": int(df["reading_behaviors"].apply(lambda x: "repetition" in str(x) if isinstance(x, (list, str)) else False).sum()) if "reading_behaviors" in df.columns else 0,
                "self_correction": int(df["reading_behaviors"].apply(lambda x: "self_correction" in str(x) if isinstance(x, (list, str)) else False).sum()) if "reading_behaviors" in df.columns else 0,
            },
        }
    )


@app.route("/api/users", methods=["GET"])
@role_required("admin")
def get_users():
    try:
        result = (
            supabase.table("users")
            .select("username, email, role, first_name, last_name, created_at")
            .execute()
        )
        return jsonify({"users": result.data or []})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/sections", methods=["GET"])
@login_required
def get_sections():
    sections = (
        students_df["section"].dropna().unique().tolist()
        if not students_df.empty
        else []
    )
    try:
        res = supabase.table("reading_diagnostics").select("section").execute()
        sections = sorted(
            list(set(sections + [r["section"] for r in res.data if r.get("section")]))
        )
    except Exception:
        pass
    return jsonify({"sections": sections})
if __name__ == "__main__":
    app.run(debug=False, host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))