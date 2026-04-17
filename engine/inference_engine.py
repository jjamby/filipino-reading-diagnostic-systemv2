import json
from typing import Dict, List


class PhilIRIEngine:
    def __init__(self, db):
        self.db = db
        self.rules = []
        self._recs = {}
        self.refresh_cache()

    def refresh_cache(self):
        """Load rules and recommendations from DB into memory."""
        try:
            # Load rules sorted by priority (Frustration Priority 10 first)
            rule_res = self.db.table("inference_rules").select("*").order("priority", desc=True).execute()
            self._rules = rule_res.data or []
            
            # Load recommendations
            rec_res = self.db.table("diagnostic_recommendations").select("*").execute()
            for row in (rec_res.data or []):
                self._recs[row["recommendation_slug"]] = row
            print(f"Engine Ready: {len(self._rules)} rules loaded from Database.")
        except Exception as e:
            print(f"Engine Init Error: {e}")

    def generate_explanation(self, diag_dict, word_pct, comp_pct, reading_type):
        level = diag_dict.get('reading_level', 'Unknown')
        lines = [
            f"Mode: {reading_type} Reading",
            f"Word Recognition: {word_pct}% ({'Passing' if word_pct >= 90 else 'Below Target'})",
            f"Comprehension: {comp_pct}% ({'Passing' if comp_pct >= 59 else 'Below Target'})",
            f"Database Match: {level} Profile"
        ]
        return lines

    def _classify(self, word_pct: float, comp_pct: float, mode: str) -> str:
        """
        Phil-IRI 2018 — Definitive Classification Logic
        Rule 1 — SAFETY FIRST (checked first, no exceptions):
            Oral:   word_pct < 90  OR  comp_pct < 59  -> Frustration
            Silent: comp_pct < 59                      -> Frustration
        Rule 2 — GRACE RULE (Phil-IRI Table 8):
            Oral:   word_pct 90-96  AND  comp_pct >= 80  -> Independent
        Rule 3 — INDEPENDENT:
            Oral:   word_pct >= 97  AND  comp_pct >= 80  -> Independent
            Silent: comp_pct >= 80                       -> Independent
        Rule 4 — INSTRUCTIONAL (passed floor, not Independent):
            All remaining cases where floor was passed.
        """
        if mode == "Silent":
            if comp_pct >= 80:
                return "Independent"
            elif comp_pct >= 59:
                return "Instructional"
            else:
                return "Frustration"
        else:
            # Oral — safety floor first
            if word_pct < 90 or comp_pct < 59:
                return "Frustration"
            # Grace Rule: borderline word score elevated by high comprehension
            if 90 <= word_pct <= 96 and comp_pct >= 80:
                return "Independent"
            # Standard Independent
            if word_pct >= 97 and comp_pct >= 80:
                return "Independent"
            # Instructional (passed floor, not Independent)
            return "Instructional"

    def full_diagnosis(self, data: Dict) -> Dict:
        # 1. Prepare Inputs (Round to handle decimal precision in DB)
        word_pct = round(float(data.get("word_reading_pct", 0) or 0), 1)
        comp_pct = round(float(data.get("comprehension_pct", 0) or 0), 1)
        mode = data.get("reading_type", "Oral")
        behaviors = data.get("reading_behaviors", [])
        gst = int(data.get("gst_score", 0) or 0)

        # 2. MATCH AGAINST DATABASE RULES
        matched_rule = None
        for rule in self._rules:
            # Check if mode matches (Oral/Silent)
            if rule['criteria_type'] == mode:
                # Check if scores fall within the min/max ranges defined in SQL
                if (rule['min_word'] <= word_pct <= rule['max_word']) and \
                   (rule['min_comp'] <= comp_pct <= rule['max_comp']):
                    matched_rule = rule
                    break # Stop at first match (rules are sorted by priority)

        # Fallback if no rule matches (should not happen with a complete set)
        level = matched_rule['result_level'] if matched_rule else "Frustration"
        slug = matched_rule['recommendation_slug'] if matched_rule else "rec_frustration"

        # 3. GET RECOMMENDATIONS FROM DB
        rec_data = self._recs.get(slug, {"suggested_activities": []})
        base_activities = rec_data.get("suggested_activities", [])
        if isinstance(base_activities, str):
            try: base_activities = json.loads(base_activities)
            except: base_activities = [base_activities]
        
        all_recos = list(base_activities)

        # 4. INJECT DYNAMIC DRILLS (Based on Manual Form 4)
        drills = {
            "word_by_word": "Drill: Practice phrased reading using slash marks (/) to group words.",
            "finger_pointing": "Drill: Use a bookmark/guide-card to develop eye-tracking.",
            "monotonous": "Drill: Teacher-led 'Echo Reading' to model expression.",
            "disregards_punctuation": "Drill: 'Punctuation Theater' – exaggerated pauses at marks.",
            "repetition": "Drill: Repeated oral reading of familiar leveled passages."
        }
        for b in behaviors:
            if b in drills:
                all_recos.insert(0, drills[b])

        return {
            "reading_level": level,
            "recommendation_slug": slug,
            "all_recommendations": all_recos,
            "explanation": self.generate_explanation({"reading_level": level}, word_pct, comp_pct, mode),
            "comprehension_pct": comp_pct,
            "word_reading_pct": word_pct,
            "priority": "🔴 High" if level == "Frustration" else "🟠 Medium" if level == "Instructional" else "🟢 Low"
        }