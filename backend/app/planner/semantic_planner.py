from __future__ import annotations

from typing import Any

import pandas as pd

from app.semantic.semantic_engine import infer_business_semantics
from app.planner.analysis_planner import (
    detect_date_columns,
    detect_identifier_columns,
    get_numeric_columns,
)


def _first(items):
    return items[0] if items else None


def _dedupe(tasks: list[dict]) -> list[dict]:
    seen = set()
    out = []
    for task in tasks:
        key = (task['tool'], task['task'], tuple(sorted(task.get('variables', {}).items())))
        if key not in seen:
            seen.add(key)
            out.append(task)
    return out


def build_semantic_analysis_plan(df: pd.DataFrame) -> dict[str, Any]:
    semantics = infer_business_semantics(df)
    bucket = semantics['role_buckets']
    kpis = list(bucket.get('kpi', []))
    measures = list(bucket.get('measure', []))
    products = list(bucket.get('product', []))
    categories = list(bucket.get('category', []))
    geographies = list(bucket.get('geography', []))
    channels = list(bucket.get('channel', []))
    times = list(bucket.get('time', []))
    dimensions = products + categories + geographies + channels
    revenue = _first([c for c in kpis if any(x in c.lower() for x in ('revenue','sales','turnover'))])
    cost = _first([c for c in kpis if any(x in c.lower() for x in ('cost','expense'))])
    discount = _first([c for c in kpis if 'discount' in c.lower()])
    profit = _first([c for c in kpis if any(x in c.lower() for x in ('profit','income','earnings'))])
    primary_metric = revenue or profit or _first(kpis) or _first(measures)
    tasks: list[dict] = []

    if revenue and times:
        tasks.append({
            'priority':'high','tool':'eda','task':'trend_analysis',
            'variables':{'date':times[0],'metric':revenue},
            'question':f'How has {revenue} changed over time?',
            'semantic_reason':'KPI + Time relationship: trend is a core business view.',
        })

    # Business dimensions are prioritized by semantic meaning rather than column order.
    dimension_groups = [
        ('product', products), ('category', categories), ('geography', geographies), ('channel', channels)
    ]
    if primary_metric:
        for role, cols in dimension_groups:
            for dim in cols[:2]:
                tasks.append({
                    'priority':'high' if role in ('product','geography') else 'medium',
                    'tool':'eda','task':'group_analysis',
                    'variables':{'dimension':dim,'metric':primary_metric},
                    'question':f'Which {role} groups contribute most to {primary_metric}?',
                    'semantic_reason':f'{role.title()} dimension paired with the primary business metric.',
                })

    if revenue and cost:
        tasks.append({
            'priority':'high','tool':'statistics','task':'correlation_and_regression',
            'variables':{'x':cost,'y':revenue},
            'question':f'What is the relationship between {cost} and {revenue}?',
            'semantic_reason':'Cost KPI and revenue KPI form a core financial relationship.',
        })

    if discount and revenue:
        tasks.append({
            'priority':'high','tool':'statistics','task':'correlation_and_regression',
            'variables':{'x':discount,'y':revenue},
            'question':f'Is {discount} associated with {revenue}, and how strong is the relationship?',
            'semantic_reason':'Discount KPI paired with revenue KPI for pricing/promotion analysis.',
        })

    if revenue and profit and revenue != profit:
        tasks.append({
            'priority':'high','tool':'statistics','task':'correlation_and_regression',
            'variables':{'x':revenue,'y':profit},
            'question':f'How are {revenue} and {profit} related?',
            'semantic_reason':'Revenue and profit KPIs form a profitability relationship.',
        })

    # Visualization follows semantic pairs.
    viz_metrics = []
    for m in [revenue, profit, cost, discount, _first(measures)]:
        if m and m not in viz_metrics:
            viz_metrics.append(m)
    for role, cols in dimension_groups:
        for dim in cols[:2]:
            for metric in viz_metrics[:2]:
                tasks.append({
                    'priority':'medium','tool':'visualization','task':'category_comparison',
                    'variables':{'dimension':dim,'metric':metric},
                    'question':f'How does {metric} differ across {role} ({dim})?',
                    'semantic_reason':f'Visual comparison of a {role} dimension against a business metric.',
                })

    if revenue and cost:
        tasks.append({
            'priority':'medium','tool':'visualization','task':'relationship',
            'variables':{'x':cost,'y':revenue},
            'question':f'Visualize the relationship between {cost} and {revenue}.',
            'semantic_reason':'Visual companion to the core cost/revenue relationship.',
        })

    for metric in viz_metrics[:3]:
        tasks.append({
            'priority':'medium','tool':'visualization','task':'distribution',
            'variables':{'metric':metric},
            'question':f'What does the distribution of {metric} look like?',
            'semantic_reason':'Distribution check for an important business metric.',
        })

    tasks.append({
        'priority':'high','tool':'quality','task':'quality_check','variables':{},
        'question':'Are there data-quality issues that could affect the analysis?',
        'semantic_reason':'Quality gate before trusting business conclusions.',
    })

    tasks = _dedupe(tasks)
    return {
        'planner_version':'2.0-semantic',
        'planning_mode':'semantic_driven',
        'dataset':{
            'rows':len(df),'columns':len(df.columns),
            'date_columns':detect_date_columns(df),
            'numeric_columns':get_numeric_columns(df),
            'identifier_columns':detect_identifier_columns(df),
        },
        'semantic_intelligence':semantics,
        'semantic_roles':bucket,
        'business_focus':{
            'primary_metric':primary_metric,
            'revenue':revenue,'profit':profit,'cost':cost,'discount':discount,
            'priority_dimensions':products + geographies + categories + channels,
        },
        'tasks':tasks,
        'plan_summary':{
            'total_tasks':len(tasks),
            'high_priority':sum(t['priority']=='high' for t in tasks),
            'medium_priority':sum(t['priority']=='medium' for t in tasks),
            'tools':sorted(set(t['tool'] for t in tasks)),
        },
    }
