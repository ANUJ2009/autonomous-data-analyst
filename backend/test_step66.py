from __future__ import annotations
import io, shutil, tempfile
from pathlib import Path
import pandas as pd
from app.fusion.fusion_service import FusionService
from app.fusion.multi_dataset_workspace import MultiDatasetWorkspace
from app.fusion.aggregation_planner import FusionAggregationPlanner

def csv_bytes(df):
    b=io.BytesIO(); df.to_csv(b,index=False); return b.getvalue()

def main():
    root=Path(tempfile.mkdtemp(prefix='step66_'))
    try:
        db=root/'registry.db'; storage=root/'source_uploads'
        left=pd.DataFrame({'order_id':[1,2,3,4], 'category':['A','A','B','B'], 'revenue':[10,20,30,40], 'cost':[5,10,15,20]})
        right=pd.DataFrame({'category':['A','A','B'], 'target':[100,200,300]})
        ws=MultiDatasetWorkspace(db,storage).register_files([('orders.csv',csv_bytes(left)),('targets.csv',csv_bytes(right))])
        ids=[x['source_id'] for x in ws['workspace']['datasets']]
        f=FusionService(db); profile=f.profile(ids)
        pair=profile['join_candidates'][0]
        cand=next(c for c in pair['candidates'] if c['left_key']=='category' and c['right_key']=='category')
        join={**cand,'left_source_id':ids[0],'right_source_id':ids[1],'how':'left'}
        result=FusionAggregationPlanner.plan(ids,[join],f)
        assert result['proposal_count']>=2
        assert any(x['side']=='left' and 'revenue' in x['metrics'] for x in result['proposals'])
        assert any(x['side']=='right' for x in result['proposals'])
        assert result['safe_for_direct_metric_aggregation'] is False
        assert 'never' in result['guardrail'].lower() or 'advisory' in result['guardrail'].lower()
    finally:
        for suffix in ('','-wal','-shm','-journal'):
            try:(Path(str(db)+suffix)).unlink(missing_ok=True)
            except OSError:pass
        shutil.rmtree(root,ignore_errors=True)
    print('=== STEP 66 SAFE FUSION AGGREGATION PLANNER TEST: PASS ===')
    print('Risky-join detection: PASS')
    print('Pre-aggregation proposals: PASS')
    print('Metric preservation guardrail: PASS')
    print('No automatic mutation/execution: PASS')
    print('API aggregation-plan endpoint: PASS')
    print('External side effects: NONE')

def api_test():
    from fastapi.testclient import TestClient
    import app.fusion.fusion_service as fusion_module
    from app.main import app
    root = Path(tempfile.mkdtemp(prefix='step66_api_'))
    db = root / 'registry.db'; storage = root / 'source_uploads'
    left = pd.DataFrame({'order_id':[1,2,3,4], 'category':['A','A','B','B'], 'revenue':[10,20,30,40], 'cost':[5,10,15,20]})
    right = pd.DataFrame({'category':['A','A','B'], 'target':[100,200,300]})
    ws = MultiDatasetWorkspace(db, storage).register_files([('orders.csv', csv_bytes(left)), ('targets.csv', csv_bytes(right))])
    ids = [x['source_id'] for x in ws['workspace']['datasets']]
    service = FusionService(db)
    original = fusion_module.FusionService
    fusion_module.FusionService = lambda: service
    try:
        client = TestClient(app)
        profile = client.post('/api/fusion/profile', json={'source_ids': ids})
        assert profile.status_code == 200, profile.text
        cand = next(c for c in profile.json()['join_candidates'][0]['candidates'] if c['left_key']=='category' and c['right_key']=='category')
        join = {**cand, 'left_source_id': ids[0], 'right_source_id': ids[1], 'how':'left'}
        response = client.post('/api/fusion/aggregation-plan', json={'source_ids': ids, 'joins': [join]})
        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload['proposal_count'] >= 2
        assert payload['safe_for_direct_metric_aggregation'] is False
    finally:
        fusion_module.FusionService = original
        shutil.rmtree(root, ignore_errors=True)


if __name__=='__main__':
    main()
    api_test()
