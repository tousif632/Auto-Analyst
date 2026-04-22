import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from database_connectors import DatabaseConnector
from llm_integration import LLMIntegration
from config import Config

st.set_page_config(page_title="Analytics Dashboard", page_icon="📊", layout="wide")

st.title("📊 Analytics Dashboard")
st.markdown("Real-time analytics and insights from your database")

# Check if connection exists
if "connector" not in st.session_state or not st.session_state.connector:
    st.warning("⚠️ Please connect to a database first from the Query page!")
    st.info("Steps:\n1. Go to the 'Query' page\n2. Configure your database connection\n3. Click 'Test Connection'\n4. Return here to view analytics")
else:
    connector = st.session_state.connector
    llm = LLMIntegration()
    
    # Connection Status
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("🔗 Status", "Connected")
    with col2:
        st.metric("💾 Database", connector.db_type.upper())
    with col3:
        try:
            tables = llm.get_database_tables(connector)
            st.metric("📋 Tables", len(tables))
        except:
            st.metric("📋 Tables", "N/A")
    
    st.divider()
    
    # Get available tables
    try:
        tables = llm.get_database_tables(connector)
        
        if not tables:
            st.info("No tables found in the database")
        else:
            # Table selection
            st.subheader("Select Table for Analysis")
            selected_table = st.selectbox("Choose a table:", tables)
            
            if selected_table:
                # Load table data
                df = llm.get_table_data(connector, selected_table, limit=1000)
                
                if df is not None:
                    st.divider()
                    
                    # Dataset Overview
                    st.subheader("📈 Dataset Overview")
                    
                    col1, col2, col3, col4 = st.columns(4)
                    
                    with col1:
                        st.metric("Total Rows", len(df))
                    with col2:
                        st.metric("Total Columns", len(df.columns))
                    with col3:
                        st.metric("Memory Usage", f"{df.memory_usage(deep=True).sum() / 1024:.2f} KB")
                    with col4:
                        null_percentage = (df.isnull().sum().sum() / (len(df) * len(df.columns))) * 100
                        st.metric("Missing Values", f"{null_percentage:.1f}%")
                    
                    st.divider()
                    
                    # Tabs for different analytics
                    tab1, tab2, tab3, tab4, tab5 = st.tabs(["📊 Column Info", "📉 Distribution", "🔗 Correlations", "📋 Data Sample", "📑 Statistics"])
                    
                    with tab1:
                        st.subheader("Column Information")
                        
                        col_info = pd.DataFrame({
                            "Column": df.columns,
                            "Data Type": df.dtypes.astype(str),
                            "Non-Null": df.count().values,
                            "Null Count": df.isnull().sum().values,
                            "Unique Values": [df[col].nunique() for col in df.columns]
                        })
                        
                        st.dataframe(col_info, use_container_width=True)
                    
                    with tab2:
                        st.subheader("Data Distribution")
                        
                        # Select numeric columns for distribution
                        numeric_cols = df.select_dtypes(include=['number']).columns.tolist()
                        
                        if numeric_cols:
                            selected_col = st.selectbox("Select column to analyze:", numeric_cols)
                            
                            col1, col2 = st.columns(2)
                            
                            with col1:
                                # Histogram
                                fig = px.histogram(df, x=selected_col, nbins=30, title=f"Distribution of {selected_col}")
                                st.plotly_chart(fig, use_container_width=True)
                            
                            with col2:
                                # Box plot
                                fig = px.box(df, y=selected_col, title=f"Box Plot of {selected_col}")
                                st.plotly_chart(fig, use_container_width=True)
                        else:
                            st.info("No numeric columns available for distribution analysis")
                    
                    with tab3:
                        st.subheader("Correlation Analysis")
                        
                        numeric_df = df.select_dtypes(include=['number'])
                        
                        if not numeric_df.empty:
                            # Correlation matrix
                            corr_matrix = numeric_df.corr()
                            
                            # Heatmap
                            fig = px.imshow(corr_matrix, 
                                          labels=dict(color="Correlation"),
                                          title="Correlation Heatmap",
                                          color_continuous_scale="RdBu",
                                          zmin=-1, zmax=1)
                            st.plotly_chart(fig, use_container_width=True)
                            
                            # Show correlation values
                            st.subheader("Top Correlations")
                            
                            # Flatten correlation matrix to find top correlations
                            corr_pairs = []
                            for i in range(len(corr_matrix.columns)):
                                for j in range(i+1, len(corr_matrix.columns)):
                                    corr_pairs.append({
                                        "Column 1": corr_matrix.columns[i],
                                        "Column 2": corr_matrix.columns[j],
                                        "Correlation": corr_matrix.iloc[i, j]
                                    })
                            
                            corr_df = pd.DataFrame(corr_pairs)
                            corr_df = corr_df.reindex(corr_df['Correlation'].abs().argsort(ascending=False))
                            
                            st.dataframe(corr_df.head(10), use_container_width=True)
                        else:
                            st.info("No numeric columns available for correlation analysis")
                    
                    with tab4:
                        st.subheader("Data Preview")
                        
                        col1, col2 = st.columns([1, 1])
                        
                        with col1:
                            rows_to_show = st.slider("Rows to display:", 5, min(100, len(df)), 20)
                        
                        with col2:
                            if st.button("🔄 Refresh Data"):
                                st.rerun()
                        
                        st.dataframe(df.head(rows_to_show), use_container_width=True)
                    
                    with tab5:
                        st.subheader("Statistical Summary")
                        
                        stats = df.describe().T
                        st.dataframe(stats, use_container_width=True)
                        
                        # Additional statistics
                        st.subheader("Additional Statistics")
                        
                        col1, col2 = st.columns(2)
                        
                        with col1:
                            st.write("**Skewness:**")
                            skewness = df.select_dtypes(include=['number']).skew()
                            st.dataframe(pd.DataFrame({"Column": skewness.index, "Skewness": skewness.values}), use_container_width=True)
                        
                        with col2:
                            st.write("**Kurtosis:**")
                            kurtosis = df.select_dtypes(include=['number']).kurtosis()
                            st.dataframe(pd.DataFrame({"Column": kurtosis.index, "Kurtosis": kurtosis.values}), use_container_width=True)
                    
                    st.divider()
                    
                    # Download options
                    st.subheader("📥 Export Data")
                    
                    col1, col2, col3 = st.columns(3)
                    
                    with col1:
                        csv = df.to_csv(index=False)
                        st.download_button(label="Download as CSV", data=csv, file_name=f"{selected_table}.csv", mime="text/csv")
                    
                    with col2:
                        excel = df.to_excel(index=False) if len(df) > 0 else b''
                        st.download_button(label="Download as Excel", data=excel, file_name=f"{selected_table}.xlsx", mime="application/vnd.ms-excel")
                else:
                    st.error(f"Could not load data from {selected_table}")
    
    except Exception as e:
        st.error(f"Error loading analytics: {str(e)}")
        st.info("Please ensure your database connection is working properly")
