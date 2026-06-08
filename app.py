import streamlit as st
from streamlit_option_menu import option_menu

# Set page config once for the whole app
st.set_page_config(page_title="Auto Analyst", page_icon="🤖", layout="wide", initial_sidebar_state="expanded")

# Import page modules
from app_pages import talk_to_data, data_cleaning, data_preprocessing, auto_learning

# Initialize session state variables if they don't exist
if 'raw_data' not in st.session_state:
    st.session_state['raw_data'] = None

# Top horizontal navbar
selected = option_menu(
    menu_title=None,
    options=["Talk to Data", "Data Cleaning", "Data Preprocessing", "Auto Learning"],
    icons=["chat-dots", "magic", "gear", "robot"],
    menu_icon="cast",
    default_index=0,
    orientation="horizontal",
    styles={
        "container": {"padding": "0!important", "background-color": "#fafafa"},
        "icon": {"color": "orange", "font-size": "18px"},
        "nav-link": {
            "font-size": "16px",
            "text-align": "center",
            "margin": "0px",
            "--hover-color": "#eee",
        },
        "nav-link-selected": {"background-color": "#02ab21"},
    }
)

# Route to the selected page module
if selected == "Talk to Data":
    talk_to_data.render()
elif selected == "Data Cleaning":
    data_cleaning.render()
elif selected == "Data Preprocessing":
    data_preprocessing.render()
elif selected == "Auto Learning":
    auto_learning.render()