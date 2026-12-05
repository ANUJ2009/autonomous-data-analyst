
from __future__ import annotations

import re
from typing import Any

import pandas as pd


# ==========================================================
# QUESTION NORMALIZATION
# ==========================================================

def _normalize(text: str) -> str:

    text = str(text).casefold()
    text = re.sub(r"[_\-]+", " ", text)
    text = re.sub(r"[^\w\s]", " ", text)

    return " ".join(text.split())


# ==========================================================
# SAFE COLUMN RESOLUTION
# ==========================================================

def _resolve_column(
    df: pd.DataFrame,
    name: str
) -> Any:

    target = _normalize(name)

    matches = [
        col for col in df.columns
        if _normalize(str(col)) == target
    ]

    if len(matches) > 1:
        raise ValueError(
            f"Column name '{name}' is ambiguous."
        )

    if not matches:
        raise ValueError(
            f"Column '{name}' was not found "
            "in the active dataset."
        )

    return matches[0]


# ==========================================================
# STANDARD GROUNDED RESPONSE
# ==========================================================

def _response(
    question: str,
    intent: str,
    answer: str,
    evidence: dict[str, Any]
) -> dict[str, Any]:

    return {
        "question": question,
        "intent": intent,
        "answer": answer,
        "evidence": evidence,
        "grounded": True,
        "note": (
            "Calculated directly from the "
            "active analysis dataset."
        ),
    }


# ==========================================================
# DATASET INTELLIGENCE ENGINE
# ==========================================================

def answer_dataset_question(
    df: pd.DataFrame,
    question: str
) -> dict[str, Any] | None:

    """
    Answer explicit dataset metadata and data-quality
    questions using deterministic Pandas calculations.

    Return None for unrelated analytical questions.
    """

    q = _normalize(question)

    rows = int(len(df))
    columns = int(len(df.columns))

    dataset_suffix = (
        r"(?: (?:are |is |does )?"
        r"(?:in |of )?(?:the |this |active )?"
        r"(?:dataset|data|table))?"
    )

    # ------------------------------------------------------
    # 1. ROW COUNT
    # ------------------------------------------------------

    if re.fullmatch(
        r"(?:how many|number of|total|count of|count)"
        r" (?:rows|records|observations|entries)"
        + dataset_suffix,
        q
    ):

        return _response(
            question,
            "dataset_row_count",
            f"The dataset contains {rows:,} rows.",
            {"row_count": rows, "value": rows}
        )

    # ------------------------------------------------------
    # 2. COLUMN COUNT
    # ------------------------------------------------------

    if re.fullmatch(
        r"(?:how many|number of|total|count of|count)"
        r" (?:columns|features|fields|variables)"
        + dataset_suffix,
        q
    ) or q == "how many columns are there":

        return _response(
            question,
            "dataset_column_count",
            f"The dataset contains {columns:,} columns.",
            {"column_count": columns, "value": columns}
        )

    # ------------------------------------------------------
    # 3. DATASET SHAPE
    # ------------------------------------------------------

    if re.fullmatch(
        r"(?:what is the |show |show me the |get the )?"
        r"(?:dataset shape|shape of the dataset|"
        r"shape of dataset|dataset dimensions|"
        r"dimensions of the dataset|data shape)",
        q
    ):

        return _response(
            question,
            "dataset_shape",
            (
                f"The dataset contains {rows:,} rows "
                f"and {columns:,} columns."
            ),
            {
                "rows": rows,
                "columns": columns,
                "shape": [rows, columns]
            }
        )

    # ------------------------------------------------------
    # 4. COLUMN NAMES
    # ------------------------------------------------------

    if re.fullmatch(
        r"(?:what are the |show me the |show |list |"
        r"list all |give me the )?"
        r"(?:column names|columns|field names|"
        r"dataset columns|dataset schema)"
        + dataset_suffix,
        q
    ):

        names = [str(col) for col in df.columns]

        return _response(
            question,
            "dataset_columns",
            "Dataset columns: " + ", ".join(names) + ".",
            {
                "columns": names,
                "column_count": columns
            }
        )

    # ------------------------------------------------------
    # 5. COLUMN-WISE MISSING VALUES
    # ------------------------------------------------------

    missing_match = re.fullmatch(
        r"(?:how many|number of|total|count of|count)"
        r" (?:missing|null|nan) values"
        r" (?:are )?in (?:the )?(.+?)(?: column)?",
        q
    )

    if missing_match:

        name = missing_match.group(1)

        if name not in {
            "dataset", "data", "table",
            "this dataset", "this data"
        }:

            col = _resolve_column(df, name)

            count = int(df[col].isna().sum())

            percentage = (
                count / rows * 100
                if rows else 0.0
            )

            return _response(
                question,
                "column_missing_values",
                (
                    f"The '{col}' column contains "
                    f"{count:,} missing values "
                    f"({percentage:.2f}% of rows)."
                ),
                {
                    "column": str(col),
                    "missing_count": count,
                    "missing_percent": percentage,
                    "value": count
                }
            )

    # ------------------------------------------------------
    # 6. TOTAL MISSING VALUES
    # ------------------------------------------------------

    if re.fullmatch(
        r"(?:how many|number of|total|count of|count)"
        r" (?:missing|null|nan) values"
        + dataset_suffix,
        q
    ):

        missing = int(df.isna().sum().sum())

        total_cells = rows * columns

        percentage = (
            missing / total_cells * 100
            if total_cells else 0.0
        )

        breakdown = {
            str(col): int(count)
            for col, count in df.isna().sum().items()
        }

        return _response(
            question,
            "dataset_missing_values",
            (
                f"The dataset contains {missing:,} "
                f"missing values ({percentage:.2f}% "
                "of all cells)."
            ),
            {
                "missing_count": missing,
                "missing_percent": percentage,
                "total_cells": total_cells,
                "by_column": breakdown,
                "value": missing
            }
        )

    # ------------------------------------------------------
    # 7. DUPLICATE ROWS
    # ------------------------------------------------------

    if re.fullmatch(
        r"(?:how many|number of|total|count of|count)"
        r" (?:exact )?duplicate (?:rows|records)"
        + dataset_suffix,
        q
    ) or q == "how many duplicate rows are there":

        duplicates = int(df.duplicated().sum())

        percentage = (
            duplicates / rows * 100
            if rows else 0.0
        )

        return _response(
            question,
            "dataset_duplicate_rows",
            (
                f"The dataset contains {duplicates:,} "
                f"duplicate rows beyond their first "
                f"occurrence ({percentage:.2f}%)."
            ),
            {
                "duplicate_count": duplicates,
                "duplicate_percent": percentage,
                "value": duplicates
            }
        )

    # ------------------------------------------------------
    # 8. UNIQUE VALUE COUNT
    # ------------------------------------------------------

    unique_match = re.fullmatch(
        r"(?:how many|number of|total|count of|count)"
        r" (?:unique|distinct) values"
        r" (?:are )?in (?:the )?(.+?)(?: column)?",
        q
    )

    if unique_match:

        col = _resolve_column(
            df,
            unique_match.group(1)
        )

        count = int(df[col].nunique(dropna=True))

        return _response(
            question,
            "column_unique_count",
            (
                f"The '{col}' column contains "
                f"{count:,} unique non-missing values."
            ),
            {
                "column": str(col),
                "unique_count": count,
                "missing_excluded": True,
                "value": count
            }
        )

    # ------------------------------------------------------
    # 9. DATA TYPES
    # ------------------------------------------------------

    if re.fullmatch(
        r"(?:what are the |show |show me the |list )?"
        r"(?:data types|column types|column data types|"
        r"dtypes)"
        + dataset_suffix,
        q
    ):

        types = {
            str(col): str(dtype)
            for col, dtype in df.dtypes.items()
        }

        details = "; ".join(
            f"{col}: {dtype}"
            for col, dtype in types.items()
        )

        return _response(
            question,
            "dataset_data_types",
            f"Column data types: {details}.",
            {"data_types": types}
        )

    # ------------------------------------------------------
    # 10. INDIVIDUAL COLUMN DATA TYPE
    # ------------------------------------------------------

    dtype_match = re.fullmatch(
        r"(?:what is the |show the |show )?"
        r"(?:data type|dtype|type)"
        r" (?:of|for) (?:the )?(.+?)(?: column)?",
        q
    )

    if dtype_match:

        col = _resolve_column(
            df,
            dtype_match.group(1)
        )

        dtype = str(df[col].dtype)

        return _response(
            question,
            "column_data_type",
            f"The data type of '{col}' is {dtype}.",
            {
                "column": str(col),
                "data_type": dtype
            }
        )

    # Not a dataset metadata question.
    # Continue through the existing analytical engine.

    return None
