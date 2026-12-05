import os, sys, tempfile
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
    reg.create('Users',{'type':'file','path':str(users)})
    reg.create('Posts',{'type':'file','path':str(posts)})
    reg.create('Comments',{'type':'file','path':str(comments)})
    from app.planner.cross_source_autonomous import answer_autonomous_cross_source
    r=answer_autonomous_cross_source('Which company has the most comments?')
    assert r['grounded'] is True
    assert r['autonomous_cross_source']['automatic_routing'] is True
    assert r['cross_source_multi_step']['path_length']==2
    assert r['cross_source_multi_step']['join_quality']['safe'] is True
    assert r['cross_source_multi_step']['join_quality']['inflation_risk'] is False
    assert r['evidence'][0]['activity_count']==5
print('=== STEP 47 JOIN-SAFETY & BUSINESS-GROUNDING TEST: PASS ===')
