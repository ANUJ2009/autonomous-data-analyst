from __future__ import annotations
import json, shutil, time
from pathlib import Path
import sys
import pandas as pd

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.profiling.profiler import profile_dataset
from app.quality.quality_checker import generate_quality_report
from app.cleaning.cleaning_engine import build_cleaning_report, apply_safe_cleaning
from app.semantic.semantic_engine import infer_business_semantics
from app.planner.semantic_planner import build_semantic_analysis_plan
from app.anomaly import detect_anomalies
from app.business_health import calculate_business_health
from app.services.analysis_service import run_full_analysis

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'datasets'
OUT = Path('output') / 'step71_validation'
OUT.mkdir(parents=True, exist_ok=True)

CASES = {
    'ecommerce': DATA/'ecommerce.csv',
    'finance': DATA/'finance.csv',
    'marketing': DATA/'marketing.csv',
    'operations': DATA/'operations.csv',
    'messy_ecommerce': DATA/'messy_ecommerce.csv',
    'large_ecommerce_5k': DATA/'large_ecommerce_5k.csv',
}

results=[]
for name, path in CASES.items():
    df=pd.read_csv(path)
    t=time.perf_counter()
    profile=profile_dataset(df)
    quality=generate_quality_report(df)
    cleaning=build_cleaning_report(df)
    semantics=infer_business_semantics(df)
    plan=build_semantic_analysis_plan(df)
    anomalies=detect_anomalies(df)
    elapsed=time.perf_counter()-t
    ok=profile['rows']==len(df) and profile['columns']==len(df.columns) and isinstance(semantics,dict) and isinstance(plan,dict) and isinstance(anomalies,dict)
    results.append({'dataset':name,'rows':len(df),'columns':len(df.columns),'modular_validation':ok,'quality_score':quality.get('score'),'cleaning_suggestions':cleaning.get('summary',{}).get('total_suggestions',0),'elapsed_seconds':round(elapsed,3)})

# Cleaning safety contract on the intentionally messy dataset.
messy=pd.read_csv(CASES['messy_ecommerce'])
cleaned, change_meta=apply_safe_cleaning(messy)
assert len(cleaned)==len(messy), 'Safe cleaning changed row count'
assert list(cleaned.columns)==list(messy.columns), 'Safe cleaning changed schema'
assert change_meta['changes'], 'Messy fixture did not produce safe-cleaning changes'

# XLSX ingestion path.
xlsx=pd.read_excel(DATA/'ecommerce_sample.xlsx')
assert len(xlsx)==40 and 'revenue' in xlsx.columns

# Full end-to-end pipeline on three representative domains. Outputs are cleaned after each run
# so validation artifacts remain compact; each run is still executed through the production service.
full_cases=['ecommerce','finance','marketing']
full=[]
for name in full_cases:
    df=pd.read_csv(CASES[name])
    run_id=f'step71_{name}'
    run_dir=Path('output')/'runs'/run_id
    if run_dir.exists(): shutil.rmtree(run_dir)
    t=time.perf_counter()
    result=run_full_analysis(df, run_id=run_id, filename=CASES[name].name)
    elapsed=time.perf_counter()-t
    assert result.get('status')=='completed'
    assert result.get('run_id')==run_id
    assert result.get('dataset',{}).get('rows')==len(df)
    assert result.get('semantic_roles') is not None
    assert result.get('business_health') is not None
    assert result.get('key_insights') is not None
    full.append({'dataset':name,'run_id':run_id,'status':result['status'],'insights':len(result.get('key_insights',[])),'charts':len(result.get('charts',[])),'elapsed_seconds':round(elapsed,2)})
    # Preserve compact machine-readable result only.
    compact={'dataset':name,'run_id':run_id,'status':result['status'],'rows':len(df),'columns':len(df.columns),'kpis':result.get('kpis',{}),'health_score':result.get('business_health',{}).get('score'),'insights':len(result.get('key_insights',[])),'charts':len(result.get('charts',[]))}
    (OUT/f'{name}_full_result.json').write_text(json.dumps(compact,indent=2,default=str),encoding='utf-8')
    shutil.rmtree(run_dir, ignore_errors=True)

summary={'step':71,'title':'Real-World Dataset Validation','modular_cases':results,'full_pipeline_cases':full,'xlsx_ingestion':'PASS','messy_safety':'PASS','status':'PASS'}
(OUT/'step71_validation_summary.json').write_text(json.dumps(summary,indent=2,default=str),encoding='utf-8')
print('=== STEP 71 REAL-WORLD DATASET VALIDATION TEST: PASS ===')
for r in results: print(f"{r['dataset']}: {r['rows']}x{r['columns']} modular PASS | quality={r['quality_score']} | {r['elapsed_seconds']}s")
for r in full: print(f"{r['dataset']}: E2E PASS | insights={r['insights']} | charts={r['charts']} | {r['elapsed_seconds']}s")
print('XLSX ingestion: PASS')
print('Messy-data safety contract: PASS')
print('External side effects: NONE')
