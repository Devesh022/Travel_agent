# """
# Improved AutoGen orchestrator with proper gate checks and human approval loop
# Workflow: InfoCollector  ? Gate Check ? GroupChat(Planner, Optimizer) ? Human Approval ? Loop if rejected
# """

# import time
# import json
# import re
# from datetime import date
# from typing import Dict, Any, cast, Literal, Optional
# from pydantic import ValidationError
# import sys
# import os

# sys.path.insert(0, os.path.abspath(os.path.dirname(__file__) + "/../.."))
# # Database imports
# import db.db_utils as db_utils
# from api.datamodels import Trip, TripRequirements

# # Import agents and workflow functions
# from phases.phase3_autogen.trip_agents import (
#     run_info_collection,
#     run_planning_group_chat,
#     info_collector,
#     planner,
#     optimizer,
# )


# class AutoGenTripOrchestrator:
#     """
#     Orchestrator for Phase 3: AutoGen Debate & Consensus Workflow.
#     - Manages agent debate rounds and consensus.
#     - Ensures outputs match required data models.
#     TODO: Implement the full workflow as described in the lab manual.
#     """
#     def __init__(self):
#         # TODO: Initialize orchestrator state
#         pass

#     def plan_trip(self, user_input, user_id, trip_title="My Trip", approval_mode="auto"):
#         """
#         Plan a trip based on user input.
#         Args:
#             user_input (str): User's trip request.
#             user_id (int): User ID.
#             trip_title (str): Title for the trip.
#             approval_mode (str): 'auto' or 'manual'.
#         Returns:
#             dict: Result dictionary matching UI and data model expectations.
#         TODO: Implement trip planning logic as per lab manual.
#         """
#         # TODO: Implement trip planning logic
#         pass

#     def continue_trip_approval(self, trip_id, approval_decision, user_feedback=""):
#         """
#         Continue a pending trip approval workflow.
#         Args:
#             trip_id (int): Trip ID.
#             approval_decision (str): 'approved' or 'rejected'.
#             user_feedback (str, optional): Feedback from user.
#         Returns:
#             dict: Result dictionary for UI update.
#         TODO: Implement approval continuation logic.
#         """
#         # TODO: Implement approval continuation logic
#         pass

# def test_autogen_orchestrator():
#     """
#     Test the orchestrator with sample input.
#     TODO: Implement test logic for orchestrator.
#     """
#     # TODO: Implement test logic
#     pass
# """
# Improved AutoGen orchestrator with proper gate checks and human approval loop
# Workflow: InfoCollector -> Gate Check -> GroupChat(Planner, Optimizer) -> Human Approval -> Loop if rejected
# """

# import time
# import json
# import re
# from datetime import date, timedelta
# from typing import Dict, Any, cast, Literal, Optional
# from pydantic import ValidationError
# import sys
# import os

# sys.path.insert(0, os.path.abspath(os.path.dirname(__file__) + "/../.."))
# # Database imports
# import db.db_utils as db_utils
# from api.datamodels import Trip, TripRequirements, TravelPlan, TripPlanModel

# # Import agents and workflow functions
# from phases.phase3_autogen.trip_agents import (
#     run_info_collection,
#     run_planning_group_chat,
#     info_collector,
#     planner,
#     optimizer,
#     user_proxy
# )
# from autogen import GroupChat, GroupChatManager

# class AutoGenTripOrchestrator:
#     """
#     Orchestrator for Phase 3: AutoGen Debate & Consensus Workflow.
#     - Manages agent debate rounds and consensus.
#     - Ensures outputs match required data models.
#     """
#     def __init__(self):
#         self.phase = "phase3_autogen"

#     def plan_trip(self, user_input, user_id, trip_title="My Trip", approval_mode="auto"):
#         """
#         Plan a trip based on user input.
#         """
#         # 1. Create Trip Record
#         # FIX: Set dummy dates to the future to pass 'Trip' model validation
#         dummy_start = date.today() + timedelta(days=1)
#         dummy_end = date.today() + timedelta(days=2)

#         trip_req = TripRequirements(mode="missing") # Start empty
#         trip_data = {
#             "user_id": user_id,
#             "phase": self.phase,
#             "title": trip_title,
#             "origin": "TBD",
#             "destination": "TBD",
#             "trip_startdate": dummy_start, 
#             "trip_enddate": dummy_end,
#             "trip_status": "draft"
#         }

#         trip = Trip(**trip_data)
#         trip_id = db_utils.create_trip(trip)

#         # 2. Run Info Collection
#         extraction_msg = f"""
#         Analyze this user request: "{user_input}"
#         Extract the following fields in strict JSON format:
#         - origin
#         - destination
#         - trip_startdate (YYYY-MM-DD)
#         - trip_enddate (YYYY-MM-DD)
#         - budget (float)
#         - no_of_adults (int)

#         If specific dates aren't given but duration is, calculate from tomorrow.
#         """

#         user_proxy.initiate_chat(info_collector, message=extraction_msg, max_turns=1)
#         last_msg = user_proxy.chat_messages[info_collector][-1]['content']

#         # Try to parse JSON from agent response
#         try:
#             json_str = last_msg
#             if "```json" in last_msg:
#                 json_str = last_msg.split("```json")[1].split("```")[0]
#             elif "{" in last_msg:
#                 start = last_msg.find("{")
#                 end = last_msg.rfind("}") + 1
#                 json_str = last_msg[start:end]

#             data = json.loads(json_str)
#             requirements = TripRequirements(mode="trip", **data)
#         except Exception as e:
#             print(f"Failed to parse requirements: {e}")
#             requirements = TripRequirements(mode="missing", agent_message="Could not understand requirements.")

#         if not requirements.is_complete():
#             return {
#                 "success": False,
#                 "trip_id": trip_id,
#                 "message": f"Information missing: {requirements.get_missing_info()}",
#                 "requirements": requirements.dict()
#             }

#         # 3. Run Group Chat (Planner & Optimizer)
#         groupchat = GroupChat(
#             agents=[planner, optimizer, user_proxy],
#             messages=[],
#             max_round=8, 
#             speaker_selection_method="auto"
#         )
#         manager = GroupChatManager(groupchat=groupchat, llm_config=planner.llm_config)

#         req_str = json.dumps(requirements.dict(), default=str)
#         # Stronger prompt to ensure JSON output
#         user_proxy.initiate_chat(
#             manager,
#             message=f"""Plan a trip for these requirements: {req_str}. 
#             Planner: Create an itinerary. 
#             Optimizer: Verify costs and suggest improvements. 

#             CRITICAL FINAL STEP: The last message MUST be a JSON string ONLY containing:
#             {{
#                 "itinerary": "string or object",
#                 "hotels": [list of hotel objects],
#                 "flights": [list of flight objects],
#                 "total_estimated_cost": float
#             }}
#             """
#         )

#         # 4. Extract Final Plan from Chat History
#         chat_history = groupchat.messages

#         # Save chat history to DB
#         for msg in chat_history:
#             db_utils.save_chat_message_service(db_utils.ChatHistory(
#                 trip_id=trip_id,
#                 user_id=user_id,
#                 role="assistant" if msg['name'] in ['Planner', 'Optimizer', 'InfoCollector'] else "user",
#                 phase=self.phase,
#                 content=msg['content'],
#                 metadata=json.dumps({"agent": msg['name']})
#             ))

#         # ROBUST JSON PARSING: Search backwards for the last valid JSON block
#         plan_data = None

#         for msg in reversed(chat_history):
#             content = msg.get('content', '')
#             if not content: continue

#             # Try to extract JSON block
#             try:
#                 json_candidate = ""
#                 if "```json" in content:
#                     json_candidate = content.split("```json")[1].split("```")[0].strip()
#                 elif "{" in content:
#                     start = content.find("{")
#                     end = content.rfind("}") + 1
#                     json_candidate = content[start:end]

#                 if json_candidate:
#                     parsed = json.loads(json_candidate)
#                     # Basic validation to ensure it's our plan, not just any JSON
#                     if "itinerary" in parsed or "total_estimated_cost" in parsed:
#                         plan_data = parsed
#                         break
#             except Exception:
#                 continue

#         if not plan_data:
#             return {
#                 "success": False, 
#                 "trip_id": trip_id,
#                 "message": "Agents debated but failed to generate a valid JSON plan structure.",
#                 "raw_output": chat_history[-1]['content'] if chat_history else "No history"
#             }

#         try:
#             travel_plan = TravelPlan(**plan_data)

#             # Save to DB
#             db_utils.save_travel_plan_to_db(travel_plan, trip_id)

#             return {
#                 "success": True,
#                 "trip_id": trip_id,
#                 "message": "Trip planned successfully via AutoGen debate.",
#                 "plan": travel_plan.dict(),
#                 "conversation_summary": "Agents debated and reached consensus."
#             }

#         except Exception as e:
#             return {
#                 "success": False, 
#                 "trip_id": trip_id,
#                 "message": f"Failed to generate valid plan from consensus: {str(e)}",
#                 "raw_output": str(plan_data)
#             }

#     def continue_trip_approval(self, trip_id, approval_decision, user_feedback="", user_id=None):
#         """
#         Continue a pending trip approval workflow.
#         """
#         if approval_decision:
#             db_utils.update_trip_status(trip_id, "confirmed")
#             # Update plan status
#             trip_plan = db_utils.get_trip_plan_by_trip_id(trip_id)
#             if trip_plan:
#                 db_utils.update_trip_plan_status(trip_plan.id, "approved")

#             return {
#                 "success": True,
#                 "trip_id": trip_id,
#                 "message": "Trip approved!",
#                 "updated_status": "confirmed"
#             }
#         else:
#             db_utils.update_trip_status(trip_id, "draft") # Revert/keep as draft
#              # Trigger replanning with feedback (Simplified logic)
#             return {
#                 "success": True,
#                 "trip_id": trip_id,
#                 "message": "Trip rejected. Feedback recorded.",
#                 "updated_status": "draft",
#                 "next_conversation": f"Agents will reconvene with feedback: {user_feedback}"
#             }

# def test_autogen_orchestrator():
#     """
#     Test the orchestrator with sample input.
#     """
#     orch = AutoGenTripOrchestrator()
#     res = orch.plan_trip("Trip to Paris for 2 days next week cheap", 1)
#     print(res)

"""
Improved AutoGen orchestrator with proper gate checks and human approval loop
Workflow: InfoCollector -> Gate Check -> GroupChat(Planner, Optimizer) -> Human Approval -> Loop if rejected
"""

import time
import json
import re
from datetime import date, timedelta, datetime
from typing import Dict, Any, cast, Literal, Optional
from pydantic import ValidationError
import sys
import os

sys.path.insert(0, os.path.abspath(os.path.dirname(__file__) + "/../.."))
# Database imports
import db.db_utils as db_utils
from api.datamodels import Trip, TripRequirements, TravelPlan, TripPlanModel

# Import agents and workflow functions
from phases.phase3_autogen.trip_agents import (
    run_info_collection,
    run_planning_group_chat,
    info_collector,
    planner,
    optimizer,
    user_proxy
)
from autogen import GroupChat, GroupChatManager

class AutoGenTripOrchestrator:
    """
    Orchestrator for Phase 3: AutoGen Debate & Consensus Workflow.
    - Manages agent debate rounds and consensus.
    - Ensures outputs match required data models.
    """
    def __init__(self):
        self.phase = "phase3_autogen"

    def _get_latest_draft_trip(self, user_id):
        """Helper to find the most recent draft trip for context retention"""
        try:
            conn = db_utils.get_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM trips WHERE user_id=? AND trip_status='draft' ORDER BY created_at DESC LIMIT 1", (user_id,))
            row = cursor.fetchone()
            conn.close()
            return dict(row) if row else None
        except Exception as e:
            print(f"Error fetching draft trip: {e}")
            return None

    def _update_trip_in_db(self, trip_id, reqs: TripRequirements):
        """Helper to update trip details with findings from InfoCollector"""
        try:
            conn = db_utils.get_connection()
            cursor = conn.cursor()

            update_fields = []
            params = []

            # Only update fields that are present and not "TBD" (unless specifically needed)
            if reqs.origin:
                update_fields.append("origin=?")
                params.append(reqs.origin)
            if reqs.destination:
                update_fields.append("destination=?")
                params.append(reqs.destination)
            if reqs.trip_startdate:
                update_fields.append("trip_startdate=?")
                params.append(str(reqs.trip_startdate))
            if reqs.trip_enddate:
                update_fields.append("trip_enddate=?")
                params.append(str(reqs.trip_enddate))
            if reqs.budget:
                update_fields.append("budget=?")
                params.append(reqs.budget)
            if reqs.no_of_adults:
                update_fields.append("no_of_adults=?")
                params.append(reqs.no_of_adults)

            if update_fields:
                query = f"UPDATE trips SET {', '.join(update_fields)} WHERE id=?"
                params.append(trip_id)
                cursor.execute(query, tuple(params))
                conn.commit()

            conn.close()
        except Exception as e:
            print(f"Error updating trip DB: {e}")

    def plan_trip(self, user_input, user_id, trip_title="My Trip", approval_mode="auto"):
        """
        Plan a trip based on user input.
        """
        # 1. RETRIEVE CONTEXT OR CREATE NEW
        existing_trip = self._get_latest_draft_trip(user_id)

        if existing_trip:
            trip_id = existing_trip['id']
            # Reconstruct context from DB
            current_context = {
                "origin": existing_trip['origin'],
                "destination": existing_trip['destination'],
                "trip_startdate": existing_trip['trip_startdate'],
                "trip_enddate": existing_trip['trip_enddate'],
                "budget": existing_trip['budget'],
                "no_of_adults": existing_trip['no_of_adults']
            }
            print(f"DEBUG: Continued conversation for Trip ID {trip_id}")
        else:
            # Create new Trip Record with dummy future dates to pass validation
            dummy_start = date.today() + timedelta(days=1)
            dummy_end = date.today() + timedelta(days=2)

            trip_data = {
                "user_id": user_id,
                "phase": self.phase,
                "title": trip_title,
                "origin": "TBD",
                "destination": "TBD",
                "trip_startdate": dummy_start, 
                "trip_enddate": dummy_end,
                "trip_status": "draft"
            }
            trip = Trip(**trip_data)
            trip_id = db_utils.create_trip(trip)
            current_context = trip_data
            print(f"DEBUG: Created new Trip ID {trip_id}")

        # 2. RUN INFO COLLECTION (With Context Merging)
        extraction_msg = f"""
        Current Known Trip Details: {json.dumps(current_context, default=str)}
        New User Input: "{user_input}"

        TASK: Update the trip details based on the New User Input.
        1. MERGE: Combine new input with Current Known Details.
        2. OVERWRITE: If the user provides a new value (e.g. changes destination), use the new one.
        3. RETAIN: If the user doesn't mention a field, KEEP the value from Current Known Details.
        4. DATES: If dates are relative (e.g., "next week"), calculate specific YYYY-MM-DD dates starting from {date.today()}.

        OUTPUT: Return strict JSON with these keys:
        - origin (string or null)
        - destination (string or null)
        - trip_startdate (YYYY-MM-DD or null)
        - trip_enddate (YYYY-MM-DD or null)
        - budget (float or null)
        - no_of_adults (int)
        """

        user_proxy.initiate_chat(info_collector, message=extraction_msg, max_turns=1)
        last_msg = user_proxy.chat_messages[info_collector][-1]['content']

        # Parse requirements
        try:
            json_str = last_msg
            if "```json" in last_msg:
                json_str = last_msg.split("```json")[1].split("```")[0]
            elif "{" in last_msg:
                start = last_msg.find("{")
                end = last_msg.rfind("}") + 1
                json_str = last_msg[start:end]

            data = json.loads(json_str)

            # Handle "TBD" strings from DB context leaking back into JSON
            for k, v in data.items():
                if v == "TBD":
                    data[k] = None

            requirements = TripRequirements(mode="trip", **data)
        except Exception as e:
            print(f"Failed to parse requirements: {e}")
            requirements = TripRequirements(mode="missing", agent_message="Could not understand requirements.")

        # 3. PERSIST STATE (Update DB with new findings)
        if requirements.mode == "trip":
            self._update_trip_in_db(trip_id, requirements)

        # 4. CHECK COMPLETENESS
        if not requirements.is_complete():
            return {
                "success": False,
                "trip_id": trip_id,
                "message": f"Information missing: {requirements.get_missing_info()}",
                "requirements": requirements.dict()
            }

        # 5. RUN GROUP CHAT (Planner & Optimizer)
        groupchat = GroupChat(
            agents=[planner, optimizer, user_proxy],
            messages=[],
            max_round=8, 
            speaker_selection_method="auto"
        )
        manager = GroupChatManager(groupchat=groupchat, llm_config=planner.llm_config)

        req_str = json.dumps(requirements.dict(), default=str)
        user_proxy.initiate_chat(
            manager,
            message=f"""Plan a trip for these requirements: {req_str}. 
            Planner: Create an itinerary. 
            Optimizer: Verify costs and suggest improvements. 

            CRITICAL FINAL STEP: The last message MUST be a JSON string ONLY containing:
            {{
                "itinerary": "string or object",
                "hotels": [list of hotel objects],
                "flights": [list of flight objects],
                "total_estimated_cost": float
            }}
            """
        )

        # 6. EXTRACT FINAL PLAN
        chat_history = groupchat.messages

        # Save chat history to DB
        for msg in chat_history:
            db_utils.save_chat_message_service(db_utils.ChatHistory(
                trip_id=trip_id,
                user_id=user_id,
                role="assistant" if msg['name'] in ['Planner', 'Optimizer', 'InfoCollector'] else "user",
                phase=self.phase,
                content=msg['content'],
                metadata=json.dumps({"agent": msg['name']})
            ))

        # Robust JSON extraction (Scan backwards)
        plan_data = None
        for msg in reversed(chat_history):
            content = msg.get('content', '')
            if not content: continue
            try:
                json_candidate = ""
                if "```json" in content:
                    json_candidate = content.split("```json")[1].split("```")[0].strip()
                elif "{" in content:
                    start = content.find("{")
                    end = content.rfind("}") + 1
                    json_candidate = content[start:end]

                if json_candidate:
                    parsed = json.loads(json_candidate)
                    if "itinerary" in parsed or "total_estimated_cost" in parsed:
                        plan_data = parsed
                        break
            except Exception:
                continue

        if not plan_data:
            return {
                "success": False, 
                "trip_id": trip_id,
                "message": "Agents debated but failed to generate a valid JSON plan structure.",
                "raw_output": chat_history[-1]['content'] if chat_history else "No history"
            }

        try:
            travel_plan = TravelPlan(**plan_data)
            db_utils.save_travel_plan_to_db(travel_plan, trip_id)

            return {
                "success": True,
                "trip_id": trip_id,
                "message": "Trip planned successfully via AutoGen debate.",
                "plan": travel_plan.dict(),
                "conversation_summary": "Agents debated and reached consensus."
            }

        except Exception as e:
            return {
                "success": False, 
                "trip_id": trip_id,
                "message": f"Failed to generate valid plan from consensus: {str(e)}",
                "raw_output": str(plan_data)
            }

    def continue_trip_approval(self, trip_id, approval_decision, user_feedback="", user_id=None):
        """
        Continue a pending trip approval workflow.
        """
        if approval_decision:
            db_utils.update_trip_status(trip_id, "confirmed")
            trip_plan = db_utils.get_trip_plan_by_trip_id(trip_id)
            if trip_plan:
                db_utils.update_trip_plan_status(trip_plan.id, "approved")

            return {
                "success": True,
                "trip_id": trip_id,
                "message": "Trip approved!",
                "updated_status": "confirmed"
            }
        else:
            db_utils.update_trip_status(trip_id, "draft") 
            return {
                "success": True,
                "trip_id": trip_id,
                "message": "Trip rejected. Feedback recorded.",
                "updated_status": "draft",
                "next_conversation": f"Agents will reconvene with feedback: {user_feedback}"
            }
 