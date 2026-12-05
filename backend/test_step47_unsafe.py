import os, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
with tempfile.TemporaryDirectory() as td:
    root=Path(td); out=root/'output'; out.mkdir(); os.chdir(root)
    users=root/'users.csv'; posts=root/'posts.csv'; comments=root/'comments.csv'
    users.write_text('id,name\n1,Alice\n2,Bob\n',encoding='utf-8')
    posts.write_text('userId,id\n1,101\n1,102\n2,103\n',encoding='utf-8')
    comments.write_text('postId,id\n101,201\n101,202\n102,203\n103,204\n',encoding='utf-8')
    # Corrupt the middle relationship so both sides of a detected key are non-unique.
    posts.write_text('userId,id\n1,101\n1,101\n2,103\n',encoding='utf-8')
    from app.registry.source_registry import SourceRegistry
    reg=SourceRegistry(out/'registry.db')
    reg.create('Users',{'type':'file','path':str(users)})
    reg.create('Posts',{'type':'file','path':str(posts)})
    reg.create('Comments',{'type':'file','path':str(comments)})
    from app.planner.cross_source_multi_step import answer_cross_source_multi_step
    try:
        answer_cross_source_multi_step('Which user has the most comments?')
    except ValueError as e:
        assert 'many-to-many' in str(e).lower()
    else:
        raise AssertionError('Unsafe many-to-many join was not blocked')
print('=== STEP 47 MANY-TO-MANY GUARDRAIL TEST: PASS ===')
