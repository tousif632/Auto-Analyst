"""
Data Cleaning Utility Functions
Provides tools for detecting and handling missing values, duplicates, outliers,
data type conversion, and string cleaning.
"""

import pandas as pd
import numpy as np
import re


def detect_missing_values(df: pd.DataFrame) -> pd.DataFrame:
    """Returns DataFrame summarizing missing values per column.
    
    Columns: Column, Missing Count, Missing Percentage, Data Type
    """
    missing_count = df.isnull().sum()
    missing_pct = (missing_count / len(df) * 100).round(2)
    
    summary = pd.DataFrame({
        'Column': df.columns,
        'Missing Count': missing_count.values,
        'Missing Percentage': missing_pct.values,
        'Data Type': df.dtypes.astype(str).values
    })
    
    # Sort by missing count descending
    summary = summary.sort_values('Missing Count', ascending=False).reset_index(drop=True)
    return summary


def handle_missing_values(df: pd.DataFrame, column: str, strategy: str, fill_value=None) -> pd.DataFrame:
    """Handle missing values for a column.
    
    Strategies:
        'drop_rows'    - Drop rows with missing values in this column
        'drop_column'  - Drop the entire column
        'fill_mean'    - Fill with column mean (numeric only)
        'fill_median'  - Fill with column median (numeric only)
        'fill_mode'    - Fill with column mode
        'fill_custom'  - Fill with a custom value
        'fill_ffill'   - Forward fill
        'fill_bfill'   - Backward fill
    """
    result = df.copy()
    
    if strategy == 'drop_rows':
        result = result.dropna(subset=[column])
    elif strategy == 'drop_column':
        result = result.drop(columns=[column])
    elif strategy == 'fill_mean':
        if pd.api.types.is_numeric_dtype(result[column]):
            result[column] = result[column].fillna(result[column].mean())
        else:
            raise ValueError(f"Cannot compute mean for non-numeric column '{column}'")
    elif strategy == 'fill_median':
        if pd.api.types.is_numeric_dtype(result[column]):
            result[column] = result[column].fillna(result[column].median())
        else:
            raise ValueError(f"Cannot compute median for non-numeric column '{column}'")
    elif strategy == 'fill_mode':
        mode_val = result[column].mode()
        if not mode_val.empty:
            result[column] = result[column].fillna(mode_val.iloc[0])
    elif strategy == 'fill_custom':
        if fill_value is not None:
            result[column] = result[column].fillna(fill_value)
    elif strategy == 'fill_ffill':
        result[column] = result[column].ffill()
    elif strategy == 'fill_bfill':
        result[column] = result[column].bfill()
    else:
        raise ValueError(f"Unknown strategy: {strategy}")
    
    return result.reset_index(drop=True)


def detect_duplicates(df: pd.DataFrame, subset=None) -> tuple:
    """Returns (duplicate_count, duplicate_rows_df)."""
    duplicated_mask = df.duplicated(subset=subset, keep=False)
    duplicate_count = df.duplicated(subset=subset, keep='first').sum()
    duplicate_rows = df[duplicated_mask]
    return duplicate_count, duplicate_rows


def remove_duplicates(df: pd.DataFrame, subset=None, keep='first') -> pd.DataFrame:
    """Remove duplicate rows.
    
    Args:
        keep: 'first', 'last', or False (remove all duplicates)
    """
    result = df.drop_duplicates(subset=subset, keep=keep).reset_index(drop=True)
    return result


def detect_outliers_iqr(df: pd.DataFrame, column: str, multiplier: float = 1.5) -> pd.Series:
    """Returns boolean mask of outliers using IQR method.
    
    True = outlier, False = not outlier.
    """
    if not pd.api.types.is_numeric_dtype(df[column]):
        raise ValueError(f"Column '{column}' is not numeric")
    
    Q1 = df[column].quantile(0.25)
    Q3 = df[column].quantile(0.75)
    IQR = Q3 - Q1
    lower_bound = Q1 - multiplier * IQR
    upper_bound = Q3 + multiplier * IQR
    
    outlier_mask = (df[column] < lower_bound) | (df[column] > upper_bound)
    return outlier_mask


def detect_outliers_zscore(df: pd.DataFrame, column: str, threshold: float = 3.0) -> pd.Series:
    """Returns boolean mask of outliers using Z-score method.
    
    True = outlier, False = not outlier.
    """
    if not pd.api.types.is_numeric_dtype(df[column]):
        raise ValueError(f"Column '{column}' is not numeric")
    
    mean = df[column].mean()
    std = df[column].std()
    
    if std == 0:
        return pd.Series([False] * len(df), index=df.index)
    
    z_scores = ((df[column] - mean) / std).abs()
    outlier_mask = z_scores > threshold
    return outlier_mask


def handle_outliers(df: pd.DataFrame, column: str, method: str, action: str, **kwargs) -> pd.DataFrame:
    """Handle outliers in a column.
    
    Args:
        method: 'iqr' or 'zscore'
        action: 'remove' (drop rows) or 'cap' (clip to bounds)
        **kwargs: multiplier (for iqr), threshold (for zscore)
    """
    result = df.copy()
    
    if method == 'iqr':
        multiplier = kwargs.get('multiplier', 1.5)
        Q1 = result[column].quantile(0.25)
        Q3 = result[column].quantile(0.75)
        IQR = Q3 - Q1
        lower_bound = Q1 - multiplier * IQR
        upper_bound = Q3 + multiplier * IQR
        outlier_mask = detect_outliers_iqr(result, column, multiplier)
    elif method == 'zscore':
        threshold = kwargs.get('threshold', 3.0)
        mean = result[column].mean()
        std = result[column].std()
        lower_bound = mean - threshold * std
        upper_bound = mean + threshold * std
        outlier_mask = detect_outliers_zscore(result, column, threshold)
    else:
        raise ValueError(f"Unknown method: {method}")
    
    if action == 'remove':
        result = result[~outlier_mask].reset_index(drop=True)
    elif action == 'cap':
        result[column] = result[column].clip(lower=lower_bound, upper=upper_bound)
    else:
        raise ValueError(f"Unknown action: {action}")
    
    return result


def convert_dtype(df: pd.DataFrame, column: str, target_type: str) -> pd.DataFrame:
    """Convert column data type.
    
    target_type: 'numeric', 'string', 'datetime', 'category', 'boolean'
    """
    result = df.copy()
    
    try:
        if target_type == 'numeric':
            result[column] = pd.to_numeric(result[column], errors='coerce')
        elif target_type == 'string':
            result[column] = result[column].astype(str)
        elif target_type == 'datetime':
            result[column] = pd.to_datetime(result[column], errors='coerce')
        elif target_type == 'category':
            result[column] = result[column].astype('category')
        elif target_type == 'boolean':
            result[column] = result[column].astype(bool)
        else:
            raise ValueError(f"Unknown target type: {target_type}")
    except Exception as e:
        raise ValueError(f"Cannot convert column '{column}' to {target_type}: {str(e)}")
    
    return result


def clean_strings(df: pd.DataFrame, column: str, operations: list) -> pd.DataFrame:
    """Clean a string column.
    
    operations: list of strings from:
        'strip'          - Strip leading/trailing whitespace
        'lowercase'      - Convert to lowercase
        'uppercase'      - Convert to uppercase
        'remove_special' - Remove special characters (keep alphanumeric and spaces)
        'remove_digits'  - Remove digits
    """
    result = df.copy()
    result[column] = result[column].astype(str)
    
    for op in operations:
        if op == 'strip':
            result[column] = result[column].str.strip()
        elif op == 'lowercase':
            result[column] = result[column].str.lower()
        elif op == 'uppercase':
            result[column] = result[column].str.upper()
        elif op == 'remove_special':
            result[column] = result[column].apply(lambda x: re.sub(r'[^a-zA-Z0-9\s]', '', x))
        elif op == 'remove_digits':
            result[column] = result[column].apply(lambda x: re.sub(r'\d+', '', x))
    
    return result


def get_cleaning_summary(original_df: pd.DataFrame, cleaned_df: pd.DataFrame) -> dict:
    """Compare original and cleaned DataFrames."""
    return {
        'rows_before': len(original_df),
        'rows_after': len(cleaned_df),
        'cols_before': len(original_df.columns),
        'cols_after': len(cleaned_df.columns),
        'missing_before': int(original_df.isnull().sum().sum()),
        'missing_after': int(cleaned_df.isnull().sum().sum()),
        'duplicates_before': int(original_df.duplicated().sum()),
        'duplicates_after': int(cleaned_df.duplicated().sum()),
        'memory_before': f"{original_df.memory_usage(deep=True).sum() / 1024:.2f} KB",
        'memory_after': f"{cleaned_df.memory_usage(deep=True).sum() / 1024:.2f} KB",
    }
