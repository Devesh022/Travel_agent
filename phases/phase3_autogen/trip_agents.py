
# # Imports only (starter template)
# import os
# from autogen import AssistantAgent, UserProxyAgent, GroupChat, GroupChatManager
# from toolkits.web_search_service import WebSearchService
# from toolkits.weather_tool import WeatherTool
# from toolkits.amadeus_hotel_search import AmadeusHotelToolkit
# from toolkits.amadeus_flight_tool import AmadeusFlightToolkit
# from toolkits.amadeus_experience_tool import AmadeusExperienceToolkit
# from toolkits.current_datetime import DateTimeTool

# # === Placeholders for tool functions ===
# def web_search(query: str) -> str:
#     """
#     Tool to search the web for travel information.
#     Args:
#         query (str): The search query string.
#     Returns:
#         str: Search results (to be defined by learner).
#     TODO: Implement logic to call a real or mock web search API.
#     """
#     pass

# def get_weather(city: str, start_date: str, end_date: str) -> str:
#     """
#     Tool to get weather forecast for a city and date range.
#     Args:
#         city (str): City name.
#         start_date (str): Start date (YYYY-MM-DD).
#         end_date (str): End date (YYYY-MM-DD).
#     Returns:
#         str: Weather forecast data (to be defined by learner).
#     TODO: Implement logic to call a real or mock weather API.
#     """
#     pass

# def search_hotels(city: str, checkin: str, checkout: str) -> str:
#     """
#     Tool to search for hotels in a city.
#     Args:
#         city (str): City name.
#         checkin (str): Check-in date (YYYY-MM-DD).
#         checkout (str): Check-out date (YYYY-MM-DD).
#     Returns:
#         str: Hotel search results (to be defined by learner).
#     TODO: Implement logic to call a real or mock hotel API.
#     """
#     pass

# def search_flights(origin: str, destination: str, departure_date: str) -> str:
#     """
#     Tool to search for flights between cities.
#     Args:
#         origin (str): Origin city.
#         destination (str): Destination city.
#         departure_date (str): Departure date (YYYY-MM-DD).
#     Returns:
#         str: Flight search results (to be defined by learner).
#     TODO: Implement logic to call a real or mock flight API.
#     """
#     pass

# def get_current_date() -> str:
#     """
#     Tool to get today's date.
#     Returns:
#         str: Current date in YYYY-MM-DD format.
#     TODO: Implement logic to return the current date.
#     """
#     pass

# # === Placeholders for agent and workflow setup ===

# # === Agent and workflow function stubs for orchestrator imports ===
# def run_info_collection(user_input: str) -> dict:
#     """
#     Run InfoCollector agent to extract trip requirements from user input.
#     Args:
#         user_input (str): The user's trip request.
#     Returns:
#         dict: Result dictionary (to be defined by learner).
#     TODO: Implement info collection logic.
#     """
#     pass

# def run_planning_group_chat(requirements_json: str) -> dict:
#     """
#     Run group chat between Planner and Optimizer agents to debate and finalize the plan.
#     Args:
#         requirements_json (str): JSON string of trip requirements.
#     Returns:
#         dict: Result dictionary (to be defined by learner).
#     TODO: Implement group chat logic.
#     """
#     pass

# def info_collector(*args, **kwargs):
#     """
#     InfoCollector agent stub (for orchestrator import).
#     TODO: Implement InfoCollector agent logic.
#     """
#     pass

# def planner(*args, **kwargs):
#     """
#     Planner agent stub (for orchestrator import).
#     TODO: Implement Planner agent logic.
#     """
#     pass

# def optimizer(*args, **kwargs):
#     """
#     Optimizer agent stub (for orchestrator import).
#     TODO: Implement Optimizer agent logic.
#     """
#     pass


# Imports only (starter template)
import os
import json
from datetime import datetime
from autogen import AssistantAgent, UserProxyAgent, GroupChat, GroupChatManager
from toolkits.web_search_service import WebSearchService
from toolkits.weather_tool import WeatherTool
from toolkits.amadeus_hotel_search import AmadeusHotelToolkit
from toolkits.amadeus_flight_tool import AmadeusFlightToolkit
from toolkits.amadeus_experience_tool import AmadeusExperienceToolkit
from toolkits.current_datetime import DateTimeTool
from dotenv import load_dotenv

load_dotenv()

# Initialize Toolkits
web_search_service = WebSearchService()
weather_tool = WeatherTool()
hotel_toolkit = AmadeusHotelToolkit()
flight_toolkit = AmadeusFlightToolkit()
experience_toolkit = AmadeusExperienceToolkit()
datetime_tool = DateTimeTool()

# === Placeholders for tool functions ===
def web_search(query: str) -> str:
    """
    Tool to search the web for travel information.
    Args:
        query (str): The search query string.
    Returns:
        str: Search results.
    """
    return str(web_search_service.search(query))

def get_weather(city: str, start_date: str, end_date: str) -> str:
    """
    Tool to get weather forecast for a city and date range.
    Args:
        city (str): City name.
        start_date (str): Start date (YYYY-MM-DD).
        end_date (str): End date (YYYY-MM-DD).
    Returns:
        str: Weather forecast data.
    """
    return str(weather_tool.get_weather_range(city, start_date, end_date))

def search_hotels(city: str, checkin: str, checkout: str) -> str:
    """
    Tool to search for hotels in a city.
    Args:
        city (str): City name.
        checkin (str): Check-in date (YYYY-MM-DD).
        checkout (str): Check-out date (YYYY-MM-DD).
    Returns:
        str: Hotel search results.
    """
    ids, hotels = hotel_toolkit.hotel_list(city)
    if not ids:
        return "No hotels found."
    # Limit to top 3 for performance
    return str(hotel_toolkit.hotel_search(ids[:3], hotels[:3], checkin, checkout))

def search_flights(origin: str, destination: str, departure_date: str) -> str:
    """
    Tool to search for flights between cities.
    Args:
        origin (str): Origin city.
        destination (str): Destination city.
        departure_date (str): Departure date (YYYY-MM-DD).
    Returns:
        str: Flight search results.
    """
    return str(flight_toolkit.flight_search(origin, destination, departure_date))

def get_current_date() -> str:
    """
    Tool to get today's date.
    Returns:
        str: Current date in YYYY-MM-DD format.
    """
    return str(datetime_tool.get_today_date()["date"])

def search_experiences(city: str) -> str:
    """Tool to search for experiences/activities"""
    return str(experience_toolkit.experience_search(city))

# Configuration
config_list = [
    {
        "model": "gpt-4o-mini",
        "api_key": os.getenv("OPENAI_API_KEY"),
        "base_url": os.getenv("OPENAI_BASE_URL"),
    }
]

llm_config = {
    "config_list": config_list,
    "temperature": 0.7,
}

# === Agents ===

# InfoCollector Agent
info_collector_agent = AssistantAgent(
    name="InfoCollector",
    system_message="""You are a Travel Requirements Specialist. 
    Your goal is to extract and validate complete travel requirements from the user.
    Engage in conversation to get: origin, destination, dates, budget, number of travelers, and preferences.
    Use tools: current_datetime (to validate dates), web_search (to validate destinations).
    Output: Return the structured requirements in JSON format when complete.
    Always use web_search as fallback if you are unsure about a location.""",
    llm_config=llm_config,
    function_map={
        "web_search": web_search,
        "get_current_date": get_current_date,
    }
)

# Planner Agent
planner_agent = AssistantAgent(
    name="Planner",
    system_message="""You are a Creative Travel Itinerary Specialist.
    Your goal is to create comprehensive travel itineraries.
    Engage in brainstorming and propose options.
    Use tools: search_flights, search_hotels, search_experiences, get_weather.
    CRITICAL: If any tool fails or returns empty, IMMEDIATELY use web_search to find alternatives.
    Do not return empty results. Debate with the Optimizer about the best options.""",
    llm_config=llm_config,
    function_map={
        "search_flights": search_flights,
        "search_hotels": search_hotels,
        "web_search": web_search,
        "get_weather": get_weather,
        "search_experiences": search_experiences
    }
)

# Optimizer Agent
optimizer_agent = AssistantAgent(
    name="Optimizer",
    system_message="""You are a Travel Cost Optimizer.
    Your goal is to optimize travel plans and challenge expensive suggestions.
    Use tools: web_search (to find deals and compare prices).
    Debate with the Planner to ensure the user gets the best value.
    Analyze the Planner's suggestions and propose cheaper alternatives.""",
    llm_config=llm_config,
    function_map={
        "web_search": web_search
    }
)

# User Proxy for Group Chat
user_proxy = UserProxyAgent(
    name="User_Proxy",
    human_input_mode="NEVER",
    max_consecutive_auto_reply=10,
    code_execution_config=False,
)

# === Agent and workflow function stubs for orchestrator imports ===
def run_info_collection(user_input: str) -> dict:
    """
    Run InfoCollector agent to extract trip requirements from user input.
    """
    # Simply ask the agent to parse the input
    user_proxy.initiate_chat(
        info_collector_agent,
        message=f"Extract trip requirements from this user input: '{user_input}'. Return a JSON with keys: origin, destination, trip_startdate, trip_enddate, budget, travelers, interests. If info is missing, indicate what is missing."
    )
    # In a real scenario, we'd parse the chat history. For now, mocking a successful extraction if simple.
    # For this template, we assume the orchestrator handles the conversation loop, 
    # but here we return a mock structure for the 'success' path or let the orchestrator parse the last message.
    last_message = user_proxy.chat_messages[info_collector_agent][-1]['content']
    return {"last_message": last_message}

def run_planning_group_chat(requirements_json: str) -> dict:
    """
    Run group chat between Planner and Optimizer agents.
    """
    groupchat = GroupChat(
        agents=[planner_agent, optimizer_agent, user_proxy], 
        messages=[], 
        max_round=10,
        speaker_selection_method="auto"
    )
    manager = GroupChatManager(groupchat=groupchat, llm_config=llm_config)

    user_proxy.initiate_chat(
        manager,
        message=f"Plan a trip based on these requirements: {requirements_json}. Planner, propose an itinerary. Optimizer, critique it and suggest savings. Reach a consensus."
    )

    # Return the conversation history
    return {"chat_history": groupchat.messages}

# Expose agents for direct import
info_collector = info_collector_agent
planner = planner_agent
optimizer = optimizer_agent    