def parse_to_numeric(val):
    """Safely parse input to float or int. Returns None if parsing fails."""
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return val
    try:
        cleaned = str(val).strip().replace("N/A", "").replace("na", "")
        if not cleaned:
            return None
        if "." in cleaned:
            return float(cleaned)
        return int(cleaned)
    except ValueError:
        return None

def get_respiratory_rate_score(rr):
    val = parse_to_numeric(rr)
    if val is None:
        return 0, True  # 0 points, missing
    if val <= 8:
        return 3, False
    elif 9 <= val <= 11:
        return 1, False
    elif 12 <= val <= 20:
        return 0, False
    elif 21 <= val <= 24:
        return 2, False
    else:  # >= 25
        return 3, False

def get_spo2_score(spo2):
    val = parse_to_numeric(spo2)
    if val is None:
        return 0, True
    if val <= 91:
        return 3, False
    elif 92 <= val <= 93:
        return 2, False
    elif 94 <= val <= 95:
        return 1, False
    else:  # >= 96
        return 0, False

def get_supplemental_oxygen_score(sup_o2):
    # sup_o2 could be boolean, int (0/1), or string "Air"/"Oxygen"
    if sup_o2 is None:
        return 0, True
    
    if isinstance(sup_o2, str):
        cleaned = sup_o2.strip().lower()
        if cleaned in ["oxygen", "supp", "supplemental", "yes", "true", "1"]:
            return 2, False
        return 0, False
    elif isinstance(sup_o2, bool):
        return 2 if sup_o2 else 0, False
    elif isinstance(sup_o2, (int, float)):
        return 2 if sup_o2 > 0 else 0, False
    return 0, False

def get_systolic_bp_score(sbp):
    val = parse_to_numeric(sbp)
    if val is None:
        return 0, True
    if val <= 90:
        return 3, False
    elif 91 <= val <= 100:
        return 2, False
    elif 101 <= val <= 110:
        return 1, False
    elif 111 <= val <= 219:
        return 0, False
    else:  # >= 220
        return 3, False

def get_heart_rate_score(hr):
    val = parse_to_numeric(hr)
    if val is None:
        return 0, True
    if val <= 40:
        return 3, False
    elif 41 <= val <= 50:
        return 1, False
    elif 51 <= val <= 90:
        return 0, False
    elif 91 <= val <= 110:
        return 1, False
    elif 111 <= val <= 130:
        return 2, False
    else:  # >= 131
        return 3, False

def get_temperature_score(temp):
    val = parse_to_numeric(temp)
    if val is None:
        return 0, True
    if val <= 35.0:
        return 3, False
    elif 35.1 <= val <= 36.0:
        return 1, False
    elif 36.1 <= val <= 38.0:
        return 0, False
    elif 38.1 <= val <= 39.0:
        return 1, False
    else:  # >= 39.1
        return 3, False

def get_gcs_score(gcs):
    # GCS: 15 is normal (Alert = 0 pts). <=14 is abnormal (Confused/V/P/U = 3 pts)
    val = parse_to_numeric(gcs)
    if val is None:
        return 0, True
    if val >= 15:
        return 0, False
    return 3, False

def calculate_news2(vitals):
    """
    Computes NEWS2 score.
    vitals dict keys:
      - heart_rate
      - spo2
      - respiratory_rate
      - systolic_bp
      - temperature
      - gcs
      - supplemental_oxygen (optional, default False)
    
    Returns:
      dict: {
        "score": int,
        "risk_level": "GREEN" | "YELLOW" | "RED",
        "breakdown": dict of individual parameter scores,
        "missing_fields": list of fields that had N/A
      }
    """
    breakdown = {}
    missing_fields = []
    
    rr_score, rr_missing = get_respiratory_rate_score(vitals.get("respiratory_rate"))
    breakdown["respiratory_rate"] = rr_score
    if rr_missing:
        missing_fields.append("respiratory_rate")
        
    spo2_score, spo2_missing = get_spo2_score(vitals.get("spo2"))
    breakdown["spo2"] = spo2_score
    if spo2_missing:
        missing_fields.append("spo2")
        
    sup_o2_score, sup_o2_missing = get_supplemental_oxygen_score(vitals.get("supplemental_oxygen", False))
    breakdown["supplemental_oxygen"] = sup_o2_score
    if sup_o2_missing:
        missing_fields.append("supplemental_oxygen")
        
    sbp_score, sbp_missing = get_systolic_bp_score(vitals.get("systolic_bp"))
    breakdown["systolic_bp"] = sbp_score
    if sbp_missing:
        missing_fields.append("systolic_bp")
        
    hr_score, hr_missing = get_heart_rate_score(vitals.get("heart_rate"))
    breakdown["heart_rate"] = hr_score
    if hr_missing:
        missing_fields.append("heart_rate")
        
    temp_score, temp_missing = get_temperature_score(vitals.get("temperature"))
    breakdown["temperature"] = temp_score
    if temp_missing:
        missing_fields.append("temperature")
        
    gcs_score, gcs_missing = get_gcs_score(vitals.get("gcs"))
    breakdown["gcs"] = gcs_score
    if gcs_missing:
        missing_fields.append("gcs")
        
    # Total score is sum of component scores
    total_score = sum(breakdown.values())
    
    # Risk Level Determination:
    # Red: Total >= 7
    # Yellow: Total 5-6, OR any single parameter score is 3
    # Green: Total 0-4 and no single parameter score is 3
    has_single_three = any(score == 3 for score in breakdown.values())
    
    if total_score >= 7:
        risk_level = "RED"
    elif total_score >= 5 or has_single_three:
        risk_level = "YELLOW"
    else:
        risk_level = "GREEN"
        
    return {
        "score": total_score,
        "risk_level": risk_level,
        "breakdown": breakdown,
        "missing_fields": missing_fields
    }
