import streamlit as st
import pandas as pd
import plotly.express as px
from utils.cleaning_utils import (
    detect_missing_values, handle_missing_values,
    detect_duplicates, remove_duplicates,
    detect_outliers_iqr, detect_outliers_zscore, handle_outliers,
    convert_dtype, clean_strings, get_cleaning_summary
)

def render():
    try:
        st.header("🧹 Data Cleaning")
        st.markdown("Upload your dataset and clean it step by step")
        
        # Section 1: File Upload
        uploaded_file = st.file_uploader("Upload a dataset", type=['csv', 'xlsx', 'xls', 'json', 'parquet', 'tsv'])
        
        if uploaded_file is not None:
            try:
                # Only load if it's a new file
                if 'uploaded_file_name' not in st.session_state or st.session_state['uploaded_file_name'] != uploaded_file.name:
                    filename = uploaded_file.name
                    ext = filename.split('.')[-1].lower()
                    
                    with st.spinner("Loading data..."):
                        if ext == 'csv':
                            df = pd.read_csv(uploaded_file)
                        elif ext in ['xlsx', 'xls']:
                            df = pd.read_excel(uploaded_file)
                        elif ext == 'json':
                            df = pd.read_json(uploaded_file)
                        elif ext == 'parquet':
                            df = pd.read_parquet(uploaded_file)
                        elif ext == 'tsv':
                            df = pd.read_csv(uploaded_file, sep='\t')
                        else:
                            st.error("Unsupported file format")
                            return

                    st.session_state['raw_data'] = df.copy()
                    st.session_state['cleaning_data'] = df.copy()
                    st.session_state['uploaded_file_name'] = uploaded_file.name
                    st.success(f"✅ Successfully loaded {filename}")
            except Exception as e:
                st.error(f"Error loading file: {str(e)}")
                return
                
        # Continue if we have data to clean
        if 'cleaning_data' in st.session_state:
            df = st.session_state['cleaning_data']
            
            # Section 2: Data Preview
            with st.expander("👀 Data Preview", expanded=True):
                col1, col2, col3 = st.columns(3)
                col1.metric("Rows", df.shape[0])
                col2.metric("Columns", df.shape[1])
                col3.metric("Memory Usage", f"{df.memory_usage(deep=True).sum() / 1024:.2f} KB")
                st.dataframe(df.head(10), use_container_width=True)

            # Section 3: Missing Values
            with st.expander("🔍 Missing Values"):
                missing_summary = detect_missing_values(df)
                if missing_summary['Missing Count'].sum() > 0:
                    st.warning(f"Found missing values in {len(missing_summary[missing_summary['Missing Count'] > 0])} columns.")
                    st.dataframe(missing_summary[missing_summary['Missing Count'] > 0], use_container_width=True)
                    
                    col_to_handle = st.selectbox("Select column to handle", missing_summary[missing_summary['Missing Count'] > 0]['Column'].tolist())
                    strategy = st.selectbox("Strategy", [
                        'drop_rows', 'drop_column', 'fill_mean', 'fill_median', 
                        'fill_mode', 'fill_custom', 'fill_ffill', 'fill_bfill'
                    ])
                    
                    custom_val = None
                    if strategy == 'fill_custom':
                        custom_val = st.text_input("Enter custom value:")
                    
                    if st.button("Apply Missing Value Fix", key='btn_missing'):
                        try:
                            st.session_state['cleaning_data'] = handle_missing_values(df, col_to_handle, strategy, custom_val)
                            st.success(f"Applied {strategy} to {col_to_handle}")
                            st.rerun()
                        except Exception as e:
                            st.error(f"Error: {str(e)}")
                else:
                    st.success("No missing values found!")

            # Section 4: Duplicate Handling
            with st.expander("📋 Duplicates"):
                dup_count, dup_rows = detect_duplicates(df)
                if dup_count > 0:
                    st.warning(f"Found {dup_count} duplicate rows.")
                    if st.checkbox("Preview duplicate rows"):
                        st.dataframe(dup_rows.head(100), use_container_width=True)
                    
                    keep_option = st.selectbox("Keep option", ['first', 'last', 'None (drop all)'])
                    keep_arg = False if keep_option == 'None (drop all)' else keep_option
                    
                    if st.button("Remove Duplicates", key='btn_dups'):
                        st.session_state['cleaning_data'] = remove_duplicates(df, keep=keep_arg)
                        st.success("Duplicates removed!")
                        st.rerun()
                else:
                    st.success("No duplicate rows found!")

            # Section 5: Outlier Detection
            with st.expander("📊 Outliers"):
                num_cols = df.select_dtypes(include='number').columns.tolist()
                if num_cols:
                    outlier_col = st.selectbox("Select numeric column for outlier detection", num_cols)
                    outlier_method = st.radio("Method", ["IQR", "Z-Score"], horizontal=True)
                    
                    if outlier_method == "IQR":
                        multiplier = st.number_input("IQR Multiplier", value=1.5, step=0.1)
                        mask = detect_outliers_iqr(df, outlier_col, multiplier)
                    else:
                        threshold = st.number_input("Z-Score Threshold", value=3.0, step=0.1)
                        mask = detect_outliers_zscore(df, outlier_col, threshold)
                    
                    outlier_count = mask.sum()
                    st.write(f"Detected **{outlier_count}** outliers ({(outlier_count/len(df)*100):.2f}% of data)")
                    
                    if outlier_count > 0:
                        st.plotly_chart(px.box(df, y=outlier_col, title=f"Box plot of {outlier_col}"), use_container_width=True)
                        outlier_action = st.selectbox("Action", ['remove', 'cap'])
                        if st.button("Apply Outlier Fix", key='btn_outliers'):
                            method_arg = 'iqr' if outlier_method == 'IQR' else 'zscore'
                            st.session_state['cleaning_data'] = handle_outliers(
                                df, outlier_col, method_arg, outlier_action, 
                                multiplier=multiplier if outlier_method == "IQR" else None,
                                threshold=threshold if outlier_method == "Z-Score" else None
                            )
                            st.success(f"Outliers {outlier_action}d for {outlier_col}")
                            st.rerun()
                else:
                    st.info("No numeric columns available for outlier detection.")

            # Section 6: Data Type Conversion
            with st.expander("🔄 Type Conversion"):
                type_col = st.selectbox("Select column to convert type", df.columns.tolist())
                st.write(f"Current type: `{df[type_col].dtype}`")
                target_type = st.selectbox("Target type", ['numeric', 'string', 'datetime', 'category', 'boolean'])
                
                if st.button("Convert Type", key='btn_type'):
                    try:
                        st.session_state['cleaning_data'] = convert_dtype(df, type_col, target_type)
                        st.success(f"Converted {type_col} to {target_type}")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Error converting type: {str(e)}")

            # Section 7: Column Management
            with st.expander("✂️ Column Management"):
                cols_to_drop = st.multiselect("Select columns to drop", df.columns.tolist())
                if st.button("Drop Columns", key='btn_drop'):
                    if cols_to_drop:
                        st.session_state['cleaning_data'] = df.drop(columns=cols_to_drop)
                        st.success(f"Dropped {len(cols_to_drop)} columns")
                        st.rerun()
                
                st.divider()
                rename_col = st.selectbox("Select column to rename", df.columns.tolist())
                new_name = st.text_input("New name")
                if st.button("Rename Column", key='btn_rename'):
                    if new_name:
                        st.session_state['cleaning_data'] = df.rename(columns={rename_col: new_name})
                        st.success(f"Renamed {rename_col} to {new_name}")
                        st.rerun()

            # Section 8: String Cleaning
            with st.expander("🔤 String Cleaning"):
                str_cols = df.select_dtypes(include=['object', 'string']).columns.tolist()
                if str_cols:
                    str_col = st.selectbox("Select string column", str_cols)
                    strip = st.checkbox("Strip whitespace", value=True)
                    lower = st.checkbox("Convert to lowercase")
                    upper = st.checkbox("Convert to uppercase")
                    rem_spec = st.checkbox("Remove special characters")
                    rem_dig = st.checkbox("Remove digits")
                    
                    if st.button("Clean String", key='btn_string'):
                        ops = []
                        if strip: ops.append('strip')
                        if lower: ops.append('lowercase')
                        if upper: ops.append('uppercase')
                        if rem_spec: ops.append('remove_special')
                        if rem_dig: ops.append('remove_digits')
                        
                        if ops:
                            st.session_state['cleaning_data'] = clean_strings(df, str_col, ops)
                            st.success(f"String cleaning applied to {str_col}")
                            st.rerun()
                else:
                    st.info("No string columns available.")

            # Section 9 & 10: Summary and Save
            st.divider()
            st.subheader("📈 Before/After Comparison")
            
            summary = get_cleaning_summary(st.session_state['raw_data'], df)
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Rows", summary['rows_after'], summary['rows_after'] - summary['rows_before'])
            c2.metric("Columns", summary['cols_after'], summary['cols_after'] - summary['cols_before'])
            c3.metric("Missing Values", summary['missing_after'], summary['missing_after'] - summary['missing_before'])
            c4.metric("Duplicates", summary['duplicates_after'], summary['duplicates_after'] - summary['duplicates_before'])
            
            st.divider()
            col_btn1, col_btn2 = st.columns(2)
            with col_btn1:
                if st.button("💾 Save to Preprocessing Pipeline", type="primary", use_container_width=True):
                    st.session_state['cleaned_data'] = df.copy()
                    st.success("✅ Dataset saved! You can now move to the Data Preprocessing page.")
                    
            with col_btn2:
                st.download_button(
                    "📥 Download Cleaned CSV", 
                    data=df.to_csv(index=False), 
                    file_name="cleaned_data.csv",
                    use_container_width=True
                )
    except Exception as e:
        st.error(f"❌ Error in Data Cleaning page: {str(e)}")
        import traceback
        st.code(traceback.format_exc())
