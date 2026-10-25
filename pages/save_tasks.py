import streamlit as st
import json
import datetime
import random
import time
from ai_agent import agentic_task, SYSTEM_PROMPT

def page_tasks():# function so that when we import it doesn't automatically runs
    st.set_page_config(page_title='Agentic - Save Tasks')
    st.subheader('Write a Task to Delegate')


    if 'messages' not in st.session_state:
        st.session_state.messages = [
            {'role': 'system', 'content': SYSTEM_PROMPT}
        ]

    for message in st.session_state.messages:
        if message.get('role') in ['user', 'assistant'] and message.get('content'):
            with st.chat_message(message['role']):
                st.markdown(message['content'])

    user_input = st.chat_input('Type your task here...')

    if user_input:
        # input_list = {
        #     'role':'user',
        #     'content':user_input
        # }
        message = {
            'role':'user',
            'content':user_input
        }
        st.session_state.messages.append(message)
        with st.chat_message(message['role']):
            st.markdown(message['content'])

        result = agentic_task(st.session_state.messages)

        message = {
            'role':'assistant',
            'content':result['text']
        }
        
        st.session_state.messages.append(message)

        with st.chat_message(message['role']):
            typing_placeholder = st.empty()
            typing_text = ''
            for character in message['content']:
                typing_text += character
                typing_placeholder.markdown(typing_text)
                time.sleep(0.01)