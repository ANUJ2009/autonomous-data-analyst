import os
from datetime import datetime

import pandas as pd

from app.planner.semantic_planner import build_semantic_analysis_plan
from app.eda.eda_engine import generate_eda_summary
from app.statistics.statistical_engine import (
    analyze_correlation,
    linear_regression,
)
from app.visualization.chart_export import write_animated_chart
from app.visualization.visualization_engine import (
    build_visualization_plan,
    create_chart,
)
from app.quality.quality_checker import generate_quality_report



class AnalysisOrchestrator:
    """
    Executes the planner's structured tasks and collects evidence.

    Design:
        Planner -> Orchestrator -> Tools -> Evidence Package

    The orchestrator does not invent numbers. Each result comes from
    a deterministic analysis tool.
    """

    def __init__(self, output_dir: str = "output/orchestration"):
        self.output_dir = output_dir

    def _execute_eda_task(self, df: pd.DataFrame, task: dict) -> dict:
        eda = generate_eda_summary(df)
        task_type = task["task"]
        variables = task["variables"]

        if task_type == "trend_analysis":
            date_column = variables["date"]
            metric = variables["metric"]

            return {
                "task_type": task_type,
                "result": eda["trend_analysis"].get(date_column, {}).get(metric, {}),
            }

        if task_type == "group_analysis":
            dimension = variables["dimension"]
            metric = variables["metric"]

            return {
                "task_type": task_type,
                "result": eda["group_analysis"].get(dimension, {}).get(metric, {}),
            }

        return {
            "task_type": task_type,
            "result": eda,
        }

    def _execute_statistics_task(
        self,
        df: pd.DataFrame,
        task: dict,
    ) -> dict:
        variables = task["variables"]
        x = variables["x"]
        y = variables["y"]

        correlation = analyze_correlation(df, x, y)
        regression = linear_regression(df, x, y)

        return {
            "task_type": task["task"],
            "correlation": correlation,
            "regression": regression,
        }

    def _execute_visualization_task(
        self,
        df: pd.DataFrame,
        task: dict,
        task_index: int,
    ) -> dict:
        variables = task["variables"]
        task_type = task["task"]

        if task_type == "category_comparison":
            spec = {
                "chart_type": "bar",
                "x": variables["dimension"],
                "y": variables["metric"],
                "reason": "Planner requested category comparison.",
            }

        elif task_type == "relationship":
            spec = {
                "chart_type": "scatter",
                "x": variables["x"],
                "y": variables["y"],
                "reason": "Planner requested numeric relationship analysis.",
            }

        elif task_type == "distribution":
            spec = {
                "chart_type": "histogram",
                "x": variables["metric"],
                "y": None,
                "reason": "Planner requested distribution analysis.",
            }

        else:
            spec = {
                "chart_type": "table",
                "x": None,
                "y": None,
                "reason": "No visualization mapping available.",
            }

        figure = create_chart(df, spec)

        if figure is None:
            return {
                "task_type": task_type,
                "chart_spec": spec,
                "chart_path": None,
            }

        os.makedirs(self.output_dir, exist_ok=True)

        chart_path = os.path.join(
            self.output_dir,
            f"task_{task_index}_chart.html",
        )

        write_animated_chart(figure, chart_path)

        return {
            "task_type": task_type,
            "chart_spec": spec,
            "chart_path": chart_path,
        }

    def _execute_quality_task(
        self,
        df: pd.DataFrame,
    ) -> dict:
        report = generate_quality_report(df)
        missing_cells = sum(
            item.get("missing_count", 0)
            for item in report.get("missing_values", {}).values()
        )
        duplicate_rows = report.get("duplicate_rows", {}).get("duplicate_rows", 0)
        return {
            "task_type": "quality_check",
            "result": {
                "rows": len(df),
                "columns": len(df.columns),
                "missing_cells": int(missing_cells),
                "duplicate_rows": int(duplicate_rows),
                "quality_score": report.get("quality_score", {}),
                "details": report,
            },
        }

    def execute_task(
        self,
        df: pd.DataFrame,
        task: dict,
        task_index: int,
    ) -> dict:
        tool = task["tool"]

        started = datetime.utcnow().isoformat() + "Z"

        try:
            if tool == "eda":
                evidence = self._execute_eda_task(df, task)

            elif tool == "statistics":
                evidence = self._execute_statistics_task(df, task)

            elif tool == "visualization":
                evidence = self._execute_visualization_task(
                    df,
                    task,
                    task_index,
                )

            elif tool == "quality":
                evidence = self._execute_quality_task(df)

            else:
                raise ValueError(
                    f"Unsupported analysis tool: {tool}"
                )

            return {
                "task_id": task_index,
                "status": "completed",
                "started_at": started,
                "tool": tool,
                "question": task["question"],
                "priority": task["priority"],
                "semantic_reason": task.get("semantic_reason", ""),
                "variables": task["variables"],
                "evidence": evidence,
            }

        except Exception as exc:
            return {
                "task_id": task_index,
                "status": "failed",
                "started_at": started,
                "tool": tool,
                "question": task["question"],
                "priority": task["priority"],
                "semantic_reason": task.get("semantic_reason", ""),
                "variables": task["variables"],
                "error": str(exc),
            }

    def run(self, df: pd.DataFrame) -> dict:
        plan = build_semantic_analysis_plan(df)

        execution_results = []

        for index, task in enumerate(plan["tasks"], start=1):
            execution_results.append(
                self.execute_task(
                    df,
                    task,
                    index,
                )
            )

        completed = [
            item
            for item in execution_results
            if item["status"] == "completed"
        ]

        failed = [
            item
            for item in execution_results
            if item["status"] == "failed"
        ]

        evidence_package = {
            "generated_at": datetime.utcnow().isoformat() + "Z",
            "planner_version": plan["planner_version"],
            "dataset": plan["dataset"],
            "semantic_roles": plan["semantic_roles"],
            "planning_mode": plan.get("planning_mode", "semantic_driven"),
            "business_focus": plan.get("business_focus", {}),
            "plan_summary": {
                "total_tasks": len(plan["tasks"]),
                "completed_tasks": len(completed),
                "failed_tasks": len(failed),
                "high_priority": sum(t.get("priority") == "high" for t in plan.get("tasks", [])),
                "medium_priority": sum(t.get("priority") == "medium" for t in plan.get("tasks", [])),
                "planning_mode": plan.get("planning_mode", "semantic_driven"),
            },
            "execution_results": execution_results,
        }

        return evidence_package


def run_autonomous_analysis(
    df: pd.DataFrame,
    output_dir: str = "output/orchestration",
) -> dict:
    """Convenience function used by the API/future AI layer."""
    return AnalysisOrchestrator(output_dir).run(df)
