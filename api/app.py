"""
FastAPI Application - LEARNING PROJECT
TODO: Complete the API implementation by connecting your AI agents

Learning Objectives:
- Learn to create FastAPI endpoints
- Understand API request/response patterns
- Integrate with agent orchestrators
- Handle different AI framework phases
"""
import sys
import os
# Add project root to Python path
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '../..'))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from fastapi import FastAPI, HTTPException, BackgroundTasks
from typing import Optional, List
from api.datamodels import HotelSuggestion, FlightSuggestion, ApprovalRequest, TripPlanModel, TravelPlan
from db import db_utils

# Import Orchestrators
from phases.phase3_autogen.trip_orchestrator import AutoGenTripOrchestrator
from phases.phase4_langgraph.trip_orchestrator import LangGraphTripOrchestrator

# Safe Import for Phase 2
try:
    from phases.phase2_crewai.trip_orchestrator import CrewAITripOrchestrator
except (ImportError, AttributeError, ModuleNotFoundError):
    class CrewAITripOrchestrator:
        def plan_trip(self, *args, **kwargs):
            return {"success": False, "message": "Phase 2 (CrewAI) is not available."}
        def continue_trip_approval(self, *args, **kwargs):
            return {"success": False, "message": "Phase 2 (CrewAI) is not available."}

app = FastAPI(title="TravelMate AI API", version="1.0.0")

# Initialize Orchestrators Map
ORCHESTRATOR_MAP = {
    "phase2_crewai": CrewAITripOrchestrator(),
    "phase3_autogen": AutoGenTripOrchestrator(),
    "phase4_langgraph": LangGraphTripOrchestrator(),
}

# =============================================================================
# API ENDPOINTS
# =============================================================================

@app.post("/api/v1/plan_trip")
def plan_trip(user_input: str, user_id: int, phase: str = "phase4_langgraph"):
    """
    Plan a trip using the specified AI framework
    """

    if phase not in ORCHESTRATOR_MAP:
        raise HTTPException(status_code=400, detail=f"Phase {phase} not implemented or invalid")

    orchestrator = ORCHESTRATOR_MAP[phase]

    try:
        # Pass trip_title to match the updated signature
        result = orchestrator.plan_trip(
            user_input=user_input, 
            user_id=user_id,
            trip_title="My Planned Trip" 
        )
        return result
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/approve")
def approve_trip(request: ApprovalRequest):
    """Approve or reject a travel plan"""

    # Default to Phase 4 if not easily determinable, or fetch from DB
    orchestrator = ORCHESTRATOR_MAP["phase4_langgraph"]

    try:
        # Check if trip exists and which phase it belongs to
        trip = db_utils.get_trip_by_id(request.trip_id)
        if trip and trip.phase in ORCHESTRATOR_MAP:
            orchestrator = ORCHESTRATOR_MAP[trip.phase]

        result = orchestrator.continue_trip_approval(
            trip_id=request.trip_id,
            approval_decision=request.approval,
            user_feedback=request.feedback,
            user_id=request.user_id 
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/")
@app.get("/api/v1/health")
def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "service": "TravelMate AI API"}

# Trip plan management endpoints
@app.get("/api/v1/trip/{trip_id}/plan")
def get_trip_plan(trip_id: int, version: Optional[int] = None):
    """Get trip plan by trip ID"""
    try:
        trip_plan = db_utils.get_trip_plan_by_trip_id(trip_id, version)
        if trip_plan:
            return {
                "success": True,
                "plan": trip_plan.to_travel_plan().dict(),
                "metadata": {
                    "trip_id": trip_plan.trip_id,
                    "version": trip_plan.version,
                    "status": trip_plan.status,
                    "generated_at": trip_plan.generated_at
                }
            }
        else:
            return {"success": False, "error": "Trip plan not found"}
    except Exception as e:
        return {"success": False, "error": str(e)}

@app.post("/api/v1/trip/{trip_id}/plan")
def save_trip_plan(trip_id: int, travel_plan: TravelPlan, version: int = 1):
    """Save a trip plan"""
    try:
        plan_id = db_utils.save_travel_plan_to_db(travel_plan, trip_id, version)
        return {
            "success": True, 
            "plan_id": plan_id,
            "message": f"Trip plan saved for trip {trip_id}"
        }
    except Exception as e:
        return {"success": False, "error": str(e)}

@app.put("/api/v1/trip-plan/{plan_id}/status")
def update_plan_status(plan_id: int, status: str):
    """Update trip plan status"""
    try:
        updated = db_utils.update_trip_plan_status(plan_id, status)
        if updated:
            return {"success": True, "message": f"Plan status updated to {status}"}
        else:
            return {"success": False, "error": "Plan not found or update failed"}
    except Exception as e:
        return {"success": False, "error": str(e)}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)