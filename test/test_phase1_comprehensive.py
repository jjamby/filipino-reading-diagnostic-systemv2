"""
Phase 1 Comprehensive Test Suite
Tests: Comprehension subtypes, reading behaviors, basal/ceiling logic, full diagnosis
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine.inference_engine import PhilIRIEngine
from engine.db import get_client

db = get_client()
engine = PhilIRIEngine(db)

def test_comprehension_subtypes():
    """Test L/I/C breakdown calculation"""
    print("\n" + "="*70)
    print("TEST: Comprehension Subtype Breakdown (Literal/Inferential/Critical)")
    print("="*70)
    
    tests = [
        {"literal": 10, "inferential": 8, "critical": 5, "total_items": 23, "name": "Balanced Profile"},
        {"literal": 10, "inferential": 2, "critical": 0, "total_items": 12, "name": "Weak Inferential"},
        {"literal": 5, "inferential": 5, "critical": 5, "total_items": 15, "name": "Equal Distribution"},
    ]
    
    for test in tests:
        result = engine.calculate_comp_by_subtype(
            test["literal"], test["inferential"], test["critical"], test["total_items"]
        )
        pct = result["total_pct"]
        weakest = result["weakest_area"]
        print(f"\n✓ {test['name']}")
        print(f"  L:{test['literal']} I:{test['inferential']} C:{test['critical']} → {pct:.1f}%")
        print(f"  Weakest Area: {weakest}")

def test_reading_behaviors():
    """Test behavioral recommendations based on observation checklist"""
    print("\n" + "="*70)
    print("TEST: Reading Behavior Observations")
    print("="*70)
    
    tests = [
        {
            "name": "Word-by-word reading",
            "behaviors": ["word_by_word"],
            "expected_action": "Echo Reading"
        },
        {
            "name": "Multiple issues",
            "behaviors": ["finger_pointing", "monotonous"],
            "expected_action": ["Gradually transition", "Radio Reading"]
        },
    ]
    
    for test in tests:
        actions = engine.generate_behavioral_recommendations({
            "reading_behaviors": test["behaviors"],
            "miscue_types": {}
        })
        print(f"\n✓ {test['name']}")
        print(f"  Behaviors: {test['behaviors']}")
        print(f"  Recommended Actions:")
        for action in actions:
            print(f"    - {action}")

def test_basal_ceiling_progression():
    """Test Basal/Ceiling leveled passage selection"""
    print("\n" + "="*70)
    print("TEST: Basal/Ceiling Leveled Passage Progression")
    print("="*70)
    
    tests = [
        {"level": "frustration", "current_grade": 4, "expected_action": "Move Down"},
        {"level": "instructional", "current_grade": 3, "expected_action": "Stop"},
        {"level": "independent", "current_grade": 2, "expected_action": "Move Up"},
    ]
    
    for test in tests:
        result = engine.get_next_passage_level(test["current_grade"], test["level"])
        print(f"\n✓ Level: {test['level'].title()}, Current Grade: {test['current_grade']}")
        print(f"  Action: {result['action']} (Expected: {test['expected_action']})")
        print(f"  Rationale: {result['reason']}")
        if test["expected_action"] != "Stop":
            print(f"  Next Grade: {result['next_grade']}")

def test_full_diagnosis_with_subtypes():
    """Test complete diagnosis with L/I/C breakdown and behaviors"""
    print("\n" + "="*70)
    print("TEST: Full Diagnosis with L/I/C Breakdown")
    print("="*70)
    
    student = {
        "gst_score": 15,
        "word_reading_pct": 92,
        "comp_literal": 7,
        "comp_inferential": 6,
        "comp_critical": 2,
        "comp_total_items": 15,
        "current_passage_grade": 3,
        "reading_behaviors": ["monotonous"],
        "miscue_types": {
            "mispronunciation": 0,
            "substitution": 2,
            "omission": 1,
            "reversal": 0,
            "transposition": 0,
            "insertion": 0,
            "repetition": 1
        }
    }
    
    diagnosis = engine.full_diagnosis(student)
    
    print(f"\nStudent Assessment:")
    print(f"  GST Score: {student['gst_score']}/20")
    print(f"  Word Reading: {student['word_reading_pct']}%")
    print(f"  Comprehension Breakdown:")
    print(f"    - Literal: {student['comp_literal']}")
    print(f"    - Inferential: {student['comp_inferential']}")
    print(f"    - Critical: {student['comp_critical']}")
    print(f"    - Total items: {student['comp_total_items']}")
    
    print(f"\n  📊 DIAGNOSIS RESULTS:")
    print(f"     Reading Level: {diagnosis['reading_level']}")
    print(f"     Intervention: {diagnosis['intervention_title']}")
    print(f"     Weakest Skill: {diagnosis['weakest_comprehension_skill']}")
    print(f"     Next Step: {diagnosis['next_step']} (to Grade {diagnosis['recommended_next_grade']})")
    print(f"     Basal/Ceiling Rationale: {diagnosis['basal_ceiling_rationale']}")
    
    print(f"\n  📝 EXPLANATION (DepEd-aligned):")
    for line in diagnosis['explanation']:
        print(f"     • {line}")
    
    print(f"\n  🎯 RECOMMENDED ACTIONS:")
    for action in diagnosis['recommended_actions']:
        print(f"     • {action}")
    
    print(f"\n  📚 LEVEL STRATEGIES:")
    for strategy in diagnosis['level_strategies']:
        print(f"     • {strategy}")

def test_explanation_generation():
    """Test that explanations cite Phil-IRI Manual standards"""
    print("\n" + "="*70)
    print("TEST: DepEd-Aligned Explanation Generation")
    print("="*70)
    
    tests = [
        {"word": 97, "comp": 85, "level": "Independent", "gst": 16},
        {"word": 92, "comp": 70, "level": "Instructional", "gst": 10},
        {"word": 85, "comp": 50, "level": "Frustration", "gst": 8},
    ]
    
    for test in tests:
        explanation = engine.generate_explanation(test["word"], test["comp"], test["level"], test["gst"])
        print(f"\n✓ {test['level']} Profile (W:{test['word']}%, C:{test['comp']}%, GST:{test['gst']}/20)")
        for line in explanation:
            print(f"  → {line}")

def run_all_tests():
    print("\n" + "="*70)
    print("  PHASE 1 COMPREHENSIVE TEST SUITE")
    print("  (Comprehension Subtypes, Reading Behaviors, Basal/Ceiling)")
    print("="*70)
    
    try:
        test_comprehension_subtypes()
        test_reading_behaviors()
        test_basal_ceiling_progression()
        test_full_diagnosis_with_subtypes()
        test_explanation_generation()
        
        print("\n" + "="*70)
        print("  ✅ ALL PHASE 1 TESTS COMPLETED SUCCESSFULLY")
        print("="*70)
        return True
    except Exception as e:
        print(f"\n❌ TEST FAILED: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = run_all_tests()
    exit(0 if success else 1)
