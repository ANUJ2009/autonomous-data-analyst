from __future__ import annotations

import re
from typing import Any

import pandas as pd

from app.planner.analysis_planner import detect_date_columns, detect_identifier_columns


def _tokens(name: str) -> set[str]:
    return {x for x in re.split(r"[^a-z0-9]+", str(name).lower()) if x}


def _score(name: str, keywords: tuple[str, ...]) -> float:
    tokens = _tokens(name)
    normalized = str(name).lower().replace('_', ' ')
    exact = sum(1 for k in keywords if k in tokens)
    phrase = sum(1 for k in keywords if k in normalized)
    return min(0.98, 0.55 + 0.12 * exact + 0.06 * max(0, phrase - exact)) if (exact or phrase) else 0.0


def _dimension_role(name: str) -> tuple[str, float] | None:
    groups = {
        'customer': ('customer', 'client', 'buyer', 'account'),
        'product': ('product', 'item', 'sku', 'model'),
        'category': ('category', 'segment', 'class', 'type'),
        'geography': ('country', 'state', 'city', 'region', 'territory', 'market', 'location'),
        'channel': ('channel', 'source', 'platform', 'medium'),
    }
    best = (None, 0.0)
    for role, keys in groups.items():
        s = _score(name, keys)
        if s > best[1]:
            best = (role, s)
    return best if best[0] else None


def infer_business_semantics(df: pd.DataFrame) -> dict[str, Any]:
    identifiers = set(detect_identifier_columns(df))
    dates = set(detect_date_columns(df))
    columns = []
    role_buckets: dict[str, list[str]] = {
        'kpi': [], 'measure': [], 'dimension': [], 'time': [], 'identifier': [], 'entity': []
    }

    for col in df.columns:
        name = str(col)
        lower = name.lower().replace('_', ' ')
        dtype = str(df[col].dtype)
        unique = int(df[col].nunique(dropna=True))
        unique_ratio = round(unique / max(len(df), 1), 3)

        if col in identifiers:
            role, confidence, reason = 'identifier', 0.98, 'identifier naming pattern'
            role_buckets['identifier'].append(name)
        elif col in dates:
            role, confidence, reason = 'time', 0.98, 'date/time values detected'
            role_buckets['time'].append(name)
        elif pd.api.types.is_numeric_dtype(df[col]):
            if any(k in lower for k in ('revenue', 'sales', 'turnover', 'profit', 'income', 'earnings', 'margin', 'cost', 'expense', 'discount')):
                role, confidence, reason = 'kpi', 0.94, 'business KPI naming pattern'
                role_buckets['kpi'].append(name)
            elif any(k in lower for k in ('quantity', 'qty', 'unit', 'amount', 'price', 'rate', 'score')):
                role, confidence, reason = 'measure', 0.90, 'numeric measure naming pattern'
                role_buckets['measure'].append(name)
            else:
                role, confidence, reason = 'measure', 0.70, 'numeric column with analytical potential'
                role_buckets['measure'].append(name)
        else:
            dim = _dimension_role(name)
            if dim:
                role, confidence, reason = dim[0], dim[1], f'{dim[0]} naming pattern'
                role_buckets['entity' if dim[0] == 'customer' else 'dimension'].append(name)
            else:
                role, confidence, reason = 'dimension', 0.68, 'categorical/text field'
                role_buckets['dimension'].append(name)

        columns.append({
            'column': name,
            'business_role': role,
            'confidence': round(confidence, 2),
            'dtype': dtype,
            'unique_values': unique,
            'unique_ratio': unique_ratio,
            'reason': reason,
        })

    # Promote common dimension names into explicit semantic groups.
    role_buckets['customer'] = [c['column'] for c in columns if c['business_role'] == 'customer']
    role_buckets['product'] = [c['column'] for c in columns if c['business_role'] == 'product']
    role_buckets['geography'] = [c['column'] for c in columns if c['business_role'] == 'geography']
    role_buckets['category'] = [c['column'] for c in columns if c['business_role'] == 'category']
    role_buckets['channel'] = [c['column'] for c in columns if c['business_role'] == 'channel']

    return {
        'version': '1.0',
        'column_semantics': columns,
        'role_buckets': role_buckets,
        'summary': {
            'columns': len(columns),
            'kpis': len(role_buckets['kpi']),
            'measures': len(role_buckets['measure']),
            'dimensions': len(role_buckets['dimension']),
            'time_fields': len(role_buckets['time']),
            'identifiers': len(role_buckets['identifier']),
            'entities': len(role_buckets['entity']),
        },
    }
