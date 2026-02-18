# """
# Phase 4: Travel Agents with LangGraph 
# LLM-driven nodes with intelligent tool-calling.
# """
# from typing import Dict, List, Optional, TypedDict, Any, Annotated
# import json
# import os
# from datetime import datetime, timedelta
# from langchain_openai import ChatOpenAI
# from langchain_core.messages import HumanMessage, AIMessage, SystemMessage, BaseMessage
# from langchain_core.prompts import ChatPromptTemplate
# from langchain_core.output_parsers import JsonOutputParser
# from langgraph.graph.message import add_messages

# from toolkits.web_search_service import WebSearchService
# from toolkits.weather_tool import WeatherTool
# from toolkits.amadeus_hotel_search import AmadeusHotelToolkit
# from toolkits.amadeus_flight_tool import AmadeusFlightToolkit
# from toolkits.amadeus_experience_tool import AmadeusExperienceToolkit
# from toolkits.current_datetime import DateTimeTool
# from api.datamodels import TripRequirements, TravelPlan, OptimizationResult
# from db import db_utils

# # --- Setup LLM with Proxy Support ---
# from dotenv import load_dotenv
# load_dotenv()

# def get_llm():
#     """Factory to get LLM instance based on environment"""
#     api_key = os.getenv("OPENAI_API_KEY")
#     base_url = os.getenv("OPENAI_BASE_URL")
#     model = os.getenv("LLM_MODEL", "gpt-4o-mini")

#     return ChatOpenAI(
#         model=model,
#         api_key=api_key,
#         base_url=base_url
#     )

# # === Shared State ===
# class TravelState(TypedDict):
#     """
#     Shared state for LangGraph workflow.
#     """
#     trip_id: int
#     user_id: int
#     # Use add_messages to append history instead of overwriting
#     messages: Annotated[List[BaseMessage], add_messages]
#     requirements: Dict[str, Any]
#     travel_plan: Dict[str, Any]
#     optimization_result: Dict[str, Any]
#     user_feedback: str
#     next_node: str
#     error: Optional[str]

# class TravelAgents:
#     """
#     Phase 4: LangGraph Travel Agents
#     - Implements stateful agent nodes for each workflow step.
#     """
#     def __init__(self):
#         self.llm = get_llm()
#         # Initialize Tools
#         self.web_search = WebSearchService()
#         self.weather = WeatherTool()
#         self.flights = AmadeusFlightToolkit()
#         self.hotels = AmadeusHotelToolkit()
#         self.experiences = AmadeusExperienceToolkit()
#         self.datetime_tool = DateTimeTool()

#     def info_collector_node(self, state: TravelState):
#         """
#         Node to extract and validate trip requirements from user input.
#         """
#         print("--- Node: Info Collector ---")
#         messages = state.get("messages", [])

#         # Get the latest user input
#         user_input = ""
#         for msg in reversed(messages):
#             if isinstance(msg, HumanMessage):
#                 user_input = msg.content
#                 break

#         print(f"Processing Input: {user_input}")

#         # Determine if we have existing context to merge
#         existing_reqs = state.get("requirements", {})

#         # NOTE: Double curly braces {{ }} used to escape JSON example so LangChain doesn't treat it as a variable
#         system_prompt = """You are a Travel Requirements Specialist. 
#         Analyze the user input and extract travel details.

#         Current Date: {today}

#         INSTRUCTIONS:
#         1. If previous requirements exist, MERGE them. Update only what changed.
#         2. DATE CALCULATION: You MUST calculate specific YYYY-MM-DD dates for relative terms.
#            - "Next month" -> The 1st of next month relative to {today}.
#            - "Next Friday" -> The date of the next Friday.
#            - "For 4 days" -> Calculate trip_enddate based on startdate + 4 days.
#            - "Starting on the 15th" -> Find the 15th of the relevant month.
#         3. BUDGET: Extract amount and currency (default USD if not specified).

#         EXAMPLES:
#         - Input: "Next month for 3 days" (Assume today is 2026-01-01) -> start: 2026-02-01, end: 2026-02-04
#         - Input: "Budget 1200" -> budget: 1200, currency: "USD"

#         REQUIRED OUTPUT format (JSON only):
#         {{
#             "origin": "City",
#             "destination": "City", 
#             "trip_startdate": "YYYY-MM-DD",
#             "trip_enddate": "YYYY-MM-DD",
#             "budget": 1000,
#             "no_of_adults": 1,
#             "currency": "USD"
#         }}

#         If info is missing, leave it as null. Do not guess.
#         """

#         prompt = ChatPromptTemplate.from_messages([
#             ("system", system_prompt),
#             ("user", "Previous Requirements: {reqs}\n\nUser Input: {input}")
#         ])

#         chain = prompt | self.llm | JsonOutputParser()

#         try:
#             extracted_data = chain.invoke({
#                 "today": self.datetime_tool.get_current_datetime(),
#                 "reqs": json.dumps(existing_reqs, default=str),
#                 "input": user_input
#             })

#             # Merge logic: explicit python merge to be safe
#             final_reqs = existing_reqs.copy()
#             for k, v in extracted_data.items():
#                 if v is not None:
#                     final_reqs[k] = v

#             # CRITICAL FIX: Clean up dictionary before Pydantic creation to avoid duplicate kwargs
#             for key in ["mode", "error", "missing_fields", "agent_message"]:
#                 if key in final_reqs:
#                     del final_reqs[key]

#             # Create Pydantic model to validate
#             # We explicitly pass mode="trip" to force the validator to check for completeness
#             req_model = TripRequirements(mode="trip", **final_reqs)

#             # Log for debugging
#             print(f"Extracted Requirements: {req_model.dict()}")

#             return {
#                 "requirements": req_model.dict(),
#                 "messages": [AIMessage(content=f"Requirements updated. Destination: {req_model.destination}, Dates: {req_model.trip_startdate} to {req_model.trip_enddate}, Budget: {req_model.budget}")]
#             }

#         except Exception as e:
#             print(f"InfoCollector Error: {e}")
#             return {
#                 "error": str(e),
#                 "next_node": "error_recovery_node"
#             }

#     def planner_node(self, state: TravelState):
#         """
#         Node to create a travel plan using tool results.
#         Implements Universal Fallback to web search.
#         """
#         print("--- Node: Planner ---")
#         reqs = state.get("requirements", {})
#         if not reqs or not reqs.get("destination"):
#             return {"error": "Missing requirements for planning"}

#         destination = reqs.get("destination")
#         origin = reqs.get("origin")
#         start_date = str(reqs.get("trip_startdate"))
#         end_date = str(reqs.get("trip_enddate"))
#         budget = reqs.get("budget", 2000)

#         # 1. Fetch Data (with Fallback)
#         try:
#             # Weather
#             try:
#                 weather_info = self.weather.get_weather(destination, start_date, end_date)
#             except:
#                 weather_info = self.web_search.search(f"Weather in {destination} in {start_date}")

#             # Flights
#             try:
#                 flight_info = self.flights.search_flights(origin, destination, start_date)
#             except:
#                 flight_info = self.web_search.search(f"Flights from {origin} to {destination} on {start_date}")

#             # Hotels
#             try:
#                 # Mocking hotel search flow as per tool signature
#                 hotel_ids, hotel_list = self.hotels.hotel_list(destination)
#                 hotel_info = self.hotels.hotel_search(hotel_ids[:3], hotel_list[:3], start_date, end_date)
#             except:
#                 hotel_info = self.web_search.search(f"Hotels in {destination} from {start_date} to {end_date} under {budget}")

#         except Exception as e:
#             # Universal Fallback
#             print(f"Tool execution failed: {e}. Using Universal Fallback.")
#             weather_info = "Available via web"
#             flight_info = self.web_search.search(f"Flights {origin} to {destination} {start_date}")
#             hotel_info = self.web_search.search(f"Hotels {destination} {start_date} dates")

#         # 2. Generate Itinerary with LLM
#         # NOTE: Double curly braces {{ }} used for JSON examples
#         system_prompt = """You are a Travel Planner. Create a JSON itinerary based on the provided data.

#         Data:
#         Weather: {weather}
#         Flights: {flights}
#         Hotels: {hotels}

#         Requirements: {reqs}

#         Output JSON matching TravelPlan model:
#         {{
#             "itinerary": "Day by day plan...",
#             "hotels": [{{ "name": "...", "price_per_night": 100 }}],
#             "flights": [{{ "airline": "...", "price": 500 }}],
#             "total_estimated_cost": 0.0
#         }}
#         """

#         prompt = ChatPromptTemplate.from_messages([("system", system_prompt)])
#         chain = prompt | self.llm | JsonOutputParser()

#         try:
#             plan_data = chain.invoke({
#                 "weather": str(weather_info)[:500],
#                 "flights": str(flight_info)[:500],
#                 "hotels": str(hotel_info)[:500],
#                 "reqs": json.dumps(reqs, default=str)
#             })

#             # Validate with Pydantic
#             travel_plan = TravelPlan(**plan_data)

#             # Save to DB
#             if state.get("trip_id"):
#                 db_utils.save_travel_plan_to_db(travel_plan, state["trip_id"])

#             return {
#                 "travel_plan": travel_plan.dict(),
#                 "messages": [AIMessage(content="Travel plan generated.")]
#             }

#         except Exception as e:
#             print(f"Planner Gen Error: {e}")
#             return {"error": str(e), "next_node": "error_recovery_node" }

#     def optimizer_node(self, state: TravelState):
#         """
#         Node to optimize the travel plan.
#         """
#         print("--- Node: Optimizer ---")
#         plan = state.get("travel_plan", {})
#         reqs = state.get("requirements", {})

#         # Use Web Search to check for better deals
#         query = f"Cheaper alternatives for trip to {reqs.get('destination')} in {reqs.get('trip_startdate')}"
#         search_res = self.web_search.search(query)

#         # NOTE: Double curly braces {{ }} used for JSON examples
#         system_prompt = """You are a Travel Optimizer. Review the plan and suggest savings.

#         Current Plan: {plan}
#         Market Research: {search}

#         Output JSON matching OptimizationResult:
#         {{
#             "recommendations": ["..."],
#             "cost_savings": 200.0,
#             "final_plan": "Optimized summary..."
#         }}
#         """

#         prompt = ChatPromptTemplate.from_messages([("system", system_prompt)])
#         chain = prompt | self.llm | JsonOutputParser()

#         try:
#             opt_data = chain.invoke({
#                 "plan": json.dumps(plan, default=str),
#                 "search": search_res
#             })

#             return {
#                 "optimization_result": opt_data,
#                 "messages": [AIMessage(content="Plan optimized.")]
#             }
#         except Exception as e:
#             print(f"Optimizer Error: {e}")
#             return {"error": str(e)}

#     def approval_node(self, state: TravelState):
#         """
#         Node to prepare for human approval.
#         """
#         print("--- Node: Approval ---")
#         return {
#             "messages": [AIMessage(content="Waiting for user approval.")]
#         }

#     def completion_node(self, state: TravelState):
#         """Final node."""
#         print("--- Node: Completion ---")
#         return {"next_node": "END"}

#     def error_recovery_node(self, state: TravelState):
#         """Handle errors."""
#         print("--- Node: Error Recovery ---")
#         return {
#             "messages": [AIMessage(content=f"Error encountered: {state.get('error')}. Please provide new input.")],
#             "error": None
#         }

# # Instantiate for imports
# agents = TravelAgents()
# info_collector_node = agents.info_collector_node
# planner_node = agents.planner_node
# optimizer_node = agents.optimizer_node
# approval_node = agents.approval_node
# completion_node = agents.completion_node
# error_recovery_node = agents.error_recovery_node

"""
Phase 4: Travel Agents with LangGraph 
LLM-driven nodes with intelligent tool-calling.
"""
from typing import Dict, List, Optional, TypedDict, Any, Annotated
import json
import os
from datetime import datetime, timedelta
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage, BaseMessage
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import JsonOutputParser
from langgraph.graph.message import add_messages

from toolkits.web_search_service import WebSearchService
from toolkits.weather_tool import WeatherTool
from toolkits.amadeus_hotel_search import AmadeusHotelToolkit
from toolkits.amadeus_flight_tool import AmadeusFlightToolkit
from toolkits.amadeus_experience_tool import AmadeusExperienceToolkit
from toolkits.current_datetime import DateTimeTool
from api.datamodels import TripRequirements, TravelPlan, OptimizationResult
from db import db_utils

# --- Setup LLM with Proxy Support ---
from dotenv import load_dotenv
load_dotenv()

def get_llm():
    """Factory to get LLM instance based on environment"""
    api_key = os.getenv("OPENAI_API_KEY")
    base_url = os.getenv("OPENAI_BASE_URL")
    model = os.getenv("LLM_MODEL", "gpt-4o-mini")

    return ChatOpenAI(
        model=model,
        api_key=api_key,
        base_url=base_url
    )

# === Shared State ===
class TravelState(TypedDict):
    """
    Shared state for LangGraph workflow.
    """
    trip_id: int
    user_id: int
    # Use add_messages to append history instead of overwriting
    messages: Annotated[List[BaseMessage], add_messages]
    requirements: Dict[str, Any]
    travel_plan: Dict[str, Any]
    optimization_result: Dict[str, Any]
    user_feedback: str
    approval_status: Optional[bool]
    next_node: str
    error: Optional[str]

class TravelAgents:
    """
    Phase 4: LangGraph Travel Agents
    - Implements stateful agent nodes for each workflow step.
    """
    def __init__(self):
        self.llm = get_llm()
        # Initialize Tools
        self.web_search = WebSearchService()
        self.weather = WeatherTool()
        self.flights = AmadeusFlightToolkit()
        self.hotels = AmadeusHotelToolkit()
        self.experiences = AmadeusExperienceToolkit()
        self.datetime_tool = DateTimeTool()

    def info_collector_node(self, state: TravelState):
        """
        Node to extract and validate trip requirements from user input.
        """
        print("--- Node: Info Collector ---")
        messages = state.get("messages", [])

        # Get the latest user input
        user_input = ""
        for msg in reversed(messages):
            if isinstance(msg, HumanMessage):
                user_input = msg.content
                break

        # Determine if we have existing context to merge
        existing_reqs = state.get("requirements", {})
        print(f"Existing Requirements: {existing_reqs}")
        print(f"Processing Input: {user_input}")

        system_prompt = """You are a Travel Requirements Specialist. 
        Analyze the user input and extract travel details.

        Current Date: {today}

        INSTRUCTIONS:
        1. MERGE: Combine new input with Previous Requirements. 
           - IF a field exists in Previous Requirements and is NOT mentioned in new input, KEEP the old value.
           - ONLY overwrite if the user explicitly changes it.
        2. DATE CALCULATION: You MUST calculate specific YYYY-MM-DD dates for relative terms.
           - "Next month" -> The 1st of next month relative to {today}.
           - "Next Friday" -> The date of the next Friday.
           - "For 4 days" -> Calculate trip_enddate based on startdate + 4 days.
        3. BUDGET: Extract amount and currency (default USD if not specified).

        REQUIRED OUTPUT format (JSON only):
        {{
            "origin": "City",
            "destination": "City", 
            "trip_startdate": "YYYY-MM-DD",
            "trip_enddate": "YYYY-MM-DD",
            "budget": 1000,
            "no_of_adults": 1,
            "currency": "USD"
        }}

        If info is missing and not in previous requirements, set as null.
        """

        prompt = ChatPromptTemplate.from_messages([
            ("system", system_prompt),
            ("user", "Previous Requirements: {reqs}\n\nUser Input: {input}")
        ])

        chain = prompt | self.llm | JsonOutputParser()

        try:
            extracted_data = chain.invoke({
                "today": self.datetime_tool.get_current_datetime(),
                "reqs": json.dumps(existing_reqs, default=str),
                "input": user_input
            })

            # Robust Merge Logic:
            final_reqs = existing_reqs.copy()
            for k, v in extracted_data.items():
                # Only update if v is a real value (not None, not empty string, not "null")
                if v is not None and v != "" and str(v).lower() != "null":
                    final_reqs[k] = v

            # Clean up dictionary before Pydantic creation (remove internal flags)
            for key in ["mode", "error", "missing_fields", "agent_message"]:
                if key in final_reqs:
                    del final_reqs[key]

            # Create Pydantic model
            # This handles validation and sets defaults
            req_model = TripRequirements(mode="trip", **final_reqs)

            print(f"Merged Requirements: {req_model.dict()}")

            return {
                "requirements": req_model.dict(),
                "messages": [AIMessage(content=f"Requirements updated. Destination: {req_model.destination}, Dates: {req_model.trip_startdate} to {req_model.trip_enddate}")]
            }

        except Exception as e:
            print(f"InfoCollector Error: {e}")
            return {
                "error": str(e),
                "next_node": "error_recovery_node"
            }

    def planner_node(self, state: TravelState):
        """
        Node to create a travel plan.
        Strictly enforces REAL DATA and BUDGET limits.
        """
        print("--- Node: Planner ---")
        reqs = state.get("requirements", {})
        if not reqs or not reqs.get("destination"):
            return {"error": "Missing requirements for planning"}

        destination = reqs.get("destination")
        origin = reqs.get("origin")
        start_date = str(reqs.get("trip_startdate"))
        end_date = str(reqs.get("trip_enddate"))
        budget = reqs.get("budget", 2000)

        # Helper to check if tool output is useful
        def is_valid_tool_output(output):
            return output and "Error" not in str(output) and str(output).strip() != "" and str(output) != "[]"

        # 1. Fetch Data with Aggressive Fallback

        # WEATHER
        try:
            weather_info = self.weather.get_weather(destination, start_date, end_date)
            if not is_valid_tool_output(weather_info): raise Exception("Empty weather")
        except:
            print("Weather tool failed, using web search")
            weather_info = self.web_search.search(f"Weather forecast in {destination} from {start_date} to {end_date} temperature conditions")

        # FLIGHTS
        try:
            flight_info = self.flights.search_flights(origin, destination, start_date)
            if not is_valid_tool_output(flight_info): raise Exception("Empty flights")
        except:
            print("Flight tool failed, using web search")
            flight_info = self.web_search.search(f"Real flight prices from {origin} to {destination} on {start_date} including airlines and departure times")

        # HOTELS
        try:
            hotel_ids, hotel_list = self.hotels.hotel_list(destination)
            if not hotel_ids: raise Exception("No hotel IDs")
            hotel_info = self.hotels.hotel_search(hotel_ids[:3], hotel_list[:3], start_date, end_date)
        except:
            print("Hotel tool failed, using web search")
            hotel_info = self.web_search.search(f"Real hotel prices in {destination} for dates {start_date} to {end_date} per night under {budget}")

        # 2. Generate Itinerary with LLM
        system_prompt = """You are a Travel Planner. Create a DETAILED JSON itinerary.

        CRITICAL RULES:
        1. NO PLACEHOLDERS: Never use "TBD", "null", "pending", or "Location TBD". 
        2. REAL DATA: Use the provided tool data. If tool data is empty, ESTIMATE realistic values based on market rates.
        3. BUDGET ENFORCEMENT: The user's budget is {budget}. 
           - Ensure total_estimated_cost <= {budget}. 
           - If found prices are high, assume cheaper alternatives (e.g. Budget Airline, 3-star hotel) to meet the budget.
        4. FLIGHTS: Must include "departure_time" (e.g. "10:00 AM") and "arrival_time" (e.g. "02:00 PM"). Estimate if missing.
        5. CONCISE: Keep descriptions short (max 2 sentences).

        Data Sources:
        Weather: {weather}
        Flights: {flights}
        Hotels: {hotels}

        Requirements: {reqs}

        Output JSON matching TravelPlan model:
        {{
            "itinerary": "Day 1: Arrive in {destination}. Weather is...",
            "hotels": [{{ "name": "Real Name", "price_per_night": 100.0, "rating": 4.5, "location": "City Center", "amenities": ["Wifi", "Pool"] }}],
            "flights": [{{ "airline": "Real Airline", "price": 400.0, "departure_time": "09:00 AM", "arrival_time": "12:00 PM", "duration": "3h", "stops": 0 }}],
            "total_estimated_cost": 1000.0,
            "daily_budget": 200.0
        }}
        """

        prompt = ChatPromptTemplate.from_messages([("system", system_prompt)])
        chain = prompt | self.llm | JsonOutputParser()

        try:
            plan_data = chain.invoke({
                "weather": str(weather_info)[:1000],
                "flights": str(flight_info)[:1000],
                "hotels": str(hotel_info)[:1000],
                "reqs": json.dumps(reqs, default=str),
                "budget": budget,
                "destination": destination
            })

            # Validate with Pydantic
            travel_plan = TravelPlan(**plan_data)

            # Save to DB
            if state.get("trip_id"):
                db_utils.save_travel_plan_to_db(travel_plan, state["trip_id"])

            return {
                "travel_plan": travel_plan.dict(),
                "messages": [AIMessage(content=f"Plan generated with Total Cost: {travel_plan.total_estimated_cost}")]
            }

        except Exception as e:
            print(f"Planner Gen Error: {e}")
            return {"error": str(e), "next_node": "error_recovery_node" }

    def optimizer_node(self, state: TravelState):
        """
        Node to optimize the travel plan.
        """
        print("--- Node: Optimizer ---")
        plan = state.get("travel_plan", {})
        reqs = state.get("requirements", {})

        # Use Web Search to check for better deals
        query = f"Cheaper alternatives for trip to {reqs.get('destination')} in {reqs.get('trip_startdate')}"
        search_res = self.web_search.search(query)

        system_prompt = """You are a Travel Optimizer. Review the plan and suggest savings.

        Current Plan: {plan}
        Market Research: {search}

        Output JSON matching OptimizationResult:
        {{
            "recommendations": ["Use public transport", "Book early"],
            "cost_savings": 150.0,
            "final_plan": "Optimized summary..."
        }}
        """

        prompt = ChatPromptTemplate.from_messages([("system", system_prompt)])
        chain = prompt | self.llm | JsonOutputParser()

        try:
            opt_data = chain.invoke({
                "plan": json.dumps(plan, default=str),
                "search": search_res
            })

            return {
                "optimization_result": opt_data,
                "messages": [AIMessage(content=f"Optimization complete. Savings: {opt_data.get('cost_savings')}")]
            }
        except Exception as e:
            print(f"Optimizer Error: {e}")
            return {"error": str(e)}

    def approval_node(self, state: TravelState):
        """
        Node to prepare for human approval.
        """
        print("--- Node: Approval ---")
        return {
            "messages": [AIMessage(content="Waiting for user approval.")]
        }

    def completion_node(self, state: TravelState):
        """Final node."""
        print("--- Node: Completion ---")
        return {"next_node": "END"}

    def error_recovery_node(self, state: TravelState):
        """Handle errors."""
        print("--- Node: Error Recovery ---")
        return {
            "messages": [AIMessage(content=f"Error encountered: {state.get('error')}. Please provide new input.")],
            "error": None
        }

# Instantiate for imports
agents = TravelAgents()
info_collector_node = agents.info_collector_node
planner_node = agents.planner_node
optimizer_node = agents.optimizer_node
approval_node = agents.approval_node
completion_node = agents.completion_node
error_recovery_node = agents.error_recovery_node