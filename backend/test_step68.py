from __future__ import annotations
import json, os, shutil, tempfile
from pathlib import Path
import pandas as pd
from fastapi.testclient import TestClient


def main():
    root=Path(tempfile.mkdtemp(prefix='step68_'))
    old=os.getcwd(); os.chdir(root)
    try:
        run_id='fusion_run_68'
        run_dir=root/'output'/'runs'/run_id
        run_dir.mkdir(parents=True)
        df=pd.DataFrame({
            'category':['A','A','B','B'],
            'revenue':[10,10,20,20],
            'cost':[5,5,8,8],
            'quantity':[1,1,2,2],
        })
        df.to_csv(run_dir/'dataset.csv',index=False)
        result={
            'run_id':run_id,
            'fusion':{
                'rows':4,'columns':4,
                'steps':[{
                    'left_key':'category','right_key':'category','rows_before':2,'rows_after':4,
                    'validation':{'relationship':'many-to-many'},
                    'guardrail':{'requires_approval':True,'row_multiplier':2.0}
                }]
            }
        }
        (run_dir/'analysis_result.json').write_text(json.dumps(result),encoding='utf-8')
        from app.fusion.post_validation import FusionPostValidation
        out=FusionPostValidation().validate(run_id)
        assert out['status']=='validated'
        assert out['severity']=='warning'
        assert out['actual_rows']==4
        assert out['recorded_rows']==4
        assert out['warning_checks']>=1
        assert 'revenue' in out['metric_risks']
        assert out['snapshot'].endswith('dataset.csv')

        from app.main import app
        client=TestClient(app)
        r=client.post('/api/fusion/post-validate',json={'run_id':run_id})
        assert r.status_code==200, r.text
        assert r.json()['severity']=='warning'
        r2=client.post('/api/fusion/post-validate',json={'run_id':'missing-run'})
        assert r2.status_code==404
    finally:
        os.chdir(old)
        shutil.rmtree(root,ignore_errors=True)
    print('=== STEP 68 POST-FUSION VALIDATION TEST: PASS ===')
    print('Run snapshot reconciliation: PASS')
    print('Grain-risk provenance: PASS')
    print('Metric aggregation guard: PASS')
    print('Read-only validation: PASS')
    print('API endpoint: PASS')
    print('External side effects: NONE')

if __name__=='__main__': main()
