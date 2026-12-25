from sqlalchemy import create_engine, text
from sqlalchemy.engine.url import URL as SAUrl
from pymongo import MongoClient
import redis
from config import Config

class DatabaseConnector:
    def __init__(self, db_type, host=None, port=None, user=None, password=None, database=None, url=None, **kwargs):
        self.db_type = db_type
        self.connection = None

        # Use provided parameters or fall back to config
        self.host = host or getattr(Config, f"{db_type.upper()}_HOST", "localhost")
        self.port = port or getattr(Config, f"{db_type.upper()}_PORT", 3306 if db_type == 'mysql' else 5432)
        self.user = user or getattr(Config, f"{db_type.upper()}_USER", "root" if db_type == 'mysql' else "postgres")
        self.password = password or getattr(Config, f"{db_type.upper()}_PASSWORD", "password")
        self.database = database or getattr(Config, f"{db_type.upper()}_DATABASE", "test")
        self.url = url or getattr(Config, f"{db_type.upper()}_URL", "")

        # For Supabase: never fall back to Config.SUPABASE_URL when individual
        # host/user/password fields were provided — stale env URL would override
        if db_type == 'supabase' and (host or user or password):
            self.url = url  # Only use an explicitly-passed URL, never Config fallback

        self.connect(**kwargs)

    def connect(self, **kwargs):
        if self.db_type == 'mysql':
            if self.url:
                uri = self.url
            else:
                uri = f"mysql+pymysql://{self.user}:{self.password}@{self.host}:{self.port}/{self.database}"
            self.connection = create_engine(uri)
        elif self.db_type == 'postgresql':
            if self.url:
                uri = self.url
            else:
                uri = f"postgresql+psycopg2://{self.user}:{self.password}@{self.host}:{self.port}/{self.database}"
            self.connection = create_engine(uri)
        elif self.db_type == 'supabase':
            if self.url:
                uri = self.url
                self.connection = create_engine(uri)
            else:
                # Use URL.create() so special chars in password (@ # etc.) are handled safely
                sa_url = SAUrl.create(
                    drivername="postgresql+psycopg2",
                    username=self.user,
                    password=self.password,
                    host=self.host,
                    port=int(self.port),
                    database=self.database,
                    query={"sslmode": "require"},
                )
                self.connection = create_engine(sa_url)
        elif self.db_type == 'mongodb':
            uri = self.url or f"mongodb://{self.host}:{self.port}"
            self.connection = MongoClient(uri)
        elif self.db_type == 'redis':
            self.connection = redis.Redis(
                host=self.host,
                port=self.port,
                password=self.password if self.password else None
            )
        else:
            raise ValueError(f"Unsupported database type: {self.db_type}")

    def get_connection(self):
        return self.connection

    def test_connection(self):
        self.last_error = None
        try:
            if self.db_type in ['mysql', 'postgresql', 'supabase']:
                with self.connection.connect() as conn:
                    conn.execute(text("SELECT 1"))
                    return True
            elif self.db_type == 'mongodb':
                self.connection.admin.command('ping')
                return True
            elif self.db_type == 'redis':
                self.connection.ping()
                return True
        except Exception as e:
            self.last_error = str(e)
            print(f"Connection test failed: {e}")
            return False