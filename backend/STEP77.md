# Step 77 — Data Hub Connect button navigation fix

The top-level **Connect Data** button now navigates to the existing **External Data Connectors** panel without the later `sourceName.focus()` call overriding the scroll position and jumping to Source Registry.

No existing connector, registry, upload, analysis, or backend behavior was replaced. The existing connector UI and APIs remain the implementation used by the Data Hub.
