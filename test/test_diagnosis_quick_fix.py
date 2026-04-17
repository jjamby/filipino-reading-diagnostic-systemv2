"""
Test cases for Phil-IRI diagnosis logic (Quick Fix)
Tests the combined_profile configuration against actual percentages

Legend:
- ✅ PASS = Result matches expected diagnosis
- ❌ FAIL = Result does not match expected diagnosis
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine.inference_engine import PhilIRIEngine
from engine.db import get_client

db = get_client()
engine = PhilIRIEngine(db)

# Test Case Set 1: Expected INDEPENDENT (Both metrics ≥ thresholds)
# Word: 97-100%, Comprehension: 80-100%
test_cases_independent = [
    {"name": "Perfect", "word": 100, "comp": 100, "expected": "Independent"},
    {"name": "Independent Min-Min", "word": 97, "comp": 80, "expected": "Independent"},
    {"name": "High Word, High Comp", "word": 99, "comp": 90, "expected": "Independent"},
    {"name": "Boundary: Word=97, Comp=80", "word": 97, "comp": 80, "expected": "Independent"},
]

# Test Case Set 2: Expected INSTRUCTIONAL (Various combinations)
# Word: 90-96%, Comprehension: 59-79% 
# OR Word: 97-100%, Comprehension: 59-79%
# OR Word: 90-96%, Comprehension: 80-100%
test_cases_instructional = [
    {"name": "Both Instructional Range", "word": 90, "comp": 59, "expected": "Instructional"},
    {"name": "Both Instructional Range (Mid)", "word": 93, "comp": 70, "expected": "Instructional"},
    {"name": "Both Instructional Range (High)", "word": 96, "comp": 79, "expected": "Instructional"},
    {"name": "Word Independent, Comp Instructional", "word": 97, "comp": 70, "expected": "Instructional"},
    {"name": "Word Instructional, Comp Independent", "word": 90, "comp": 80, "expected": "Instructional"},
    {"name": "Boundary: Word=90, Comp=59", "word": 90, "comp": 59, "expected": "Instructional"},
    {"name": "Boundary: Word=96, Comp=79", "word": 96, "comp": 79, "expected": "Instructional"},
]

# Test Case Set 3: Expected FRUSTRATION
# Word: 0-89% (any) OR Comprehension: 0-58% (any)
test_cases_frustration = [
    {"name": "Both Frustration", "word": 50, "comp": 40, "expected": "Frustration"},
    {"name": "Low Word, High Comp", "word": 85, "comp": 95, "expected": "Frustration"},
    {"name": "High Word, Low Comp", "word": 99, "comp": 50, "expected": "Frustration"},
    {"name": "Word Frustration, Comp Instructional", "word": 87, "comp": 70, "expected": "Frustration"},
    {"name": "Word Independent, Comp Frustration", "word": 97, "comp": 45, "expected": "Frustration"},
    {"name": "Boundary: Word=89, Comp=100", "word": 89, "comp": 100, "expected": "Frustration"},
    {"name": "Boundary: Word=100, Comp=58", "word": 100, "comp": 58, "expected": "Frustration"},
    {"name": "Zero Scores", "word": 0, "comp": 0, "expected": "Frustration"},
]

# Test Case Set 4: Real Student Scenarios
test_cases_real_students = [
    {"name": "Student A (Original Screenshot)", "word": 90, "comp": 65, "expected": "Instructional"},
    {"name": "Struggling Learner", "word": 75, "comp": 55, "expected": "Frustration"},
    {"name": "Advanced Reader", "word": 98, "comp": 85, "expected": "Independent"},
    {"name": "Fluent but Struggling Comprehension", "word": 92, "comp": 50, "expected": "Frustration"},
    {"name": "Good Comprehension, Poor Fluency", "word": 85, "comp": 75, "expected": "Frustration"},
    {"name": "Developing Instructional Level", "word": 91, "comp": 62, "expected": "Instructional"},
]

# Combined test suite
all_test_cases = [
    ("INDEPENDENT LEVEL", test_cases_independent),
    ("INSTRUCTIONAL LEVEL", test_cases_instructional),
    ("FRUSTRATION LEVEL", test_cases_frustration),
    ("REAL STUDENT SCENARIOS", test_cases_real_students),
]

# Run tests
def run_tests():
    total_tests = 0
    passed_tests = 0
    failed_tests = []

    for category, test_group in all_test_cases:
        print(f"\n{'='*70}")
        print(f"  {category}")
        print('='*70)
        
        for test in test_group:
            total_tests += 1
            result = engine.get_diagnosis_from_rules(test["word"], test["comp"])
            actual = result.get("reading_level")
            expected = test["expected"]
            
            status = "✅ PASS" if actual == expected else "❌ FAIL"
            print(f"\n{status} | {test['name']}")
            print(f"       Word: {test['word']:3.0f}%, Comp: {test['comp']:3.0f}%")
            print(f"       Expected: {expected:15} | Got: {actual}")
            
            if actual != expected:
                passed_tests += 0
                failed_tests.append({
                    "test": test['name'],
                    "word": test['word'],
                    "comp": test['comp'],
                    "expected": expected,
                    "actual": actual
                })
            else:
                passed_tests += 1
    
    # Summary
    print(f"\n{'='*70}")
    print(f"  TEST SUMMARY")
    print('='*70)
    print(f"Total Tests:  {total_tests}")
    print(f"Passed:       {passed_tests} ✅")
    print(f"Failed:       {len(failed_tests)} ❌")
    
    if failed_tests:
        print(f"\nFailed Tests:")
        for fail in failed_tests:
            print(f"  - {fail['test']}: Expected {fail['expected']}, got {fail['actual']}")
    
    return passed_tests == total_tests

if __name__ == "__main__":
    success = run_tests()
    exit(0 if success else 1)
