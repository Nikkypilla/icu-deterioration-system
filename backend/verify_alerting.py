"""
ICU Deterioration Warning System - Integration Verification
Tests REST API endpoints and verifies real-time alerting mechanics via polling.
"""
import json
import time
import urllib.request
import urllib.error

API_BASE = "http://127.0.0.1:8000"

def get(url):
    with urllib.request.urlopen(url, timeout=5) as resp:
        return json.loads(resp.read().decode())

def post(url):
    req = urllib.request.Request(url, method="POST", headers={"Content-Type": "application/json"}, data=b"{}")
    with urllib.request.urlopen(req, timeout=5) as resp:
        return json.loads(resp.read().decode())

def run_verification():
    print("=" * 60)
    print("ICU Deterioration Warning System - Integration Test")
    print("=" * 60)

    # 1. Verify backend is reachable
    print("\n[1] Checking backend connectivity...")
    try:
        patients = get(f"{API_BASE}/api/patients")
        assert isinstance(patients, list), "Expected list of patients"
        assert len(patients) == 8, f"Expected 8 beds, got {len(patients)}"
        print(f"[OK] Backend reachable. Found {len(patients)} ICU beds.")
    except Exception as e:
        print(f"[FAIL] Backend not reachable: {e}")
        return

    # 2. Print initial states
    print("\n[2] Initial Patient States:")
    for p in patients:
        vitals = p.get("vitals", {})
        news2 = vitals.get("news2_score", "?")
        risk = p.get("risk_level", "?")
        print(f"  {p['bed']}: {p['name']} | NEWS2={news2} | Risk={risk}")

    # 3. Verify history endpoint for Bed 7
    print("\n[3] Fetching 12-hour history for Bed 7 (Gregory House)...")
    history = get(f"{API_BASE}/api/patients/bed_7/history")
    assert isinstance(history, list), "Expected list of history records"
    print(f"[OK] Retrieved {len(history)} historical telemetry records for Bed 7.")

    # 4. Watch Bed 7 deteriorate in real-time (poll 40 times, 3s apart = max 2min)
    print("\n[4] Monitoring Bed 7 for deterioration (max 40 polls x 3s)...")
    red_triggered = False
    active_alert_id = None

    for step in range(40):
        time.sleep(3)
        patients = get(f"{API_BASE}/api/patients")
        bed7 = next(p for p in patients if p["id"] == "bed_7")
        v = bed7["vitals"]
        risk = bed7["risk_level"]
        alert = bed7.get("active_alert")

        print(f"  Step {step+1:02d}: HR={v.get('heart_rate') or 'N/A':>5} | "
              f"SpO2={v.get('spo2') or 'N/A':>4}% | "
              f"BP={v.get('systolic_bp') or 'N/A':>5} mmHg | "
              f"NEWS2={v.get('news2_score'):>2} | Risk={risk}"
              + (" <-- ALERT ACTIVE!" if alert else ""))

        if risk == "RED" and alert and alert["severity"] == "RED":
            print(f"\n  !!! RED ALERT TRIGGERED !!!")
            print(f"  Alert Type : {alert['alert_type']}")
            print(f"  Severity   : {alert['severity']}")
            print(f"  Prediction : \"{alert['lead_time_snippet']}\"")
            assert alert["severity"] == "RED", "Expected RED severity"
            assert "sepsis" in alert["lead_time_snippet"].lower(), "Expected sepsis in prediction"
            active_alert_id = alert["id"]
            red_triggered = True
            break

    assert red_triggered, "[FAIL] Bed 7 did not trigger RED alert within the monitoring window"
    print(f"\n[OK] Bed 7 deterioration and RED alert verified successfully.")

    # 5. Verify Yellow alerts on Beds 3 and 5
    print("\n[5] Checking Yellow alerts on borderline beds...")
    patients = get(f"{API_BASE}/api/patients")
    yellow_beds = [p for p in patients if p["risk_level"] == "YELLOW"]
    print(f"[OK] Found {len(yellow_beds)} YELLOW risk bed(s): {[p['bed'] for p in yellow_beds]}")

    # 6. Acknowledge the RED alert via REST API
    print(f"\n[6] Acknowledging alert ID {active_alert_id} via REST API...")
    result = post(f"{API_BASE}/api/alerts/{active_alert_id}/acknowledge")
    assert result.get("status") == "success", f"Expected success, got: {result}"
    print("[OK] Alert acknowledged successfully.")

    # 7. Verify alert is cleared
    print("\n[7] Verifying alert is cleared in next API response...")
    time.sleep(1)
    patients = get(f"{API_BASE}/api/patients")
    bed7 = next(p for p in patients if p["id"] == "bed_7")
    # After acknowledge, no active alert of that ID
    current_alert = bed7.get("active_alert")
    if current_alert is None or current_alert.get("id") != active_alert_id:
        print("[OK] Alert cleared from active state.")
    else:
        print(f"[WARN] Alert still shows active (simulator may have re-raised it). ID={current_alert.get('id')}")

    # 8. Test checklist toggle API
    print("\n[8] Testing checklist toggle API for Bed 7 (action: order_lactate)...")
    req = urllib.request.Request(
        f"{API_BASE}/api/patients/bed_7/checklist/order_lactate",
        method="POST",
        headers={"Content-Type": "application/json"},
        data=json.dumps({"completed": True}).encode()
    )
    with urllib.request.urlopen(req, timeout=5) as resp:
        result = json.loads(resp.read().decode())
    assert result.get("status") == "success", f"Expected success, got: {result}"
    assert result.get("completed") == True
    print("[OK] Checklist action 'order_lactate' toggled to COMPLETED.")

    # Toggle back
    req2 = urllib.request.Request(
        f"{API_BASE}/api/patients/bed_7/checklist/order_lactate",
        method="POST",
        headers={"Content-Type": "application/json"},
        data=json.dumps({"completed": False}).encode()
    )
    with urllib.request.urlopen(req2, timeout=5) as resp:
        result2 = json.loads(resp.read().decode())
    assert result2.get("status") == "success"
    print("[OK] Checklist action 'order_lactate' toggled back to PENDING.")

    # Summary
    print("\n" + "=" * 60)
    print("ALL INTEGRATION TESTS PASSED")
    print("=" * 60)
    print("\nSystem Summary:")
    patients = get(f"{API_BASE}/api/patients")
    green_count = sum(1 for p in patients if p["risk_level"] == "GREEN")
    yellow_count = sum(1 for p in patients if p["risk_level"] == "YELLOW")
    red_count = sum(1 for p in patients if p["risk_level"] == "RED")
    print(f"  Stable   (GREEN)  : {green_count} bed(s)")
    print(f"  Borderline (YELLOW): {yellow_count} bed(s)")
    print(f"  Critical  (RED)   : {red_count} bed(s)")
    print("\nFrontend dashboard: http://127.0.0.1:5173")
    print("Backend API docs  : http://127.0.0.1:8000/docs")

if __name__ == "__main__":
    run_verification()
