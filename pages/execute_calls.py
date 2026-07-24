import streamlit as st
from caller_agent import execute_pending_calls
from databases import tasks_collection


def page_calls():
    st.title("Execute Calls")

    col1,col2 = st.columns(2)

    with col1:
        if st.button('Execute Calls'):
            result = execute_pending_calls()

            for line in result:
                st.write(line)
    with col2:
        if st.button("Fetch Status"):
            st.write("Fetching Status of Tasks...")
            
    st.divider()
    st.subheader("Task Board")

    for task in tasks_collection.find():
        st.write(f"""**{task['title']}** -- {task['status']} -- {task['assignee_name']}""")

        