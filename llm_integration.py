from langchain_openai import ChatOpenAI
from langchain_groq import ChatGroq
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_experimental.sql import SQLDatabaseChain
from langchain_community.utilities import SQLDatabase
from config import Config
from sqlalchemy import text
import pandas as pd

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