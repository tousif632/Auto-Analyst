import streamlit as st
import pandas as pd
import plotly.express as px
from utils.preprocessing_utils import (
    label_encode, onehot_encode, ordinal_encode,
    scale_features, select_features_correlation,
    select_features_variance, select_features_kbest,
    split_data, apply_smote, apply_pca, detect_task_type
)

def render():
    try:
        st.header("⚙️ Data Preprocessing")
        st.markdown("Prepare your cleaned data for machine learning")
    
        # Check for cleaned data
        if 'cleaned_data' in st.session_state:
            df_base = st.session_state['cleaned_data']
            st.info(f"Loaded cleaned dataset with {df_base.shape[0]} rows and {df_base.shape[1]} columns.")
        else:
            st.warning("No cleaned data found in session. You can upload a new file here, but it's recommended to go through Data Cleaning first.")
            uploaded_file = st.file_uploader("Upload a dataset", type=['csv', 'xlsx', 'json', 'parquet'])
            if uploaded_file is not None:
                if uploaded_file.name.endswith('.csv'):
                    df_base = pd.read_csv(uploaded_file)
                elif uploaded_file.name.endswith('.xlsx'):
                    df_base = pd.read_excel(uploaded_file)
                elif uploaded_file.name.endswith('.json'):
                    df_base = pd.read_json(uploaded_file)
                elif uploaded_file.name.endswith('.parquet'):
                    df_base = pd.read_parquet(uploaded_file)
                st.session_state['cleaned_data'] = df_base.copy()
                st.success("File loaded!")
                st.rerun()
            else:
                return

        # Initialize preprocessing working copy if not exists
        if 'preprocessing_data' not in st.session_state:
            st.session_state['preprocessing_data'] = df_base.copy()
            
        df = st.session_state['preprocessing_data']
        
        # Section 1: Target Variable Selection
        st.subheader("🎯 1. Target Variable")
        target_options = ['None (Unsupervised)'] + df.columns.tolist()
        
        # Determine default index if already set
        default_index = 0
        if 'target_column' in st.session_state and st.session_state['target_column'] in df.columns:
            default_index = target_options.index(st.session_state['target_column'])
            
        target_col = st.selectbox("Select target variable to predict", target_options, index=default_index)
        
        if target_col != 'None (Unsupervised)':
            task_type = detect_task_type(df, target_col)
            st.session_state['target_column'] = target_col
            st.session_state['task_type'] = task_type
            st.success(f"Detected Task Type: **{task_type.upper()}**")
        else:
            st.session_state['target_column'] = None
            st.session_state['task_type'] = 'clustering'
            st.success("Task Type: **CLUSTERING (Unsupervised)**")

        # Display preview
        with st.expander("👀 View Current Data"):
            st.dataframe(df.head(), use_container_width=True)

        # Section 2: Encoding
        with st.expander("🏷️ 2. Feature Encoding"):
            cat_cols = df.select_dtypes(include=['object', 'category']).columns.tolist()
            if target_col in cat_cols:
                cat_cols.remove(target_col)
                
            if cat_cols:
                st.write("Categorical columns found:", cat_cols)
                enc_method = st.selectbox("Encoding Method", ["Label Encoding", "One-Hot Encoding", "Ordinal Encoding"])
                cols_to_encode = st.multiselect("Select columns to encode", cat_cols, default=cat_cols)
                
                if st.button("Apply Encoding"):
                    if cols_to_encode:
                        try:
                            if enc_method == "Label Encoding":
                                encoded_df, _ = label_encode(df, cols_to_encode)
                            elif enc_method == "One-Hot Encoding":
                                encoded_df = onehot_encode(df, cols_to_encode)
                            elif enc_method == "Ordinal Encoding":
                                encoded_df, _ = ordinal_encode(df, cols_to_encode)
                                
                            st.session_state['preprocessing_data'] = encoded_df
                            st.success(f"Applied {enc_method}")
                            st.rerun()
                        except Exception as e:
                            st.error(f"Encoding failed: {str(e)}")
            else:
                st.info("No categorical features to encode.")

        # Section 3: Scaling
        with st.expander("📏 3. Feature Scaling"):
            num_cols = df.select_dtypes(include='number').columns.tolist()
            if target_col in num_cols:
                num_cols.remove(target_col)
                
            if num_cols:
                st.write("Numeric columns found:", num_cols)
                scale_method = st.selectbox("Scaling Method", ["Standard Scaler", "Min-Max Scaler", "Robust Scaler"])
                cols_to_scale = st.multiselect("Select columns to scale", num_cols, default=num_cols)
                
                if st.button("Apply Scaling"):
                    if cols_to_scale:
                        try:
                            method_arg = scale_method.split('-')[0].split()[0].lower() # 'standard', 'minmax', 'robust'
                            if method_arg == 'min': method_arg = 'minmax'
                            
                            scaled_df, _ = scale_features(df, cols_to_scale, method=method_arg)
                            st.session_state['preprocessing_data'] = scaled_df
                            st.success(f"Applied {scale_method}")
                            st.rerun()
                        except Exception as e:
                            st.error(f"Scaling failed: {str(e)}")
            else:
                st.info("No numeric features to scale.")

        # Section 4: Feature Selection
        with st.expander("🎚️ 4. Feature Selection"):
            if target_col and target_col != 'None (Unsupervised)':
                fs_method = st.selectbox("Selection Method", ["Correlation-based", "Variance Threshold", "Select K-Best"])
                
                if fs_method == "Correlation-based":
                    threshold = st.slider("Absolute Correlation Threshold", 0.0, 1.0, 0.05)
                    if st.button("Select Features", key="fs_corr"):
                        sel_cols = select_features_correlation(df, target_col, threshold)
                        st.session_state['preprocessing_data'] = df[sel_cols + [target_col]]
                        st.success(f"Selected {len(sel_cols)} features.")
                        st.rerun()
                        
                elif fs_method == "Variance Threshold":
                    var_thresh = st.number_input("Variance Threshold", 0.0, 1.0, 0.01)
                    if st.button("Select Features", key="fs_var"):
                        sel_cols = select_features_variance(df.drop(columns=[target_col]), var_thresh)
                        st.session_state['preprocessing_data'] = df[sel_cols + [target_col]]
                        st.success(f"Selected {len(sel_cols)} features.")
                        st.rerun()
                        
                elif fs_method == "Select K-Best":
                    k_best = st.number_input("K", 1, max(1, len(df.columns)-1), min(10, len(df.columns)-1))
                    if st.button("Select Features", key="fs_kbest"):
                        sel_cols = select_features_kbest(df, target_col, int(k_best), task=st.session_state.get('task_type', 'classification'))
                        st.session_state['preprocessing_data'] = df[sel_cols + [target_col]]
                        st.success(f"Selected {len(sel_cols)} features.")
                        st.rerun()
            else:
                st.info("Target variable required for supervised feature selection.")

        # Section 5: Train-Test Split (just info/settings for later)
        with st.expander("✂️ 5. Train-Test Split Configuration"):
            st.write("Configure the split ratio for the final ML project.")
            test_size = st.slider("Test Size Ratio", 0.1, 0.5, 0.2)
            stratify = st.checkbox("Stratify by target", value=True) if st.session_state.get('task_type') == 'classification' else False
            st.session_state['test_size'] = test_size
            st.session_state['stratify'] = stratify
            st.success(f"Split ratio set to {100-int(test_size*100)}/{int(test_size*100)}")

        # Section 6: Imbalanced Data (SMOTE)
        with st.expander("⚖️ 6. Handle Imbalanced Data (SMOTE)"):
            if st.session_state.get('task_type') == 'classification':
                st.write("Current Class Distribution:")
                class_dist = df[target_col].value_counts().reset_index()
                class_dist.columns = ['Class', 'Count']
                st.plotly_chart(px.bar(class_dist, x='Class', y='Count', color='Class'))
                
                if st.button("Apply SMOTE"):
                    with st.spinner("Applying SMOTE..."):
                        try:
                            X = df.drop(columns=[target_col])
                            y = df[target_col]
                            
                            # Note: SMOTE requires numeric data. 
                            # Check if all columns are numeric
                            if not all(pd.api.types.is_numeric_dtype(X[col]) for col in X.columns):
                                st.error("All features must be numeric (encoded) before applying SMOTE.")
                            else:
                                X_res, y_res = apply_smote(X, y)
                                df_res = X_res.copy()
                                df_res[target_col] = y_res
                                st.session_state['preprocessing_data'] = df_res
                                st.success(f"SMOTE applied! Total rows increased from {len(df)} to {len(df_res)}.")
                                st.rerun()
                        except Exception as e:
                            st.error(f"SMOTE failed: {str(e)}")
            else:
                st.info("SMOTE is only applicable for Classification tasks.")

        # Section 7: Save and Continue
        st.divider()
        col_btn1, col_btn2 = st.columns(2)
        
        with col_btn1:
            if st.button("💾 Save & Proceed to Auto Learning", type="primary", use_container_width=True):
                # Check if categorical features still exist (must be encoded for models)
                features = [c for c in df.columns if c != target_col]
                cat_remaining = df[features].select_dtypes(include=['object', 'category']).columns.tolist()
                
                if cat_remaining:
                    st.warning(f"Warning: You have un-encoded categorical features: {cat_remaining}. Most models require numeric inputs. Please encode them.")
                else:
                    st.session_state['processed_data'] = df.copy()
                    st.session_state['feature_columns'] = features
                    st.success("✅ Preprocessing complete! You can now move to the Auto Learning page.")
                    
        with col_btn2:
            st.download_button(
                "📥 Download Preprocessed CSV",
                data=df.to_csv(index=False),
                file_name="preprocessed_data.csv",
                use_container_width=True
            )
    except Exception as e:
        st.error(f"❌ Error in Data Preprocessing page: {str(e)}")
        import traceback
        st.code(traceback.format_exc())
