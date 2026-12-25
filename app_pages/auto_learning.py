import streamlit as st
import pandas as pd
from llm_integration import LLMIntegration
from utils.code_generator import (
    generate_training_notebook, get_default_training_code,
    generate_inference_app, generate_requirements_txt,
    generate_readme, create_project_zip
)

def render():
    try:
        st.header("🤖 Auto Learning")
        st.markdown("Let AI suggest the best model for your data and generate a complete ML project.")
    
        # Ensure we have data
        if 'processed_data' in st.session_state:
            df = st.session_state['processed_data']
        elif 'cleaned_data' in st.session_state:
            df = st.session_state['cleaned_data']
            st.warning("Using cleaned data. It is recommended to run through Data Preprocessing first to encode categorical variables.")
        else:
            st.error("No data found! Please go to Data Cleaning to upload and prepare your dataset.")
            return

        target_column = st.session_state.get('target_column')
        task_type = st.session_state.get('task_type', 'unknown')
        feature_columns = st.session_state.get('feature_columns', [c for c in df.columns if c != target_column])
        
        llm = LLMIntegration()

        # Step 1: Dataset Analysis
        st.subheader("1️⃣ Dataset Analysis")
        col1, col2, col3 = st.columns(3)
        col1.metric("Features", len(feature_columns))
        col2.metric("Target", target_column if target_column else "None")
        col3.metric("Task Type", task_type.upper())

        if st.button("🔍 Ask AI to Analyze Dataset"):
            with st.spinner("Analyzing dataset..."):
                analysis = llm.analyze_dataset(df)
                st.session_state['dataset_analysis'] = analysis
                
        if 'dataset_analysis' in st.session_state:
            st.info(st.session_state['dataset_analysis'])

        st.divider()

        # Step 2: Model Suggestion & Selection
        st.subheader("2️⃣ Model Selection")
        
        dataset_info = {
            'shape': df.shape,
            'n_features': len(feature_columns),
            'n_numeric': len(df.select_dtypes(include='number').columns),
            'n_categorical': len(df.select_dtypes(exclude='number').columns),
            'target': target_column,
            'target_unique': df[target_column].nunique() if target_column else 0,
            'missing_pct': (df.isnull().sum().sum() / df.size * 100).round(2)
        }

        if st.button("🧠 Get AI Model Suggestions"):
            with st.spinner("Generating suggestions..."):
                try:
                    from rag_integration import RAGIntegration
                    rag = RAGIntegration("ml_knowledge")
                    rag.index_ml_knowledge()
                    suggestions = llm.suggest_models_with_rag(dataset_info, task_type, rag)
                except Exception as rag_err:
                    st.warning(f"RAG suggestion encountered an issue ({rag_err}), falling back to direct LLM...")
                    suggestions = llm.suggest_models(dataset_info, task_type)
                st.session_state['model_suggestions'] = suggestions
                
        if 'model_suggestions' in st.session_state:
            st.success(st.session_state['model_suggestions'])

        st.write("**Choose a Model:**")
        if task_type == 'classification':
            model_options = ['Logistic Regression', 'Random Forest Classifier', 'XGBoost Classifier', 'SVM', 'KNN', 'Gradient Boosting Classifier']
        elif task_type == 'regression':
            model_options = ['Linear Regression', 'Ridge Regression', 'Lasso Regression', 'Random Forest Regressor', 'XGBoost Regressor', 'SVR', 'Gradient Boosting Regressor']
        else:
            model_options = ['K-Means', 'DBSCAN', 'Hierarchical Clustering']

        selected_model = st.selectbox("Select Model to Generate", model_options)

        st.divider()

        # Step 3 & 4: Code Generation and Download
        st.subheader("3️⃣ Generate ML Project")
        st.write(f"Generate a complete Python project folder to train and deploy your {selected_model} model.")
        
        if st.button("⚡ Generate Project ZIP", type="primary"):
            with st.spinner("AI is writing the code..."):
                try:
                    # 1. Try LLM for custom training code, fallback to template
                    custom_code = llm.generate_training_code(
                        dataset_info, selected_model, task_type, feature_columns, target_column
                    )
                    
                    # 2. Generate Notebook
                    notebook_dict = generate_training_notebook(
                        dataset_info, selected_model, 'sklearn', feature_columns, 
                        target_column, task_type, custom_code
                    )
                    
                    # 3. Try LLM for custom app code, fallback to template
                    app_code = llm.generate_app_code(
                        selected_model, feature_columns, target_column, task_type
                    )
                    if not app_code:
                        app_code = generate_inference_app(
                            selected_model, feature_columns, target_column, task_type
                        )
                    
                    # 4. Requirements and Readme
                    requirements = generate_requirements_txt(selected_model)
                    readme = generate_readme(selected_model, task_type)
                    
                    # 5. Package ZIP
                    zip_bytes = create_project_zip(df, notebook_dict, app_code, requirements, readme)
                    
                    st.session_state['generated_zip'] = zip_bytes
                    st.session_state['generated_model_name'] = selected_model
                    
                    st.success("✅ Project Generated Successfully!")
                    
                except Exception as e:
                    st.error(f"Code generation failed: {str(e)}")

        if 'generated_zip' in st.session_state:
            st.download_button(
                label="📦 Download Complete ML Project (ZIP)",
                data=st.session_state['generated_zip'],
                file_name=f"{st.session_state['generated_model_name'].replace(' ', '_').lower()}_project.zip",
                mime="application/zip",
                type="primary"
            )
            
            st.markdown("""
            ### What's inside the ZIP?
            - `cleaned_dataset.csv` - Your preprocessed dataset
            - `train_model.ipynb` - Jupyter Notebook with the training pipeline
            - `app.py` - Streamlit app for making predictions
            - `requirements.txt` - Dependencies
            - `README.md` - Setup instructions
            
            **Next Steps:** Extract the ZIP, run `pip install -r requirements.txt`, run the Jupyter Notebook to train the model, and then run `streamlit run app.py`!
            """)
    except Exception as e:
        st.error(f"❌ Error loading Auto Learning page: {str(e)}")
        import traceback
        st.code(traceback.format_exc())
