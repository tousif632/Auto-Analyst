"""
Data Preprocessing Utility Functions
Provides tools for encoding, scaling, feature selection, train-test split,
handling imbalanced data, and dimensionality reduction.
"""

import pandas as pd
import numpy as np
from sklearn.preprocessing import (
    LabelEncoder, StandardScaler, MinMaxScaler, RobustScaler
)
from sklearn.feature_selection import (
    VarianceThreshold, SelectKBest, f_classif, f_regression
)
from sklearn.model_selection import train_test_split
from sklearn.decomposition import PCA


def label_encode(df: pd.DataFrame, columns: list) -> tuple:
    """Label encode specified columns.
    
    Returns:
        (encoded_df, encoders_dict) where encoders_dict maps column name to LabelEncoder
    """
    result = df.copy()
    encoders = {}
    
    for col in columns:
        le = LabelEncoder()
        # Handle NaN by filling temporarily
        mask = result[col].isnull()
        result[col] = result[col].fillna('__MISSING__')
        result[col] = le.fit_transform(result[col].astype(str))
        # Restore NaN
        if mask.any():
            result.loc[mask, col] = np.nan
        encoders[col] = le
    
    return result, encoders


def onehot_encode(df: pd.DataFrame, columns: list, drop_first: bool = True) -> pd.DataFrame:
    """One-hot encode specified columns using pd.get_dummies.
    
    Returns:
        Encoded DataFrame with original columns replaced by dummy columns.
    """
    result = pd.get_dummies(df, columns=columns, drop_first=drop_first, dtype=int)
    return result


def ordinal_encode(df: pd.DataFrame, columns: list) -> tuple:
    """Ordinal encode specified columns.
    
    Returns:
        (encoded_df, encoders_dict)
    """
    result = df.copy()
    encoders = {}
    
    for col in columns:
        le = LabelEncoder()
        mask = result[col].isnull()
        result[col] = result[col].fillna('__MISSING__')
        result[col] = le.fit_transform(result[col].astype(str))
        if mask.any():
            result.loc[mask, col] = np.nan
        encoders[col] = le
    
    return result, encoders


def scale_features(df: pd.DataFrame, columns: list, method: str = 'standard') -> tuple:
    """Scale specified feature columns.
    
    Args:
        method: 'standard' (StandardScaler), 'minmax' (MinMaxScaler), 'robust' (RobustScaler)
    
    Returns:
        (scaled_df, scaler_object)
    """
    result = df.copy()
    
    if method == 'standard':
        scaler = StandardScaler()
    elif method == 'minmax':
        scaler = MinMaxScaler()
    elif method == 'robust':
        scaler = RobustScaler()
    else:
        raise ValueError(f"Unknown scaling method: {method}")
    
    result[columns] = scaler.fit_transform(result[columns])
    return result, scaler


def select_features_correlation(df: pd.DataFrame, target: str, threshold: float = 0.05) -> list:
    """Select features with absolute correlation above threshold with the target.
    
    Returns:
        List of selected column names (excluding target).
    """
    numeric_df = df.select_dtypes(include=['number'])
    
    if target not in numeric_df.columns:
        # Return all non-target columns if target is not numeric
        return [col for col in df.columns if col != target]
    
    correlations = numeric_df.corr()[target].abs()
    selected = correlations[correlations >= threshold].index.tolist()
    
    # Remove target from the list
    if target in selected:
        selected.remove(target)
    
    return selected


def select_features_variance(df: pd.DataFrame, threshold: float = 0.01) -> list:
    """Select features with variance above threshold.
    
    Returns:
        List of selected column names.
    """
    numeric_df = df.select_dtypes(include=['number'])
    
    if numeric_df.empty:
        return list(df.columns)
    
    selector = VarianceThreshold(threshold=threshold)
    selector.fit(numeric_df)
    
    selected_mask = selector.get_support()
    selected_cols = numeric_df.columns[selected_mask].tolist()
    
    # Include non-numeric columns as well
    non_numeric = [col for col in df.columns if col not in numeric_df.columns]
    
    return selected_cols + non_numeric


def select_features_kbest(df: pd.DataFrame, target: str, k: int = 10, task: str = 'classification') -> list:
    """Select K best features using statistical tests.
    
    Args:
        task: 'classification' (uses f_classif) or 'regression' (uses f_regression)
    
    Returns:
        List of selected column names.
    """
    numeric_df = df.select_dtypes(include=['number'])
    
    if target not in df.columns:
        raise ValueError(f"Target column '{target}' not found in DataFrame")
    
    feature_cols = [col for col in numeric_df.columns if col != target]
    
    if len(feature_cols) == 0:
        return []
    
    X = numeric_df[feature_cols].fillna(0)
    y = df[target]
    
    # Adjust k if larger than number of features
    k = min(k, len(feature_cols))
    
    score_func = f_classif if task == 'classification' else f_regression
    
    try:
        selector = SelectKBest(score_func=score_func, k=k)
        selector.fit(X, y)
        selected_mask = selector.get_support()
        selected_cols = [feature_cols[i] for i in range(len(feature_cols)) if selected_mask[i]]
        return selected_cols
    except Exception:
        # Fallback: return all features
        return feature_cols


def split_data(df: pd.DataFrame, target: str, test_size: float = 0.2, 
               stratify: bool = False, random_state: int = 42) -> tuple:
    """Split data into train and test sets.
    
    Returns:
        (X_train, X_test, y_train, y_test)
    """
    X = df.drop(columns=[target])
    y = df[target]
    
    stratify_col = y if stratify else None
    
    try:
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=test_size, random_state=random_state, stratify=stratify_col
        )
    except ValueError:
        # If stratify fails (e.g., class has too few members), fall back
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=test_size, random_state=random_state
        )
    
    return X_train, X_test, y_train, y_test


def apply_smote(X_train: pd.DataFrame, y_train: pd.Series) -> tuple:
    """Apply SMOTE oversampling to handle class imbalance.
    
    Returns:
        (X_resampled, y_resampled)
    """
    try:
        from imblearn.over_sampling import SMOTE
        smote = SMOTE(random_state=42)
        X_res, y_res = smote.fit_resample(X_train, y_train)
        return (
            pd.DataFrame(X_res, columns=X_train.columns),
            pd.Series(y_res, name=y_train.name)
        )
    except ImportError:
        raise ImportError(
            "imbalanced-learn is required for SMOTE. Install with: pip install imbalanced-learn"
        )


def apply_pca(df: pd.DataFrame, n_components: int = 2) -> tuple:
    """Apply PCA dimensionality reduction.
    
    Args:
        n_components: Number of principal components to keep.
    
    Returns:
        (reduced_df, pca_object, explained_variance_ratio)
    """
    numeric_df = df.select_dtypes(include=['number'])
    
    # Ensure n_components doesn't exceed the number of features or samples
    max_components = min(numeric_df.shape[0], numeric_df.shape[1])
    n_components = min(n_components, max_components)
    
    pca = PCA(n_components=n_components)
    reduced = pca.fit_transform(numeric_df.fillna(0))
    
    col_names = [f"PC{i+1}" for i in range(n_components)]
    reduced_df = pd.DataFrame(reduced, columns=col_names, index=df.index)
    
    # Add non-numeric columns back
    for col in df.columns:
        if col not in numeric_df.columns:
            reduced_df[col] = df[col].values
    
    return reduced_df, pca, pca.explained_variance_ratio_


def detect_task_type(df: pd.DataFrame, target: str) -> str:
    """Detect if the task is classification or regression.
    
    Rules:
        - Object/category dtype → classification
        - Boolean dtype → classification
        - Numeric with ≤ 20 unique values → classification
        - Numeric with > 20 unique values → regression
    """
    if target not in df.columns:
        return 'unknown'
    
    col = df[target]
    
    if col.dtype == 'object' or col.dtype.name == 'category':
        return 'classification'
    elif col.dtype == 'bool':
        return 'classification'
    elif pd.api.types.is_numeric_dtype(col):
        n_unique = col.nunique()
        if n_unique <= 20:
            return 'classification'
        else:
            return 'regression'
    else:
        return 'classification'
