"""
Code Generator Utilities
Generates ML project files: Jupyter notebook, Streamlit inference app,
requirements.txt, README.md, and packages them into a ZIP file.
"""

import nbformat
from nbformat.v4 import new_notebook, new_code_cell, new_markdown_cell
import zipfile
import io
import pandas as pd


# ─── MODEL IMPORT MAPPINGS ──────────────────────────────────────────────────────

MODEL_IMPORTS = {
    # Classification
    'Logistic Regression': ('from sklearn.linear_model import LogisticRegression', 'LogisticRegression(max_iter=1000, random_state=42)'),
    'Random Forest Classifier': ('from sklearn.ensemble import RandomForestClassifier', 'RandomForestClassifier(n_estimators=100, random_state=42)'),
    'XGBoost Classifier': ('from xgboost import XGBClassifier', 'XGBClassifier(n_estimators=100, random_state=42, eval_metric="mlogloss")'),
    'SVM': ('from sklearn.svm import SVC', 'SVC(kernel="rbf", random_state=42)'),
    'KNN': ('from sklearn.neighbors import KNeighborsClassifier', 'KNeighborsClassifier(n_neighbors=5)'),
    'Gradient Boosting Classifier': ('from sklearn.ensemble import GradientBoostingClassifier', 'GradientBoostingClassifier(n_estimators=100, random_state=42)'),
    # Regression
    'Linear Regression': ('from sklearn.linear_model import LinearRegression', 'LinearRegression()'),
    'Ridge Regression': ('from sklearn.linear_model import Ridge', 'Ridge(alpha=1.0)'),
    'Lasso Regression': ('from sklearn.linear_model import Lasso', 'Lasso(alpha=1.0)'),
    'Random Forest Regressor': ('from sklearn.ensemble import RandomForestRegressor', 'RandomForestRegressor(n_estimators=100, random_state=42)'),
    'XGBoost Regressor': ('from xgboost import XGBRegressor', 'XGBRegressor(n_estimators=100, random_state=42)'),
    'SVR': ('from sklearn.svm import SVR', 'SVR(kernel="rbf")'),
    'Gradient Boosting Regressor': ('from sklearn.ensemble import GradientBoostingRegressor', 'GradientBoostingRegressor(n_estimators=100, random_state=42)'),
    # Clustering
    'K-Means': ('from sklearn.cluster import KMeans', 'KMeans(n_clusters=3, random_state=42)'),
    'DBSCAN': ('from sklearn.cluster import DBSCAN', 'DBSCAN(eps=0.5, min_samples=5)'),
    'Hierarchical Clustering': ('from sklearn.cluster import AgglomerativeClustering', 'AgglomerativeClustering(n_clusters=3)'),
}


def get_default_training_code(model_name: str, task_type: str,
                               feature_columns: list, target_column: str) -> str:
    """Generate default training code for a given model.
    
    Returns multi-line string of Python code.
    """
    if model_name not in MODEL_IMPORTS:
        model_name = list(MODEL_IMPORTS.keys())[0]

    model_import, model_init = MODEL_IMPORTS[model_name]
    features_str = str(feature_columns)

    if task_type == 'clustering':
        return f'''import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import silhouette_score
{model_import}
import joblib

# Load dataset
df = pd.read_csv("cleaned_dataset.csv")
print(f"Dataset shape: {{df.shape}}")
print(df.head())

# Select features
feature_columns = {features_str}
X = df[feature_columns].fillna(0)

# Scale features
scaler = StandardScaler()
X_scaled = scaler.fit_transform(X)

# Train model
model = {model_init}
clusters = model.fit_predict(X_scaled)

# Add cluster labels to dataframe
df["Cluster"] = clusters
print(f"\\nCluster distribution:\\n{{df['Cluster'].value_counts()}}")

# Evaluate
if len(set(clusters)) > 1:
    score = silhouette_score(X_scaled, clusters)
    print(f"\\nSilhouette Score: {{score:.4f}}")

# Visualize (first 2 features)
plt.figure(figsize=(10, 6))
plt.scatter(X_scaled[:, 0], X_scaled[:, 1], c=clusters, cmap="viridis", alpha=0.6)
plt.xlabel(feature_columns[0])
plt.ylabel(feature_columns[1] if len(feature_columns) > 1 else feature_columns[0])
plt.title(f"{model_name} Clustering Results")
plt.colorbar(label="Cluster")
plt.tight_layout()
plt.savefig("clustering_results.png", dpi=150)
plt.show()

# Save model
joblib.dump(model, "model.joblib")
joblib.dump(scaler, "scaler.joblib")
print("\\nModel saved to model.joblib")
print("Scaler saved to scaler.joblib")
'''

    # Classification or Regression
    if task_type == 'classification':
        metrics_import = "from sklearn.metrics import accuracy_score, classification_report, confusion_matrix"
        metrics_code = f'''# Evaluate
y_pred = model.predict(X_test)
accuracy = accuracy_score(y_test, y_pred)
print(f"\\nAccuracy: {{accuracy:.4f}}")
print(f"\\nClassification Report:\\n{{classification_report(y_test, y_pred)}}")

# Confusion Matrix
cm = confusion_matrix(y_test, y_pred)
plt.figure(figsize=(8, 6))
sns.heatmap(cm, annot=True, fmt="d", cmap="Blues")
plt.title("Confusion Matrix")
plt.xlabel("Predicted")
plt.ylabel("Actual")
plt.tight_layout()
plt.savefig("confusion_matrix.png", dpi=150)
plt.show()'''
    else:
        metrics_import = "from sklearn.metrics import mean_squared_error, r2_score, mean_absolute_error"
        metrics_code = f'''# Evaluate
y_pred = model.predict(X_test)
mse = mean_squared_error(y_test, y_pred)
rmse = np.sqrt(mse)
mae = mean_absolute_error(y_test, y_pred)
r2 = r2_score(y_test, y_pred)
print(f"\\nMean Squared Error:  {{mse:.4f}}")
print(f"Root MSE:            {{rmse:.4f}}")
print(f"Mean Absolute Error: {{mae:.4f}}")
print(f"R² Score:            {{r2:.4f}}")

# Actual vs Predicted
plt.figure(figsize=(8, 6))
plt.scatter(y_test, y_pred, alpha=0.5)
plt.plot([y_test.min(), y_test.max()], [y_test.min(), y_test.max()], "r--", lw=2)
plt.xlabel("Actual")
plt.ylabel("Predicted")
plt.title("Actual vs Predicted")
plt.tight_layout()
plt.savefig("actual_vs_predicted.png", dpi=150)
plt.show()'''

    return f'''import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from sklearn.model_selection import train_test_split
{metrics_import}
{model_import}
import joblib

# Load dataset
df = pd.read_csv("cleaned_dataset.csv")
print(f"Dataset shape: {{df.shape}}")
print(df.head())
print(df.describe())

# Prepare features and target
feature_columns = {features_str}
target_column = "{target_column}"

X = df[feature_columns].fillna(0)
y = df[target_column]

print(f"\\nFeatures shape: {{X.shape}}")
print(f"Target distribution:\\n{{y.value_counts() if y.dtype == 'object' or y.nunique() <= 20 else y.describe()}}")

# Train-test split
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
print(f"\\nTraining set: {{X_train.shape[0]}} samples")
print(f"Testing set:  {{X_test.shape[0]}} samples")

# Train model
model = {model_init}
model.fit(X_train, y_train)
print(f"\\nModel trained: {model_name}")

{metrics_code}

# Save model
joblib.dump(model, "model.joblib")
print("\\nModel saved to model.joblib")
'''


def generate_training_notebook(dataset_info: dict, model_name: str, model_type: str,
                               feature_columns: list, target_column: str,
                               task_type: str, training_code: str = None) -> dict:
    """Generate a Jupyter notebook for model training.
    
    Returns nbformat notebook dict.
    """
    nb = new_notebook()
    cells = []

    # 1. Title
    cells.append(new_markdown_cell(
        f"# {model_name} — {task_type.title()} Model Training\n\n"
        f"**Auto-generated by Auto Analyst**\n\n"
        f"Dataset: {dataset_info.get('shape', 'Unknown')} | "
        f"Features: {len(feature_columns)} | "
        f"Target: {target_column or 'N/A (unsupervised)'}"
    ))

    # 2. Get training code
    if training_code is None:
        training_code = get_default_training_code(model_name, task_type, feature_columns, target_column)

    # Split code into logical cells
    code_sections = _split_code_into_cells(training_code)
    for section_title, section_code in code_sections:
        if section_title:
            cells.append(new_markdown_cell(f"## {section_title}"))
        cells.append(new_code_cell(section_code))

    # 3. Summary
    cells.append(new_markdown_cell(
        "## Next Steps\n\n"
        "1. Review the model performance metrics above\n"
        "2. Tune hyperparameters if needed\n"
        "3. The trained model is saved as `model.joblib`\n"
        "4. Run `streamlit run app.py` to deploy the inference app\n"
        "5. Upload new data through the app to get predictions"
    ))

    nb['cells'] = cells
    return nb


def _split_code_into_cells(code: str) -> list:
    """Split training code into logical notebook cells.
    
    Returns list of (section_title, code_string) tuples.
    """
    lines = code.strip().split('\n')
    cells = []
    current_section = None
    current_lines = []

    # Simple heuristic: split on comment blocks
    section_markers = {
        'import': 'Imports & Setup',
        'Load dataset': 'Load Dataset',
        'load data': 'Load Dataset',
        'read_csv': 'Load Dataset',
        'Prepare features': 'Prepare Features',
        'feature_columns': None,
        'Train-test split': 'Train-Test Split',
        'train_test_split': None,
        'Train model': 'Train Model',
        'model.fit': None,
        'Evaluate': 'Evaluation',
        'accuracy': None,
        'Save model': 'Save Model',
        'joblib.dump': None,
    }

    # Simpler approach: put all code in one cell if it's manageable
    if len(lines) < 60:
        return [("Training Pipeline", code.strip())]

    # Otherwise, split by comment blocks
    for line in lines:
        stripped = line.strip()
        if stripped.startswith('# ') and len(stripped) > 4:
            # This is a section comment
            if current_lines:
                cells.append((current_section, '\n'.join(current_lines)))
                current_lines = []
            current_section = stripped[2:].strip()
        current_lines.append(line)

    if current_lines:
        cells.append((current_section, '\n'.join(current_lines)))

    return cells


def generate_inference_app(model_name: str, feature_columns: list,
                           target_column: str, task_type: str) -> str:
    """Generate a Streamlit app.py for model inference."""
    
    # Build feature input fields
    feature_inputs = []
    for col in feature_columns:
        safe_col = col.replace("'", "\\'")
        feature_inputs.append(
            f'        "{safe_col}": st.number_input("{safe_col}", value=0.0, format="%.4f")'
        )
    
    feature_inputs_str = ',\n'.join(feature_inputs)
    features_list_str = str(feature_columns)

    return f'''import streamlit as st
import pandas as pd
import numpy as np
import joblib

st.set_page_config(page_title="{model_name} Predictor", page_icon="🤖", layout="wide")

st.title("🤖 {model_name} — Prediction App")
st.markdown("Enter feature values below or upload a CSV for batch predictions.")

# Load model
@st.cache_resource
def load_model():
    try:
        return joblib.load("model.joblib")
    except FileNotFoundError:
        st.error("❌ Model file not found! Run the training notebook first.")
        return None

model = load_model()

if model is not None:
    tab1, tab2 = st.tabs(["🔢 Single Prediction", "📂 Batch Prediction"])
    
    with tab1:
        st.subheader("Enter Feature Values")
        
        col1, col2 = st.columns(2)
        feature_values = {{}}
        feature_columns = {features_list_str}
        
        for i, col_name in enumerate(feature_columns):
            with (col1 if i % 2 == 0 else col2):
                feature_values[col_name] = st.number_input(
                    col_name, value=0.0, format="%.4f", key=f"input_{{col_name}}"
                )
        
        if st.button("🚀 Predict", type="primary"):
            input_df = pd.DataFrame([feature_values])
            prediction = model.predict(input_df)
            
            st.divider()
            st.subheader("Prediction Result")
            st.success(f"**{target_column}**: {{prediction[0]}}")
    
    with tab2:
        st.subheader("Upload CSV for Batch Predictions")
        
        uploaded_file = st.file_uploader("Upload CSV", type=["csv"])
        
        if uploaded_file is not None:
            batch_df = pd.read_csv(uploaded_file)
            st.write(f"Uploaded {{len(batch_df)}} rows")
            st.dataframe(batch_df.head(), use_container_width=True)
            
            feature_columns = {features_list_str}
            missing_cols = [c for c in feature_columns if c not in batch_df.columns]
            
            if missing_cols:
                st.error(f"Missing columns: {{missing_cols}}")
            else:
                if st.button("🚀 Predict Batch", type="primary"):
                    X_batch = batch_df[feature_columns]
                    predictions = model.predict(X_batch)
                    batch_df["{target_column}_predicted"] = predictions
                    
                    st.subheader("Results")
                    st.dataframe(batch_df, use_container_width=True)
                    
                    csv = batch_df.to_csv(index=False)
                    st.download_button(
                        "📥 Download Predictions CSV",
                        data=csv,
                        file_name="predictions.csv",
                        mime="text/csv"
                    )
'''


def generate_requirements_txt(model_name: str) -> str:
    """Generate requirements.txt for the ML project."""
    reqs = [
        "pandas",
        "numpy",
        "scikit-learn",
        "streamlit",
        "joblib",
        "matplotlib",
        "seaborn",
    ]
    
    if 'XGBoost' in model_name or 'xgboost' in model_name.lower():
        reqs.append("xgboost")
    
    return '\n'.join(reqs)


def generate_readme(model_name: str, task_type: str) -> str:
    """Generate README.md with setup and usage instructions."""
    return f'''# Auto Analyst ML Project

## {model_name} — {task_type.title()} Model

This project was auto-generated by **Auto Analyst**. It contains everything you need to train and deploy a {model_name} model.

## 📁 Project Structure

```
auto_analyst_project/
├── cleaned_dataset.csv      # Preprocessed dataset
├── train_model.ipynb        # Training notebook
├── app.py                   # Streamlit inference app
├── requirements.txt         # Python dependencies
└── README.md                # This file
```

## 🚀 Getting Started

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Train the Model

Open `train_model.ipynb` in Jupyter Notebook/Lab and run all cells:

```bash
jupyter notebook train_model.ipynb
```

This will:
- Load and explore the dataset
- Train the {model_name} model
- Evaluate performance
- Save the trained model to `model.joblib`

### 3. Deploy the Inference App

After training, run the Streamlit app:

```bash
streamlit run app.py
```

The app allows you to:
- Enter feature values for single predictions
- Upload CSV files for batch predictions
- Download prediction results

## 📊 Model Details

| Property | Value |
|----------|-------|
| Model | {model_name} |
| Task | {task_type.title()} |
| Framework | scikit-learn{" + XGBoost" if "XGBoost" in model_name else ""} |
| Deployment | Streamlit |

## 📝 Notes

- Review and tune hyperparameters in the training notebook for better performance
- Ensure your input data matches the training data format
- The model file (`model.joblib`) must exist before running the app

---
*Generated by Auto Analyst*
'''


def create_project_zip(df: pd.DataFrame, notebook_dict: dict, app_code: str,
                       requirements: str, readme: str) -> bytes:
    """Create a ZIP file containing the complete ML project.
    
    Returns bytes of the ZIP file.
    """
    buffer = io.BytesIO()
    
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as zf:
        # Add dataset
        csv_buffer = io.StringIO()
        df.to_csv(csv_buffer, index=False)
        zf.writestr('auto_analyst_project/cleaned_dataset.csv', csv_buffer.getvalue())
        
        # Add notebook
        notebook_str = nbformat.writes(notebook_dict)
        zf.writestr('auto_analyst_project/train_model.ipynb', notebook_str)
        
        # Add app
        zf.writestr('auto_analyst_project/app.py', app_code)
        
        # Add requirements
        zf.writestr('auto_analyst_project/requirements.txt', requirements)
        
        # Add readme
        zf.writestr('auto_analyst_project/README.md', readme)
    
    buffer.seek(0)
    return buffer.getvalue()
