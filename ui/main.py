import streamlit as st
import requests
import json
import pandas as pd
from pathlib import Path
import sys

API_BASE_URL = "http://localhost:8000"

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT))
try:
    from db import db_utils
except ImportError:
    from db import db_utils

def plan_trip_api(user_input, user_id, phase):
    try:
        response = requests.post(
            f"{API_BASE_URL}/api/v1/plan_trip",
            params={"user_input": user_input, "user_id": user_id, "phase": phase},
            timeout=180
        )
        if response.status_code == 200:
            return response.json()
        else:
            st.error(f"API Error: {response.status_code} - {response.text}")
    except Exception as e:
        st.error(f"Connection Error: {str(e)}")
    return None

def approve_api(trip_id, user_id, approval, feedback=None):
    payload = {"trip_id": trip_id, "user_id": user_id, "approval": approval}
    if feedback:
        payload["feedback"] = feedback
    try:
        response = requests.post(f"{API_BASE_URL}/api/v1/approve", json=payload, timeout=30)
        if response.status_code == 200:
            return response.json()
    except Exception as e:
        st.error(f"Connection Error: {str(e)}")
    return None

st.set_page_config(page_title="TravelMate AI", layout="wide")
st.sidebar.title("TravelMate AI")
page = st.sidebar.radio("Navigate", ["Welcome Page", "Trip Planner", "Database Viewer"])

if page == "Welcome Page":
    st.title("Welcome to TravelMate AI - Learning Project")
    st.markdown("### Ready for Phase 4 (LangGraph)")

elif page == "Trip Planner":
    st.title("TravelMate Trip Planner")

    if "messages" not in st.session_state:
        st.session_state["messages"] = []
    if "trip_id" not in st.session_state:
        st.session_state["trip_id"] = None
    if "plan" not in st.session_state:
        st.session_state["plan"] = None
    if "awaiting_approval" not in st.session_state:
        st.session_state["awaiting_approval"] = False

    with st.sidebar:
        # Added phase4_langgraph to the list
        phase = st.selectbox("AI Phase", ["phase2_crewai", "phase3_autogen", "phase4_langgraph"])
        user_list = db_utils.get_all_users()
        if user_list:
            username = st.selectbox("User", user_list)
            user_id = db_utils.get_user_id_by_name(username)

    for msg in st.session_state["messages"]:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    prompt = st.chat_input("Ask your travel planner...")
    if prompt and user_id:
        st.session_state["messages"].append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        with st.spinner("Agents are planning your trip..."):
            api_result = plan_trip_api(prompt, user_id, phase)

        if api_result and api_result.get("success"):
            st.session_state["plan"] = api_result
            st.session_state["trip_id"] = api_result.get("trip_id")
            
            # Check for completion vs info gathering
            if api_result.get("plan"):
                st.session_state["awaiting_approval"] = True
                plan_data = api_result.get("plan", {})

                # FIX: Ensure itinerary is a string before slicing
                itinerary_raw = plan_data.get('itinerary', '')
                if isinstance(itinerary_raw, (dict, list)):
                    itinerary_text = json.dumps(itinerary_raw, indent=2)
                else:
                    itinerary_text = str(itinerary_raw)

                summary = f"**Trip Planned!**\n\nItinerary: {itinerary_text[:300]}..." 
                st.session_state["messages"].append({"role": "assistant", "content": summary})
                with st.chat_message("assistant"):
                    st.markdown(summary)
            else:
                # Still gathering info
                msg = "I need a bit more info. " + json.dumps(api_result.get("requirements", {}))
                st.session_state["messages"].append({"role": "assistant", "content": msg})
                with st.chat_message("assistant"):
                    st.markdown(msg)

        else:
            err = api_result.get("message") if api_result else "Unknown error"
            st.error(f"Error: {err}")

    if st.session_state["awaiting_approval"] and st.session_state["plan"]:
        col1, col2 = st.columns(2)
        with col1:
            if st.button("Approve"):
                approve_api(st.session_state["trip_id"], user_id, True)
                st.success("Approved!")
                st.session_state["awaiting_approval"] = False
                st.rerun()

elif page == "Database Viewer":
    st.title("Database Tables")
    tables = ["users", "trips", "trip_plans", "chat_history"]
    selected_table = st.selectbox("Select a table", tables)
    try:
        df = db_utils.load_table_as_dataframe(selected_table)
        st.dataframe(df)
    except:
        st.error("Could not load table")