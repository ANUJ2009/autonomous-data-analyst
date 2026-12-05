import sqlite3
import tempfile
from pathlib import Path
import pandas as pd
from app.entity.entity_service import EntityModelService


def main():
    with tempfile.TemporaryDirectory() as td:
        db = str(Path(td) / 'registry.db')
        # Use source registry directly with local CSV configs.
        from app.registry.source_registry import SourceRegistry
        users = Path(td) / 'users.csv'; posts = Path(td) / 'posts.csv'
        pd.DataFrame({'id':[1,2,3], 'name':['A','B','C']}).to_csv(users, index=False)
        pd.DataFrame({'userId':[1,1,2,3], 'id':[10,11,12,13], 'title':['a','b','c','d']}).to_csv(posts, index=False)
        reg=SourceRegistry(db)
        u=reg.create('Users', {'type':'file','path':str(users),'format':'csv'})
        p=reg.create('Posts', {'type':'file','path':str(posts),'format':'csv'})
        out=EntityModelService(db).build_model([u['source_id'],p['source_id']])
        rel=out['relationships']
        assert any(r['left_key']=='userId' and r['right_key']=='id' for r in rel) or any(r['left_key']=='id' and r['right_key']=='userId' for r in rel)
        assert not any(r['left_key']=='id' and r['right_key']=='id' for r in rel)
        assert out['summary']['entities']==2
        print('=== STEP 31 ENTITY MODEL TEST: PASS ===')
        print('Entities:', out['summary']['entities'])
        print('Relationships:', out['summary']['relationships'])
        print('Generic id-id rejected: PASS')

if __name__ == '__main__': main()
