from pathlib import Path
import pandas as pd
import tempfile
from app.entity.entity_qa import answer_entity_question

with tempfile.TemporaryDirectory() as td:
    # Test the reasoning layer directly with a temporary registry-independent monkeypatch.
    import app.entity.entity_qa as qa
    users = pd.DataFrame({"id":[1,2,3],"name":["Asha","Bharat","Chitra"],"address.city":["Delhi","Pune","Delhi"],"company.name":["Acme","Beta","Acme"]})
    posts = pd.DataFrame({"userId":[1,1,1,2,2,3],"id":[1,2,3,4,5,6],"title":["a"]*6})
    qa._load_sources=lambda source_ids=None: ({"u":users,"p":posts},{"u":"JSONPlaceholder Users","p":"JSONPlaceholder Posts"})
    qa.EntityModelService.build_model=lambda self, source_ids=None: {"relationships":[{"left_source_id":"p","right_source_id":"u","left_key":"userId","right_key":"id","confidence":0.95,"relationship":"many-to-one","direction":"left_to_right"}]}
    r=answer_entity_question("Which users created the most posts?", ["u","p"])
    assert r["intent"]=="entity_ranking" and r["evidence"][0]["name"]=="Asha" and r["evidence"][0]["activity_count"]==3
    r2=answer_entity_question("Which users have more than 2 posts?", ["u","p"])
    assert r2["intent"]=="entity_threshold" and r2["evidence"][0]["name"]=="Asha"
    r3=answer_entity_question("Which company has the most posts?", ["u","p"])
    assert r3["evidence"][0]["company.name"]=="Acme" and r3["evidence"][0]["activity_count"]==4
print("=== STEP 32 ENTITY-AWARE QA TEST: PASS ===")
print("Relationship-aware ranking: PASS")
print("Threshold filtering: PASS")
print("Parent dimension reasoning: PASS")
