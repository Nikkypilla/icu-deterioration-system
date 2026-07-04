import time
import random
import asyncio
from datetime import datetime, timedelta
from database import get_db_connection, save_telemetry, save_alert
from news2 import calculate_news2

# Global tick tracker to drive the dynamic deterioration animation for Bed 7
simulation_ticks = 0

def get_base_vitals(patient_id):
    """
    Returns standard baseline values for each patient.
    """
    baselines = {
        "bed_1": {"hr": 72, "spo2": 98, "rr": 14, "sbp": 120, "temp": 36.6, "gcs": 15, "sup_o2": False},
        "bed_2": {"hr": 68, "spo2": 99, "rr": 12, "sbp": 115, "temp": 36.8, "gcs": 15, "sup_o2": False},
        "bed_3": {"hr": 92, "spo2": 94, "rr": 21, "sbp": 105, "temp": 37.1, "gcs": 15, "sup_o2": False}, # Fluctuating Yellow
        "bed_4": {"hr": 78, "spo2": 97, "rr": 16, "sbp": 125, "temp": 36.5, "gcs": 15, "sup_o2": False},
        "bed_5": {"hr": 94, "spo2": 95, "rr": 19, "sbp": 98,  "temp": 38.3, "gcs": 15, "sup_o2": True},  # Fluctuating Yellow
        "bed_6": {"hr": 70, "spo2": 98, "rr": 15, "sbp": 118, "temp": 36.7, "gcs": 15, "sup_o2": False},
        "bed_7": {"hr": 75, "spo2": 98, "rr": 14, "sbp": 118, "temp": 36.8, "gcs": 15, "sup_o2": False}, # Sepsis spiral
        "bed_8": {"hr": 74, "spo2": 98, "rr": 13, "sbp": 122, "temp": 36.6, "gcs": 15, "sup_o2": False}, # N/A testing
    }
    return baselines.get(patient_id, baselines["bed_1"])

def generate_patient_vitals_realtime(patient_id, ticks):
    """
    Generates new vital signs for a given patient based on the time tick.
    """
    base = get_base_vitals(patient_id)
    
    if patient_id in ["bed_1", "bed_2", "bed_4", "bed_6"]:
        # Stable patients
        hr = int(base["hr"] + random.uniform(-3, 3))
        spo2 = min(100, int(base["spo2"] + random.uniform(-1, 1)))
        rr = int(base["rr"] + random.uniform(-1, 1))
        sbp = int(base["sbp"] + random.uniform(-4, 4))
        temp = round(base["temp"] + random.uniform(-0.2, 0.2), 1)
        gcs = base["gcs"]
        sup_o2 = base["sup_o2"]
        
    elif patient_id == "bed_3":
        # Fluctuating Yellow (HR/RR borderline)
        # NEWS2 should fluctuate around 4 - 6
        hr = int(92 + random.uniform(-4, 4))  # 91-110 is 1 pt, 51-90 is 0 pt
        spo2 = min(100, int(94 + random.uniform(-1, 1))) # 94-95 is 1 pt, >=96 is 0 pt
        rr = int(21 + random.choice([-1, 0, 1, 2])) # 21-24 is 2 pts, 12-20 is 0 pt
        sbp = int(106 + random.uniform(-3, 3)) # 101-110 is 1 pt
        temp = round(37.0 + random.uniform(-0.2, 0.2), 1)
        gcs = 15
        sup_o2 = False
        
    elif patient_id == "bed_5":
        # Fluctuating Yellow (Temp/BP borderline)
        # NEWS2 should fluctuate around 4 - 6
        hr = int(92 + random.uniform(-2, 2)) # 1 pt
        spo2 = min(100, int(95 + random.uniform(-1, 1))) # 0 or 1 pt
        rr = int(18 + random.uniform(-1, 2)) # 0 or 1 pt
        sbp = int(97 + random.uniform(-4, 4)) # <=90 is 3 pt, 91-100 is 2 pt, 101-110 is 1 pt
        temp = round(38.2 + random.uniform(-0.3, 0.3), 1) # 38.1-39.0 is 1 pt
        gcs = 15
        sup_o2 = True # 2 pts
        
    elif patient_id == "bed_7":
        # Bed 7 Sepsis spiral
        if ticks < 10:
            # Stage 1: Stable baseline
            hr = int(75 + random.uniform(-2, 2))
            spo2 = min(100, int(98 + random.uniform(-1, 1)))
            rr = int(14 + random.uniform(-1, 1))
            sbp = int(118 + random.uniform(-3, 3))
            temp = round(36.8 + random.uniform(-0.1, 0.1), 1)
            gcs = 15
            sup_o2 = False
        elif 10 <= ticks <= 30:
            # Stage 2: Steady deterioration over 20 steps (60s)
            factor = (ticks - 10) / 20.0
            hr = int(75 + factor * 40 + random.uniform(-2, 2))          # 75 -> 115 (+2 pts)
            spo2 = int(98 - factor * 11 + random.uniform(-0.5, 0.5))    # 98 -> 87 (+3 pts)
            rr = int(14 + factor * 11 + random.uniform(-1, 1))          # 14 -> 25 (+3 pts)
            sbp = int(118 - factor * 33 + random.uniform(-2, 2))        # 118 -> 85 (+3 pts)
            temp = round(36.8 + factor * 1.7 + random.uniform(-0.1, 0.1), 1) # 36.8 -> 38.5 (+1 pt)
            gcs = 14 if ticks < 20 else 13                              # 15 -> 14 -> 13 (+3 pts)
            sup_o2 = True if ticks >= 18 else False                     # False -> True (+2 pts)
        else:
            # Stage 3: Critical Red state
            hr = int(115 + random.uniform(-4, 4))
            spo2 = max(80, int(86 + random.uniform(-2, 2)))
            rr = int(26 + random.uniform(-2, 2))
            sbp = int(84 + random.uniform(-4, 4))
            temp = round(38.6 + random.uniform(-0.2, 0.2), 1)
            gcs = 13
            sup_o2 = True
            
    elif patient_id == "bed_8":
        # Bed 8: Stable with occasional N/A sensor fields (15% chance per metric)
        hr = None if random.random() < 0.15 else int(base["hr"] + random.uniform(-3, 3))
        spo2 = None if random.random() < 0.15 else min(100, int(base["spo2"] + random.uniform(-1, 1)))
        rr = None if random.random() < 0.15 else int(base["rr"] + random.uniform(-1, 1))
        sbp = None if random.random() < 0.15 else int(base["sbp"] + random.uniform(-4, 4))
        temp = None if random.random() < 0.15 else round(base["temp"] + random.uniform(-0.2, 0.2), 1)
        gcs = None if random.random() < 0.15 else base["gcs"]
        sup_o2 = base["sup_o2"]
        
    return {
        "heart_rate": hr,
        "spo2": spo2,
        "respiratory_rate": rr,
        "systolic_bp": sbp,
        "temperature": temp,
        "gcs": gcs,
        "supplemental_oxygen": sup_o2
    }

def seed_historical_data():
    """
    Populates SQLite DB with 12 hours of historical telemetry (72 records per patient, 10 min intervals).
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Check if telemetry_history is already seeded
    cursor.execute("SELECT COUNT(*) FROM telemetry_history")
    count = cursor.fetchone()[0]
    if count > 0:
        conn.close()
        return
        
    print("Seeding database with 12 hours of historical patient vitals...")
    now = datetime.utcnow()
    
    # Seed 72 intervals (720 minutes = 12 hours, at 10-minute intervals)
    for p_idx in range(1, 9):
        pid = f"bed_{p_idx}"
        base = get_base_vitals(pid)
        
        for step in range(72):
            # Time offsets going back from 12 hours ago
            time_offset = timedelta(minutes=10 * (72 - step))
            timestamp = (now - time_offset).isoformat()
            
            # Generate vitals based on profile
            if pid in ["bed_1", "bed_2", "bed_4", "bed_6"]:
                # Normal stable
                hr = int(base["hr"] + random.uniform(-3, 3))
                spo2 = min(100, int(base["spo2"] + random.uniform(-1, 1)))
                rr = int(base["rr"] + random.uniform(-1, 1))
                sbp = int(base["sbp"] + random.uniform(-4, 4))
                temp = round(base["temp"] + random.uniform(-0.2, 0.2), 1)
                gcs = base["gcs"]
                sup_o2 = base["sup_o2"]
                
            elif pid == "bed_3":
                # Fluctuating Yellow
                hr = int(92 + random.uniform(-4, 4))
                spo2 = min(100, int(94 + random.uniform(-1, 1)))
                rr = int(21 + random.choice([-1, 0, 1, 2]))
                sbp = int(105 + random.uniform(-4, 4))
                temp = round(37.0 + random.uniform(-0.2, 0.2), 1)
                gcs = 15
                sup_o2 = False
                
            elif pid == "bed_5":
                # Fluctuating Yellow
                hr = int(91 + random.uniform(-2, 2))
                spo2 = min(100, int(95 + random.uniform(-1, 1)))
                rr = int(18 + random.uniform(-1, 2))
                sbp = int(98 + random.uniform(-4, 4))
                temp = round(38.3 + random.uniform(-0.3, 0.3), 1)
                gcs = 15
                sup_o2 = True
                
            elif pid == "bed_7":
                # Bed 7 Sepsis spiral:
                # Steps 0 to 55 (first ~9 hours): Stable baseline
                # Steps 56 to 72 (last ~3 hours): Progressive deterioration
                if step < 55:
                    hr = int(74 + random.uniform(-2, 2))
                    spo2 = min(100, int(98 + random.uniform(-1, 1)))
                    rr = int(13 + random.uniform(-1, 1))
                    sbp = int(119 + random.uniform(-3, 3))
                    temp = round(36.7 + random.uniform(-0.1, 0.1), 1)
                    gcs = 15
                    sup_o2 = False
                else:
                    factor = (step - 55) / (72.0 - 55.0)
                    hr = int(74 + factor * 41 + random.uniform(-2, 2))
                    spo2 = int(98 - factor * 11 + random.uniform(-0.5, 0.5))
                    rr = int(13 + factor * 12 + random.uniform(-1, 1))
                    sbp = int(119 - factor * 34 + random.uniform(-2, 2))
                    temp = round(36.7 + factor * 1.8 + random.uniform(-0.1, 0.1), 1)
                    gcs = 14 if step < 65 else 13
                    sup_o2 = True if step >= 62 else False
                    
            elif pid == "bed_8":
                # Bed 8: Stable with occasional N/A fields
                hr = None if random.random() < 0.1 else int(base["hr"] + random.uniform(-3, 3))
                spo2 = None if random.random() < 0.1 else min(100, int(base["spo2"] + random.uniform(-1, 1)))
                rr = None if random.random() < 0.1 else int(base["rr"] + random.uniform(-1, 1))
                sbp = None if random.random() < 0.1 else int(base["sbp"] + random.uniform(-4, 4))
                temp = None if random.random() < 0.1 else round(base["temp"] + random.uniform(-0.2, 0.2), 1)
                gcs = None if random.random() < 0.1 else base["gcs"]
                sup_o2 = base["sup_o2"]
            
            # Run calculations
            vitals_dict = {
                "heart_rate": hr, "spo2": spo2, "respiratory_rate": rr,
                "systolic_bp": sbp, "temperature": temp, "gcs": gcs,
                "supplemental_oxygen": sup_o2
            }
            res = calculate_news2(vitals_dict)
            
            cursor.execute("""
            INSERT INTO telemetry_history (patient_id, timestamp, heart_rate, spo2, respiratory_rate, systolic_bp, temperature, gcs, news2_score, risk_level)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (pid, timestamp, hr, spo2, rr, sbp, temp, gcs, res["score"], res["risk_level"]))
            
        # Seed alerts that historical data would trigger
        if pid == "bed_7":
            # Seed a historical sepsis alert for Bed 7 towards the end
            alert_time = (now - timedelta(minutes=60)).isoformat()
            cursor.execute("""
            INSERT INTO alerts (patient_id, timestamp, alert_type, severity, lead_time_snippet, is_acknowledged)
            VALUES (?, ?, ?, ?, ?, 0)
            """, (pid, alert_time, "Sepsis Warning", "RED", "High sepsis probability within 4 hours"))
            
        elif pid in ["bed_3", "bed_5"]:
            alert_time = (now - timedelta(minutes=180)).isoformat()
            cursor.execute("""
            INSERT INTO alerts (patient_id, timestamp, alert_type, severity, lead_time_snippet, is_acknowledged)
            VALUES (?, ?, ?, ?, ?, 0)
            """, (pid, alert_time, "Deterioration Warning", "YELLOW", "Borderline vitals: closely monitor"))
            
    conn.commit()
    conn.close()
    print("Database seeding completed.")

async def run_simulation_loop(on_update_callback=None):
    """
    Background simulation loop. Runs forever, updating vitals every 3 seconds.
    Calls `on_update_callback` with updated patient states.
    """
    global simulation_ticks
    print("Starting vital signs simulation thread...")
    await asyncio.to_thread(seed_historical_data)
    
    while True:
        try:
            # Generate new vitals for each bed
            for p_idx in range(1, 9):
                pid = f"bed_{p_idx}"
                vitals = generate_patient_vitals_realtime(pid, simulation_ticks)
                
                # Calculate NEWS2
                res = calculate_news2(vitals)
                
                # Save to database
                await asyncio.to_thread(
                    save_telemetry,
                    patient_id=pid,
                    hr=vitals["heart_rate"],
                    spo2=vitals["spo2"],
                    rr=vitals["respiratory_rate"],
                    sbp=vitals["systolic_bp"],
                    temp=vitals["temperature"],
                    gcs=vitals["gcs"],
                    news2_score=res["score"],
                    risk_level=res["risk_level"]
                )
                
                # Check for Alerts
                if res["risk_level"] == "RED":
                    # For Bed 7 (Sepsis spiral)
                    lead_time = "High sepsis probability within 4 hours" if pid == "bed_7" else "Critical NEWS2 score: immediate assessment required"
                    await asyncio.to_thread(save_alert, pid, "Sepsis Warning" if pid == "bed_7" else "Clinical Deterioration", "RED", lead_time)
                elif res["risk_level"] == "YELLOW":
                    lead_time = "Borderline deterioration risk: monitor closely"
                    await asyncio.to_thread(save_alert, pid, "Deterioration Warning", "YELLOW", lead_time)
            
            # Increment simulation counter
            simulation_ticks += 1
            
            # Fire update callback if registered
            if on_update_callback:
                await on_update_callback()
                
        except Exception as e:
            print(f"Error in simulation loop: {e}")
            
        # Sleep for 3 seconds
        await asyncio.sleep(3)
