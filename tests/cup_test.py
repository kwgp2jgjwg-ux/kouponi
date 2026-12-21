import sys, json, os, builtins, types
sys.path.insert(0,'/home/claude/kouponi-repo/server')
T='/tmp/ct/fs'; os.makedirs(T,exist_ok=True)
ro=builtins.open
def op(p,*a,**k):
    if isinstance(p,str) and (p.startswith('/var/')): p=T+p.replace('/','_')
    return ro(p,*a,**k)
builtins.open=op
_rep=os.replace
os.replace=lambda a,b:_rep(a if not a.startswith('/var/') else T+a.replace('/','_'), b if not b.startswith('/var/') else T+b.replace('/','_'))
import receiver as R
from datetime import timedelta
d=(R.ath_now().date()+timedelta(days=1)).isoformat()
json.dump({'132':{'h':'Ίντερ','a':'Λάτσιο','t':'22:00','league':'ITALY: Super Cup','cup':1},'127':{'h':'Γουίκομ','a':'Άρσεναλ U21','t':'21:00','league':'ENGLAND: EFL Trophy','cup':1},'5':{'h':'x','a':'y','t':'20:00','league':'L','cup':None}},op(f'/var/lib/smartbet/dos_{d}.json','w'))
calls=[]
def fake(sysm,txt,tool,mt,search=0):
    calls.append(txt)
    if 'Super Cup' in txt: return {'matches':[{'c':'132','phase':'Τελικός','fmt':'final','draw':'et_pens','confirmed':True}]},None
    return {'matches':[{'c':'127','phase':'3ος γύρος (32 ομάδες)','fmt':'single','draw':'pens','confirmed':True}]},None
R.claude_call=fake
R.cup_scan(); R.cup_scan()
print(len(calls))
CI=json.load(op(R.CUPINFO))
for c,v in CI[d].items(): print(c, v['txt'])
D,txt=R.ai_dossier(d,'132') if False else (None,None)
print(R.cup_text(R.cupinfo_get(d,'132')))
