import os, sys, json, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

with tempfile.TemporaryDirectory() as td:
    root=Path(td); out=root/'output'; out.mkdir(); os.chdir(root)
    users=root/'users.csv'; posts=root/'posts.csv'; comments=root/'comments.csv'
    users.write_text('id,name,company.name\n1,Alice,Acme\n2,Bob,Zenith\n3,Cara,Acme\n',encoding='utf-8')
    posts.write_text('userId,id,title\n1,101,A\n1,102,B\n2,103,C\n1,104,D\n3,105,E\n',encoding='utf-8')
    comments.write_text('postId,id,body\n101,201,c1\n101,202,c2\n102,203,c3\n104,204,c4\n105,205,c5\n',encoding='utf-8')
    from app.registry.source_registry import SourceRegistry
    reg=SourceRegistry(out/'registry.db')
    ids=[]
    for name,path in [('Users',users),('Posts',posts),('Comments',comments)]:
        ids.append(reg.create(name,{'type':'file','path':str(path)})['source_id'])
    run='base123456'
    rdir=out/'runs'/run; rdir.mkdir(parents=True)
    (rdir/'analysis_result.json').write_text(json.dumps({'run_id':run,'dataset':{'rows':10},'kpis':{'revenue':700000,'profit':175000,'margin_pct':25},'business_health':{'score':96.2},'key_insights':[{'title':'Revenue growth','message':'Revenue increased','severity':'positive'}]}),encoding='utf-8')
    from app.cross_source_insights import build_unified_cross_source_insight
    result=build_unified_cross_source_insight('Which company has the most comments?', ids, run)
    assert result['grounded'] is True
    u=result['unified_business_insight']
    assert u['enabled'] is True
    assert u['business_context']['kpis']['revenue']==700000
    assert u['business_context']['business_health']['score']==96.2
    assert 'Acme' in result['answer'] or 'Acme' in u['cross_source_answer']
print('=== STEP 48 UNIFIED CROSS-SOURCE BUSINESS INSIGHT TEST: PASS ===')
