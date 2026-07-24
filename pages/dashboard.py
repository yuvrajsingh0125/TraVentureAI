from caller_agent import fetch_conversation_status
import streamlit as st

def page_dashboard():#function to display dashboard
    st.title("Dashboard")
    if st.button('Fetch Conversation Status'):
        result = fetch_conversation_status()
        for line in result:
            st.write(f"This is result : {line}")