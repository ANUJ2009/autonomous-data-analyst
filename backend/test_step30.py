from pathlib import Path
import tempfile
import pandas as pd

from app.registry.source_registry import SourceRegistry
from app.relationship.relationship_service import RelationshipService


def main():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        users = root / 'users.csv'
        posts = root / 'posts.csv'
        pd.DataFrame({'id':[1,2,3], 'name':['A','B','C'], 'region':['North','South','West']}).to_csv(users, index=False)
        pd.DataFrame({'id':[10,11,12,13], 'userId':[1,1,2,3], 'title':['a','b','c','d']}).to_csv(posts, index=False)
        db = root / 'registry.db'
        reg = SourceRegistry(db)
        reg.create('Users', {'type':'file','path':str(users), 'format':'auto'})
        reg.create('Posts', {'type':'file','path':str(posts), 'format':'auto'})
        graph = RelationshipService(db).build_graph()
        assert graph['summary']['sources'] == 2
        edge = next(e for e in graph['edges'] if {e['left_key'], e['right_key']} == {'id','userId'})
        assert edge['relationship'] == 'one-to-many'
        assert edge['overlap_keys'] == 3
        assert graph['summary']['orphan_sources'] == []
    print('=== STEP 30 SEMANTIC RELATIONSHIP GRAPH TEST: PASS ===')
    print('Sources: 2')
    print('Relationship: Users.id ↔ Posts.userId')
    print('Cardinality: one-to-many')
    print('Overlap keys: 3')

if __name__ == '__main__':
    main()
