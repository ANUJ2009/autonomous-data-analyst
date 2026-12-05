import pandas as pd
import numpy as np

from scipy import stats
from sklearn.linear_model import LinearRegression
from sklearn.metrics import r2_score


def detect_identifier_columns(df: pd.DataFrame) -> list:
    identifiers = []

    for column in df.columns:
        name = str(column).lower().strip()

        if (
            name == "id"
            or name.endswith("_id")
            or name.endswith("id")
            or "identifier" in name
        ):
            identifiers.append(column)

    return identifiers


def get_numeric_analysis_columns(df: pd.DataFrame) -> list:
    numeric = list(df.select_dtypes(include=np.number).columns)
    identifiers = set(detect_identifier_columns(df))

    return [
        column for column in numeric
        if column not in identifiers
    ]


def _clean_pair(df: pd.DataFrame, x: str, y: str) -> pd.DataFrame:
    if x not in df.columns or y not in df.columns:
        raise ValueError("Both variables must exist in the dataset.")

    pair = df[[x, y]].copy()
    pair[x] = pd.to_numeric(pair[x], errors="coerce")
    pair[y] = pd.to_numeric(pair[y], errors="coerce")
    return pair.dropna()


def correlation_test(
    df: pd.DataFrame,
    x: str,
    y: str,
    method: str = "pearson",
) -> dict:
    pair = _clean_pair(df, x, y)

    if len(pair) < 3:
        raise ValueError("At least 3 valid observations are required.")

    if method.lower() == "spearman":
        coefficient, p_value = stats.spearmanr(pair[x], pair[y])
        method_name = "Spearman"
    else:
        coefficient, p_value = stats.pearsonr(pair[x], pair[y])
        method_name = "Pearson"

    return {
        "test": f"{method_name} correlation",
        "variable_x": x,
        "variable_y": y,
        "n": len(pair),
        "coefficient": round(float(coefficient), 6),
        "p_value": round(float(p_value), 6),
        "significant_at_0_05": bool(p_value < 0.05),
    }


def correlation_confidence_interval(
    df: pd.DataFrame,
    x: str,
    y: str,
    confidence: float = 0.95,
) -> dict:
    pair = _clean_pair(df, x, y)

    if len(pair) < 4:
        raise ValueError(
            "At least 4 valid observations are required for a correlation CI."
        )

    r, _ = stats.pearsonr(pair[x], pair[y])
    n = len(pair)

    if abs(r) >= 1:
        return {
            "correlation": round(float(r), 6),
            "confidence_level": confidence,
            "lower": round(float(r), 6),
            "upper": round(float(r), 6),
        }

    alpha = 1 - confidence
    z = np.arctanh(r)
    standard_error = 1 / np.sqrt(n - 3)
    critical = stats.norm.ppf(1 - alpha / 2)

    lower = np.tanh(z - critical * standard_error)
    upper = np.tanh(z + critical * standard_error)

    return {
        "correlation": round(float(r), 6),
        "confidence_level": confidence,
        "lower": round(float(lower), 6),
        "upper": round(float(upper), 6),
    }


def one_sample_mean_ci(
    series: pd.Series,
    confidence: float = 0.95,
) -> dict:
    values = pd.to_numeric(series, errors="coerce").dropna()

    if len(values) < 2:
        raise ValueError("At least 2 valid observations are required.")

    mean = float(values.mean())
    standard_error = stats.sem(values)
    alpha = 1 - confidence
    critical = stats.t.ppf(1 - alpha / 2, len(values) - 1)
    margin = critical * standard_error

    return {
        "n": len(values),
        "mean": round(mean, 6),
        "confidence_level": confidence,
        "lower": round(mean - margin, 6),
        "upper": round(mean + margin, 6),
    }


def one_sample_t_test(
    series: pd.Series,
    population_mean: float,
) -> dict:
    values = pd.to_numeric(series, errors="coerce").dropna()

    if len(values) < 2:
        raise ValueError("At least 2 valid observations are required.")

    statistic, p_value = stats.ttest_1samp(
        values,
        population_mean,
    )

    return {
        "test": "One-sample t-test",
        "n": len(values),
        "population_mean": population_mean,
        "sample_mean": round(float(values.mean()), 6),
        "t_statistic": round(float(statistic), 6),
        "p_value": round(float(p_value), 6),
        "significant_at_0_05": bool(p_value < 0.05),
    }


def independent_t_test(
    df: pd.DataFrame,
    value_column: str,
    group_column: str,
) -> dict:
    data = df[[value_column, group_column]].copy()
    data[value_column] = pd.to_numeric(
        data[value_column],
        errors="coerce",
    )
    data = data.dropna()

    groups = data[group_column].unique()

    if len(groups) != 2:
        raise ValueError(
            "Independent t-test requires exactly 2 groups."
        )

    group_a = data.loc[
        data[group_column] == groups[0],
        value_column,
    ]
    group_b = data.loc[
        data[group_column] == groups[1],
        value_column,
    ]

    if len(group_a) < 2 or len(group_b) < 2:
        raise ValueError(
            "Each group needs at least 2 valid observations."
        )

    statistic, p_value = stats.ttest_ind(
        group_a,
        group_b,
        equal_var=False,
    )

    pooled_sd = np.sqrt(
        (
            (len(group_a) - 1) * group_a.var(ddof=1)
            + (len(group_b) - 1) * group_b.var(ddof=1)
        )
        / (len(group_a) + len(group_b) - 2)
    )

    cohen_d = (
        (group_a.mean() - group_b.mean()) / pooled_sd
        if pooled_sd > 0
        else np.nan
    )

    return {
        "test": "Welch independent t-test",
        "value_column": value_column,
        "group_column": group_column,
        "groups": [str(groups[0]), str(groups[1])],
        "group_means": {
            str(groups[0]): round(float(group_a.mean()), 6),
            str(groups[1]): round(float(group_b.mean()), 6),
        },
        "n": {
            str(groups[0]): len(group_a),
            str(groups[1]): len(group_b),
        },
        "t_statistic": round(float(statistic), 6),
        "p_value": round(float(p_value), 6),
        "cohen_d": (
            round(float(cohen_d), 6)
            if pd.notna(cohen_d)
            else None
        ),
        "significant_at_0_05": bool(p_value < 0.05),
    }


def anova_test(
    df: pd.DataFrame,
    value_column: str,
    group_column: str,
) -> dict:
    data = df[[value_column, group_column]].copy()
    data[value_column] = pd.to_numeric(
        data[value_column],
        errors="coerce",
    )
    data = data.dropna()

    groups = [
        group[value_column].values
        for _, group in data.groupby(group_column)
        if len(group) >= 2
    ]

    if len(groups) < 2:
        raise ValueError(
            "ANOVA requires at least 2 groups with 2+ observations."
        )

    statistic, p_value = stats.f_oneway(*groups)

    return {
        "test": "One-way ANOVA",
        "value_column": value_column,
        "group_column": group_column,
        "number_of_groups": len(groups),
        "f_statistic": round(float(statistic), 6),
        "p_value": round(float(p_value), 6),
        "significant_at_0_05": bool(p_value < 0.05),
    }


def chi_square_test(
    df: pd.DataFrame,
    column_a: str,
    column_b: str,
) -> dict:
    contingency = pd.crosstab(
        df[column_a],
        df[column_b],
    )

    if contingency.shape[0] < 2 or contingency.shape[1] < 2:
        raise ValueError(
            "Chi-square requires at least 2 categories in each variable."
        )

    statistic, p_value, degrees_of_freedom, expected = (
        stats.chi2_contingency(contingency)
    )

    return {
        "test": "Chi-square test of independence",
        "variable_a": column_a,
        "variable_b": column_b,
        "chi2_statistic": round(float(statistic), 6),
        "degrees_of_freedom": int(degrees_of_freedom),
        "p_value": round(float(p_value), 6),
        "significant_at_0_05": bool(p_value < 0.05),
        "expected_counts_minimum": round(
            float(expected.min()),
            6,
        ),
    }


def linear_regression(
    df: pd.DataFrame,
    x: str,
    y: str,
) -> dict:
    pair = _clean_pair(df, x, y)

    if len(pair) < 3:
        raise ValueError(
            "At least 3 valid observations are required."
        )

    x_values = pair[[x]].values
    y_values = pair[y].values

    model = LinearRegression()
    model.fit(x_values, y_values)

    predictions = model.predict(x_values)
    r_squared = r2_score(y_values, predictions)

    return {
        "test": "Simple linear regression",
        "predictor": x,
        "target": y,
        "n": len(pair),
        "intercept": round(float(model.intercept_), 6),
        "slope": round(float(model.coef_[0]), 6),
        "r_squared": round(float(r_squared), 6),
        "direction": (
            "positive"
            if model.coef_[0] > 0
            else "negative"
            if model.coef_[0] < 0
            else "none"
        ),
    }


def interpret_p_value(p_value: float) -> str:
    if p_value < 0.001:
        return "Very strong statistical evidence against the null hypothesis."
    if p_value < 0.01:
        return "Strong statistical evidence against the null hypothesis."
    if p_value < 0.05:
        return "Statistically significant at the 5% level."
    return "Not statistically significant at the 5% level."


def interpret_correlation(r: float) -> str:
    strength = abs(r)

    if strength < 0.2:
        label = "very weak"
    elif strength < 0.4:
        label = "weak"
    elif strength < 0.6:
        label = "moderate"
    elif strength < 0.8:
        label = "strong"
    else:
        label = "very strong"

    direction = (
        "positive"
        if r > 0
        else "negative"
        if r < 0
        else "no"
    )

    return f"{label} {direction} relationship"


def analyze_correlation(
    df: pd.DataFrame,
    x: str,
    y: str,
) -> dict:
    result = correlation_test(df, x, y, method="pearson")
    result["confidence_interval"] = correlation_confidence_interval(
        df, x, y
    )
    result["interpretation"] = (
        f"The variables show a "
        f"{interpret_correlation(result['coefficient'])}."
    )
    result["statistical_interpretation"] = interpret_p_value(
        result["p_value"]
    )

    return result


def generate_statistical_overview(df: pd.DataFrame) -> dict:
    # IMPORTANT: identifiers such as order_id/customer_id are excluded.
    numeric_columns = get_numeric_analysis_columns(df)

    correlations = []

    for i, x in enumerate(numeric_columns):
        for y in numeric_columns[i + 1:]:
            try:
                correlations.append(
                    analyze_correlation(df, x, y)
                )
            except ValueError:
                continue

    confidence_intervals = {}

    for column in numeric_columns:
        try:
            confidence_intervals[column] = one_sample_mean_ci(
                df[column]
            )
        except ValueError:
            continue

    regressions = []

    # Only analyze real analytical numeric variables, never IDs.
    for x in numeric_columns:
        for y in numeric_columns:
            if x == y:
                continue

            try:
                regressions.append(
                    linear_regression(df, x, y)
                )
            except ValueError:
                continue

    return {
        "sample_size": len(df),
        "numeric_columns": numeric_columns,
        "identifier_columns_excluded": detect_identifier_columns(df),
        "correlations": correlations,
        "mean_confidence_intervals": confidence_intervals,
        "regressions": regressions,
    }
