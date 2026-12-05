import os, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

with tempfile.TemporaryDirectory() as td:
    root = Path(td)
    out = root / 'output'
    out.mkdir()
    users = root / 'users.csv'
    posts = root / 'posts.csv'
    users.write_text('id,name,company.name\n1,Alice,Acme\n2,Bob,Zenith\n3,Cara,Acme\n', encoding='utf-8')
    posts.write_text('userId,id,title\n1,101,A\n1,102,B\n2,103,C\n1,104,D\n3,105,E\n', encoding='utf-8')
    os.chdir(root)
    from app.registry.source_registry import SourceRegistry
    reg = SourceRegistry(out / 'registry.db')
    reg.create('JSONPlaceholder Users', {'type':'file','path':str(users)})
    reg.create('JSONPlaceholder Posts', {'type':'file','path':str(posts)})
    from app.planner.cross_source_agent import answer_cross_source_question
    result = answer_cross_source_question('Which company has the most posts?')
    assert result['cross_source']['autonomous'] is True
    assert len(result['cross_source']['selected_source_ids']) == 2
    assert result['cross_source']['selected_relationship']['right_key'] == 'userId'
    assert result['evidence'][0]['activity_count'] == 4
    assert result['answer'].startswith('Acme has the most')
print('=== STEP 44 AUTONOMOUS CROSS-SOURCE TEST: PASS ===')
