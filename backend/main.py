import asyncio
import json
from typing import List
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from contextlib import asynccontextmanager

from database import (
    init_db,
    get_latest_patients_states,
    get_patient_history,
    acknowledge_alert,
    toggle_checklist
)
from simulator import run_simulation_loop

class ChecklistToggleRequest(BaseModel):
    completed: bool

# WebSocket Connection Manager
class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        # Send initial state immediately on connection
        try:
            initial_data = get_latest_patients_states()
            await websocket.send_json({
                "type": "INITIAL_STATE",
                "data": initial_data
            })
        except Exception as e:
            print(f"Error sending initial state: {e}")

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: dict):
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception as e:
                # Connection might be dead, it will be cleaned up on disconnect
                pass

manager = ConnectionManager()

async def broadcast_update():
    """
    Callback fired by the simulator loop on every vital sign update step.
    Fetches the latest patient states and broadcasts to all WebSocket connections.
    """
    states = await asyncio.to_thread(get_latest_patients_states)
    await manager.broadcast({
        "type": "TELEMETRY_UPDATE",
        "data": states
    })

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Initialize DB and start simulation loop
    init_db()
    print("Database initialized.")
    
    # Start the simulation loop as a background task
    sim_task = asyncio.create_task(run_simulation_loop(on_update_callback=broadcast_update))
    print("Simulator background task started.")
    
    yield
    
    # Shutdown: Cancel simulator background task
    sim_task.cancel()
    try:
        await sim_task
    except asyncio.CancelledError:
        print("Simulator background task terminated.")

# Create FastAPI App with Lifespan
app = FastAPI(
    title="ICU Deterioration Warning System API",
    description="Real-time clinical decision support API with NEWS2 scoring and simulator.",
    version="1.0.0",
    lifespan=lifespan
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # In production, restrict this to the frontend domain
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# REST Endpoints
@app.get("/api/patients")
def read_patients():
    """
    Retrieve latest clinical state for all 8 ICU patients.
    """
    try:
        return get_latest_patients_states()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/patients/{patient_id}/history")
def read_patient_history(patient_id: str, limit: int = 360):
    """
    Retrieve historical telemetry data (default up to last 12 hours) for a patient.
    """
    try:
        history = get_patient_history(patient_id, limit=limit)
        return history
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/patients/{patient_id}/checklist/{action_id}")
async def update_patient_checklist(patient_id: str, action_id: str, payload: ChecklistToggleRequest):
    """
    Toggle a bedside clinical action status in the patient's protocol checklist.
    """
    try:
        toggle_checklist(patient_id, action_id, payload.completed)
        # Fetch updated states to broadcast changes to all clients
        asyncio.create_task(broadcast_update())
        return {"status": "success", "patient_id": patient_id, "action_id": action_id, "completed": payload.completed}
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/alerts/{alert_id}/acknowledge")
async def acknowledge_patient_alert(alert_id: int):
    """
    Acknowledge a patient's active warning alert.
    """
    try:
        acknowledge_alert(alert_id)
        # Fetch updated states to broadcast changes to all clients
        asyncio.create_task(broadcast_update())
        return {"status": "success", "alert_id": alert_id}
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

# WebSocket Endpoint
@app.websocket("/ws/telemetry")
async def websocket_telemetry(websocket: WebSocket):
    """
    WebSocket endpoint for real-time telemetry updates.
    """
    await manager.connect(websocket)
    try:
        while True:
            # Keep-alive loop. We listen for any incoming client messages (e.g. pings)
            data = await websocket.receive_text()
            # If client sends a manual toggle or message, we can process it here
            try:
                msg = json.loads(data)
                if msg.get("type") == "PING":
                    await websocket.send_json({"type": "PONG"})
            except json.JSONDecodeError:
                pass
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as e:
        print(f"WebSocket error: {e}")
        manager.disconnect(websocket)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=False)
