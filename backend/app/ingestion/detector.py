
import pandas as pd


def looks_like_date(series: pd.Series) -> bool:

    # Boolean columns are not dates.
    if pd.api.types.is_bool_dtype(series):
        return False

    # Already recognized datetime columns.
    if pd.api.types.is_datetime64_any_dtype(series):
        return True

    # Only inspect text-based columns for date detection.
    if not (
        pd.api.types.is_object_dtype(series)
        or pd.api.types.is_string_dtype(series)
    ):
        return False

    sample = series.dropna().head(20)

    if len(sample) == 0:
        return False

    parsed = pd.to_datetime(
        sample,
        errors="coerce"
    )

    success_rate = parsed.notna().mean()

    return success_rate >= 0.8


def detect_column_types(df: pd.DataFrame) -> dict:

    result = {}

    for column in df.columns:

        series = df[column]

        # Boolean and nullable Boolean columns.
        if pd.api.types.is_bool_dtype(series):

            result[column] = "categorical"

        # Date and datetime columns.
        elif looks_like_date(series):

            result[column] = "date"

        # Numerical columns excluding Boolean.
        elif (
            pd.api.types.is_numeric_dtype(series)
            and not pd.api.types.is_bool_dtype(series)
        ):

            result[column] = "numerical"

        # Remaining columns are categorical.
        else:

            result[column] = "categorical"

    return result
