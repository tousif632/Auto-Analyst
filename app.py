import streamlit as st

st.set_page_config(page_title="Auto Analyst", page_icon="🤖", layout="wide", initial_sidebar_state="expanded")

st.title("🤖 Auto Analyst - Database Query with LLM")
st.markdown("### Intelligent Database Analysis and Real-time Analytics")

st.info("👋 Welcome! Use the sidebar to navigate between features.")

# Feature overview
col1, col2 = st.columns(2)

with col1:
    st.subheader("🔍 Query Page")
    st.markdown("""
    - Connect to your database
    - Ask questions in natural language
    - Get instant results in table format
    - Download query results as CSV
    
    **Supported Databases:**
    - MySQL
    - PostgreSQL
    - Supabase
    - MongoDB
    - Redis
    """)

with col2:
    st.subheader("📊 Dashboard Page")
    st.markdown("""
    - Real-time analytics
    - Data distribution charts
    - Correlation analysis
    - Statistical summaries
    - Column information
    - Export data capabilities
    """)

st.divider()

st.subheader("🚀 Getting Started")

with st.expander("Step 1: Connect to Database", expanded=True):
    st.write("""
    1. Go to the **Query** page from the sidebar
    2. Select your database type
    3. Enter connection details
    4. Click **Test Connection**
    """)

with st.expander("Step 2: Query Your Data"):
    st.write("""
    1. After connecting, view available tables
    2. Enter a natural language question
    3. Click **Submit Query**
    4. Results appear in a formatted table
    """)

with st.expander("Step 3: Analyze with Dashboard"):
    st.write("""
    1. Go to the **Dashboard** page
    2. Select a table to analyze
    3. Explore statistics and visualizations
    4. Download data if needed
    """)

st.divider()

st.subheader("💡 Example Queries")
examples = [
    "Show me all cities in the database",
    "Find the top 10 records",
    "Count records by category",
    "Show data from the last 30 days",
    "Get average values by group"
]

for example in examples:
    st.caption(f"• {example}")