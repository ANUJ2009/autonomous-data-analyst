import pandas as pd


def profile_dataset(df: pd.DataFrame) -> dict:
    profile = {
        "rows": len(df),
        "columns": len(df.columns),
        "column_names": list(df.columns),
        "missing_values": {},
        "duplicates": int(df.duplicated().sum()),
        "data_types": {},
    }

    for column in df.columns:
        profile["missing_values"][column] = int(df[column].isna().sum())
        profile["data_types"][column] = str(df[column].dtype)

    return profile
