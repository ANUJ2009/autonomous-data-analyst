from pathlib import Path
import shutil, tempfile, pandas as pd

from app.services.analysis_service import run_full_analysis
from app.monitoring.monitor_service import MonitoringService
from app.incidents.incident_service import IncidentService
from app.incidents.incident_evidence import IncidentEvidenceService

root=Path(tempfile.mkdtemp(prefix='step53_'))
try:
    # Run analysis artifacts are intentionally written to the app working directory;
    # use the real sample data so the enrichment path matches production.
    df=pd.read_csv('data/sample_sales.csv')
    r=run_full_analysis(df, run_id='step53base', filename='sample_sales.csv')
    assert r['status']=='completed'
    ms=MonitoringService()
    # Create a lightweight monitoring job baseline pointing at this completed run.
    import sqlite3
    with sqlite3.connect('output/registry.db') as c:
        c.execute("INSERT OR REPLACE INTO monitor_jobs(job_id,name,source_path,interval_seconds,enabled,last_run_id,last_checked_at,last_status) VALUES(?,?,?,?,1,?,CURRENT_TIMESTAMP,'baseline')", ('step53job','Step 53 Test',str(Path('data/sample_sales.csv').resolve()),60,'step53base'))
    # Create a synthetic incident from a notification using the same DB, then enrich it.
    from app.notifications import NotificationService
    ns=NotificationService(); n=ns.create(job_id='step53job', event_id='step53evt', severity='warning', title='Dataset changed', message='revenue changed by 12.5% since the previous run.', notification_type='data_change', evidence={'changed_metrics':[{'metric':'revenue','label':'Revenue','previous':100,'current':112.5,'delta':12.5,'percent_change':12.5}]})
    incs=IncidentService(); incs.sync(); inc=incs.list(limit=50)[0]
    enriched=IncidentEvidenceService().enrich(inc['incident_id'])
    assert enriched and 'evidence' in enriched
    ctx=enriched['evidence'].get('incident_context',{})
    assert ctx.get('run_id') == 'step53base'
    assert ctx.get('changed_metrics')
    assert 'guardrail' in ctx
    print('=== STEP 53 INCIDENT EVIDENCE TEST: PASS ===')
    print('Run evidence attached:', ctx['run_id'])
    print('Changed metrics:', len(ctx['changed_metrics']))
    print('Root-cause evidence available:', bool(ctx.get('root_cause_investigation')))
    print('Recommendations:', len(ctx.get('recommendations',[])))
finally:
    pass
