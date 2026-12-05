import pandas as pd


def looks_like_date(series: pd.Series) -> bool:
    if pd.api.types.is_datetime64_any_dtype(series):
        return True

    if series.dtype != "object":
        return False

    sample = series.dropna().head(20)

    if len(sample) == 0:
        return False

    parsed = pd.to_datetime(sample, errors="coerce")
    success_rate = parsed.notna().mean()

    return success_rate >= 0.8


def detect_column_types(df: pd.DataFrame) -> dict:
    result = {}

    for column in df.columns:
        series = df[column]

        if looks_like_date(series):
            result[column] = "date"
        elif pd.api.types.is_numeric_dtype(series):
            result[column] = "numerical"
        else:
            result[column] = "categorical"

    return result
