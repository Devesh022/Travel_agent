from crewai import Agent, Task, Crew, Process, LLM
from crewai.tools import BaseTool
from typing import Dict, Any, Optional, List
import os
import json
from datetime import datetime
from pathlib import Path

# Import tools
from toolkits.web_search_service import WebSearchService
from toolkits.weather_tool import WeatherTool
from toolkits.amadeus_hotel_search import AmadeusHotelToolkit
from toolkits.amadeus_flight_tool import AmadeusFlightToolkit
from toolkits.amadeus_experience_tool import AmadeusExperienceToolkit
from toolkits.current_datetime import DateTimeTool
from api.datamodels import TripRequirements, TravelPlan, OptimizationResult

# --- AUTHENTICATION FIX START ---
from dotenv import load_dotenv, find_dotenv

# 1. Force load the .env file
loaded = load_dotenv(find_dotenv())
if not loaded:
    # Fallback: Try manual path if find_dotenv fails in this specific lab env
    current_file = Path(__file__).resolve()
    project_root = current_file.parent.parent.parent
    env_path = project_root / '.env'
    if env_path.exists():
        load_dotenv(dotenv_path=env_path)

# 2. SYNC VARIABLES: LiteLLM often requires OPENAI_API_BASE
base_url = os.getenv("OPENAI_BASE_URL")
if base_url:
    os.environ["OPENAI_API_BASE"] = base_url
# --- AUTHENTICATION FIX END ---

"""
Phase 2: CrewAI Agents - Implemented
"""

# --- Tool Wrappers with Fallback ---

class SearchWebTool(BaseTool):
    name: str = "Search Web"
    description: str = "Search the web for travel information, reviews, and missing details. Use this as a fallback when other tools fail."

    def _run(self, query: str) -> str:
        try:
            service = WebSearchService()
            return service.search(query)
        except Exception as e:
            return f"Web search failed: {str(e)}"

class GetWeatherTool(BaseTool):
    name: str = "Get Weather"
    description: str = "Get weather forecast for a city and date range."

    def _run(self, city: str, start_date: str, end_date: str) -> str:
        try:
            tool = WeatherTool()
            return tool.get_weather(city, start_date, end_date)
        except Exception as e:
            print(f"Weather tool failed: {e}. Switching to Web Search.")
            return WebSearchService().search(f"Weather forecast for {city} from {start_date} to {end_date}")

class SearchHotelsTool(BaseTool):
    name: str = "Search Hotels"
    description: str = "Search for hotels in a city for specific dates."

    def _run(self, city: str, checkin: str, checkout: str, adults: int = 1) -> str:
        try:
            tool = AmadeusHotelToolkit()
            return str(tool.search_hotels(city, checkin, checkout, adults))
        except Exception as e:
            print(f"Hotel tool failed: {e}. Switching to Web Search.")
            return WebSearchService().search(f"Hotels in {city} from {checkin} to {checkout} for {adults} adults prices and details")

class SearchFlightsTool(BaseTool):
    name: str = "Search Flights"
    description: str = "Search for flights between origin and destination."

    def _run(self, origin: str, destination: str, departure_date: str, return_date: str = None) -> str:
        try:
            tool = AmadeusFlightToolkit()
            return str(tool.search_flights(origin, destination, departure_date, return_date))
        except Exception as e:
            print(f"Flight tool failed: {e}. Switching to Web Search.")
            query = f"Flights from {origin} to {destination} on {departure_date}"
            if return_date:
                query += f" returning {return_date}"
            return WebSearchService().search(query)

class SearchExperiencesTool(BaseTool):
    name: str = "Search Experiences"
    description: str = "Find local activities and experiences in a destination."

    def _run(self, city: str) -> str:
        try:
            tool = AmadeusExperienceToolkit()
            return str(tool.search_experiences(city))
        except Exception as e:
            print(f"Experience tool failed: {e}. Switching to Web Search.")
            return WebSearchService().search(f"Top things to do and experiences in {city}")

class GetCurrentDateTool(BaseTool):
    name: str = "Get Current Date"
    description: str = "Get today's date."

    def _run(self) -> str:
        return datetime.now().strftime("%Y-%m-%d")

# --- Agents ---

def get_llm():
    """Factory to get LLM instance based on environment"""
    api_key = os.getenv("OPENAI_API_KEY")
    base_url = os.getenv("OPENAI_BASE_URL")
    model = os.getenv("LLM_MODEL", "gpt-4o-mini")

    if not base_url:
        print("CRITICAL WARNING: OPENAI_BASE_URL is not found. Requests may default to public OpenAI servers.")

    return LLM(
        model=model,
        api_key=api_key,
        base_url=base_url
    )

def info_collector() -> Agent:
    """Agent to extract trip requirements from user input."""
    return Agent(
        role='Travel Requirements Specialist',
        goal='Extract and validate complete travel requirements from user requests.',
        backstory="""You are an experienced travel consultant who specializes in understanding customer needs 
        and gathering comprehensive travel requirements. You handle incomplete information by identifying what is missing.
        You ensure strict adherence to date and location formats.""",
        tools=[SearchWebTool(), GetCurrentDateTool()],
        llm=get_llm(),
        verbose=True,
        allow_delegation=False
    )

def planner() -> Agent:
    """Agent to create a travel plan using real data."""
    return Agent(
        role='Travel Itinerary Specialist',
        goal='Create comprehensive travel itineraries with flights, hotels, and activities.',
        backstory="""You are a skilled travel planner with extensive knowledge of destinations. 
        You build practical, day-by-day itineraries.
        CRITICAL: If a specific booking tool fails, you IMMEDIATELY use your Web Search tool to find alternative information.""",
        tools=[
            SearchFlightsTool(), 
            SearchHotelsTool(), 
            SearchExperiencesTool(), 
            GetWeatherTool(), 
            SearchWebTool() # Explicitly available for direct use
        ],
        llm=get_llm(),
        verbose=True,
        allow_delegation=False
    )

def optimizer() -> Agent:
    """Agent to optimize travel plan for cost and value."""
    return Agent(
        role='Travel Cost Optimizer',
        goal='Analyze and optimize the travel plan for cost, timing, and feasibility.',
        backstory="""You are a financial analyst specializing in travel cost optimization. 
        You review itineraries to find cost savings and ensure the pace is realistic.""",
        tools=[SearchWebTool()],
        llm=get_llm(),
        verbose=True,
        allow_delegation=False
    )

# --- Tasks ---

def define_tasks(agents: Dict[str, Agent], user_input: str, user_id: int) -> List[Task]:
    """Define the sequential tasks for the crew."""

    # Task 1: Information Collection
    collect_task = Task(
        description=f"""
        Analyze the following user travel request: "{user_input}".
        Extract: origin, destination, trip_startdate (YYYY-MM-DD), trip_enddate (YYYY-MM-DD), 
        no_of_adults, no_of_children, budget (amount and currency), and preferences.

        CRITICAL OUTPUT RULES:
        1. Return ONLY a valid JSON string.
        2. Date Format: "YYYY-MM-DD" string (e.g. "2026-02-15").
        3. Missing Text Fields: Use empty string "" (NOT null, NOT None).
        4. Do not include markdown formatting like ```json ... ```.

        Expected fields: origin, destination, trip_startdate, trip_enddate, no_of_adults, no_of_children, budget, currency, accommodation_type, travel_preferences, travel_constraints.
        """,
        expected_output="A valid JSON string containing the trip requirements.",
        agent=agents['info_collector']
        # FIX: REMOVED output_pydantic to avoid strict validation crash. We parse manually in Orchestrator.
    )

    # Task 2: Planning
    plan_task = Task(
        description="""
        Based on the requirements, create a detailed travel plan.
        1. Search for flights (use fallback if API fails).
        2. Search for hotels (use fallback if API fails).
        3. Find activities and check weather.

        Construct a day-by-day itinerary. Ensure costs are within budget.
        Output MUST be a valid JSON matching TravelPlan.
        """,
        expected_output="A JSON object containing the complete travel plan.",
        agent=agents['planner'],
        context=[collect_task],
        output_pydantic=TravelPlan
    )

    # Task 3: Optimization
    optimize_task = Task(
        description="""
        Review the travel plan. Analyze costs and suggest savings.
        Suggest 1-2 alternative options.
        Output MUST be a valid JSON matching OptimizationResult.
        """,
        expected_output="A JSON object containing optimization recommendations.",
        agent=agents['optimizer'],
        context=[plan_task],
        output_pydantic=OptimizationResult
    )

    return [collect_task, plan_task, optimize_task]
