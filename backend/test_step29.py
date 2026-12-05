import os, tempfile
from pathlib import Path
import pandas as pd

os.environ.setdefault('LLM_PROVIDER','mock')

from app.registry.source_registry import SourceRegistry
from app.fusion.fusion_service import FusionService

with tempfile.TemporaryDirectory() as td:
    root=Path(td); db=root/'registry.db'
    users=root/'users.csv'; posts=root/'posts.csv'
    pd.DataFrame({'id':[1,2,3], 'name':['A','B','C'], 'region':['N','S','W']}).to_csv(users,index=False)
    pd.DataFrame({'id':[101,102,103,104], 'userId':[1,1,2,99], 'title':['p1','p2','p3','p4'], 'score':[10,20,30,40]}).to_csv(posts,index=False)
    reg=SourceRegistry(db)
    u=reg.create('Users',{'type':'file','path':str(users)})
    p=reg.create('Posts',{'type':'file','path':str(posts)})
    svc=FusionService(db)
    prof=svc.profile([u['source_id'],p['source_id']])
    candidates=[c for pair in prof['join_candidates'] for c in pair['candidates']]
    assert any(c['left_key']=='id' and c['right_key']=='userId' for c in candidates), candidates
    preview=svc.preview([u['source_id'],p['source_id']],[{
        'left_source_id':u['source_id'],'right_source_id':p['source_id'],
        'left_key':'id','right_key':'userId','how':'left'}])
    assert preview['rows']==4, preview
    assert preview['steps'][0]['validation']['relationship']=='one-to-many', preview
    assert preview['steps'][0]['validation']['unmatched_left_keys']==1, preview
    analysis=svc.analyze([u['source_id'],p['source_id']],[{
        'left_source_id':u['source_id'],'right_source_id':p['source_id'],
        'left_key':'id','right_key':'userId','how':'left'}],'users_posts_fused.csv')
    assert analysis['fusion']['rows']==4
    assert analysis['fusion']['steps'][0]['validation']['unmatched_left_keys']==1
    assert analysis['run_id']

print('=== STEP 29 MULTI-SOURCE FUSION TEST: PASS ===')
print('Join discovery: PASS')
print('Join validation/cardinality: PASS')
print('Unmatched-key detection: PASS')
print('Fused autonomous analysis: PASS')
