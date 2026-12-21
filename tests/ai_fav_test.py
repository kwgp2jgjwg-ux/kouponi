import sys, json, types, os, tempfile
sys.path.insert(0,'/home/claude/kouponi-repo/server')
import builtins
tmp=tempfile.mkdtemp()
real_open=builtins.open
def fake(p,*a,**k):
    if isinstance(p,str) and (p.startswith('/var/') ):
        p=os.path.join(tmp,p.replace('/','_'))
    return real_open(p,*a,**k)
builtins.open=fake
import receiver as R
import os as _o
_rep=os.replace
R.os.replace=lambda a,b: _rep(a if a.startswith(tmp) else os.path.join(tmp,a.replace('/','_')), b if b.startswith(tmp) else os.path.join(tmp,b.replace('/','_')))
d='2026-12-22'
dos={'120':{'h':'Α','a':'Β','league':'L','t':'23:59','hs':'x','hh':'x','as':'x','aa':'x','hl':[],'al':[],'h2h':[],'out':{},'doubt':{}},
     '121':{'h':'Γ','a':'Δ','league':'L','t':'23:59','hs':'x','hh':'x','as':'x','aa':'x','hl':[],'al':[],'h2h':[],'out':{},'doubt':{}}}
json.dump(dos,real_open(os.path.join(tmp,f'_var_lib_smartbet_dos_{d}.json'),'w'))
R.ai_budget=lambda: True
R.claude_call=lambda s,t,tool,mt,**kw: ({'play':[{'c':120,'k':'1','pc':74,'why':'καλή φόρμα'},{'c':999,'k':'1','pc':80,'why':'x'}],'trap':[{'c':121,'why':'απουσίες'}],'slip':{'cs':[120,121],'note':'μικρό'}},None)
print(R.ai_fav({'d':d,'cs':['120','121']}))
R.claude_call=lambda *a: (_ for _ in ()).throw(Exception('should be cached'))
print(R.ai_fav({'d':d,'cs':['120','121']})[0])
print(R.ai_fav({'d':d,'peek':1})[0])
# re-ask with new match: AI tries to change 120's pick -> must stay '1'
dos['122']={**dos['121'],'h':'Ε','a':'Ζ'}
json.dump(dos,real_open(os.path.join(tmp,f'_var_lib_smartbet_dos_{d}.json'),'w'))
seen={}
def cc(s,t,tool,mt,**kw):
    seen['t']=t
    return ({'play':[{'c':120,'k':'Over 2.5','pc':66,'why':'άλλη'},{'c':122,'k':'2','pc':70,'why':'νέο'}],'trap':[],'slip':{'cs':[120,122],'note':''}},None)
R.claude_call=cc
r=R.ai_fav({'d':d,'cs':['120','121','122']})[1]['fav']
print([(e['c'],e['k'],e['why']) for e in r['play']]); print('prior in prompt:', 'ήδη δώσει' in seen['t'])
R.aikey=lambda: (_ for _ in ()).throw(Exception('no api call expected'))
print(R.ai_pick({'d':d,'c':'122'}))
