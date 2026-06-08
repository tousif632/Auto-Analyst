# Auto Analyst

Auto Analyst is a Streamlit-based data assistant for database exploration, data cleaning, preprocessing, and automated machine learning project generation.

This tool connects to SQL and NoSQL data sources, enables natural language database querying, assists with dataset cleanup, prepares data for modeling, and generates a downloadable ML project bundle.

## Features

- **Talk to Data**
  - Connect to MySQL, PostgreSQL, Supabase, MongoDB, and Redis
  - Test database connections from the UI
  - Discover table metadata and preview table data
  - Use natural language to generate SQL queries for supported SQL sources
- **Data Cleaning**
  - Upload CSV, XLSX, JSON, Parquet, and TSV datasets
  - Detect and handle missing values, duplicates, and outliers
  - Convert column datatypes, clean string columns, drop/rename columns
  - Download cleaned dataset or save into the preprocessing pipeline
- **Data Preprocessing**
  - Encode categorical variables with Label, One-Hot, or Ordinal encoding
  - Scale numeric features with Standard, Min-Max, or Robust scaling
  - Perform feature selection using correlation, variance, or K-Best
  - Configure train/test split and apply SMOTE for imbalanced classification
- **Auto Learning**
  - Analyze datasets using LLM-powered insights
  - Get model recommendations for classification, regression, or clustering
  - Generate a downloadable ML project ZIP with training notebook, inference app, requirements, and README

## Repository Structure

- `app.py` - Main Streamlit app launcher
- `app_pages/` - Page modules for each app section
  - `talk_to_data.py`
  - `data_cleaning.py`
  - `data_preprocessing.py`
  - `auto_learning.py`
- `database_connectors.py` - Database connection utilities for SQL and NoSQL systems
- `llm_integration.py` - LLM helper methods for query generation, dataset analysis, and code generation
- `config.py` - Environment and default configuration
- `requirements.txt` - Python dependencies
- `utils/` - Data utilities for cleaning, preprocessing, and code generation

## Requirements

- Python 3.10 or newer
- `pip` package manager
- Recommended: virtual environment

## Installation

1. Clone the repository:
   ```bash
   git clone https://github.com/<your-user>/<your-repo>.git
   cd "Auto Analyst"
   ```

2. Create and activate a virtual environment:
   ```bash
   python -m venv .venv
   .venv\Scripts\activate
   ```

3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

4. Create a `.env` file in the repository root and configure your credentials:
   ```ini
   MYSQL_HOST=localhost
   MYSQL_PORT=3306
   MYSQL_USER=root
   MYSQL_PASSWORD=password
   MYSQL_DATABASE=test

   POSTGRES_HOST=localhost
   POSTGRES_PORT=5432
   POSTGRES_USER=postgres
   POSTGRES_PASSWORD=password
   POSTGRES_DATABASE=test

   SUPABASE_URL=postgresql://user:password@host:port/database
   MONGODB_URI=mongodb://localhost:27017
   REDIS_HOST=localhost
   REDIS_PORT=6379
   REDIS_PASSWORD=

   GOOGLE_API_KEY=your_google_api_key
   GOOGLE_MODEL=gemini-2.5-flash-lite
   ```

## Running the App

Start the Streamlit interface:

```bash
streamlit run app.py
```

Then open the local URL shown in the terminal.

## Usage Guide

### Talk to Data
1. Open the **Talk to Data** page.
2. Select your database type and enter connection details.
3. Click **Test Connection**.
4. If connected, list tables and ask a natural language query.
5. Review results, download CSV, or continue exploring analytics.

> Note: Natural language query conversion is implemented for MySQL, PostgreSQL, and Supabase. MongoDB and Redis support connection testing but do not currently support automated query generation.

### Data Cleaning
1. Upload a dataset file.
2. Preview the data and metrics.
3. Detect and fix missing values, duplicates, and outliers.
4. Convert types, clean strings, rename/drop columns.
5. Save cleaned data for preprocessing or download as CSV.

### Data Preprocessing
1. Use cleaned data or upload a new dataset.
2. Select a target variable or choose unsupervised clustering.
3. Apply encoding, scaling, and feature selection.
4. Configure train/test split settings.
5. Apply SMOTE for classification when needed.
6. Save preprocessed data for Auto Learning.

### Auto Learning
1. Analyze your dataset using the built-in AI assistant.
2. Request model suggestions for your task type.
3. Select a model and generate a complete ML project ZIP.
4. Download the ZIP and use it to train and deploy your model.

## Configuration

`config.py` loads values from `.env`. Common settings include:

- `MYSQL_*`, `POSTGRES_*`, `SUPABASE_*`
- `MONGODB_URI`
- `REDIS_*`
- `GOOGLE_API_KEY`, `GOOGLE_MODEL`
- `MAX_UPLOAD_SIZE_MB`
- `MAX_ROWS_DISPLAY`
- `DEFAULT_TEST_SIZE`

## Notes

- The LLM integration uses the Google Gemini model through `langchain_google_genai`.
- SQL query generation is powered by `langchain_experimental.sql.SQLDatabaseChain`.
- Generated ML projects include `train_model.ipynb`, `app.py`, `requirements.txt`, and a README.

## Troubleshooting

- Ensure your virtual environment is activated and dependencies are installed.
- Verify database credentials and access permissions.
- Make sure the LLM API key is valid and network access is available.

## License

Add a license file to make this project shareable under your chosen terms.
