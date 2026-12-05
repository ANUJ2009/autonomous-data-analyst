<div align="center">

# Autonomous Data Analyst

### From raw data to evidence-backed insights — automatically.

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Pandas](https://img.shields.io/badge/Pandas-150458?style=for-the-badge&logo=pandas&logoColor=white)
![Gemini](https://img.shields.io/badge/Gemini-AI-4285F4?style=for-the-badge&logo=google&logoColor=white)
![JavaScript](https://img.shields.io/badge/JavaScript-F7DF1E?style=for-the-badge&logo=javascript&logoColor=black)
![Plotly](https://img.shields.io/badge/Plotly-3F4F75?style=for-the-badge&logo=plotly&logoColor=white)

**Automated Analytics · Hybrid AI · Data Intelligence · Multi-Source Fusion**

[Features](#features) • [Architecture](#system-architecture) • [Installation](#installation) • [Demo](#demo-workflow) • [Screenshots](#dashboard-screenshots)

</div>

---

## Overview

Autonomous Data Analyst is an AI-assisted analytics platform that transforms structured datasets into statistical summaries, visualizations, quality diagnostics and evidence-backed answers. It combines semantic-driven analytical planning, deterministic Python computation and optional Google Gemini integration to reduce manual analytical effort.

Unlike a chatbot that simply generates numerical claims, the platform executes supported analytical operations against the active dataset. Its rule-based fallback allows supported questions to work without an external AI service.

## Problem statement

Traditional data analysis requires manual data preparation, technical expertise, chart configuration and repeated investigation across sources. This project brings these activities into a unified web interface, making exploratory analysis more accessible while preserving traceability and user control.

## Features

| Module | Capabilities |
|---|---|
| Overview | CSV/Excel ingestion, dataset summaries, KPIs and autonomous analytical planning |
| Ask Analyst | Natural-language queries, aggregations, rankings, comparisons, metadata queries and supported follow-ups |
| Insights | Automated patterns, trends, segment insights and evidence-backed findings |
| Analysis | Descriptive statistics, correlation, temporal aggregation and automatic visualizations |
| Health & Alerts | Missing values, duplicates, IQR outliers, temporal and segment anomalies, severity-based alerts |
| Data Intelligence | Schema and semantic role detection, cleaning recommendations, conservative cleaning preview and cleaned CSV export |
| Sources & Fusion | Reusable source definitions, HTTP and database connectivity, multi-dataset workspace, join discovery, guarded fusion and cross-source routing |
| History | Persistent analysis runs, dataset versions, historical comparisons and run-scoped conversation memory |
| Governance | Evidence, execution guardrails, auditability and explainable confidence |
| Monitoring | Configurable source refresh jobs and persistent in-app notifications with acknowledge/resolve actions |
| Reports | HTML, PDF and JSON exports of persisted analysis results |

## Technology stack

| Layer | Technologies |
|---|---|
| Frontend | HTML5, CSS3, JavaScript, animated dashboard |
| API and server | Python, FastAPI, Uvicorn, python-multipart |
| Data processing | Pandas, NumPy, OpenPyXL |
| Statistical and ML dependencies | SciPy, Statsmodels, scikit-learn |
| Visualization | Plotly |
| AI integration | Google Gemini, google-genai, rule-based planning, python-dotenv |
| Connectivity | HTTP, CSV, Excel, JSON, SQLite, SQLAlchemy, Boto3 |
| Reporting | ReportLab, HTML, JSON |
| Development | VS Code, PowerShell, Git, GitHub, pip, venv |

The dependency list also includes the OpenAI SDK; Gemini is the documented optional hybrid planner. Installed libraries do not imply that every library is used by every analytical path. No custom LLM training is required.

## System architecture

```mermaid
flowchart TD
    A[Web dashboard] --> B[FastAPI REST API]
    B --> C[Dataset ingestion and source registry]
    C --> D[Profiling and safe cleaning]
    D --> E[Semantic analytical planner]
    E --> F[Statistical execution engine]
    F --> G[Insights and visualizations]
    F --> H[Health and anomaly detection]
    B --> I[Hybrid question engine]
    D --> I
    I --> J[Grounded analytical answers]
    C --> K[Guarded data fusion]
    K --> D
    G --> L[Persistent runs and reports]
    H --> L
    J --> L
    L --> A
    B --> M[Monitoring scheduler]
    M --> C
```

## Hybrid AI workflow

```mermaid
flowchart TD
    Q[User question] --> M{Supported metadata query?}
    M -->|Yes| D[Direct dataset calculation]
    M -->|No| A{Gemini available and enabled?}
    A -->|Yes| P[Generate structured analytical plan]
    P --> V[Validate and execute supported plan]
    A -->|No| R[Rule-based fallback]
    V -->|Unsupported or failed| R
    V -->|Success| E[Evidence-backed result]
    R -->|Supported| D
    R -->|Unsupported| U[Safe unsupported response]
    D --> E
    E --> O[Dashboard answer]
```

The LLM interprets questions; deterministic Python operations calculate supported numerical answers. This reduces hallucination risk but does not guarantee that every interpreted intent is correct. Metadata questions can bypass the LLM entirely.

## Analytical methods

- **Descriptive statistics:** counts, totals, averages and distribution summaries.
- **IQR outlier detection:** `IQR = Q3 - Q1`; observations outside `Q1 - 1.5 × IQR` and `Q3 + 1.5 × IQR` are potential outliers.
- **Correlation:** statistical associations between numerical variables, not proof of causation.
- **Temporal analysis:** period aggregation, comparisons and change detection with temporal safeguards.
- **Data quality:** missing-value and duplicate diagnostics, formatting checks and safe cleaning recommendations.
- **Explainable confidence:** evidence strength, sample coverage, data quality, statistical strength and source reliability.
- **Governed fusion:** compatible join keys, join previews and integrity checks.

Potential outliers and duplicates are not automatically treated as invalid records. Business-sensitive cleaning requires review.

## Installation

### Prerequisites

- Python 3 (a compatible environment such as Python 3.11 is recommended)
- Git
- Optional Google AI Studio API key for Gemini-assisted queries

### 1. Clone the repository

```powershell
git clone https://github.com/ANUJ2009/autonomous-data-analyst.git
cd autonomous-data-analyst/backend
```

### 2. Create an isolated Python environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If PowerShell blocks activation, use `.\.venv\Scripts\python.exe` directly instead of changing system-wide security settings.

### 3. Configure optional Gemini integration

```powershell
Copy-Item .env.example .env
```

Edit `backend/.env` locally:

```dotenv
GEMINI_ENABLED=false
GEMINI_API_KEY=
GEMINI_MODEL=your_supported_gemini_model_id
```

For AI-assisted mode, set `GEMINI_ENABLED=true`, supply your own key and select a model supported by your account and the planner. Never commit real credentials. Basic supported deterministic queries do not require Gemini.

### 4. Start the application

From the `backend` directory:

```powershell
python -m uvicorn app.main:app --reload
```

Open:

- Dashboard: http://127.0.0.1:8000/
- Interactive API documentation: http://127.0.0.1:8000/docs

The development server serves the active frontend from `backend/frontend`. It is not a hardened production deployment.

## Demo workflow

1. Upload a reviewed CSV or Excel sample.
2. Inspect the overview, data quality diagnostics and cleaning preview.
3. Explore automatically generated insights and charts.
4. Ask a supported question in Ask Analyst.
5. Inspect health alerts and evidence.
6. Review source connectivity, history and governance.
7. Export a report where supported.

Example questions (column-dependent):

- How many rows are in the dataset?
- What is the shape of the dataset?
- Which product generated the highest revenue?
- What about the second best?
- What is the total revenue by quarter?

## Dashboard screenshots

<!-- Add actual dashboard captures to docs/screenshots/ at the repository root. Remove the comment markers below when the corresponding images exist. -->

| View | Screenshot to add |
|---|---|
| Overview | `docs/screenshots/overview.png` |
| Ask Analyst | `docs/screenshots/ask-analyst.png` |
| Analysis | `docs/screenshots/analysis.png` |
| Health & Alerts | `docs/screenshots/health-alerts.png` |
| Sources & Fusion | `docs/screenshots/sources-fusion.png` |

<!--
![Overview](docs/screenshots/overview.png)
![Ask Analyst](docs/screenshots/ask-analyst.png)
![Analysis](docs/screenshots/analysis.png)
![Health and Alerts](docs/screenshots/health-alerts.png)
![Sources and Fusion](docs/screenshots/sources-fusion.png)
-->

## Project structure

```text
autonomous-data-analyst/
├── backend/
│   ├── app/                  # API and analytical modules
│   ├── frontend/             # Active dashboard and static assets
│   ├── validation/           # Test scripts and sample datasets
│   ├── requirements.txt
│   └── .env.example
├── docs/                     # Optional documentation and screenshots
├── .gitignore
└── README.md
```

This is a simplified runtime-oriented tree; the repository also contains earlier root-level development folders.

## Testing and validation

Development validation included deterministic aggregations, offline fallback, temporal safeguards, boolean-column handling, HTTP CSV ingestion and dataset metadata queries. The repository contains validation scripts and sample datasets for further testing.

A tested Titanic HTTP CSV example returned 891 rows, 15 columns and 177 missing age values. Generic survival-rate questions remain a known limitation.

## Security and responsible use

- Keep `.env`, API keys, local databases, generated `output/` data and private uploads out of Git.
- Review datasets and screenshots for sensitive information before publishing.
- Use read-only source access where possible.
- Review statistical findings before making business decisions.
- Add authentication, restricted CORS, source-access controls and deployment hardening before exposing the application publicly.

## Limitations and future scope

- Complex or ambiguous natural-language questions may be unsupported.
- Generic rate and percentage intelligence needs further development.
- External AI-assisted queries depend on API availability and configuration.
- Connector coverage, monitoring reliability and large-scale performance require additional end-to-end validation.
- Future improvements include local LLM integration, streaming analytics, advanced anomaly detection and production deployment.

## Author

**Anuj Kumar** — B.Tech Computer Science and Engineering

[GitHub profile](https://github.com/ANUJ2009)

---

<div align="center">

**Built to make data analysis more accessible, transparent and reproducible.**

</div>
