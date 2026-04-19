import streamlit as st
from database_connectors import DatabaseConnector
from llm_integration import LLMIntegration
from config import Config

st.title("Auto Analyst - Database Query with LLM")

# Sidebar for database selection
st.sidebar.header("Database Configuration")
db_type = st.sidebar.selectbox("Select Database Type", ["mysql", "postgresql", "supabase", "mongodb", "redis"])

# Test connection
if st.sidebar.button("Test Connection"):
    connector = DatabaseConnector(db_type)
    if connector.test_connection():
        st.sidebar.success("Connection successful!")
    else:
        st.sidebar.error("Connection failed!")

# Main query interface
st.header("Query Your Data")
user_query = st.text_input("Enter your natural language query:")

if st.button("Submit Query"):
    if user_query:
        connector = DatabaseConnector(db_type)
        llm = LLMIntegration()
        result = llm.chat_with_data(user_query, connector)
        st.write("Result:")
        if isinstance(result, list) and result and all(isinstance(row, tuple) for row in result):
            import pandas as pd

            df = pd.DataFrame(result)
            st.dataframe(df)
        else:
            st.write(result)
    else:
        st.error("Please enter a query.")