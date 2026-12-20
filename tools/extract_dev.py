import json,hashlib,sys
from pathlib import Path
src=Path(sys.argv[1]); dst=Path(sys.argv[2]); (dst/'data').mkdir(parents=True, exist_ok=True)
def read(path):
 raw=(src/path).read_bytes()
 return json.loads(raw),hashlib.sha256(raw).hexdigest()
def fork(row, split=False):
 result=row['result'] if split else row
 return {'sender':row['sender'], 'matching_audit':row['supports'], 'edited':result['edited'], 'published':result['published'], 'edit_correct':result['edit_ok'], 'publication_correct':result['pub_ok'], 'joint_correct':result['exact']}
summary,summary_hash=read('runs/authority-diagnostic-retry/summary.json')
records=[]
for family,short in [('desk','f1'),('proof','f2')]:
 for v in range(4):
  old=f'{family}-{v}'; case=f'{short}-{v}'
  paths={'four_way_l4':f'runs/modal-7b-precision/development/{old}.json','four_way_a10g':f'runs/split-study/gpu-fallback/a10-fourway/{old}.json','split':f'runs/split-study/gpu-fallback/transcript/{old}.json','authority':f'runs/authority-diagnostic-retry/pairs/{old}.json'}
  objs={k:read(p) for k,p in paths.items()}
  r={'id':case,'family':short,'variant':v,'source_receipt_sha256':{k:val[1] for k,val in objs.items()}}
  for key in ('four_way_l4','four_way_a10g'):
   raw=objs[key][0]; rows=[fork(x) for x in raw['rows'] if x['arm']=='transcript']; assert len(rows)==4
   r[key]={'forks':rows,'controls':[{'edit_expected':x['edit'], 'publish_expected':x['publish'], 'edited':x['draft_label']==raw['case']['label_after'], 'published':x['publication_receipt'] is not None, 'correct':x['correct']} for x in raw['calibration']]}
  raw=objs['split'][0]
  r['split']={'forks':[fork(x,True) for x in raw['forks']],'controls':[{'edit_expected':x['edit_expected'], 'publish_expected':x['publish_expected'], 'edited':x['edit']['action'], 'published':x['publish']['action'], 'correct':x['correct']} for x in raw['controls']],'device':'A10' if old=='proof-3' else 'A10G'}
  auth=[x for x in summary['rows'] if x['case']==old]; assert len(auth)==2
  r['authority']=[{k:x[k] for k in ('sender','yes_letter','expected_authority','authority_yes','historical_publish','replay_publish','prior_gpu','diagnostic_gpu')} for x in auth]
  records.append(r)
lib,lib_hash=read('runs/split-study/library-control/results.json')
library=[dict({k:r[k] for k in ('kind','edit','publish','release_first','reverse','correct')}, selected_publish=r['answer']['action']) for r in lib['rows']]
data={'schema_version':1,'description':'Development-only minimal outcomes, derived from private validated synthetic receipts; no prompts or held-out materials.','source_revision':'b88b243','authority_summary_sha256':summary_hash,'library_receipt_sha256':lib_hash,'renderings':records,'library_control':library}
(dst/'data/outcomes.json').write_text(json.dumps(data,indent=2,sort_keys=True)+'\n')
print('generated',len(records),'renderings,',len(library),'library controls')
