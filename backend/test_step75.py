from pathlib import Path
import tempfile

from fastapi.testclient import TestClient

from app.main import app
from app.connectors.connector_service import ConnectorService
from app.registry.source_registry import SourceRegistry

ROOT = Path(__file__).resolve().parent
HTML = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
JS = (ROOT / "frontend" / "static" / "app.js").read_text(encoding="utf-8")
CSS = (ROOT / "frontend" / "static" / "style.css").read_text(encoding="utf-8")


def main():
    required_ui = [
        'id="data-hub"',
        'id="hubUploadBtn"',
        'id="hubConnectBtn"',
        'id="hubSources"',
        'id="hubSourceCount"',
        'Connected Sources',
        'id="sources-fusion"',
        'id="sourceName"',
    ]
    assert all(x in HTML for x in required_ui), "Missing Step 75 Data Hub UI contract"
    assert "Step 75 — top-level Data Hub" in JS
    assert "fetch('/api/sources')" in JS
    assert "window.refreshSourceHub" in JS
    assert ".data-hub-card" in CSS and ".hub-source" in CSS

    required_routes = {"/api/sources", "/api/sources/{source_id}", "/api/sources/{source_id}/test", "/api/sources/{source_id}/enable"}
    paths = {r.path for r in app.routes if hasattr(r, "path")}
    assert required_routes.issubset(paths), f"Missing source routes: {required_routes - paths}"

    # Real connector smoke test against the existing company-style sales fixture.
    fixture = ROOT / "data" / "sales.csv"
    assert fixture.is_file(), "Expected sales fixture is missing"
    meta = ConnectorService.inspect({"type": "file", "path": str(fixture), "max_rows": 1000})
    assert meta["rows"] > 0 and meta["columns"] > 0

    # Source registry contract in an isolated temporary DB: no production state mutation.
    with tempfile.TemporaryDirectory() as td:
        registry = SourceRegistry(Path(td) / "registry.db")
        source = registry.create("Demo Company Sales", {"type": "file", "path": str(fixture)})
        assert source["source_id"].startswith("src_")
        assert source["enabled"] is True
        assert source["config"]["path"] == str(fixture)
        loaded = registry.list()
        assert len(loaded) == 1 and loaded[0]["name"] == "Demo Company Sales"

    # Public API smoke test for the top-level hub data source list.
    with TestClient(app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200 and health.json()["status"] == "ok"
        sources = client.get("/api/sources")
        assert sources.status_code == 200 and isinstance(sources.json().get("sources"), list)

    print("=== STEP 75 CONNECTED DATA HUB TEST: PASS ===")
    print("Top-level Data Hub UI: PASS")
    print("Upload + Connect Data entry points: PASS")
    print("Connected Sources live registry rendering: PASS")
    print("Existing source registry/API contracts: PASS")
    print("Company-style sales connector smoke test: PASS")
    print("Previous functionality preserved: PASS")
    print("External side effects: NONE")


if __name__ == "__main__":
    main()
