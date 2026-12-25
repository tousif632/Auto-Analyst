import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from database_connectors import DatabaseConnector
from llm_integration import LLMIntegration
from config import Config
from rag_integration import RAGIntegration

def render():
    try:
        st.header("💬 Talk to Your Data")
        st.markdown("Connect to your database, query it using natural language, and analyze the results in real-time.")
        
        # Sidebar: Database connection configuration
        st.sidebar.header("Database Configuration")
        db_type = st.sidebar.selectbox(
            "Select Database Type",
            ["mysql", "postgresql", "supabase", "mongodb", "redis"],
            help="Choose your database type"
        )
        
        st.sidebar.subheader("Connection Details")
        
        # Dynamic input fields based on db type
        db_host, db_port, db_user, db_password, db_name, db_url = "", "", "", "", "", ""
        if db_type in ['mysql', 'postgresql', 'supabase']:
            if db_type == 'supabase':
                st.sidebar.info("💡 Use the **Pooler** host from your Supabase dashboard (Project Settings → Database → Connection Pooling). Avoids DNS/firewall issues with the direct host.")
                db_host = st.sidebar.text_input(
                    "Supabase Pooler Host",
                    placeholder="aws-0-ap-south-1.pooler.supabase.com",
                    value=Config.SUPABASE_HOST if hasattr(Config, 'SUPABASE_HOST') else ""
                )
                db_port = st.sidebar.number_input("Port", value=int(Config.SUPABASE_PORT) if hasattr(Config, 'SUPABASE_PORT') else 5432)
                db_user = st.sidebar.text_input(
                    "Username",
                    placeholder="postgres.yourprojectref",
                    help="For pooler: use postgres.YOUR_PROJECT_REF (found in Supabase dashboard)",
                    value=Config.SUPABASE_USER if hasattr(Config, 'SUPABASE_USER') else ""
                )
                db_password = st.sidebar.text_input("Password", type="password",
                    help="Your Supabase database password. Special characters like @ are handled safely.",
                    value=Config.SUPABASE_PASSWORD if hasattr(Config, 'SUPABASE_PASSWORD') else ""
                )
                db_name = st.sidebar.text_input("Database Name",
                    value=Config.SUPABASE_DATABASE if hasattr(Config, 'SUPABASE_DATABASE') else "postgres"
                )
            else:
                db_host = st.sidebar.text_input(f"{db_type.upper()} Host", value="localhost")
                db_port = st.sidebar.number_input(f"{db_type.upper()} Port", value=3306 if db_type == 'mysql' else 5432)
                db_user = st.sidebar.text_input(f"{db_type.upper()} Username")
                db_password = st.sidebar.text_input(f"{db_type.upper()} Password", type="password")
                db_name = st.sidebar.text_input(f"{db_type.upper()} Database Name")
        elif db_type == 'mongodb':
            db_url = st.sidebar.text_input("MongoDB URI", placeholder="mongodb://localhost:27017")
        elif db_type == 'redis':
            db_host = st.sidebar.text_input("Redis Host", value="localhost")
            db_port = st.sidebar.number_input("Redis Port", value=6379)
            db_password = st.sidebar.text_input("Redis Password", type="password")

        if st.sidebar.button("🔗 Test Connection", type="primary"):
            try:
                connector = DatabaseConnector(
                    db_type, host=db_host, port=db_port, user=db_user,
                    password=db_password, database=db_name, url=db_url
                )
                if connector.test_connection():
                    st.sidebar.success("✅ Connection successful!")
                    st.session_state['connector'] = connector
                    st.session_state['show_tables'] = True
                else:
                    err_detail = getattr(connector, 'last_error', 'Unknown error')
                    st.sidebar.error(f"❌ Connection failed!\n\n{err_detail}")
            except Exception as e:
                st.sidebar.error(f"❌ Connection error: {str(e)}")

        # Main area tabs
        tab_query, tab_analytics = st.tabs(["🔍 Query", "📊 Analytics"])
        
        with tab_query:
            if "connector" in st.session_state:
                llm = LLMIntegration()
                
                st.subheader("Available Tables")
                try:
                    tables = llm.get_database_tables(st.session_state['connector'])
                    if tables:
                        st.write(f"Found **{len(tables)}** tables: {', '.join(tables)}")
                    else:
                        st.info("No tables found in the database.")
                except Exception as e:
                    st.warning(f"Could not load tables: {str(e)}")
                
                st.divider()
                
                st.subheader("Ask a Question")
                user_query = st.text_input("Enter your natural language query:", placeholder="e.g., Show me all cities")
                
                if st.button("🚀 Submit Query", type="primary"):
                    if user_query:
                        with st.spinner("Processing..."):
                            try:
                                connector = st.session_state['connector']
                                if connector.db_type in ['mongodb', 'redis']:
                                    rag = RAGIntegration(f"{connector.db_type}_rag")
                                    result = llm.query_nosql_with_rag(user_query, connector, rag)
                                else:
                                    result = llm.chat_with_data(user_query, connector)
                                
                                st.subheader("Results")
                                if connector.db_type in ['mongodb', 'redis']:
                                    with st.expander("🧠 RAG-Powered Answer", expanded=True):
                                        st.write(result)
                                elif isinstance(result, list) and result and isinstance(result[0], tuple):
                                    df = pd.DataFrame(result)
                                    st.dataframe(df, use_container_width=True)
                                    csv = df.to_csv(index=False)
                                    st.download_button("📥 Download Results (CSV)", data=csv, file_name="query_results.csv")
                                elif isinstance(result, str):
                                    try:
                                        import ast
                                        parsed = ast.literal_eval(result)
                                        if isinstance(parsed, list) and parsed and isinstance(parsed[0], tuple):
                                            df = pd.DataFrame(parsed)
                                            st.dataframe(df, use_container_width=True)
                                            csv = df.to_csv(index=False)
                                            st.download_button("📥 Download Results (CSV)", data=csv, file_name="query_results.csv")
                                        else:
                                            st.write(result)
                                    except:
                                        st.write(result)
                                else:
                                    st.write(result)
                            except Exception as e:
                                st.error(f"Query failed: {str(e)}")
                    else:
                        st.warning("Please enter a query.")
            else:
                st.info("👈 Please connect to a database using the sidebar first.")

        with tab_analytics:
            if "connector" in st.session_state:
                llm = LLMIntegration()
                try:
                    tables = llm.get_database_tables(st.session_state['connector'])
                    if tables:
                        selected_table = st.selectbox("Choose a table for analysis:", tables)
                        if selected_table:
                            df = llm.get_table_data(st.session_state['connector'], selected_table, limit=Config.MAX_ROWS_DISPLAY)
                            
                            if df is not None and not df.empty:
                                st.subheader("Dataset Overview")
                                col1, col2, col3, col4 = st.columns(4)
                                col1.metric("Rows", len(df))
                                col2.metric("Columns", len(df.columns))
                                col3.metric("Memory", f"{df.memory_usage(deep=True).sum() / 1024:.2f} KB")
                                col4.metric("Missing Values", f"{(df.isnull().sum().sum() / df.size * 100):.1f}%")
                                
                                sub_tab1, sub_tab2, sub_tab3, sub_tab4, sub_tab5 = st.tabs([
                                    "Column Info", "Distribution", "Correlations", "Data Sample", "Statistics"
                                ])
                                
                                with sub_tab1:
                                    col_info = pd.DataFrame({
                                        "Column": df.columns,
                                        "Data Type": df.dtypes.astype(str),
                                        "Non-Null": df.count().values,
                                        "Null Count": df.isnull().sum().values,
                                        "Unique Values": [df[c].nunique() for c in df.columns]
                                    })
                                    st.dataframe(col_info, use_container_width=True)
                                    
                                with sub_tab2:
                                    num_cols = df.select_dtypes(include='number').columns
                                    if not num_cols.empty:
                                        sel_col = st.selectbox("Select numeric column:", num_cols)
                                        c1, c2 = st.columns(2)
                                        with c1:
                                            st.plotly_chart(px.histogram(df, x=sel_col, title=f"Distribution of {sel_col}"), use_container_width=True)
                                        with c2:
                                            st.plotly_chart(px.box(df, y=sel_col, title=f"Box plot of {sel_col}"), use_container_width=True)
                                    else:
                                        st.info("No numeric columns available.")
                                        
                                with sub_tab3:
                                    num_df = df.select_dtypes(include='number')
                                    if not num_df.empty:
                                        corr = num_df.corr()
                                        st.plotly_chart(px.imshow(corr, text_auto=True, color_continuous_scale='RdBu_r', title="Correlation Heatmap"), use_container_width=True)
                                    else:
                                        st.info("No numeric columns available.")
                                        
                                with sub_tab4:
                                    st.dataframe(df.head(100), use_container_width=True)
                                    
                                with sub_tab5:
                                    st.dataframe(df.describe(), use_container_width=True)
                                    
                                st.divider()
                                st.subheader("Export Data")
                                c1, c2 = st.columns(2)
                                with c1:
                                    st.download_button("Download CSV", data=df.to_csv(index=False), file_name=f"{selected_table}.csv")
                                with c2:
                                    try:
                                        import io
                                        buffer = io.BytesIO()
                                        with pd.ExcelWriter(buffer, engine='openpyxl') as writer:
                                            df.to_excel(writer, index=False)
                                        st.download_button("Download Excel", data=buffer.getvalue(), file_name=f"{selected_table}.xlsx")
                                    except ImportError:
                                        st.warning("openpyxl required for Excel export")
                            else:
                                st.error(f"Could not load data for {selected_table}.")
                    else:
                        st.info("No tables available for analysis.")
                except Exception as e:
                    st.error(f"Error loading analytics: {str(e)}")
            else:
                st.info("👈 Please connect to a database to view analytics.")
    except Exception as e:
        st.error(f"❌ Error loading Talk to Data page: {str(e)}")
        import traceback
        st.code(traceback.format_exc())
