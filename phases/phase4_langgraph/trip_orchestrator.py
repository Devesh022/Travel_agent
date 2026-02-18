# """
# Phase 4: Travel Orchestrator with LangGraph
# """

# from typing import Dict, Any, Literal
# from langgraph.graph import StateGraph, START, END
# from langgraph.checkpoint.memory import MemorySaver
# from langchain_core.messages import HumanMessage
# import json
# import sys
# import os
# from datetime import datetime, timedelta

# # Add root path to ensure imports work
# sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

# # Local imports
# from phases.phase4_langgraph.trip_agents import (
#     TravelState, 
#     info_collector_node, 
#     planner_node, 
#     optimizer_node,
#     approval_node, 
#     completion_node, 
#     error_recovery_node
# )
# from api.datamodels import Trip, TripRequirements, TravelPlan
# from db import db_utils

# class LangGraphTripOrchestrator:
#     """
#     Orchestrator for Phase 4: LangGraph Stateful Workflow.
#     """
#     def __init__(self):
#         self.phase = "phase4_langgraph"
#         self.checkpointer = MemorySaver()
#         self.workflow = self._build_graph()

#     def _build_graph(self):
#         """Define the StateGraph structure"""
#         workflow = StateGraph(TravelState)

#         # Add Nodes
#         workflow.add_node("info_collector", info_collector_node)
#         workflow.add_node("planner", planner_node)
#         workflow.add_node("optimizer", optimizer_node)
#         workflow.add_node("approval", approval_node)
#         workflow.add_node("error_recovery", error_recovery_node)
#         workflow.add_node("completion", completion_node)

#         # Add Edges
#         workflow.add_edge(START, "info_collector")

#         # Conditional Edge from InfoCollector
#         def route_info(state):
#             # If error exists, go to recovery
#             if state.get("error"):
#                 return "error_recovery"

#             reqs = state.get("requirements", {})

#             # FIX: Ensure 'mode' is handled correctly to avoid duplicate kwarg error
#             reqs_copy = reqs.copy()
#             reqs_copy["mode"] = "trip"

#             # Check completeness using the Pydantic model logic
#             model = TripRequirements(**reqs_copy)

#             if model.is_complete():
#                 return "planner"

#             # If incomplete, stop and wait for user input
#             return "END" 

#         workflow.add_conditional_edges(
#             "info_collector",
#             route_info,
#             {
#                 "planner": "planner",
#                 "error_recovery": "error_recovery",
#                 "END": END
#             }
#         )

#         # Planner -> Optimizer
#         workflow.add_edge("planner", "optimizer")

#         # Optimizer -> Approval
#         workflow.add_edge("optimizer", "approval")

#         # Approval -> Human (Breakpoint) -> Conditional
#         workflow.add_edge("approval", END) 

#         # Error recovery -> END
#         workflow.add_edge("error_recovery", END)

#         # Compile with checkpointer and interrupt
#         return workflow.compile(
#             checkpointer=self.checkpointer,
#             interrupt_before=["approval"]
#         )

#     def plan_trip(self, user_id, user_input, phase="phase4_langgraph", trip_title="My Trip"):
#         """
#         Plan a trip using LangGraph workflow.
#         """
#         # We use a deterministic thread_id based on user_id for this lab's simplicity.
#         thread_id = f"user_{user_id}_active_trip"

#         # Initialize state config with higher recursion limit
#         config = {
#             "configurable": {"thread_id": thread_id},
#             "recursion_limit": 50
#         }

#         # Check if graph has history
#         current_state = self.workflow.get_state(config)

#         if not current_state.values:
#             # START NEW TRIP
#             print(f"Starting new workflow for thread {thread_id}")

#             # Use future dates for placeholder to pass Pydantic validation
#             today = datetime.now().date()
#             start_placeholder = today + timedelta(days=1)
#             end_placeholder = today + timedelta(days=2)

#             # Create DB Record
#             new_trip = Trip(
#                 user_id=user_id,
#                 phase=self.phase,
#                 title=trip_title,
#                 origin="TBD", destination="TBD",
#                 trip_startdate=start_placeholder, 
#                 trip_enddate=end_placeholder, 
#                 trip_status="draft"
#             )
#             trip_id = db_utils.create_trip(new_trip)

#             initial_state = {
#                 "trip_id": trip_id,
#                 "user_id": user_id,
#                 "messages": [HumanMessage(content=user_input)],
#                 "requirements": {},
#                 "travel_plan": {},
#                 "optimization_result": {},
#                 "error": None
#             }

#             # Run Graph
#             result = self.workflow.invoke(initial_state, config=config)
#         else:
#             # CONTINUE EXISTING
#             print(f"Resuming workflow for thread {thread_id}")
#             # Add new user message
#             result = self.workflow.invoke(
#                 {"messages": [HumanMessage(content=user_input)]}, 
#                 config=config
#             )

#         # Extract outputs
#         final_state = self.workflow.get_state(config).values

#         return {
#             "success": True,
#             "trip_id": final_state.get("trip_id"),
#             "message": "Workflow executed.",
#             "requirements": final_state.get("requirements"),
#             "plan": final_state.get("travel_plan"),
#             "optimization": final_state.get("optimization_result"),
#             "awaiting_approval": "approval" in str(result) or "Wait" in str(final_state.get("messages", [])[-1])
#         }

#     def continue_trip_approval(self, trip_id, approval_decision, user_feedback="", user_id=None):
#         """
#         Resume workflow after human approval.
#         """
#         thread_id = f"user_{user_id}_active_trip"
#         config = {"configurable": {"thread_id": thread_id}}

#         # Update State with decision
#         if approval_decision:
#             db_utils.update_trip_status(trip_id, "confirmed")
#             return {"success": True, "message": "Trip Approved and Confirmed!", "status": "confirmed"}
#         else:
#             # Resume graph with feedback to trigger re-planning
#             db_utils.update_trip_status(trip_id, "draft")

#             return {
#                 "success": True, 
#                 "message": "Trip rejected. Please provide new requirements.", 
#                 "status": "draft",
#                 "next_node": "info_collector"
#             }
 

"""
Phase 4: Travel Orchestrator with LangGraph
"""

from typing import Dict, Any, Literal
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver
from langchain_core.messages import HumanMessage
import json
import sys
import os
from datetime import datetime, timedelta

# Add root path to ensure imports work
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

# Local imports
from phases.phase4_langgraph.trip_agents import (
    TravelState, 
    info_collector_node, 
    planner_node, 
    optimizer_node,
    approval_node, 
    completion_node, 
    error_recovery_node
)
from api.datamodels import Trip, TripRequirements, TravelPlan
from db import db_utils

class LangGraphTripOrchestrator:
    """
    Orchestrator for Phase 4: LangGraph Stateful Workflow.
    """
    def __init__(self):
        self.phase = "phase4_langgraph"
        self.checkpointer = MemorySaver()
        self.workflow = self._build_graph()

    def _build_graph(self):
        """Define the StateGraph structure"""
        workflow = StateGraph(TravelState)

        # Add Nodes
        workflow.add_node("info_collector", info_collector_node)
        workflow.add_node("planner", planner_node)
        workflow.add_node("optimizer", optimizer_node)
        workflow.add_node("approval", approval_node)
        workflow.add_node("error_recovery", error_recovery_node)
        workflow.add_node("completion", completion_node)

        # Add Edges
        workflow.add_edge(START, "info_collector")

        # Conditional Edge from InfoCollector
        def route_info(state):
            if state.get("error"):
                return "error_recovery"

            reqs = state.get("requirements", {})

            # Clean copy for checking
            reqs_copy = reqs.copy()
            for key in ["mode", "error", "missing_fields", "agent_message"]:
                if key in reqs_copy: del reqs_copy[key]

            model = TripRequirements(mode="trip", **reqs_copy)

            if model.is_complete():
                return "planner"

            return "END" # Wait for user

        workflow.add_conditional_edges(
            "info_collector",
            route_info,
            {
                "planner": "planner",
                "error_recovery": "error_recovery",
                "END": END
            }
        )

        # Planner -> Optimizer
        workflow.add_edge("planner", "optimizer")

        # Optimizer -> Approval
        workflow.add_edge("optimizer", "approval")

        # Approval -> Conditional (Completion or InfoCollector)
        def route_approval(state):
            if state.get("approval_status") is True:
                return "completion"
            elif state.get("approval_status") is False:
                return "info_collector" # Loop back for revisions
            return END # Should stop here if no decision yet (Wait)

        workflow.add_conditional_edges(
            "approval",
            route_approval,
            {
                "completion": "completion",
                "info_collector": "info_collector",
                END: END
            }
        )

        workflow.add_edge("completion", END)
        workflow.add_edge("error_recovery", END)

        return workflow.compile(
            checkpointer=self.checkpointer,
            interrupt_before=["approval"]
        )

    def plan_trip(self, user_id, user_input, phase="phase4_langgraph", trip_title="My Trip"):
        """
        Plan a trip using LangGraph workflow.
        Handles multi-turn conversations by reusing draft trips.
        """
        thread_id = f"user_{user_id}_active_trip"

        config = {
            "configurable": {"thread_id": thread_id},
            "recursion_limit": 50
        }

        # Check if graph has history
        current_state = self.workflow.get_state(config)
        trip_id = None

        # 1. Attempt to reuse existing draft trip from state
        if current_state.values and current_state.values.get("trip_id"):
            stored_trip_id = current_state.values.get("trip_id")
            # Verify it is still a draft in DB
            existing_trip = db_utils.get_trip_by_id(stored_trip_id)
            if existing_trip and existing_trip.trip_status == "draft":
                trip_id = stored_trip_id
                print(f"Continuing existing draft trip ID: {trip_id}")

        # 2. If no valid draft trip found, create a new one
        if not trip_id:
            print(f"Starting new workflow for thread {thread_id}")
            today = datetime.now().date()
            start_placeholder = today + timedelta(days=1)
            end_placeholder = today + timedelta(days=2)

            new_trip = Trip(
                user_id=user_id,
                phase=self.phase,
                title=trip_title,
                origin="TBD", destination="TBD",
                trip_startdate=start_placeholder, 
                trip_enddate=end_placeholder, 
                trip_status="draft"
            )
            trip_id = db_utils.create_trip(new_trip)

            # Force clear state for fresh start
            initial_state = {
                "trip_id": trip_id,
                "user_id": user_id,
                "messages": [HumanMessage(content=user_input)],
                "requirements": {},
                "travel_plan": {},
                "optimization_result": {},
                "error": None,
                "approval_status": None
            }
            result = self.workflow.invoke(initial_state, config=config)

        else:
            # 3. Continue existing flow
            print(f"Resuming workflow for thread {thread_id}")
            result = self.workflow.invoke(
                {"messages": [HumanMessage(content=user_input)], "trip_id": trip_id}, 
                config=config
            )

        final_state = self.workflow.get_state(config).values
        next_steps = self.workflow.get_state(config).next
        awaiting_approval = "approval" in next_steps

        return {
            "success": True,
            "trip_id": final_state.get("trip_id"),
            "message": "Workflow executed.",
            "requirements": final_state.get("requirements"),
            "plan": final_state.get("travel_plan"),
            "optimization": final_state.get("optimization_result"),
            "awaiting_approval": awaiting_approval
        }

    def continue_trip_approval(self, trip_id, approval_decision, user_feedback="", user_id=None):
        """
        Resume workflow after human approval.
        """
        thread_id = f"user_{user_id}_active_trip"
        config = {"configurable": {"thread_id": thread_id}}

        status = "confirmed" if approval_decision else "draft"
        db_utils.update_trip_status(trip_id, status)

        print(f"Resuming graph for approval: {approval_decision}")

        resume_update = {
            "approval_status": approval_decision,
            "user_feedback": user_feedback
        }

        self.workflow.update_state(config, resume_update)
        result = self.workflow.invoke(None, config=config)

        if approval_decision:
             return {"success": True, "message": "Trip Approved and Confirmed!", "status": "confirmed"}
        else:
            return {
                "success": True, 
                "message": "Trip rejected. Workflow reset to requirements gathering.", 
                "status": "draft",
                "next_node": "info_collector"
            }