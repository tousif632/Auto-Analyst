import streamlit as st
from database_connectors import DatabaseConnector
from llm_integration import LLMIntegration
from config import Config
import pandas as pd

st.set_page_config(page_title="Query Data", page_icon="🔍", layout="wide")

st.title("🔍 Query Your Data")
st.markdown("Ask questions in natural language and get results from your database")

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
if st.sidebar.button("🔗 Test Connection", type="primary"):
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
            st.session_state.connector = connector
            st.session_state.show_tables = True
        else:
            st.sidebar.error("❌ Connection failed! Check your credentials.")
    except Exception as e:
        st.sidebar.error(f"❌ Connection error: {str(e)}")

# Display available tables if connection successful
if "show_tables" in st.session_state and st.session_state.show_tables:
    st.divider()
    st.subheader("📊 Available Database Tables")
    
    try:
        llm = LLMIntegration()
        tables = llm.get_database_tables(st.session_state.connector)
        
        if tables:
            st.write(f"Found **{len(tables)}** tables:")
            
            # Create tabs for each table
            table_tabs = st.tabs(tables)
            
            for idx, table_name in enumerate(tables):
                with table_tabs[idx]:
                    st.write(f"**Table:** `{table_name}`")
                    df = llm.get_table_data(st.session_state.connector, table_name, limit=50)
                    if df is not None:
                        st.dataframe(df, use_container_width=True)
                        st.caption(f"Showing first 50 rows | Total columns: {len(df.columns)}")
                    else:
                        st.warning("Could not retrieve data from this table.")
        else:
            st.info("No tables found in the database.")
    except Exception as e:
        st.warning(f"Could not load tables: {str(e)}")
    
    st.divider()

# Main query interface
st.header("💬 Ask Your Question")
user_query = st.text_input("Enter your natural language query:", placeholder="e.g., Show me all cities in Afghanistan")

if st.button("🚀 Submit Query", type="primary"):
    if user_query:
        try:
            # Use stored connector or create new one
            if "connector" not in st.session_state:
                connector = DatabaseConnector(
                    db_type,
                    host=db_host,
                    port=db_port,
                    user=db_user,
                    password=db_password,
                    database=db_name,
                    url=db_url
                )
            else:
                connector = st.session_state.connector
            
            llm = LLMIntegration()
            
            with st.spinner("🔄 Processing your query..."):
                result = llm.chat_with_data(user_query, connector)
            
            st.divider()
            
            st.subheader("📊 Results")
            
            # Handle different result formats
            if isinstance(result, list) and result:
                # Check if it's a list of tuples
                if all(isinstance(row, tuple) for row in result):
                    # Convert tuples to DataFrame
                    df = pd.DataFrame(result)
                    st.dataframe(df, use_container_width=True)
                    
                    # Download button
                    csv = df.to_csv(index=False)
                    st.download_button(label="📥 Download Results as CSV", data=csv, file_name="query_results.csv", mime="text/csv")
                    
                elif all(isinstance(row, dict) for row in result):
                    # Already dict format
                    df = pd.DataFrame(result)
                    st.dataframe(df, use_container_width=True)
                else:
                    st.write(result)
            elif isinstance(result, str):
                # Try to parse if it's a string representation of data
                try:
                    import ast
                    parsed = ast.literal_eval(result)
                    if isinstance(parsed, list) and parsed and all(isinstance(row, tuple) for row in parsed):
                        df = pd.DataFrame(parsed)
                        st.dataframe(df, use_container_width=True)
                    else:
                        st.write(result)
                except:
                    st.write(result)
            else:
                st.write(result)
        except Exception as e:
            st.error(f"❌ Query failed: {str(e)}")
    else:
        st.warning("Please enter a query.")
