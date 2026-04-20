import streamlit as st
from database_connectors import DatabaseConnector
from llm_integration import LLMIntegration
from config import Config

st.title("Auto Analyst - Database Query with LLM")

# Sidebar for database configuration
st.sidebar.header("Database Configuration")

# Database type selection
db_type = st.sidebar.selectbox(
    "Select Database Type",
    ["mysql", "postgresql", "supabase", "mongodb", "redis"],
    help="Choose your database type"
)

# Dynamic input fields based on database type
st.sidebar.subheader("Connection Details")

if db_type in ['mysql', 'postgresql', 'supabase']:
    # SQL Database inputs
    if db_type == 'supabase':
        db_url = st.sidebar.text_input(
            "Database URL",
            placeholder="postgresql://user:password@host:port/database",
            help="Full PostgreSQL connection URL for Supabase"
        )
        db_host = ""
        db_port = ""
        db_user = ""
        db_password = ""
        db_name = ""
    else:
        db_host = st.sidebar.text_input(f"{db_type.upper()} Host", value="localhost")
        db_port = st.sidebar.number_input(f"{db_type.upper()} Port", value=3306 if db_type == 'mysql' else 5432, min_value=1, max_value=65535)
        db_user = st.sidebar.text_input(f"{db_type.upper()} Username")
        db_password = st.sidebar.text_input(f"{db_type.upper()} Password", type="password")
        db_name = st.sidebar.text_input(f"{db_type.upper()} Database Name")
        db_url = ""

elif db_type == 'mongodb':
    db_url = st.sidebar.text_input(
        "MongoDB URI",
        placeholder="mongodb://localhost:27017",
        help="MongoDB connection URI"
    )
    db_host = ""
    db_port = ""
    db_user = ""
    db_password = ""
    db_name = ""

elif db_type == 'redis':
    db_host = st.sidebar.text_input("Redis Host", value="localhost")
    db_port = st.sidebar.number_input("Redis Port", value=6379, min_value=1, max_value=65535)
    db_password = st.sidebar.text_input("Redis Password", type="password")
    db_url = ""
    db_user = ""
    db_name = ""

# Test connection button
if st.sidebar.button("Test Connection"):
    try:
        # Create connector with user-provided credentials
        connector = DatabaseConnector(
            db_type,
            host=db_host,
            port=db_port,
            user=db_user,
            password=db_password,
            database=db_name,
            url=db_url
        )
        if connector.test_connection():
            st.sidebar.success("✅ Connection successful!")
        else:
            st.sidebar.error("❌ Connection failed! Check your credentials.")
    except Exception as e:
        st.sidebar.error(f"❌ Connection error: {str(e)}")

# Main query interface
st.header("Query Your Data")
user_query = st.text_input("Enter your natural language query:", placeholder="e.g., Show me all customers from New York")

if st.button("Submit Query", type="primary"):
    if user_query:
        try:
            # Create connector with user-provided credentials
            connector = DatabaseConnector(
                db_type,
                host=db_host,
                port=db_port,
                user=db_user,
                password=db_password,
                database=db_name,
                url=db_url
            )
            llm = LLMIntegration()
            result = llm.chat_with_data(user_query, connector)

            st.write("### Results:")
            if isinstance(result, list) and result and all(isinstance(row, tuple) for row in result):
                import pandas as pd
                df = pd.DataFrame(result)
                st.dataframe(df, use_container_width=True)
            else:
                st.write(result)
        except Exception as e:
            st.error(f"Query failed: {str(e)}")
    else:
        st.warning("Please enter a query.")