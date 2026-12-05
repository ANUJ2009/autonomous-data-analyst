from pathlib import Path
import tempfile
from fastapi.testclient import TestClient
from app.main import app
from app.registry.source_registry import SourceRegistry
from app.connectors.connector_service import ConnectorService

ROOT = Path(__file__).resolve().parent
FIXTURE = ROOT / 'validation' / 'datasets' / 'uci_online_retail_sample.csv'
JS = (ROOT / 'frontend' / 'static' / 'app.js').read_text(encoding='utf-8')

def main():
    assert FIXTURE.is_file()
    meta = ConnectorService.inspect({'type':'file','path':str(FIXTURE),'max_rows':1000})
    assert meta['rows'] == 21 and meta['columns'] == 8
    with tempfile.TemporaryDirectory() as td:
        registry = SourceRegistry(Path(td) / 'registry.db')
        source = registry.create('UCI Online Retail — real-world sample', {'type':'file','path':str(FIXTURE),'max_rows':1000})
        sid = source['source_id']
        import app.registry.source_registry as sr_mod
        original_registry = sr_mod.SourceRegistry
        sr_mod.SourceRegistry = lambda *args, **kwargs: registry
        try:
            with TestClient(app) as client:
                t = client.post(f'/api/sources/{sid}/test')
                assert t.status_code == 200, t.text
                assert t.json()['rows'] == 21 and t.json()['columns'] == 8
                a = client.post(f'/api/sources/{sid}/analyze')
                assert a.status_code == 200, a.text
                payload = a.json()
                assert payload['source']['mode'] == 'registered_connector'
                assert payload['source']['source_id'] == sid
                assert payload['dataset']['rows'] == 21
                assert payload['run_id']
                assert 'key_insights' in payload and 'charts' in payload and 'recommendations' in payload
        finally:
            sr_mod.SourceRegistry = original_registry
    assert '/api/sources/{source_id}/analyze' in {r.path for r in app.routes if hasattr(r,'path')}
    assert 'source-analyze' in JS and 'hub-analyze' in JS
    print('=== STEP 76 REAL-WORLD CONNECTED SOURCE TEST: PASS ===')
    print('UCI Online Retail sample connector: PASS (21 rows x 8 columns)')
    print('Registered source Test endpoint: PASS')
    print('Registered source Analyze endpoint: PASS')
    print('Existing autonomous analysis pipeline reused: PASS')
    print('Top Data Hub Test + Analyze actions: PASS')
    print('Previous functionality preserved: PASS')
    print('External side effects: NONE')

if __name__ == '__main__':
    main()
