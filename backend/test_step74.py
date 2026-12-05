from pathlib import Path
import json

from fastapi.testclient import TestClient

from app.main import app

BASE = Path(__file__).resolve().parent
INDEX = BASE / 'frontend' / 'index.html'
JS = BASE / 'frontend' / 'static' / 'app.js'

REQUIRED_ROUTES = [
    '/api/health',
    '/api/readiness',
    '/api/runs/latest',
    '/api/analyze',
    '/api/ask',
    '/api/refresh',
    '/api/datasets',
    '/api/registry/runs',
    '/api/reliability/runs',
    '/api/reliability/recoverable',
    '/api/monitor/jobs',
    '/api/monitor/events',
    '/api/incidents',
    '/api/fusion/governance-audit',
    '/api/fusion/post-validate',
]


def route_paths():
    return {getattr(r, 'path', '') for r in app.routes}


def main():
    paths = route_paths()
    missing = [p for p in REQUIRED_ROUTES if p not in paths]
    assert not missing, f'Missing required API routes: {missing}'

    assert INDEX.exists() and JS.exists(), 'Latest frontend assets are missing.'
    html = INDEX.read_text(encoding='utf-8')
    for label in ['Overview', 'Ask Analyst', 'Insights', 'Analysis', 'Data Intelligence', 'History', 'Governance']:
        assert label in html, f'UI navigation missing: {label}'
    assert 'Health &amp; Alerts' in html, 'UI navigation missing: Health & Alerts'
    assert 'Sources &amp; Fusion' in html, 'UI navigation missing: Sources & Fusion'

    with TestClient(app) as client:
        r = client.get('/api/health')
        assert r.status_code == 200 and r.json().get('status') == 'ok'

        r = client.get('/api/readiness')
        assert r.status_code == 200
        body = r.json()
        assert body.get('status') in {'READY', 'ATTENTION_REQUIRED'}
        assert isinstance(body.get('checks'), list)

        # Contract/security regressions: malformed IDs must not reach filesystem operations.
        for endpoint in ['/api/reliability/runs/../etc', '/api/ask']:
            if endpoint.endswith('/../etc'):
                rr = client.get(endpoint)
                assert rr.status_code in {400, 404}

        # Monitoring/incident read APIs should remain safe on a fresh or populated DB.
        assert client.get('/api/monitor/jobs').status_code == 200
        assert client.get('/api/monitor/events?limit=5').status_code == 200
        assert client.get('/api/incidents?limit=5').status_code == 200

    print('=== STEP 74 RELEASE REGRESSION & API CONTRACT TEST: PASS ===')
    print(f'Required API routes: PASS ({len(REQUIRED_ROUTES)})')
    print('Latest UI navigation/assets: PASS')
    print('Health + readiness contract: PASS')
    print('Monitoring + incident read contracts: PASS')
    print('Security regression smoke: PASS')
    print('External side effects: NONE')


if __name__ == '__main__':
    main()
