# Step 78 — Multi-page animated UI shell

## Scope
- Replaces the horizontal anchor navigation with a responsive sidebar navigation.
- Splits the existing dashboard workspace into Overview, Ask Analyst, Insights, Analysis, Health & Alerts, Data Intelligence, Sources & Fusion, History, and Governance pages.
- Adds subtle page/card entrance animations, active navigation states, responsive mobile horizontal navigation, and reduced-motion support.
- Preserves existing section IDs, form IDs, buttons, API endpoints, and analysis handlers. Existing sections are moved into page containers at runtime; their contents and IDs are retained.
- The Data Hub Connect Data action routes users to Sources & Fusion.
- After an analysis completes, the UI routes to the Analysis page.

## Run
Use the same backend startup command as previous steps:

```powershell
cd E:\autonomous-data-analyst-step1\backend
.\venv\Scripts\Activate.ps1
uvicorn app.main:app --reload
```

Hard refresh the browser with `Ctrl + F5` after replacing the project files.

## Validation
- JavaScript syntax validation: `node --check frontend/static/app.js`
- JavaScript syntax validation: `node --check frontend/static/ui-shell.js`
- Backend/API behavior is unchanged by this UI-only step.
- Sources & Fusion, Data Intelligence, and Governance pages remain accessible before the first analysis so users can register/connect sources and build source intelligence without first uploading a file.
