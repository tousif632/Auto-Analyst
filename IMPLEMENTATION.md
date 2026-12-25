# Auto Analyst — Implementation Guide

This guide describes what Auto Analyst does, how its current implementation is organized, how data moves through it, and how to run and configure it. It is based on the source files in this repository; it distinguishes implemented behavior from capabilities that are not currently complete.

## 1. What the project is

Auto Analyst is a Python application built with Streamlit. It brings several data-analysis tasks together in a browser-based interface:

- Connect to supported SQL and NoSQL databases.
- Ask questions about SQL databases in natural language and inspect table data.
- Upload, inspect, clean, and prepare tabular datasets.
- Ask a Gemini model for dataset analysis and machine-learning model suggestions.
- Generate a downloadable ZIP containing a dataset, a training notebook, an inference app, dependencies, and a README.
- Use retrieval-augmented generation (RAG) to search uploaded data, sample MongoDB/Redis data, and an embedded machine-learning knowledge collection.

The app is an interactive analyst's workbench, not a hosted model-training service or a database management system. It does not provide user accounts, project/workspace isolation, or a production deployment layer.

## 2. Technology and runtime

- **Language:** Python (the README specifies Python 3.10 or newer).
- **Web UI:** Streamlit and `streamlit-option-menu`.
- **Data manipulation:** pandas and NumPy.
- **Charts:** Plotly; Matplotlib and Seaborn are also used in generated training code.
- **Machine learning:** scikit-learn, XGBoost, imbalanced-learn, and joblib.
- **Database access:** SQLAlchemy, PyMySQL, psycopg2, PyMongo, and redis-py.
- **LLM integration:** LangChain wrappers for Google Gemini, OpenAI, and Groq are installed; the current `LLMIntegration` implementation uses Google Gemini.
- **SQL natural-language querying:** LangChain's `SQLDatabaseChain`.
- **RAG:** ChromaDB with `langchain-chroma` and Google Generative AI embeddings.
- **Generated notebook:** `nbformat`.
- **Configuration:** `python-dotenv` reads `.env`.

Dependencies are listed in [requirements.txt](./requirements.txt). The requirements are not pinned to specific versions.

## 3. Repository map

| Path | Responsibility |
|---|---|
| [app.py](./app.py) | Streamlit entry point, global page setup, navigation, and page routing. |
| [app_pages/talk_to_data.py](./app_pages/talk_to_data.py) | Database connection UI, SQL/NoSQL question handling, table analytics, and exports. |
| [app_pages/data_cleaning.py](./app_pages/data_cleaning.py) | File upload, data-quality inspection, cleaning controls, comparison, and export. |
| [app_pages/data_preprocessing.py](./app_pages/data_preprocessing.py) | Target/task selection, encoding, scaling, feature selection, split settings, SMOTE, and saving prepared data. |
| [app_pages/auto_learning.py](./app_pages/auto_learning.py) | Dataset analysis, model recommendations and selection, and ZIP generation. |
| [app_pages/rag_explorer.py](./app_pages/rag_explorer.py) | RAG indexing controls, embedding visualization, dataset chat, and ML knowledge-base recommendations. |
| [database_connectors.py](./database_connectors.py) | SQLAlchemy, MongoDB, and Redis connector construction and connection tests. |
| [llm_integration.py](./llm_integration.py) | Gemini-backed SQL/data prompts, dataset analysis, suggestions, code generation, and RAG prompts. |
| [rag_integration.py](./rag_integration.py) | Chroma persistence, Gemini embeddings, indexing, similarity search, ML knowledge, and embedding helpers. |
| [config.py](./config.py) | Loads environment settings and supplies defaults through `Config`. |
| [utils/cleaning_utils.py](./utils/cleaning_utils.py) | Data cleaning and summary functions. |
| [utils/preprocessing_utils.py](./utils/preprocessing_utils.py) | Encoding, scaling, feature-selection, split, SMOTE, PCA, and task-detection functions. |
| [utils/code_generator.py](./utils/code_generator.py) | Creates the training notebook, inference app, generated README and requirements, and ZIP archive. |
| [test_connector.py](./test_connector.py) | Manual connector-construction smoke script. |
| [vector_store/](./vector_store) | Local persistent Chroma data created at runtime; it can contain indexed data and is not source code. |

## 4. Application startup and navigation

Run `streamlit run app.py` from the repository root. `app.py` sets Streamlit's page title/layout, initializes `raw_data` in Streamlit session state if needed, imports the page modules, and displays a horizontal menu with five sections:

1. Talk to Data
2. Data Cleaning
3. Data Preprocessing
4. Auto Learning
5. RAG Explorer

The selected section calls that module's `render()` function. Streamlit reruns the script after UI interactions; `st.session_state` is used to carry user selections, dataframes, database connectors, generated results, and chat state between reruns in the current browser session.

## 5. Main data workflow

### 5.1 Upload and clean

The Data Cleaning page accepts CSV, XLSX/XLS, JSON, Parquet, and TSV uploads. It loads a newly selected filename into:

- `raw_data`: an original copy used for before/after comparison.
- `cleaning_data`: the mutable working copy.
- `uploaded_file_name`: used to avoid reloading the same upload on each Streamlit rerun.

The page previews the working dataframe and offers operations from `utils/cleaning_utils.py`:

- **Missing values:** report counts/percentages; drop affected rows or a column, fill with mean/median/mode/custom value, or forward/backward fill. Mean and median are restricted to numeric columns.
- **Duplicates:** count and preview duplicate rows, then keep the first/last occurrence or remove every member of duplicate groups.
- **Outliers:** detect numeric-column values by IQR or Z-score; remove rows or cap values to the calculated bounds.
- **Types:** convert a column to numeric, string, datetime, category, or boolean.
- **Columns:** drop selected columns or rename one column.
- **Strings:** strip whitespace, change case, remove special characters, or remove digits.

The comparison reports row, column, missing-value, and duplicate counts before and after cleaning. **Save to Preprocessing Pipeline** places a copy of the current dataframe in `cleaned_data`; the download button exports the current working dataframe as CSV.

### 5.2 Preprocess

The Data Preprocessing page starts from `cleaned_data`, or accepts a new CSV/XLSX/JSON/Parquet file if no cleaned data exists. It keeps a working copy as `preprocessing_data`.

The user can:

- Choose a target column or select the unsupervised option. `detect_task_type()` treats object/category/bool targets as classification; numeric targets with at most 20 distinct values are also classified as classification, otherwise as regression. The unsupervised choice sets the task to clustering.
- Label encode, one-hot encode, or ordinal encode categorical columns.
- Scale selected numeric columns with standard, min-max, or robust scaling.
- Select features using absolute correlation with the target, a variance threshold, or SelectKBest (ANOVA F-test for classification and F-regression otherwise).
- Set a train/test ratio and a classification stratification preference for later project generation.
- Apply SMOTE to classification data after features are numeric.

**Save & Proceed to Auto Learning** verifies that feature columns are not still object/category typed, then stores a copy as `processed_data` and stores feature names in `feature_columns`. The page also stores `target_column`, `task_type`, `test_size`, and `stratify` in session state.

### 5.3 Analyze, recommend, and generate

Auto Learning prefers `processed_data`; if it is absent, it uses `cleaned_data` and warns that preprocessing is recommended. It reads the target/task/features from session state, builds a dataset summary, and offers:

- Gemini-generated dataset analysis using shape, column types, missing counts, descriptive statistics, and up to three sample rows.
- Model recommendations. The page first builds/indexes the ML knowledge base and asks Gemini to recommend models using retrieved algorithm notes; if that RAG path fails, it attempts direct Gemini recommendations.
- A model selector with classification, regression, or clustering model choices.
- ZIP generation. The app attempts to generate custom training code and custom inference-app code with Gemini. The notebook generator uses a default template when training code is unavailable, and the inference app has a default template when generated app code is unavailable.

The ZIP contains:

```text
auto_analyst_project/
├── cleaned_dataset.csv
├── train_model.ipynb
├── app.py
├── requirements.txt
└── README.md
```

The notebook trains/evaluates a selected model and generally saves `model.joblib` when run. The generated Streamlit app expects that model file and supports individual predictions and CSV batch predictions. The archive is generated in memory and made available through Streamlit's download button; it is not automatically extracted or deployed.

## 6. Talk to Data: databases and analytics

### Supported connectors

`DatabaseConnector` currently constructs connectors for:

- **MySQL:** SQLAlchemy engine using a supplied URL or a PyMySQL URI.
- **PostgreSQL:** SQLAlchemy engine using a supplied URL or a psycopg2 URI.
- **Supabase:** PostgreSQL-compatible SQLAlchemy engine; a supplied URL is preferred, otherwise SSL mode is requested.
- **MongoDB:** `MongoClient` using a supplied URI or host/port.
- **Redis:** redis-py client using host, port, and optional password.

The UI asks for credentials/connection values, creates a connector on **Test Connection**, and stores a successful connector in `st.session_state["connector"]`. The connection test executes `SELECT 1` for SQL, `ping` for MongoDB, or `PING` for Redis.

### SQL path

For MySQL, PostgreSQL, and Supabase, the app lists tables from the database, previews a selected table, and offers column summaries, numeric histograms/box plots, a numeric correlation heatmap, a 100-row sample, descriptive statistics, and CSV/XLSX export. Analytics table reads use `MAX_ROWS_DISPLAY` as their row limit.

Natural-language SQL requests are passed to `SQLDatabaseChain` with the configured Gemini model and the connected SQLAlchemy engine. The returned value is displayed, with simple parsing for result strings that look like lists of tuples. The app does not provide a separate SQL editor or a query approval layer.

### MongoDB and Redis path

The Talk to Data page routes MongoDB and Redis questions through `query_nosql_with_rag()`, not through SQL generation. It indexes a sample of MongoDB documents or Redis keys/values into Chroma, retrieves similar content, and asks Gemini to provide commands/query code, an explanation, and an expected output format. This response is generated guidance; the page does not execute the generated MongoDB query or Redis commands.

MongoDB samples are limited to 20 documents per collection in the current implementation. Redis indexing scans up to 100 keys and supports string, hash, list, set, and sorted-set values. SQL table discovery/analytics are not implemented for MongoDB or Redis in this UI.

## 7. RAG and embeddings

`RAGIntegration` creates a persistent Chroma client under `vector_store/` by default and configures Google embeddings with `models/gemini-embedding-001`. Its principal operations are:

- Convert dataframe row groups to text documents and index them.
- Index MongoDB documents and Redis key/value samples.
- Index a built-in list of ML algorithm descriptions in a separate `ml_knowledge` collection.
- Run similarity searches on the active collection or ML knowledge collection.
- Return raw embedding vectors for visualization.
- Report collection counts and clear/recreate the active collection.

The embedding/indexing helpers batch API calls and retry common quota/rate-limit failures. The RAG Explorer uses PCA via NumPy SVD to plot a sample of embeddings in 2D and compares query embeddings to sampled vectors with cosine similarity.

Dataset chat retrieves up to six similar chunks and sends those chunks, the dataframe's column names/row count, and recent chat history to Gemini. The current dataframe indexer defaults to chunks of 10 rows and at most 100 rows; dataset chat requests chunks of 30 rows. The indexer returns the existing document count without reindexing whenever the collection is already non-empty. Consequently, a reused collection may represent an earlier dataset rather than the current one.

RAG improves relevance by grounding prompts in retrieved text; it is not a guarantee of exact calculations or complete coverage. In particular, row sampling and top-k retrieval mean that a generated answer may not reflect every row.

## 8. Configuration and secrets

`config.py` calls `load_dotenv()` and reads settings from environment variables, falling back to defaults. Relevant variables are:

| Variable(s) | Use |
|---|---|
| `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DATABASE` | MySQL defaults. |
| `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DATABASE` | PostgreSQL defaults. |
| `SUPABASE_URL` and `SUPABASE_HOST`, `SUPABASE_PORT`, `SUPABASE_USER`, `SUPABASE_PASSWORD`, `SUPABASE_DATABASE` | Supabase/PostgreSQL connection values. |
| `MONGODB_URI` | MongoDB default URI. |
| `REDIS_HOST`, `REDIS_PORT`, `REDIS_PASSWORD` | Redis defaults. |
| `GOOGLE_API_KEY`, `GOOGLE_MODEL` | Gemini chat model; default model is `gemini-2.5-flash-lite`. |
| `OPENAI_API_KEY`, `GROQ_API_KEY`, `GROQ_MODEL` | Defined in configuration, but not selected by the current `LLMIntegration` initializer. |
| `MAX_UPLOAD_SIZE_MB` | Defined with a default of 200 MB; the current upload widgets do not enforce this value in application code. |
| `MAX_ROWS_DISPLAY` | Maximum rows requested for SQL analytics previews; default 1000. |
| `DEFAULT_TEST_SIZE` | Defined with a default of 0.2; the preprocessing UI currently initializes its slider directly to 0.2 rather than reading this setting. |

Create a local `.env` file for credentials. Do not commit credentials or real connection strings. The repository's `.gitignore` excludes `.env`, Python environments, bytecode, and SQLite files. Streamlit's database form also accepts credentials in the UI for the current session.

## 9. Installation and running

From the repository root on Windows:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
streamlit run app.py
```

On macOS/Linux, activate the environment with `source .venv/bin/activate` instead. Streamlit prints a local URL when the server starts.

Add the API key used by the app to `.env`, at minimum:

```ini
GOOGLE_API_KEY=your_google_api_key
GOOGLE_MODEL=gemini-2.5-flash-lite
```

Configure database environment values if using connector defaults; otherwise supply database details in the Talk to Data sidebar.

## 10. Data handling and operational boundaries

- Uploaded tabular data is held in Streamlit session state during the app session. The app's normal upload/cleaning path does not write the source file to a project data directory.
- RAG indexing sends embedding requests to Google's embedding service and persists resulting vectors/documents locally under `vector_store/`. The directory can contain representations of indexed user data; treat it as data, not disposable source.
- Dataset analysis, generated code, and RAG prompts send summaries, samples, or retrieved content to the configured Gemini API. Do not use sensitive data unless its handling is permitted by your organization's policies and the provider configuration.
- Database credentials are used to establish connections. Use least-privilege accounts and prefer read-only access for exploratory querying.
- Natural-language SQL is generated and run through the SQL chain. Review and constrain database permissions accordingly; the application does not implement a read-only SQL guard.
- The generated ML project contains a copy of the selected dataframe in `cleaned_dataset.csv`; sharing the ZIP therefore shares that dataset.
- Generated model code is produced by an LLM or a local template. Review and test generated code before running it with real data or deploying it.

## 11. Tests and validation

The repository currently includes `test_connector.py`, a manual script that constructs representative connectors and prints whether construction succeeded. It does not contain assertions, does not test successful connections to live services, and is not a comprehensive automated test suite.

Run it with:

```powershell
python test_connector.py
```

The script may create client/engine objects and can report construction success even when a database is unavailable; connection checks are performed by the app's **Test Connection** action.

## 12. Current limitations and implementation notes

- Google Gemini is the active chat LLM even though OpenAI and Groq integrations are dependencies/configuration options.
- SQL natural-language querying is available for MySQL, PostgreSQL, and Supabase only. MongoDB/Redis return RAG-based suggested queries/commands rather than executing generated requests.
- The database analytics page only discovers SQL tables. It limits selected-table reads, but `MAX_UPLOAD_SIZE_MB` is not currently applied to upload controls.
- Dataset task detection uses a simple dtype/unique-value heuristic; it is not a substitute for confirming the modeling objective.
- Some preprocessing utilities (train/test split and PCA) exist but are not part of the current preprocessing page flow. Split settings are stored for downstream use; the default training template independently uses an 80/20 split.
- Encoders/scalers are returned by utility functions but the page does not persist them as a complete reusable preprocessing pipeline. The generated inference templates use numeric inputs and do not generally reproduce the full preprocessing workflow.
- Clustering and supervised model generation have different needs; review generated training/inference code for the selected task and model before relying on its outputs.
- Chroma collections persist between app runs. Collection names are reused, and dataframe indexing skips an already-populated collection, so clear or otherwise manage collections when changing datasets.
- There is no authentication or per-user authorization layer in the application. Do not expose the Streamlit server or database credentials to untrusted users.

## 13. Troubleshooting

| Symptom | Checks |
|---|---|
| App fails during startup | Activate the intended virtual environment, install `requirements.txt`, and run Streamlit from the repository root. |
| Gemini requests fail | Confirm `GOOGLE_API_KEY`, API/network access, model availability, and provider quota. RAG embedding calls also require the Google key. |
| SQL connection test fails | Check host/port reachability, database name, user permissions, URL format, and the relevant SQL driver dependency. |
| MongoDB or Redis connection fails | Verify URI/host/port, authentication, network access, and that the server permits the connection. |
| File upload fails | Confirm the format is supported and the file can be parsed by pandas; Excel and Parquet require their relevant installed engines. |
| SMOTE fails | Encode categorical features first and ensure the minority class has enough examples for SMOTE. |
| RAG results appear unrelated to the current dataset | Check whether the Chroma collection already contains documents. Clear/rebuild the collection when changing its dataset. |
| Generated inference app cannot load a model | Run the generated training notebook first and verify `model.joblib` is in the same working directory as the generated app. |

## 14. License

The existing README notes that a license should be added before redistribution. Check the repository for a license file and establish the project's licensing terms before publishing or reusing the code.
