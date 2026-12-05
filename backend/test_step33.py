import pandas as pd
import tempfile
import app.agent_nl as agent

users=pd.DataFrame({'id':[1,2,3],'name':['Asha','Bharat','Chitra']})
posts=pd.DataFrame({'userId':[1,1,1,2,3],'id':[1,2,3,4,5]})
agent.answer_entity_question=lambda q, source_ids, run_id, root: {'intent':'entity_ranking','answer':'Asha has the most posts.','grounded':True,'evidence':[{'name':'Asha','activity_count':3}]}
r=agent.answer_agent_question(pd.DataFrame(), 'Which users created the most posts?', source_ids=['u','p'])
assert r['agent']['intent']=='entity' and r['evidence'][0]['name']=='Asha'
with tempfile.TemporaryDirectory() as td:
    df=pd.DataFrame({'category':['A','B','A'],'revenue':[100,50,80]})
    r=agent.answer_agent_question(df,'Which category has the highest revenue?',None,td)
    assert r['agent']['intent']=='ranking' and r['evidence']['leader']=='A'
    r=agent.answer_agent_question(df,'What is the total revenue?',None,td)
    assert r['agent']['intent']=='aggregate' and r['evidence']['value']==230
print('=== STEP 33 NATURAL-LANGUAGE AGENT TEST: PASS ===')
print('Intent routing: PASS')
print('Entity delegation: PASS')
print('Dataset analytics delegation: PASS')
