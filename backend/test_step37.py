from pathlib import Path
import tempfile
import pandas as pd
from app.agent_memory import AgentMemory

with tempfile.TemporaryDirectory() as td:
    mem=AgentMemory(Path(td))
    mem.append('Why did revenue increase?', {'intent':'root_cause','answer':'Revenue increased 15%.','grounded':True,'evidence':{'metric':'revenue'}})
    mem.append('What about Phone?', {'intent':'comparison','answer':'Phone contributed most.','grounded':True,'evidence':{'segment':'Phone'}})
    assert len(mem.load()) == 2
    ctx=mem.context(1)
    assert ctx[0]['question'] == 'What about Phone?'
print('=== STEP 37 AGENT MEMORY TEST: PASS ===')
print('Persistent JSONL memory: PASS')
print('Context retrieval: PASS')
