"""
CSV Schema Validator
Validates that uploaded CSVs conform to the required ARGUS transaction schema.
"""

import pandas as pd
from typing import Tuple

REQUIRED_COLUMNS = {
    "transaction_id": str,
    "sender_id": str,
    "receiver_id": str,
    "amount": float,
    "timestamp": str,
}


def validate_csv(df: pd.DataFrame) -> Tuple[bool, str]:
    """
    Validate a DataFrame against the required schema.

    Returns:
        (True, "") on success
        (False, error_message) on failure
    """
    # 1. Check all required columns exist
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        return False, f"Missing required columns: {missing}"

    # 2. Check no wholly-empty mandatory columns
    for col in REQUIRED_COLUMNS:
        if df[col].isnull().all():
            return False, f"Column '{col}' is entirely empty."

    # 3. Validate amount is numeric
    try:
        df["amount"] = pd.to_numeric(df["amount"], errors="raise")
    except Exception:
        return False, "Column 'amount' contains non-numeric values."

    if (df["amount"] < 0).any():
        return False, "Column 'amount' contains negative values."

    # 4. Validate timestamps
    try:
        df["timestamp"] = pd.to_datetime(df["timestamp"], format="%Y-%m-%d %H:%M:%S")
    except Exception:
        # Try flexible parsing as a fallback
        try:
            df["timestamp"] = pd.to_datetime(df["timestamp"])
        except Exception:
            return False, "Column 'timestamp' contains unparseable datetime values. Expected YYYY-MM-DD HH:MM:SS."

    # 5. Minimum row count
    if len(df) < 1:
        return False, "CSV contains no transaction rows."

    return True, ""


def clean_and_cast(df: pd.DataFrame) -> pd.DataFrame:
    """
    Cast columns to correct dtypes after validation.
    Assumes validate_csv has already passed.
    """
    df = df.copy()
    df["amount"] = pd.to_numeric(df["amount"])
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    for col in ["transaction_id", "sender_id", "receiver_id"]:
        df[col] = df[col].astype(str).str.strip()
    return df
