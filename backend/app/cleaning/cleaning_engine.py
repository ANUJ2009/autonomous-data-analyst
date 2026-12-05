
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd


@dataclass
class CleaningSuggestion:
    column: str | None
    issue: str
    action: str
    safety: str
    affected_rows: int
    reason: str

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


def _is_numeric_non_boolean(series: pd.Series) -> bool:
    """Identify numerical columns while excluding Boolean columns."""
    return (
        pd.api.types.is_numeric_dtype(series)
        and not pd.api.types.is_bool_dtype(series)
    )


def _numeric_parseability(series: pd.Series) -> float:
    if pd.api.types.is_bool_dtype(series):
        return 0.0

    non_null = series.dropna().astype(str).str.strip()

    if non_null.empty:
        return 0.0

    parsed = pd.to_numeric(non_null, errors="coerce")

    return float(parsed.notna().mean())


def _date_parseability(series: pd.Series) -> float:
    if pd.api.types.is_bool_dtype(series):
        return 0.0

    non_null = series.dropna().astype(str).str.strip()

    if non_null.empty:
        return 0.0

    parsed = pd.to_datetime(non_null, errors="coerce")

    return float(parsed.notna().mean())


def build_cleaning_report(df: pd.DataFrame) -> dict[str, Any]:

    suggestions: list[CleaningSuggestion] = []
    safe_actions: list[str] = []
    review_actions: list[str] = []

    # Exact duplicate rows are detected but never silently removed.
    duplicates = int(df.duplicated().sum())

    if duplicates:
        suggestions.append(CleaningSuggestion(
            None,
            "duplicate_rows",
            "Review and optionally remove exact duplicate rows",
            "review",
            duplicates,
            "Duplicate records can be valid repeated transactions, "
            "so removal needs confirmation."
        ))

        review_actions.append(
            f"Review {duplicates} exact duplicate rows before removing them."
        )

    for col in df.columns:

        s = df[col]

        missing = int(s.isna().sum())

        is_boolean = pd.api.types.is_bool_dtype(s)
        is_numeric = _is_numeric_non_boolean(s)

        blank_strings = 0

        # String formatting and representation checks.
        if not is_boolean and (
            pd.api.types.is_string_dtype(s)
            or s.dtype == object
        ):

            text = s.astype("string")

            blank_strings = int(
                (
                    text.notna()
                    & text.str.strip().eq("")
                ).sum()
            )

            whitespace_rows = int(
                (
                    text.notna()
                    & text.ne(text.str.strip())
                ).sum()
            )

            if whitespace_rows:

                suggestions.append(CleaningSuggestion(
                    col,
                    "whitespace",
                    "Trim leading/trailing whitespace",
                    "safe",
                    whitespace_rows,
                    "Whitespace-only formatting differences can "
                    "create false category duplicates."
                ))

                safe_actions.append(
                    f"Trim whitespace in '{col}' "
                    f"({whitespace_rows} rows)."
                )

            if blank_strings:

                suggestions.append(CleaningSuggestion(
                    col,
                    "blank_strings",
                    "Convert blank/whitespace-only strings to missing values",
                    "safe",
                    blank_strings,
                    "Blank strings should be represented consistently "
                    "as missing values."
                ))

                safe_actions.append(
                    f"Normalize {blank_strings} blank values "
                    f"in '{col}' to missing."
                )

            numeric_rate = _numeric_parseability(s)

            if numeric_rate >= 0.95 and not is_numeric:

                suggestions.append(CleaningSuggestion(
                    col,
                    "numeric_as_text",
                    "Convert numeric-looking text to numeric",
                    "safe",
                    int(s.notna().sum()),
                    f"{numeric_rate:.1%} of non-null values "
                    "parse as numbers."
                ))

                safe_actions.append(
                    f"Convert '{col}' to numeric because "
                    f"{numeric_rate:.1%} of values are numeric-looking."
                )

            elif (
                _date_parseability(s) >= 0.95
                and not pd.api.types.is_datetime64_any_dtype(s)
            ):

                suggestions.append(CleaningSuggestion(
                    col,
                    "date_as_text",
                    "Convert date-looking text to datetime",
                    "review",
                    int(s.notna().sum()),
                    "Most values parse as dates; review ambiguous "
                    "date formats before converting."
                ))

                review_actions.append(
                    f"Review date conversion for '{col}' before applying it."
                )

        # Missing-value handling.
        # Boolean columns must not use median imputation.
        if missing:

            if is_boolean:
                action = "Impute with mode / preserve missing Boolean values"

            elif is_numeric:
                action = "Impute with median"

            else:
                action = "Impute with mode / explicit missing label"

            suggestions.append(CleaningSuggestion(
                col,
                "missing_values",
                action,
                "review",
                missing,
                "Missing-value treatment depends on business meaning "
                "and should not be applied blindly."
            ))

            review_actions.append(
                f"Choose a missing-value strategy for '{col}' "
                f"({missing} missing)."
            )

        # Numerical analysis.
        # Boolean columns are intentionally excluded from IQR.
        if is_numeric:

            negative = int((s < 0).sum())

            if negative:

                suggestions.append(CleaningSuggestion(
                    col,
                    "negative_values",
                    "Review negative values",
                    "review",
                    negative,
                    "Negative values may be valid refunds, "
                    "adjustments, or data errors."
                ))

                review_actions.append(
                    f"Review {negative} negative values in '{col}'."
                )

            clean = s.dropna()

            if len(clean) >= 4:

                q1, q3 = clean.quantile([0.25, 0.75])

                iqr = q3 - q1

                if iqr != 0:

                    mask = (
                        (clean < q1 - 1.5 * iqr)
                        | (clean > q3 + 1.5 * iqr)
                    )

                    outliers = int(mask.sum())

                    if outliers:

                        suggestions.append(CleaningSuggestion(
                            col,
                            "outliers",
                            "Review IQR outliers; do not auto-delete",
                            "review",
                            outliers,
                            "Outliers can be legitimate business events."
                        ))

                        review_actions.append(
                            f"Review {outliers} IQR outliers in '{col}'."
                        )

    # Category consistency: report case/whitespace variants.
    for col in df.columns:

        s = df[col]

        # Boolean columns do not require spelling consistency checks.
        if pd.api.types.is_bool_dtype(s):
            continue

        if not (
            pd.api.types.is_string_dtype(s)
            or s.dtype == object
            or str(s.dtype) == "category"
        ):
            continue

        vals = s.dropna().astype(str).str.strip()

        groups: dict[str, set[str]] = {}

        for v in vals.unique():

            groups.setdefault(
                v.casefold(),
                set()
            ).add(v)

        variants = {
            k: sorted(v)
            for k, v in groups.items()
            if len(v) > 1
        }

        if variants:

            count = sum(
                len(v) for v in variants.values()
            )

            suggestions.append(CleaningSuggestion(
                col,
                "category_inconsistency",
                "Review category labels with case/format variants",
                "review",
                count,
                f"Found {len(variants)} normalized label groups "
                "with multiple spellings."
            ))

            review_actions.append(
                f"Review inconsistent category labels in '{col}'."
            )

    return {
        "safe_auto_fixes": safe_actions,

        "review_required": review_actions,

        "suggestions": [
            s.as_dict() for s in suggestions
        ],

        "summary": {
            "total_suggestions": len(suggestions),

            "safe_fixes": sum(
                1 for s in suggestions
                if s.safety == "safe"
            ),

            "review_items": sum(
                1 for s in suggestions
                if s.safety == "review"
            ),

            "exact_duplicate_rows": duplicates,
        },

        "policy": (
            "Only formatting/representation fixes are safe by default. "
            "Missing-value imputation, duplicate removal, outlier removal "
            "and business-rule changes require review."
        ),
    }


def apply_safe_cleaning(
    df: pd.DataFrame
) -> tuple[pd.DataFrame, dict[str, Any]]:

    cleaned = df.copy()

    changes: list[dict[str, Any]] = []

    for col in cleaned.columns:

        s = cleaned[col]

        # Preserve Boolean values and nullable Boolean data types.
        if pd.api.types.is_bool_dtype(s):
            continue

        if (
            pd.api.types.is_string_dtype(s)
            or s.dtype == object
        ):

            text = s.astype("string")

            trimmed = text.str.strip()

            whitespace_changed = int(
                (
                    text.notna()
                    & text.ne(trimmed)
                ).sum()
            )

            blank_count = int(
                (
                    trimmed.notna()
                    & trimmed.eq("")
                ).sum()
            )

            trimmed = trimmed.mask(
                trimmed.eq(""),
                pd.NA
            )

            cleaned[col] = trimmed

            if whitespace_changed:

                changes.append({
                    "column": col,
                    "action": "trim_whitespace",
                    "rows": whitespace_changed
                })

            if blank_count:

                changes.append({
                    "column": col,
                    "action": "blank_to_missing",
                    "rows": blank_count
                })

            # Convert only when every non-null value is numeric-looking.
            non_null = cleaned[col].dropna()

            if not non_null.empty:

                parsed = pd.to_numeric(
                    non_null,
                    errors="coerce"
                )

                if parsed.notna().all():

                    cleaned[col] = pd.to_numeric(
                        cleaned[col],
                        errors="coerce"
                    )

                    changes.append({
                        "column": col,
                        "action": "numeric_text_to_numeric",
                        "rows": int(cleaned[col].notna().sum())
                    })

    return cleaned, {
        "changes": changes,
        "rows": len(cleaned),
        "columns": len(cleaned.columns)
    }


def preview_cleaning(
    df: pd.DataFrame,
    sample_rows: int = 8
) -> dict[str, Any]:

    cleaned, changes = apply_safe_cleaning(df)

    before = (
        df.head(sample_rows)
        .copy()
        .astype(object)
        .where(
            pd.notna(df.head(sample_rows)),
            None
        )
    )

    after = (
        cleaned.head(sample_rows)
        .copy()
        .astype(object)
        .where(
            pd.notna(cleaned.head(sample_rows)),
            None
        )
    )

    return {
        "diagnostics": build_cleaning_report(df),

        "safe_cleaning": changes,

        "preview": {
            "before": before.to_dict(orient="records"),
            "after": after.to_dict(orient="records"),
        },
    }
