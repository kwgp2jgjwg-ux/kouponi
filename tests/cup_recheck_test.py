import sys, json, os, builtins
sys.path.insert(0,'/home/claude/kouponi-repo/server')
T='/tmp/ct/fs/'; os.makedirs(T,exist_ok=True)
ro=builtins.open
m=lambda p: T+p.replace('/','_') if isinstance(p,str) and p.startswith('/var/') else p
builtins.open=lambda p,*a,**k: ro(m(p),*a,**k)
_r=os.replace; os.replace=lambda a,b:_r(m(a),m(b))
import receiver as R
from datetime import timedelta
d=(R.ath_now().date()+timedelta(days=1)).isoformat()
json.dump({'132':{'h':'Ίντερ','a':'Λάτσιο','t':'23:59','league':'ITALY: Super Cup','cup':1,'hs':'','as':'','hh':'','aa':'','hl':[],'al':[],'h2h':[],'out':{},'doubt':{}}},open(f'/var/lib/smartbet/dos_{d}.json','w'))
seq=[]
def fake(sysm,txt,tool,mt,search=0):
    seq.append(tool['name'])
    if tool['name']=='kypello':
        n=seq.count('kypello')
        f='final' if n!=2 else 'single'   # 2η αναζήτηση διαφωνεί -> 3η αποφασίζει
        return {'matches':[{'c':'132','phase':'Τελικός','fmt':f,'draw':'et_pens','confirmed':True}]},None
    return {'k':'Over 2.5','pc':60,'why':'x','fmt':'Ημιτελικός','fmtok':False,'crit':{}},None
R.claude_call=fake; R.aikey=lambda:'k'
R.cup_scan(); print(seq, R.cupinfo_get(d,'132')['txt'])
print(R.ai_pick({'d':d,'c':'132'})[1]['ai'].get('fmtwarn'), R.cupinfo_get(d,'132'))
