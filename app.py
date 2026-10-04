import json
from databases import DBHelper
from pages.save_tasks import page_tasks
from pages.dashboard import page_dashboard
# from pages.execute_calls import page_calls
import streamlit as st

def main():
    # page_tasks()
    # page_calls()
    
    pg = st.navigation(
        [st.Page(page_tasks, title='Save Tasks', icon='💾'),
         st.Page(page_dashboard, title='Dashboard', icon='📊'),
        #  st.Page(page_calls, title='Execute Calls', icon='📞')
        ]
    )
    pg.run()

if __name__ == '__main__':
    main()