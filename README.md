# Auto Analyst

A project to connect to various databases (SQL and NoSQL) and query them using natural language with LLM integration.

## Setup

1. Install dependencies:
   ```
   pip install -r requirements.txt
   ```

2. Configure your database credentials and GROQ API key in `.env` file.

3. Run the application:
   ```
   streamlit run app.py
   ```

## Supported Databases

- MySQL
- PostgreSQL
- Supabase (PostgreSQL-based)
- MongoDB
- Redis

## Features

- **Dynamic Database Connections**: Enter your own database credentials directly in the UI
- **Multiple Database Support**: MySQL, PostgreSQL, Supabase, MongoDB, and Redis
- **Natural Language Queries**: Use LLM (Google Gemini) to convert natural language to SQL
- **Real-time Connection Testing**: Test your database connections before querying
- **Beautiful UI**: Clean Streamlit interface with organized sidebar configuration

## Usage

1. **Select Database Type**: Choose from MySQL, PostgreSQL, Supabase, MongoDB, or Redis
2. **Enter Connection Details**:
   - For SQL databases: Host, Port, Username, Password, Database Name
   - For Supabase: Full connection URL
   - For MongoDB: Connection URI
   - For Redis: Host, Port, Password
3. **Test Connection**: Click "Test Connection" to verify credentials
4. **Query Your Data**: Enter natural language queries like "Show me sales by region" or "Find customers from New York"

1. **Select Database Type**: Choose from MySQL, PostgreSQL, Supabase, MongoDB, or Redis
2. **Enter Connection Details**:
   - For SQL databases: Host, Port, Username, Password, Database Name
   - For Supabase: Full connection URL
   - For MongoDB: Connection URI
   - For Redis: Host, Port, Password
3. **Test Connection**: Click "Test Connection" to verify credentials
4. **Query Your Data**: Enter natural language queries like "Show me sales by region" or "Find customers from New York"