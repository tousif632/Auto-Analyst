import os
from dotenv import load_dotenv

load_dotenv(override=True)

class Config:
    # SQL Databases
    MYSQL_HOST = os.getenv('MYSQL_HOST', 'localhost')
    MYSQL_PORT = int(os.getenv('MYSQL_PORT', 3306))
    MYSQL_USER = os.getenv('MYSQL_USER', 'root')
    MYSQL_PASSWORD = os.getenv('MYSQL_PASSWORD', 'password')
    MYSQL_DATABASE = os.getenv('MYSQL_DATABASE', 'test')

    POSTGRES_HOST = os.getenv('POSTGRES_HOST', 'localhost')
    POSTGRES_PORT = int(os.getenv('POSTGRES_PORT', 5432))
    POSTGRES_USER = os.getenv('POSTGRES_USER', 'postgres')
    POSTGRES_PASSWORD = os.getenv('POSTGRES_PASSWORD', 'password')
    POSTGRES_DATABASE = os.getenv('POSTGRES_DATABASE', 'test')

    SUPABASE_HOST = os.getenv('SUPABASE_HOST', 'your_supabase_host')
    SUPABASE_PORT = int(os.getenv('SUPABASE_PORT', 5432))
    SUPABASE_USER = os.getenv('SUPABASE_USER', 'postgres')
    SUPABASE_PASSWORD = os.getenv('SUPABASE_PASSWORD', 'your_supabase_password')
    SUPABASE_DATABASE = os.getenv('SUPABASE_DATABASE', 'postgres')
    SUPABASE_URL = os.getenv('SUPABASE_URL', '')

    # NoSQL Databases
    MONGODB_URI = os.getenv('MONGODB_URI', 'mongodb://localhost:27017')
    REDIS_HOST = os.getenv('REDIS_HOST', 'localhost')
    REDIS_PORT = int(os.getenv('REDIS_PORT', 6379))
    REDIS_PASSWORD = os.getenv('REDIS_PASSWORD', '')

    # LLM API
    OPENAI_API_KEY = os.getenv('OPENAI_API_KEY', '')
    GROQ_API_KEY = os.getenv('GROQ_API_KEY', '')
    GROQ_MODEL = os.getenv('GROQ_MODEL', 'llama3-70b-8192')
    GOOGLE_API_KEY = os.getenv('GOOGLE_API_KEY', '')
    GOOGLE_MODEL = os.getenv('GOOGLE_MODEL', 'gemini-2.5-flash-lite')

    # App Settings
    MAX_UPLOAD_SIZE_MB = int(os.getenv('MAX_UPLOAD_SIZE_MB', 200))
    MAX_ROWS_DISPLAY = int(os.getenv('MAX_ROWS_DISPLAY', 1000))
    DEFAULT_TEST_SIZE = float(os.getenv('DEFAULT_TEST_SIZE', 0.2))