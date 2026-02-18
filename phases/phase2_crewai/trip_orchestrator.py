# Disable telemetry FIRST - before any other imports
import os
os.environ["CREWAI_TELEMETRY"] = "false"
os.environ["OTEL_SDK_DISABLED"] = "true"

# Suppress warnings
import warnings
warnings.filterwarnings("ignore")

import time
import json
import re
from datetime import datetime, date, timedelta
from typing import Dict, Any, Optional, List
from pydantic import ValidationError

# Custom JSON encoder for date objects
class DateTimeEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, (datetime, date)):
            return o.isoformat()
        return super().default(o)

# CrewAI imports
from crewai import Crew, Process

# Local imports
import db.db_utils as db_utils
from api.datamodels import TripRequirements, Trip, TravelPlan, OptimizationResult, ChatHistory
from phases.phase2_crewai.trip_agents import (
    info_collector, planner, optimizer, define_tasks
)

def clean_json_output(output_str):
    """Helper to extract JSON from potential markdown wrapping"""
    if not isinstance(output_str, str):
        return output_str

    # Remove markdown code blocks
    cleaned = output_str.replace("```json", "").replace("```", "").strip()
    return cleaned

class CrewAITripOrchestrator:
    """
    Orchestrator for Phase 2: CrewAI Sequential Agent Workflow.
    """
    def __init__(self):
        self.agents = {
            'info_collector': info_collector(),
            'planner': planner(),
            'optimizer': optimizer()
        }

    def plan_trip(self, user_input, user_id, trip_title="My Trip", approval_callback=None, conversation_history=None):
        try:
            # 1. Initialize Trip in DB
            # Use date.today() and tomorrow for placeholder dates
            today_date = date.today()
            start_placeholder = today_date + timedelta(days=1)
            end_placeholder = today_date + timedelta(days=2)

            new_trip = Trip(
                user_id=user_id,
                title=trip_title,
                phase="phase2_crewai",
                origin="TBD",
                destination="TBD",
                trip_startdate=start_placeholder,
                trip_enddate=end_placeholder,
                budget=0.0,
                trip_status="draft",
                created_at=datetime.now()
            )

            try:
                trip_id = db_utils.create_trip(new_trip)
            except Exception as db_err:
                print(f"DB Creation Warning: {db_err}")
                trip_id = 999 

            # Log User Message
            if trip_id != 999:
                chat_msg = ChatHistory(
                    trip_id=trip_id,
                    user_id=user_id,
                    role="user",
                    content=user_input,
                    created_at=datetime.now()
                )
                db_utils.save_chat_message(chat_msg)

            # 2. Define Tasks
            tasks = define_tasks(self.agents, user_input, user_id)

            # 3. Create and Run Crew
            crew = Crew(
                agents=list(self.agents.values()),
                tasks=tasks,
                process=Process.sequential,
                verbose=True
            )

            # Execute
            crew_output = crew.kickoff()

            # 4. Process Outputs
            requirements_task = tasks[0]
            plan_task = tasks[1]
            optimization_task = tasks[2]

            # --- MANUAL PARSING FOR INFOCOLLECTOR TO FIX STRICT DATES ---
            req_data = None
            try:
                raw_output = str(requirements_task.output.raw)
                json_str = clean_json_output(raw_output)
                data_dict = json.loads(json_str)

                # Convert date strings to Date objects for Strict Pydantic Models
                if 'trip_startdate' in data_dict and isinstance(data_dict['trip_startdate'], str):
                    data_dict['trip_startdate'] = datetime.strptime(data_dict['trip_startdate'], '%Y-%m-%d').date()
                if 'trip_enddate' in data_dict and isinstance(data_dict['trip_enddate'], str):
                    data_dict['trip_enddate'] = datetime.strptime(data_dict['trip_enddate'], '%Y-%m-%d').date()

                # Create the Pydantic object manually
                req_data = TripRequirements(**data_dict)
            except Exception as e:
                print(f"Manual Parsing Warning: {e}")
                # Fallback empty requirements if parsing fails
                pass

            # Standard access for others
            plan_data = plan_task.output.pydantic
            opt_data = optimization_task.output.pydantic

            # 5. Database Updates
            if trip_id != 999:
                # 6. Save Travel Plan
                if plan_data and isinstance(plan_data, TravelPlan):
                    db_utils.save_travel_plan_to_db(plan_data, trip_id, version=1)

            # 7. Construct Response
            return {
                "success": True,
                "trip_id": trip_id,
                "message": "Trip planned successfully via CrewAI agents.",
                "requirements": req_data.dict() if req_data else {},
                "plan": plan_data.dict() if plan_data else {},
                "optimization": opt_data.dict() if opt_data else {}
            }

        except Exception as e:
            print(f"Error in plan_trip: {str(e)}")
            import traceback
            traceback.print_exc()
            return {
                "success": False,
                "error": str(e),
                "message": f"Error during planning: {str(e)}"
            }

    def continue_trip_approval(self, trip_id, approval_decision, user_feedback="", user_id=None):
        """
        Continue a pending trip approval workflow.
        """
        try:
            if approval_decision:
                status = "confirmed"
            else:
                status = "cancelled"

            db_utils.update_trip_status(trip_id, status)

            action_word = "approved" if approval_decision else "rejected"
            action_msg = f"User {action_word} the plan."
            if user_feedback:
                action_msg += f" Feedback: {user_feedback}"

            if user_id:
                user_msg_obj = ChatHistory(
                    trip_id=trip_id,
                    user_id=user_id,
                    role="user",
                    content=action_msg,
                    created_at=datetime.now()
                )
                db_utils.save_chat_message(user_msg_obj)

            plan = db_utils.get_trip_plan_by_trip_id(trip_id)
            plan_id = plan.id if plan else None

            if not approval_decision and user_feedback:
                if user_id:
                    sys_msg_obj = ChatHistory(
                        trip_id=trip_id,
                        user_id=user_id,
                        role="system",
                        content="Plan rejected. Please start a new request to revise.",
                        created_at=datetime.now()
                    )
                    db_utils.save_chat_message(sys_msg_obj)

            return {
                "success": True,
                "trip_id": trip_id,
                "approval": approval_decision,
                "updated_status": status,
                "plan_id": plan_id,
                "message": f"Travel plan {status} successfully"
            }
        except Exception as e:
            return {"success": False, "error": str(e)}

def test_orchestrator():
    orch = CrewAITripOrchestrator()
    result = orch.plan_trip(
        user_input="Plan a weekend trip to Paris for 2 people next month budget 2000 EUR",
        user_id=1,
        trip_title="Test Paris Trip"
    )
    print(json.dumps(result, indent=2, cls=DateTimeEncoder))

if __name__ == "__main__":
    test_orchestrator()
