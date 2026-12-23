"""Generate a compact design brief and expand it to individually addressable plots."""
from pathlib import Path
from themes import THEMES

TEXT = {'type':'string'}
INT = {'type':'integer'}

def record(**fields):
    return dict(type='object',properties=fields,required=list(fields),additionalProperties=False)

SPEC = record(type=TEXT,district=TEXT,purpose=TEXT,quantity=INT,width=INT,depth=INT,
              floors=INT)
SCHEMA = record(name=TEXT,groups=dict(type='array',items=SPEC))

def baseline(context):
    theme = THEMES[context['terrain']['theme']]
    n = min(context['limit'],4+(context['population']+3)//4)
    types=theme['types']
    roles=['civic','commercial','workshop','supply','housing','housing']
    purposes=['Host public gatherings','Trade local goods','Produce and repair goods',
              'Supply the settlement','House residents','House residents']
    groups=[]
    for i in range(n):
        j=i if i<6 else 4+i%2
        if n<=4 and i==n-1:
            j=4
        # X and Z vary independently, including for repeated housing types.
        w,d=[(15,11),(8,12),(11,8),(6,10),(7,9),(10,7),
             (6,8),(9,9),(5,7),(8,8),(7,8),(6,11),(10,9)][i%13]
        if context['feedback']:
            w,d=5+i%3,6+i%4
        groups.append(dict(type=types[j],district=roles[j],purpose=purposes[j],
                           quantity=1,width=w,depth=d,floors=2 if j in (0,4,5) else 1))
    return dict(name=context['terrain']['theme'].title()+' Commons',groups=groups)

def shares(quantities, limit):
    """Trim an oversized program instead of rejecting it. Every group keeps one building if possible."""
    out=[0]*len(quantities)
    while sum(out)<limit and out!=quantities:
        for i,q in enumerate(quantities):
            if out[i]<q and sum(out)<limit:
                out[i]+=1
    return out

def expand(raw,limit,theme):
    if not isinstance(raw,dict) or not isinstance(raw.get('name'),str) or not raw['name'].strip():
        raise ValueError('Provide a settlement name')
    if not isinstance(raw.get('groups'),list) or not raw['groups']:
        raise ValueError('Missing building groups')
    specs=[]
    share=None
    for n,g in enumerate(raw['groups']):
        if not isinstance(g,dict) or any(not isinstance(g.get(k),str) or not g[k].strip()
                                        for k in ('type','district','purpose')):
            raise ValueError('Missing building description')
        for key,low,high in [('quantity',1,10**6),('width',5,15),('depth',5,15),('floors',1,3)]:
            if type(g.get(key))!=int or not low<=g[key]<=high:
                raise ValueError(f'{key} must be an integer from {low} to {high}')
        if share is None:
            share=shares([k.get('quantity') if isinstance(k,dict) and type(k.get('quantity'))==int and k['quantity']>0 else 1
                          for k in raw['groups']],limit)
        for _ in range(share[n]):
            specs.append(dict(type=g['type'],district=g['district'],purpose=g['purpose'],
                floors=g['floors'],size=[g['width'],1,g['depth']]))
    return specs

def design(report,agent,limit,population):
    theme=THEMES[report['theme']]
    ctx=dict(terrain=report,reference=theme['reference'],style=theme['style'],
             population=population,limit=limit,feedback=agent.feedback)
    if hasattr(agent.policy,'generate'):
        skill=(Path(__file__).parent/'skills/designer/SKILL.md').read_text()
        raw=agent.policy.generate(skill,ctx,SCHEMA)
    else:
        raw=baseline(ctx)
    specs=expand(raw,limit,theme)
    agent.log.append(dict(agent='designer',building_count=len(specs)))
    return dict(name=raw['name'],reference=theme['reference'],style=theme['style'],
                program=[s['type'] for s in specs]),specs
