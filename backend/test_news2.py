from news2 import calculate_news2

def run_tests():
    print("Running NEWS2 engine tests...")

    # Case 1: Perfect Health (NEWS2 = 0, GREEN)
    vitals_1 = {
        "heart_rate": 70,
        "spo2": 98,
        "respiratory_rate": 15,
        "systolic_bp": 120,
        "temperature": 36.7,
        "gcs": 15,
        "supplemental_oxygen": False
    }
    res_1 = calculate_news2(vitals_1)
    assert res_1["score"] == 0, f"Expected 0, got {res_1['score']}"
    assert res_1["risk_level"] == "GREEN", f"Expected GREEN, got {res_1['risk_level']}"
    print("[OK] Case 1: Perfect health score passed.")

    # Case 2: Yellow Risk - Score = 5 (YELLOW)
    vitals_2 = {
        "heart_rate": 95,          # 1 pt
        "spo2": 95,                # 1 pt
        "respiratory_rate": 22,    # 2 pts
        "systolic_bp": 105,        # 1 pt
        "temperature": 36.5,       # 0 pts
        "gcs": 15,                 # 0 pts
        "supplemental_oxygen": False # 0 pts
    }
    res_2 = calculate_news2(vitals_2)
    assert res_2["score"] == 5, f"Expected 5, got {res_2['score']}"
    assert res_2["risk_level"] == "YELLOW", f"Expected YELLOW, got {res_2['risk_level']}"
    print("[OK] Case 2: Medium risk score 5 passed.")

    # Case 3: Yellow Risk - Single Parameter = 3 (YELLOW, but total score is 3)
    vitals_3 = {
        "heart_rate": 70,          # 0 pts
        "spo2": 98,                # 0 pts
        "respiratory_rate": 15,    # 0 pts
        "systolic_bp": 120,        # 0 pts
        "temperature": 34.5,       # 3 pts (severe hypothermia)
        "gcs": 15,                 # 0 pts
        "supplemental_oxygen": False # 0 pts
    }
    res_3 = calculate_news2(vitals_3)
    assert res_3["score"] == 3, f"Expected 3, got {res_3['score']}"
    assert res_3["risk_level"] == "YELLOW", f"Expected YELLOW (due to single 3), got {res_3['risk_level']}"
    print("[OK] Case 3: Single parameter score of 3 triggers Yellow passed.")

    # Case 4: Red Risk - Critical (RED)
    vitals_4 = {
        "heart_rate": 135,         # 3 pts
        "spo2": 88,                # 3 pts
        "respiratory_rate": 26,    # 3 pts
        "systolic_bp": 85,         # 3 pts
        "temperature": 38.5,       # 1 pt
        "gcs": 13,                 # 3 pts
        "supplemental_oxygen": True # 2 pts
    }
    res_4 = calculate_news2(vitals_4)
    assert res_4["score"] == 18, f"Expected 18, got {res_4['score']}"
    assert res_4["risk_level"] == "RED", f"Expected RED, got {res_4['risk_level']}"
    print("[OK] Case 4: Red risk critical score passed.")

    # Case 5: Missing Vitals (N/A Handling)
    vitals_5 = {
        "heart_rate": "N/A",       # Missing (should parse to None, contribute 0 pts)
        "spo2": 98,                # 0 pts
        "respiratory_rate": None,  # Missing (0 pts)
        "systolic_bp": 120,        # 0 pts
        "temperature": "36.8",     # 0 pts
        "gcs": 15,                 # 0 pts
        "supplemental_oxygen": False
    }
    res_5 = calculate_news2(vitals_5)
    assert res_5["score"] == 0, f"Expected 0, got {res_5['score']}"
    assert "heart_rate" in res_5["missing_fields"], "heart_rate should be marked missing"
    assert "respiratory_rate" in res_5["missing_fields"], "respiratory_rate should be marked missing"
    assert res_5["risk_level"] == "GREEN", "Expected GREEN"
    print("[OK] Case 5: Missing vitals gracefully handled and skipped passed.")

    print("\nAll NEWS2 engine tests passed successfully!")

if __name__ == "__main__":
    run_tests()
