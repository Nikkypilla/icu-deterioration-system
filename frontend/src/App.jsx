import React, { useState, useEffect, useRef, useMemo } from 'react';
import { 
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend
} from 'recharts';
import { 
  Activity, Shield, ShieldAlert, ShieldCheck, Volume2, VolumeX, Clock, 
  User, CheckSquare, Bell, Heart, RefreshCw, X, AlertOctagon, HelpCircle 
} from 'lucide-react';

const API_BASE = "http://localhost:8000";
const WS_BASE = "ws://localhost:8000";

// Checklist Definitions per Risk Level
const CHECKLIST_PROTOCOLS = {
  GREEN: [
    { id: "monitor_routine", text: "Routine monitoring (q12h vitals)" },
    { id: "review_meds", text: "Perform routine medication reconciliation" },
    { id: "verify_iv", text: "Assess IV access patency" }
  ],
  YELLOW: [
    { id: "increase_freq", text: "Increase vitals frequency to q1h-q2h" },
    { id: "review_oxygen", text: "Evaluate SpO2 scale and supplement needs" },
    { id: "draw_labs", text: "Order stat blood work (CBC, BMP, LFTs)" },
    { id: "notify_md", text: "Notify attending provider / resident" }
  ],
  RED: [
    { id: "order_lactate", text: "Order serial serum lactate levels", critical: true },
    { id: "increase_o2", text: "Increase supplemental O2 (target SpO2 94-98%)", critical: true },
    { id: "notify_rrt", text: "Notify Rapid Response Team (RRT) immediately", critical: true },
    { id: "blood_cultures", text: "Draw 2 sets of blood cultures (prior to antibiotics)", critical: true },
    { id: "iv_fluids", text: "Initiate IV crystalloid fluid bolus (30mL/kg)", critical: true },
    { id: "broad_antibiotics", text: "Administer empiric broad-spectrum antibiotics within 1 hour", critical: true }
  ]
};

export default function App() {
  const [patients, setPatients] = useState([]);
  const [selectedPatientId, setSelectedPatientId] = useState(null);
  const [historyData, setHistoryData] = useState([]);
  const [wsStatus, setWsStatus] = useState("Connecting...");
  const [isMuted, setIsMuted] = useState(false);
  const [activeTab, setActiveTab] = useState("checklist");
  const [showNotificationToast, setShowNotificationToast] = useState(null);
  
  const wsRef = useRef(null);
  const lastAlertIds = useRef({}); // Track seen alerts to trigger audio/toasts once

  // Find currently selected patient object
  const selectedPatient = useMemo(() => {
    return patients.find(p => p.id === selectedPatientId);
  }, [patients, selectedPatientId]);

  // Audio alarm synthesiser
  const triggerAudioAlarm = (severity) => {
    if (isMuted) return;
    try {
      const audioCtx = new (window.AudioContext || window.webkitAudioContext)();
      const osc = audioCtx.createOscillator();
      const gain = audioCtx.createGain();
      osc.connect(gain);
      gain.connect(audioCtx.destination);

      if (severity === "RED") {
        // High-pitched urgent double beep
        osc.type = "sine";
        osc.frequency.setValueAtTime(987.77, audioCtx.currentTime); // B5
        gain.gain.setValueAtTime(0, audioCtx.currentTime);
        gain.gain.linearRampToValueAtTime(0.4, audioCtx.currentTime + 0.05);
        gain.gain.setValueAtTime(0.4, audioCtx.currentTime + 0.15);
        gain.gain.linearRampToValueAtTime(0, audioCtx.currentTime + 0.2);

        osc.frequency.setValueAtTime(987.77, audioCtx.currentTime + 0.25);
        gain.gain.setValueAtTime(0, audioCtx.currentTime + 0.25);
        gain.gain.linearRampToValueAtTime(0.4, audioCtx.currentTime + 0.3);
        gain.gain.setValueAtTime(0.4, audioCtx.currentTime + 0.4);
        gain.gain.linearRampToValueAtTime(0, audioCtx.currentTime + 0.45);

        osc.start();
        osc.stop(audioCtx.currentTime + 0.5);
      } else {
        // Medium pitch double beep
        osc.type = "sine";
        osc.frequency.setValueAtTime(587.33, audioCtx.currentTime); // D5
        gain.gain.setValueAtTime(0, audioCtx.currentTime);
        gain.gain.linearRampToValueAtTime(0.2, audioCtx.currentTime + 0.05);
        gain.gain.setValueAtTime(0.2, audioCtx.currentTime + 0.2);
        gain.gain.linearRampToValueAtTime(0, audioCtx.currentTime + 0.25);

        osc.start();
        osc.stop(audioCtx.currentTime + 0.3);
      }
    } catch (e) {
      console.warn("Audio Context blocked or failed:", e);
    }
  };

  // Connect WebSockets
  useEffect(() => {
    let reconnectTimer;
    
    function connect() {
      setWsStatus("Connecting...");
      const ws = new WebSocket(`${WS_BASE}/ws/telemetry`);
      wsRef.current = ws;

      ws.onopen = () => {
        setWsStatus("Connected");
      };

      ws.onmessage = (event) => {
        const msg = JSON.parse(event.data);
        if (msg.type === "INITIAL_STATE" || msg.type === "TELEMETRY_UPDATE") {
          setPatients(msg.data);
          
          // Check for new alerts to trigger alerts
          msg.data.forEach(p => {
            if (p.active_alert) {
              const alertId = p.active_alert.id;
              if (!lastAlertIds.current[p.id] || lastAlertIds.current[p.id] !== alertId) {
                lastAlertIds.current[p.id] = alertId;
                
                // Play Sound and show toast
                triggerAudioAlarm(p.active_alert.severity);
                setShowNotificationToast({
                  patientName: p.name,
                  bed: p.bed,
                  alertType: p.active_alert.alert_type,
                  severity: p.active_alert.severity,
                  snippet: p.active_alert.lead_time_snippet
                });
                
                // Hide toast after 8 seconds
                setTimeout(() => {
                  setShowNotificationToast(prev => {
                    if (prev && prev.bed === p.bed) return null;
                    return prev;
                  });
                }, 8000);
              }
            } else {
              // Clear last seen alert ID if resolved/acknowledged
              lastAlertIds.current[p.id] = null;
            }
          });
        }
      };

      ws.onclose = () => {
        setWsStatus("Disconnected");
        reconnectTimer = setTimeout(connect, 3000); // Retry every 3s
      };

      ws.onerror = () => {
        ws.close();
      };
    }

    connect();

    return () => {
      clearTimeout(reconnectTimer);
      if (wsRef.current) wsRef.current.close();
    };
  }, [isMuted]);

  // Fetch history when patient details modal opens
  useEffect(() => {
    if (selectedPatientId) {
      fetch(`${API_BASE}/api/patients/${selectedPatientId}/history`)
        .then(res => res.json())
        .then(data => {
          // Format timestamps to local HH:MM for charts
          const formatted = data.map(item => ({
            ...item,
            timeLabel: new Date(item.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
          }));
          setHistoryData(formatted);
        })
        .catch(err => console.error("Error fetching patient history:", err));
    } else {
      setHistoryData([]);
    }
  }, [selectedPatientId]);

  // Handle clinical checklist action toggles
  const handleToggleAction = async (patientId, actionId, completed) => {
    try {
      const response = await fetch(`${API_BASE}/api/patients/${patientId}/checklist/${actionId}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ completed })
      });
      if (!response.ok) throw new Error("Failed to toggle action");
    } catch (e) {
      console.error(e);
    }
  };

  // Handle alert acknowledgement
  const handleAcknowledgeAlert = async (alertId) => {
    try {
      const response = await fetch(`${API_BASE}/api/alerts/${alertId}/acknowledge`, {
        method: "POST"
      });
      if (!response.ok) throw new Error("Failed to acknowledge alert");
      
      // Close toast if active
      setShowNotificationToast(null);
    } catch (e) {
      console.error(e);
    }
  };

  // Detect sudden trend dips in vitals history
  const trendDips = useMemo(() => {
    if (historyData.length < 5) return [];
    const dips = [];

    const getMinMaxLast = (key) => {
      const vals = historyData.map(d => d[key]).filter(v => v !== null && v !== undefined);
      if (vals.length === 0) return null;
      return {
        max: Math.max(...vals),
        min: Math.min(...vals),
        last: vals[vals.length - 1]
      };
    };

    // 1. SpO2 Dip check
    const spo2 = getMinMaxLast("spo2");
    if (spo2 && spo2.max - spo2.last >= 4) {
      dips.push({
        metric: "Oxygen Saturation (SpO2)",
        value: `${spo2.last}%`,
        description: `Sudden Drop of ${spo2.max - spo2.last}% from baseline max (${spo2.max}%)`,
        severity: "CRITICAL"
      });
    }

    // 2. Systolic BP Dip check
    const sbp = getMinMaxLast("systolic_bp");
    if (sbp && sbp.max - sbp.last >= 20) {
      dips.push({
        metric: "Systolic Blood Pressure (SBP)",
        value: `${sbp.last} mmHg`,
        description: `Acute Hypotension: fell by ${sbp.max - sbp.last} mmHg from normal levels`,
        severity: "CRITICAL"
      });
    }

    // 3. Heart Rate Rise check (tachycardia trend)
    const hr = getMinMaxLast("heart_rate");
    if (hr && hr.last - hr.min >= 25) {
      dips.push({
        metric: "Heart Rate (HR)",
        value: `${hr.last} bpm`,
        description: `Acute Tachycardia: rose by ${hr.last - hr.min} bpm over trajectory`,
        severity: "WARNING"
      });
    }

    return dips;
  }, [historyData]);

  // Vitals scoring highlights helper
  const getVitalScoreColor = (score) => {
    if (score === 3) return "text-clinicalRed bg-clinicalRed/10 border-clinicalRed/30";
    if (score === 2) return "text-orange-400 bg-orange-400/10 border-orange-400/20";
    if (score === 1) return "text-clinicalYellow bg-clinicalYellow/10 border-clinicalYellow/20";
    return "text-clinicalMuted";
  };

  return (
    <div className="min-h-screen grid-overlay relative flex flex-col font-sans bg-clinicalBg text-clinicalText select-none">
      
      {/* Header */}
      <header className="h-16 border-b border-clinicalBorder px-6 flex items-center justify-between glass-panel sticky top-0 z-30">
        <div className="flex items-center gap-3">
          <div className="bg-clinicalRed/10 border border-clinicalRed/30 rounded-lg p-2 heart-beat-icon">
            <Heart className="w-5 h-5 text-clinicalRed fill-clinicalRed" />
          </div>
          <div>
            <h1 className="text-lg font-bold tracking-tight bg-gradient-to-r from-slate-100 to-slate-400 bg-clip-text text-transparent">
              ICU Clinician Decision Support Monitor
            </h1>
            <p className="text-xs text-clinicalMuted">NEWS2 Deterioration & Sepsis Telemetry Hub</p>
          </div>
        </div>

        {/* Network & Sound Control */}
        <div className="flex items-center gap-4">
          <div className="flex items-center gap-2 text-xs">
            <span className={`w-2.5 h-2.5 rounded-full ${wsStatus === "Connected" ? "bg-clinicalGreen animate-pulse" : "bg-clinicalRed"}`} />
            <span className="text-slate-400">{wsStatus}</span>
          </div>

          <button 
            onClick={() => setIsMuted(!isMuted)}
            className="p-2 border border-clinicalBorder hover:border-slate-500 rounded-lg bg-clinicalPanel transition"
          >
            {isMuted ? <VolumeX className="w-4 h-4 text-clinicalRed" /> : <Volume2 className="w-4 h-4 text-clinicalGreen" />}
          </button>
        </div>
      </header>

      {/* Warning Overlay Toast */}
      {showNotificationToast && (
        <div className="fixed bottom-6 right-6 z-50 max-w-md w-full glass-panel border border-clinicalRed bg-clinicalPanel shadow-[0_0_25px_rgba(239,68,68,0.35)] rounded-xl overflow-hidden p-4 flex gap-4 animate-bounce">
          <div className="bg-clinicalRed/15 border border-clinicalRed/30 rounded-xl p-3 flex items-center justify-center self-start">
            <AlertOctagon className="w-8 h-8 text-clinicalRed animate-pulse" />
          </div>
          <div className="flex-1">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold text-clinicalRed uppercase tracking-wider">Bedside Warning Alert</span>
              <button onClick={() => setShowNotificationToast(null)}>
                <X className="w-4 h-4 text-clinicalMuted hover:text-slate-200" />
              </button>
            </div>
            <h3 className="font-bold text-slate-100 mt-1">{showNotificationToast.bed}: {showNotificationToast.patientName}</h3>
            <p className="text-sm font-semibold text-orange-400 mt-0.5">{showNotificationToast.alertType} ({showNotificationToast.severity})</p>
            <p className="text-xs text-slate-300 mt-2 bg-clinicalBg/60 border border-clinicalBorder p-2 rounded-lg font-mono">
              💡 {showNotificationToast.snippet}
            </p>
          </div>
        </div>
      )}

      {/* Main Body */}
      <main className="flex-1 p-6 flex flex-col gap-6">
        
        {/* System Summary Stats */}
        <section className="grid grid-cols-1 md:grid-cols-4 gap-4">
          <div className="border border-clinicalBorder bg-clinicalPanel p-4 rounded-xl flex items-center justify-between shadow-lg">
            <div>
              <span className="text-xs text-clinicalMuted uppercase font-semibold">Total Monitored Beds</span>
              <h2 className="text-2xl font-bold font-mono text-slate-200 mt-1">{patients.length} Beds</h2>
            </div>
            <div className="bg-slate-800 p-2.5 rounded-lg border border-clinicalBorder"><User className="w-5 h-5 text-slate-400" /></div>
          </div>

          <div className="border border-clinicalBorder bg-clinicalPanel p-4 rounded-xl flex items-center justify-between shadow-lg">
            <div>
              <span className="text-xs text-clinicalMuted uppercase font-semibold">Stable Patients</span>
              <h2 className="text-2xl font-bold font-mono text-clinicalGreen mt-1">
                {patients.filter(p => p.risk_level === "GREEN").length} Patients
              </h2>
            </div>
            <div className="bg-clinicalGreen/10 p-2.5 rounded-lg border border-clinicalGreen/20"><ShieldCheck className="w-5 h-5 text-clinicalGreen" /></div>
          </div>

          <div className="border border-clinicalBorder bg-clinicalPanel p-4 rounded-xl flex items-center justify-between shadow-lg">
            <div>
              <span className="text-xs text-clinicalMuted uppercase font-semibold">Borderline Risk (NEWS2 5-6)</span>
              <h2 className="text-2xl font-bold font-mono text-clinicalYellow mt-1">
                {patients.filter(p => p.risk_level === "YELLOW").length} Patients
              </h2>
            </div>
            <div className="bg-clinicalYellow/10 p-2.5 rounded-lg border border-clinicalYellow/20"><Shield className="w-5 h-5 text-clinicalYellow" /></div>
          </div>

          <div className="border border-clinicalBorder bg-clinicalPanel p-4 rounded-xl flex items-center justify-between shadow-lg">
            <div>
              <span className="text-xs text-clinicalMuted uppercase font-semibold">Critical Alarm (NEWS2 &ge; 7)</span>
              <h2 className="text-2xl font-bold font-mono text-clinicalRed mt-1">
                {patients.filter(p => p.risk_level === "RED").length} Patients
              </h2>
            </div>
            <div className="bg-clinicalRed/10 p-2.5 rounded-lg border border-clinicalRed/20"><ShieldAlert className="w-5 h-5 text-clinicalRed" /></div>
          </div>
        </section>

        {/* Dashboard Grid */}
        <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
          {patients.map(p => {
            const isRed = p.risk_level === "RED";
            const isYellow = p.risk_level === "YELLOW";
            let cardClass = "vital-card-green";
            if (isRed) cardClass = "vital-card-red";
            if (isYellow) cardClass = "vital-card-yellow";

            return (
              <div 
                key={p.id}
                onClick={() => setSelectedPatientId(p.id)}
                className={`cursor-pointer rounded-xl p-5 shadow-2xl relative overflow-hidden ${cardClass}`}
              >
                {/* Bed Badge & Risk Code */}
                <div className="flex items-center justify-between border-b border-clinicalBorder/40 pb-3">
                  <div>
                    <span className="text-xs text-clinicalMuted uppercase font-mono tracking-wider font-semibold">{p.bed}</span>
                    <h3 className="font-bold text-slate-100 tracking-tight mt-0.5">{p.name}</h3>
                  </div>
                  <div className={`px-2.5 py-1 rounded-full text-xs font-bold font-mono uppercase border ${
                    isRed ? "text-clinicalRed bg-clinicalRed/10 border-clinicalRed/20" : 
                    isYellow ? "text-clinicalYellow bg-clinicalYellow/10 border-clinicalYellow/20" : 
                    "text-clinicalGreen bg-clinicalGreen/10 border-clinicalGreen/20"
                  }`}>
                    NEWS2: {p.vitals.news2_score}
                  </div>
                </div>

                {/* Patient Vitals Matrix */}
                <div className="grid grid-cols-2 gap-y-4 gap-x-2 mt-4">
                  {/* Heart Rate */}
                  <div className="flex flex-col">
                    <span className="text-[10px] text-clinicalMuted uppercase tracking-wider">Heart Rate</span>
                    <span className="font-bold font-mono text-slate-200 text-lg flex items-baseline gap-1 mt-0.5">
                      {p.vitals.heart_rate !== null ? p.vitals.heart_rate : <span className="text-slate-600 font-normal">N/A</span>}
                      {p.vitals.heart_rate !== null && <span className="text-[10px] text-slate-500 font-normal">bpm</span>}
                    </span>
                  </div>

                  {/* SpO2 */}
                  <div className="flex flex-col">
                    <span className="text-[10px] text-clinicalMuted uppercase tracking-wider">SpO2 (O2 Sat)</span>
                    <span className="font-bold font-mono text-slate-200 text-lg flex items-baseline gap-1 mt-0.5">
                      {p.vitals.spo2 !== null ? p.vitals.spo2 : <span className="text-slate-600 font-normal">N/A</span>}
                      {p.vitals.spo2 !== null && <span className="text-[10px] text-slate-500 font-normal">%</span>}
                    </span>
                  </div>

                  {/* Respiration Rate */}
                  <div className="flex flex-col">
                    <span className="text-[10px] text-clinicalMuted uppercase tracking-wider">Resp Rate</span>
                    <span className="font-bold font-mono text-slate-200 text-lg flex items-baseline gap-1 mt-0.5">
                      {p.vitals.respiratory_rate !== null ? p.vitals.respiratory_rate : <span className="text-slate-600 font-normal">N/A</span>}
                      {p.vitals.respiratory_rate !== null && <span className="text-[10px] text-slate-500 font-normal">/min</span>}
                    </span>
                  </div>

                  {/* Blood Pressure */}
                  <div className="flex flex-col">
                    <span className="text-[10px] text-clinicalMuted uppercase tracking-wider">Systolic BP</span>
                    <span className="font-bold font-mono text-slate-200 text-lg flex items-baseline gap-1 mt-0.5">
                      {p.vitals.systolic_bp !== null ? p.vitals.systolic_bp : <span className="text-slate-600 font-normal">N/A</span>}
                      {p.vitals.systolic_bp !== null && <span className="text-[10px] text-slate-500 font-normal">mmHg</span>}
                    </span>
                  </div>

                  {/* Temp */}
                  <div className="flex flex-col">
                    <span className="text-[10px] text-clinicalMuted uppercase tracking-wider">Temperature</span>
                    <span className="font-bold font-mono text-slate-200 text-lg flex items-baseline gap-1 mt-0.5">
                      {p.vitals.temperature !== null ? p.vitals.temperature : <span className="text-slate-600 font-normal">N/A</span>}
                      {p.vitals.temperature !== null && <span className="text-[10px] text-slate-500 font-normal">°C</span>}
                    </span>
                  </div>

                  {/* GCS */}
                  <div className="flex flex-col">
                    <span className="text-[10px] text-clinicalMuted uppercase tracking-wider">GCS Score</span>
                    <span className="font-bold font-mono text-slate-200 text-lg flex items-baseline gap-1 mt-0.5">
                      {p.vitals.gcs !== null ? p.vitals.gcs : <span className="text-slate-600 font-normal">N/A</span>}
                      {p.vitals.gcs !== null && <span className="text-[10px] text-slate-500 font-normal">/15</span>}
                    </span>
                  </div>
                </div>

                {/* Active Alert Banner */}
                {p.active_alert && (
                  <div className="mt-4 border-t border-clinicalBorder/40 pt-3 flex items-center gap-2">
                    <Bell className={`w-3.5 h-3.5 ${isRed ? "text-clinicalRed" : "text-clinicalYellow"} animate-bounce`} />
                    <span className="text-[10px] font-bold text-slate-200 truncate uppercase">
                      {p.active_alert.alert_type} Active
                    </span>
                  </div>
                )}
              </div>
            );
          })}
        </section>
      </main>

      {/* Patient expanded drawer / modal */}
      {selectedPatientId && selectedPatient && (
        <div className="fixed inset-0 bg-slate-950/80 backdrop-blur-sm z-40 flex items-center justify-center p-4">
          <div className="bg-clinicalPanel border border-clinicalBorder rounded-2xl w-full max-w-5xl shadow-2xl overflow-hidden flex flex-col h-[85vh]">
            
            {/* Modal Header */}
            <header className="p-6 border-b border-clinicalBorder/60 flex items-center justify-between bg-slate-900/60">
              <div className="flex items-center gap-4">
                <div className="p-2 border border-clinicalBorder bg-slate-800 rounded-lg">
                  <User className="w-6 h-6 text-slate-400" />
                </div>
                <div>
                  <h2 className="font-bold text-xl text-slate-200 tracking-tight">{selectedPatient.bed}: {selectedPatient.name}</h2>
                  <div className="flex items-center gap-3 mt-1.5">
                    <span className={`px-2 py-0.5 rounded text-xs font-bold font-mono border ${
                      selectedPatient.risk_level === "RED" ? "text-clinicalRed bg-clinicalRed/10 border-clinicalRed/30" : 
                      selectedPatient.risk_level === "YELLOW" ? "text-clinicalYellow bg-clinicalYellow/10 border-clinicalYellow/30" : 
                      "text-clinicalGreen bg-clinicalGreen/10 border-clinicalGreen/30"
                    }`}>
                      NEWS2: {selectedPatient.vitals.news2_score} ({selectedPatient.risk_level})
                    </span>
                    <span className="text-xs text-clinicalMuted flex items-center gap-1">
                      <Clock className="w-3.5 h-3.5" /> Latest update: {
                        selectedPatient.vitals.timestamp ? 
                        new Date(selectedPatient.vitals.timestamp).toLocaleTimeString() : 
                        "N/A"
                      }
                    </span>
                  </div>
                </div>
              </div>

              <button 
                onClick={() => setSelectedPatientId(null)}
                className="p-2 border border-clinicalBorder hover:border-slate-500 rounded-lg bg-slate-800 transition"
              >
                <X className="w-5 h-5 text-clinicalMuted hover:text-slate-200" />
              </button>
            </header>

            {/* Modal Tab Controls */}
            <div className="border-b border-clinicalBorder/40 flex px-6 py-2 gap-4 bg-slate-900/25">
              <button 
                onClick={() => setActiveTab("checklist")}
                className={`px-4 py-2 text-xs font-semibold uppercase tracking-wider border-b-2 transition ${
                  activeTab === "checklist" ? "border-clinicalGreen text-slate-200" : "border-transparent text-clinicalMuted hover:text-slate-200"
                }`}
              >
                Bedside Protocol & Checklist
              </button>
              <button 
                onClick={() => setActiveTab("charts")}
                className={`px-4 py-2 text-xs font-semibold uppercase tracking-wider border-b-2 transition ${
                  activeTab === "charts" ? "border-clinicalGreen text-slate-200" : "border-transparent text-clinicalMuted hover:text-slate-200"
                }`}
              >
                Historical Trajectories (12h)
              </button>
            </div>

            {/* Modal Main Content */}
            <div className="flex-1 overflow-y-auto p-6 flex flex-col gap-6">
              
              {/* Alert Snippet Alert Panel */}
              {selectedPatient.active_alert && (
                <div className={`p-4 border rounded-xl flex justify-between items-start gap-4 shadow-lg ${
                  selectedPatient.risk_level === "RED" ? "bg-clinicalRed/10 border-clinicalRed/40 text-clinicalRed" : "bg-clinicalYellow/5 border-clinicalYellow/35 text-clinicalYellow"
                }`}>
                  <div className="flex gap-3">
                    <AlertOctagon className="w-5 h-5 shrink-0 mt-0.5 animate-pulse" />
                    <div>
                      <h4 className="font-bold text-slate-200 text-sm">Active Warning: {selectedPatient.active_alert.alert_type}</h4>
                      <p className="text-xs text-slate-300 mt-1 font-mono">{selectedPatient.active_alert.lead_time_snippet}</p>
                    </div>
                  </div>
                  <button 
                    onClick={() => handleAcknowledgeAlert(selectedPatient.active_alert.id)}
                    className={`px-3 py-1.5 rounded-lg text-xs font-bold border transition shrink-0 ${
                      selectedPatient.risk_level === "RED" ? "border-clinicalRed bg-clinicalRed/25 hover:bg-clinicalRed/40 text-slate-100" : "border-clinicalYellow bg-clinicalYellow/20 hover:bg-clinicalYellow/30 text-slate-100"
                    }`}
                  >
                    Acknowledge Alert
                  </button>
                </div>
              )}

              {/* Checklist Tab */}
              {activeTab === "checklist" && (
                <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
                  
                  {/* Bedside Protocol Checklist (2 columns) */}
                  <div className="md:col-span-2 border border-clinicalBorder bg-slate-900/40 p-5 rounded-xl">
                    <h3 className="font-bold text-slate-200 text-sm flex items-center gap-2 mb-4">
                      <CheckSquare className="w-4 h-4 text-clinicalGreen" /> Bedside Response Protocol Checklist
                    </h3>
                    <div className="flex flex-col gap-3">
                      {CHECKLIST_PROTOCOLS[selectedPatient.risk_level].map(item => {
                        const isChecked = selectedPatient.checklist?.[item.id] || false;
                        return (
                          <label 
                            key={item.id} 
                            className={`flex items-start gap-3 p-3 rounded-lg border cursor-pointer transition select-none ${
                              isChecked ? "border-clinicalGreen/40 bg-clinicalGreen/5 text-slate-300" : 
                              item.critical ? "border-clinicalRed/30 hover:border-slate-500 bg-slate-800/30 text-slate-300" :
                              "border-clinicalBorder hover:border-slate-500 bg-slate-800/30 text-slate-300"
                            }`}
                          >
                            <input 
                              type="checkbox"
                              checked={isChecked}
                              onChange={(e) => handleToggleAction(selectedPatient.id, item.id, e.target.checked)}
                              className="mt-1 w-4 h-4 rounded border-clinicalBorder bg-slate-800 text-clinicalGreen focus:ring-0 focus:ring-offset-0"
                            />
                            <div>
                              <span className={`text-sm ${isChecked ? "line-through text-clinicalMuted" : ""}`}>
                                {item.text}
                              </span>
                              {item.critical && !isChecked && (
                                <span className="ml-2 px-1.5 py-0.5 rounded text-[10px] bg-clinicalRed/20 text-clinicalRed border border-clinicalRed/30 font-bold uppercase">
                                  Critical Action
                                </span>
                              )}
                            </div>
                          </label>
                        );
                      })}
                    </div>
                  </div>

                  {/* Parameters Points Panel (1 column) */}
                  <div className="border border-clinicalBorder bg-slate-900/40 p-5 rounded-xl flex flex-col">
                    <h3 className="font-bold text-slate-200 text-sm mb-4">NEWS2 Score Analysis</h3>
                    <div className="flex-1 flex flex-col gap-3">
                      {/* Vitals point grid */}
                      <div className="flex justify-between items-center text-xs border-b border-clinicalBorder/40 pb-2">
                        <span className="text-clinicalMuted">Parameter</span>
                        <span className="text-clinicalMuted">Value</span>
                      </div>
                      
                      {/* HR */}
                      <div className="flex justify-between items-center text-xs">
                        <span className="text-slate-300">Heart Rate (HR)</span>
                        <span className="font-mono text-slate-200">{selectedPatient.vitals.heart_rate || "N/A"}</span>
                      </div>

                      {/* SpO2 */}
                      <div className="flex justify-between items-center text-xs">
                        <span className="text-slate-300">Oxygen Saturation (SpO2)</span>
                        <span className="font-mono text-slate-200">{selectedPatient.vitals.spo2 || "N/A"}%</span>
                      </div>

                      {/* RR */}
                      <div className="flex justify-between items-center text-xs">
                        <span className="text-slate-300">Respiration Rate (RR)</span>
                        <span className="font-mono text-slate-200">{selectedPatient.vitals.respiratory_rate || "N/A"}/min</span>
                      </div>

                      {/* BP */}
                      <div className="flex justify-between items-center text-xs">
                        <span className="text-slate-300">Systolic BP</span>
                        <span className="font-mono text-slate-200">{selectedPatient.vitals.systolic_bp || "N/A"} mmHg</span>
                      </div>

                      {/* Temp */}
                      <div className="flex justify-between items-center text-xs">
                        <span className="text-slate-300">Temperature</span>
                        <span className="font-mono text-slate-200">{selectedPatient.vitals.temperature || "N/A"} °C</span>
                      </div>

                      {/* GCS */}
                      <div className="flex justify-between items-center text-xs">
                        <span className="text-slate-300">GCS Consciousness</span>
                        <span className="font-mono text-slate-200">{selectedPatient.vitals.gcs || "N/A"}/15</span>
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {/* Charts Tab */}
              {activeTab === "charts" && (
                <div className="flex flex-col gap-6">
                  
                  {/* Trend Dips Warnings */}
                  {trendDips.length > 0 && (
                    <div className="border border-clinicalRed/30 bg-clinicalRed/5 rounded-xl p-4 flex flex-col gap-2">
                      <h4 className="text-xs font-bold text-clinicalRed uppercase tracking-wider flex items-center gap-1.5">
                        <AlertOctagon className="w-4 h-4 shrink-0" /> Sudden Trajectory Drops Detected (Last 12 Hours)
                      </h4>
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-3 mt-1">
                        {trendDips.map((dip, idx) => (
                          <div key={idx} className="bg-slate-900/60 border border-clinicalBorder p-3 rounded-lg flex flex-col justify-between">
                            <span className="text-xs font-semibold text-slate-200">{dip.metric}: {dip.value}</span>
                            <span className="text-[11px] text-slate-400 mt-1">{dip.description}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Recharts Trajectories */}
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-6 h-[400px]">
                    
                    {/* SpO2 & SBP Chart */}
                    <div className="border border-clinicalBorder bg-slate-900/40 p-4 rounded-xl flex flex-col">
                      <h4 className="text-xs font-bold text-clinicalMuted uppercase tracking-wider mb-3">Oxygenation & Blood Pressure</h4>
                      <div className="flex-1 min-h-[250px]">
                        <ResponsiveContainer width="100%" height="100%">
                          <LineChart data={historyData} margin={{ top: 5, right: 20, left: -15, bottom: 5 }}>
                            <CartesianGrid strokeDasharray="3 3" stroke="#222f47" />
                            <XAxis dataKey="timeLabel" stroke="#64748b" tick={{ fontSize: 10 }} />
                            <YAxis yAxisId="spo2" domain={[70, 100]} stroke="#10b981" tick={{ fontSize: 10 }} />
                            <YAxis yAxisId="bp" domain={[70, 150]} orientation="right" stroke="#ef4444" tick={{ fontSize: 10 }} />
                            <Tooltip contentStyle={{ backgroundColor: "#131c2e", borderColor: "#222f47", color: "#e2e8f0" }} />
                            <Legend wrapperStyle={{ fontSize: 11 }} />
                            <Line yAxisId="spo2" type="monotone" dataKey="spo2" stroke="#10b981" strokeWidth={2} name="SpO2 (%)" dot={false} />
                            <Line yAxisId="bp" type="monotone" dataKey="systolic_bp" stroke="#ef4444" strokeWidth={2} name="Systolic BP (mmHg)" dot={false} />
                          </LineChart>
                        </ResponsiveContainer>
                      </div>
                    </div>

                    {/* HR & RR Chart */}
                    <div className="border border-clinicalBorder bg-slate-900/40 p-4 rounded-xl flex flex-col">
                      <h4 className="text-xs font-bold text-clinicalMuted uppercase tracking-wider mb-3">Heart Rate & Respiration Rate</h4>
                      <div className="flex-1 min-h-[250px]">
                        <ResponsiveContainer width="100%" height="100%">
                          <LineChart data={historyData} margin={{ top: 5, right: 20, left: -15, bottom: 5 }}>
                            <CartesianGrid strokeDasharray="3 3" stroke="#222f47" />
                            <XAxis dataKey="timeLabel" stroke="#64748b" tick={{ fontSize: 10 }} />
                            <YAxis yAxisId="hr" domain={[40, 150]} stroke="#f59e0b" tick={{ fontSize: 10 }} />
                            <YAxis yAxisId="rr" domain={[5, 35]} orientation="right" stroke="#38bdf8" tick={{ fontSize: 10 }} />
                            <Tooltip contentStyle={{ backgroundColor: "#131c2e", borderColor: "#222f47", color: "#e2e8f0" }} />
                            <Legend wrapperStyle={{ fontSize: 11 }} />
                            <Line yAxisId="hr" type="monotone" dataKey="heart_rate" stroke="#f59e0b" strokeWidth={2} name="HR (bpm)" dot={false} />
                            <Line yAxisId="rr" type="monotone" dataKey="respiratory_rate" stroke="#38bdf8" strokeWidth={2} name="Resp Rate (/min)" dot={false} />
                          </LineChart>
                        </ResponsiveContainer>
                      </div>
                    </div>

                  </div>
                </div>
              )}

            </div>
          </div>
        </div>
      )}
    </div>
  );
}
