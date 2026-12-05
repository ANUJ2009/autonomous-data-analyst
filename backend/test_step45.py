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
    a=reg.create('Users',{'type':'file','path':str(users)})
    b=reg.create('Posts',{'type':'file','path':str(posts)})
    c=reg.create('Comments',{'type':'file','path':str(comments)})
    from app.planner.cross_source_multi_step import answer_cross_source_multi_step
    r=answer_cross_source_multi_step('Which company has the most comments?')
    assert r['grounded'] is True
    x=r['cross_source_multi_step']
    assert x['path_length']==2
    assert len(x['join_steps'])==2
    assert x['rows_after_joins']==5
    assert r['evidence'][0]['activity_count']==5
    assert 'Acme has the most comments' in r['answer']
print('=== STEP 45 AUTONOMOUS CROSS-SOURCE MULTI-STEP TEST: PASS ===')
