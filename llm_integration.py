from langchain_openai import ChatOpenAI
from langchain_groq import ChatGroq
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_experimental.sql import SQLDatabaseChain
from langchain_community.utilities import SQLDatabase
from config import Config
from sqlalchemy import text
import pandas as pd
from typing import Optional


class LLMIntegration:
    def __init__(self):
        self.llm = ChatGoogleGenerativeAI(api_key=Config.GOOGLE_API_KEY, model=Config.GOOGLE_MODEL)

    def get_database_tables(self, db_connector):
        """Retrieve all tables from the database"""
        try:
            if db_connector.db_type in ['mysql', 'postgresql', 'supabase']:
                connection = db_connector.connection
                with connection.connect() as conn:
                    if db_connector.db_type == 'mysql':
                        result = conn.execute(text("SHOW TABLES"))
                    else:  # postgresql or supabase
                        result = conn.execute(text("SELECT table_name FROM information_schema.tables WHERE table_schema='public'"))
                    
                    tables = [row[0] for row in result.fetchall()]
                    return tables
            else:
                return []
        except Exception as e:
            print(f"Error retrieving tables: {e}")
            return []

    def get_table_data(self, db_connector, table_name, limit=100):
        """Retrieve data from a specific table"""
        try:
            if db_connector.db_type in ['mysql', 'postgresql', 'supabase']:
                connection = db_connector.connection
                query = f"SELECT * FROM {table_name} LIMIT {limit}"
                df = pd.read_sql(query, connection)
                return df
            else:
                return None
        except Exception as e:
            print(f"Error retrieving data from {table_name}: {e}")
            return None

    def generate_sql_query(self, natural_language_query, db_connection):
        # Assuming SQL database
        db = SQLDatabase(db_connection)
        chain = SQLDatabaseChain.from_llm(
            self.llm,
            db,
            verbose=True,
            return_direct=True,
        )
        result = chain.run(natural_language_query)
        return result

    def query_database(self, natural_language_query, db_connector):
        if db_connector.db_type in ['mysql', 'postgresql', 'supabase']:
            result = self.generate_sql_query(natural_language_query, db_connector.connection)
            return result
        else:
            # For NoSQL, need different handling
            # For now, return a message
            return f"NoSQL query generation not implemented for {db_connector.db_type}"

    def chat_with_data(self, user_query, db_connector):
        # Simple implementation: generate query and execute
        result = self.query_database(user_query, db_connector)
        return result

    # ─── NEW METHODS FOR AUTO LEARNING ───────────────────────────────────

    def analyze_dataset(self, df: pd.DataFrame) -> str:
        """Use LLM to analyze a dataset and provide insights."""
        try:
            # Build a concise dataset summary for the LLM
            summary = f"""Dataset Shape: {df.shape[0]} rows, {df.shape[1]} columns

Columns and Types:
{chr(10).join(f"- {col}: {dtype} (unique: {df[col].nunique()}, missing: {df[col].isnull().sum()})" for col, dtype in zip(df.columns, df.dtypes))}

Numeric Column Statistics:
{df.describe().to_string() if len(df.select_dtypes(include='number').columns) > 0 else 'No numeric columns'}

Sample Data (first 3 rows):
{df.head(3).to_string()}
"""
            prompt = f"""You are a data scientist. Analyze this dataset and provide:
1. A brief overview of what this dataset appears to contain
2. Key observations about the data quality (missing values, outliers, data types)
3. Potential relationships between variables
4. Suggestions for which column could be a good target variable
5. Recommended preprocessing steps

Dataset Summary:
{summary}

Provide a clear, concise analysis in bullet points."""

            response = self.llm.invoke(prompt)
            return response.content
        except Exception as e:
            return f"Error analyzing dataset: {str(e)}"

    def suggest_models(self, dataset_info: dict, task_type: str) -> str:
        """Use LLM to suggest the best ML models for the dataset."""
        try:
            prompt = f"""You are a machine learning expert. Based on the following dataset information, suggest the top 3 best models for this {task_type} task.

Dataset Info:
- Shape: {dataset_info.get('shape', 'Unknown')}
- Number of features: {dataset_info.get('n_features', 'Unknown')}
- Number of numeric features: {dataset_info.get('n_numeric', 'Unknown')}
- Number of categorical features: {dataset_info.get('n_categorical', 'Unknown')}
- Target column: {dataset_info.get('target', 'Unknown')}
- Target unique values: {dataset_info.get('target_unique', 'Unknown')}
- Missing values: {dataset_info.get('missing_pct', 'Unknown')}%
- Task type: {task_type}

For each model, provide:
1. Model name (use exact names: for classification use 'Logistic Regression', 'Random Forest Classifier', 'XGBoost Classifier', 'SVM', 'KNN', 'Gradient Boosting Classifier'; for regression use 'Linear Regression', 'Ridge Regression', 'Lasso Regression', 'Random Forest Regressor', 'XGBoost Regressor', 'SVR', 'Gradient Boosting Regressor'; for clustering use 'K-Means', 'DBSCAN', 'Hierarchical Clustering')
2. Why it's suitable for this dataset
3. Pros and cons
4. Expected performance level (Low/Medium/High)

Format each suggestion clearly with headers."""

            response = self.llm.invoke(prompt)
            return response.content
        except Exception as e:
            return f"Error suggesting models: {str(e)}"

    def generate_training_code(self, dataset_info: dict, model_name: str, 
                                task_type: str, feature_columns: list, 
                                target_column: str) -> str:
        """Use LLM to generate custom training code."""
        try:
            features_str = ", ".join([f"'{col}'" for col in feature_columns[:20]])  # Limit to 20 for prompt size
            
            prompt = f"""Generate Python code for training a {model_name} model for a {task_type} task.

Dataset details:
- File: 'cleaned_dataset.csv'
- Features: [{features_str}]
- Target: '{target_column}'
- Task: {task_type}

The code should:
1. Load data from CSV
2. Prepare features (X) and target (y)
3. Split into train/test (80/20)
4. Train the {model_name} model with good hyperparameters
5. Evaluate with appropriate metrics
6. Print evaluation results
7. Save the model using joblib to 'model.joblib'

Use scikit-learn and/or xgboost. Return ONLY the Python code, no explanations.
Make sure to include all necessary imports at the top."""

            response = self.llm.invoke(prompt)
            code = response.content
            # Clean up markdown code blocks if present
            if "```python" in code:
                code = code.split("```python")[1].split("```")[0]
            elif "```" in code:
                code = code.split("```")[1].split("```")[0]
            return code.strip()
        except Exception as e:
            return None

    def generate_app_code(self, model_name: str, feature_columns: list, 
                          target_column: str, task_type: str) -> str:
        """Use LLM to generate a Streamlit inference app."""
        try:
            features_str = ", ".join([f"'{col}'" for col in feature_columns[:20]])
            
            prompt = f"""Generate a Streamlit app.py for model inference.

Model: {model_name}
Task: {task_type}
Features: [{features_str}]
Target: {target_column}

The app should:
1. Load the saved model from 'model.joblib' using joblib
2. Have a title and description
3. Provide number_input fields for each feature
4. Have a Predict button
5. Show the prediction result nicely
6. Also allow CSV file upload for batch predictions with download button
7. Use st.columns for layout

Return ONLY the Python code, no explanations. Include all imports."""

            response = self.llm.invoke(prompt)
            code = response.content
            if "```python" in code:
                code = code.split("```python")[1].split("```")[0]
            elif "```" in code:
                code = code.split("```")[1].split("```")[0]
            return code.strip()
        except Exception as e:
            return None

    # ─── RAG-POWERED METHODS ──────────────────────────────────────────────

    def query_nosql_with_rag(self, natural_language_query: str, db_connector, rag) -> str:
        """Use RAG to answer questions about NoSQL databases (MongoDB or Redis)."""
        try:
            db_type = db_connector.db_type

            if db_type == 'mongodb':
                mongo_client = db_connector.connection
                # List all databases / use default db; iterate collections
                db = mongo_client.get_default_database() if hasattr(mongo_client, 'get_default_database') else mongo_client[list(mongo_client.list_database_names())[0]]
                collection_names = db.list_collection_names()

                for collection_name in collection_names:
                    collection = db[collection_name]
                    docs = list(collection.find({}, {'_id': 0}).limit(20))
                    if docs:
                        rag.index_mongodb_docs(docs, collection_name)

                relevant_docs = rag.search(natural_language_query, k=5)
                context = "\n---\n".join([doc.page_content for doc in relevant_docs])

                prompt = f"""You are a MongoDB expert. Based on these sample documents from the database:
{context}

Answer this question or write a MongoDB query (as Python pymongo code) to answer: {natural_language_query}

Provide: 1) The pymongo query code 2) A plain English explanation of what the query does 3) Expected result format"""

                response = self.llm.invoke(prompt)
                return response.content

            elif db_type == 'redis':
                rag.index_redis_keys(db_connector.connection, sample_size=100)
                relevant_docs = rag.search(natural_language_query, k=5)
                context = "\n---\n".join([doc.page_content for doc in relevant_docs])

                prompt = f"""You are a Redis expert. Based on these keys/values from the Redis instance:
{context}

Answer this question or write Redis commands to answer: {natural_language_query}

Provide: 1) The Redis commands 2) Plain English explanation 3) Expected output"""

                response = self.llm.invoke(prompt)
                return response.content

            else:
                return f"RAG-powered NoSQL querying not supported for db_type: {db_type}"

        except Exception as e:
            return f"Error in query_nosql_with_rag: {str(e)}"

    def chat_with_dataset_rag(self, user_query: str, df: pd.DataFrame, rag, chat_history: list = None) -> str:
        """Use RAG over an uploaded DataFrame to answer user questions with conversation history."""
        try:
            rag.index_dataframe(df, source_name="uploaded_dataset", chunk_size=30)
            relevant_docs = rag.search(user_query, k=6)
            context = "\n---\n".join([doc.page_content for doc in relevant_docs])

            chat_history_str = ""
            if chat_history:
                chat_history_str = "\n".join(
                    f"{entry.get('role', 'user').capitalize()}: {entry.get('content', '')}"
                    for entry in chat_history
                )

            prompt = f"""You are a data analyst. Use these relevant data rows to answer the user's question.

Dataset columns: {list(df.columns)}
Total rows: {len(df)}

Relevant data rows retrieved:
{context}

{f'Conversation so far:\n{chat_history_str}' if chat_history else ''}

User question: {user_query}

Provide a clear, data-driven answer. If you need to calculate something, show the calculation."""

            response = self.llm.invoke(prompt)
            return response.content

        except Exception as e:
            return f"Error in chat_with_dataset_rag: {str(e)}"

    def suggest_models_with_rag(self, dataset_info: dict, task_type: str, rag) -> str:
        """Use RAG over ML knowledge base to suggest the best models for the dataset."""
        try:
            query = f"best {task_type} model for {dataset_info.get('n_features')} features"
            ml_docs = rag.search_ml_knowledge(query, k=3)
            knowledge_context = "\n---\n".join([doc.page_content for doc in ml_docs])

            prompt = f"""You are a machine learning expert. Use this ML knowledge base context to suggest the best 3 models.

ML Knowledge Base:
{knowledge_context}

Dataset Info:
- Shape: {dataset_info.get('shape')}
- Features: {dataset_info.get('n_features')} ({dataset_info.get('n_numeric')} numeric, {dataset_info.get('n_categorical')} categorical)
- Target: {dataset_info.get('target')} ({dataset_info.get('target_unique')} unique values)
- Missing values: {dataset_info.get('missing_pct')}%
- Task type: {task_type}

For each suggested model provide: name, why it fits this data, pros/cons, expected performance."""

            response = self.llm.invoke(prompt)
            return response.content

        except Exception as e:
            return f"Error in suggest_models_with_rag: {str(e)}"