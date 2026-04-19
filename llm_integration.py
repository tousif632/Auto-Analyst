from langchain_openai import ChatOpenAI
from langchain_groq import ChatGroq
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_experimental.sql import SQLDatabaseChain
from langchain_community.utilities import SQLDatabase
from config import Config

class LLMIntegration:
    def __init__(self):
        self.llm = ChatGoogleGenerativeAI(api_key=Config.GOOGLE_API_KEY, model=Config.GOOGLE_MODEL)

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