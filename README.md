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

- Connect to databases using credentials from environment variables.
- Use LLM (Google Gemini) to convert natural language queries to SQL queries.
- Simple web interface with Streamlit.

## Note

NoSQL query generation is not fully implemented yet. Currently supports SQL databases for text-to-SQL.