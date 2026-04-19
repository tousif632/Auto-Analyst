from sqlalchemy import create_engine, text
from pymongo import MongoClient
import redis
from config import Config

class DatabaseConnector:
    def __init__(self, db_type, **kwargs):
        self.db_type = db_type
        self.connection = None
        self.connect(**kwargs)

    def connect(self, **kwargs):
        if self.db_type == 'mysql':
            uri = f"mysql+pymysql://{Config.MYSQL_USER}:{Config.MYSQL_PASSWORD}@{Config.MYSQL_HOST}:{Config.MYSQL_PORT}/{Config.MYSQL_DATABASE}"
            self.connection = create_engine(uri)
        elif self.db_type == 'postgresql':
            uri = f"postgresql+psycopg2://{Config.POSTGRES_USER}:{Config.POSTGRES_PASSWORD}@{Config.POSTGRES_HOST}:{Config.POSTGRES_PORT}/{Config.POSTGRES_DATABASE}"
            self.connection = create_engine(uri)
        elif self.db_type == 'supabase':
            if Config.SUPABASE_URL:
                uri = Config.SUPABASE_URL
            else:
                uri = f"postgresql+psycopg2://{Config.SUPABASE_USER}:{Config.SUPABASE_PASSWORD}@{Config.SUPABASE_HOST}:{Config.SUPABASE_PORT}/{Config.SUPABASE_DATABASE}?sslmode=require"
            self.connection = create_engine(uri)
        elif self.db_type == 'mongodb':
            self.connection = MongoClient(Config.MONGODB_URI)
        elif self.db_type == 'redis':
            self.connection = redis.Redis(host=Config.REDIS_HOST, port=Config.REDIS_PORT, password=Config.REDIS_PASSWORD)
        else:
            raise ValueError(f"Unsupported database type: {self.db_type}")

    def get_connection(self):
        return self.connection

    def test_connection(self):
        try:
            if self.db_type in ['mysql', 'postgresql', 'supabase']:
                with self.connection.connect() as conn:
                    result = conn.execute(text("SELECT 1"))
                    return True
            elif self.db_type == 'mongodb':
                self.connection.admin.command('ping')
                return True
            elif self.db_type == 'redis':
                self.connection.ping()
                return True
        except Exception as e:
            print(f"Connection test failed: {e}")
            return False