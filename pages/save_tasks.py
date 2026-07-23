import streamlit as st
import json
import datetime
import random
import time
from ai_agent import agentic_task

def page_tasks():# function so that when we import it doesn't automatically runs
    st.set_page_config(page_title='Agentic - Save Tasks')
    st.subheader('Write a Task to Delegate')


    if 'messages' not in st.session_state:
        st.session_state.messages = []

    for message in st.session_state.messages:
        with st.chat_message(message['role']):
            st.markdown(message['text'])

    user_input = st.chat_input('Type your task here...')

    if user_input:
        input_list = {
            'role':'user',
            'content':user_input
        }
        message = {
            'role':'user',
            'text':user_input
        }
        st.session_state.messages.append(message)
        with st.chat_message(message['role']):
            st.markdown(message['text'])

        result = agentic_task(input_list)

        message = {
            'role':'assistant',
            'text':result['text']
        }
        
        st.session_state.messages.append(message)

        with st.chat_message(message['role']):
            typing_placeholder = st.empty()
            typing_text = ''
            for character in message['text']:
                typing_text += character
                typing_placeholder.markdown(typing_text)
                time.sleep(0.01)