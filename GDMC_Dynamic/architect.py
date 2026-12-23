"""Bridge between settlement plots and Nao's local building coordinates."""
import json
import sys
from pathlib import Path
from urllib import request
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'nao_code'))
import settlement_build as nao
import llm_plan
import variety

THEME = dict(temperate='howl',taiga='arendelle',snowy='elsa',desert='agrabah',
             savanna='zootopia',jungle='elven',wetlands='laketown',badlands='radiator')

class GeometryError(Exception):
    pass

def ask(policy,messages):
    payload=dict(model=policy.model,messages=messages,max_tokens=1800,temperature=0.3,
                 chat_template_kwargs=dict(enable_thinking=False),
                 response_format=dict(type='json_object'))
    req=request.Request(policy.url,data=json.dumps(payload).encode(),
                        headers={'Content-Type':'application/json'})
    try:
        with request.urlopen(req,timeout=policy.timeout) as stream:
            return json.load(stream)['choices'][0]['message']['content']
    except (OSError,KeyError,ValueError,IndexError) as exc:
        raise RuntimeError(f'Architect request to {policy.url} failed: {exc}') from exc

def design_one(b,theme,shape,policy):
    w,_,d=b['size']
    wall,pos=nao.door_from_entrance(b,w,d)
    site=dict(max_width=w,max_depth=d,entrance=wall)
    roof=shape['roof']['type']
    brief=dict(**site,name=b['id'].lower(),purpose=b['type']+' - '+b['purpose'],biome=theme,
               notes=f"Exactly {w} wide by {d} deep, {b['floors']} floors, {roof} roof, door on {wall} at position {pos}.")
    messages=[dict(role='system',content=llm_plan.SYSTEM),
              dict(role='user',content=llm_plan.user_prompt(brief))]
    for attempt in range(3):
        if policy is None:
            p=nao.rule_plan(b,shape,10**6)
            errors=nao.check_plan(p,site)
        else:
            reply=ask(policy,messages)
            try:
                p,errors=llm_plan.check_reply(reply,site)
            except (KeyError,TypeError,AttributeError,IndexError):
                errors=['Invalid JSON field structure']
        if not errors:
            if p['size']!=dict(width=w,depth=d) or len(p['floors'])!=b['floors']:
                errors.append(brief['notes'])
            if p['door']['position']!=pos:
                errors.append(f'Door must be at {pos}')
        if not errors:
            p.update(name=brief['name'],roof=roof)
            if policy is not None:
                policy.trace.append(dict(role='architect',selected=b['id'],attempts=attempt+1))
            return p
        if policy is None:
            break
        messages=messages[:2]+[dict(role='assistant',content=reply),
                               dict(role='user',content=llm_plan.repair_prompt(errors))]
    raise RuntimeError(f"Architect rejected {b['id']}: {errors}")

def finalize(buildings,report,policy):
    theme=THEME[report['theme']]
    meta,shape,tokens=nao.load_theme(theme)
    for index,b in enumerate(buildings):
        plan=design_one(b,theme,shape,policy)
        w,_,d=b['size']
        plan['windows']=variety.fill_windows(plan,nao.make_windows(w,d,len(plan['floors']),plan['door'],shape.get('walls')!='solid'))
        errors=nao.check_plan(plan,dict(max_width=w,max_depth=d,entrance=plan['door']['wall']))
        if errors:
            raise GeometryError(f"{b['id']}: {errors}")
        plan['variant']=variety.choose(b,index,shape,theme,tokens['joinery']['door'].split(':')[1].removesuffix('_door'))
        bp=variety.blueprint(plan,shape,theme)
        off=nao.place(b,plan,bp)
        x,y,z=b['origin']
        w,_,d=b['size']
        if tuple(off)!=(x,y,z) or any(not (-1<=c['x']<=w and -1<=c['z']<=d) for c in bp['cells']):
            raise GeometryError(f"{b['id']} exceeds its plot or requires external stairs")
        top=max(c['y'] for c in bp['cells'])
        if 'y_bounds' in report:
            low,high=report['y_bounds']
            if y-4<low or y+top+2>high:
                raise GeometryError(f"{b['id']} exceeds build-area Y limits including clearance")
        b['size'][1]=top+1
        b['max_corner'][1]=y+top
        b['area']=w*d
        b['foundation']=shape.get('base',{}).get('type','plinth')
        b['architecture']=plan
        b['construction_y_range']=[y-4,y+top+2]
        warnings,_=nao.check_building(b,plan,bp,off,variety.tokens_for(plan,tokens))
        if warnings:
            raise GeometryError(str(warnings))
    return dict(theme=theme,shape=shape,roles=tokens,provisional=meta.get('provisional',False),
                source='nao_rules' if policy is None else 'nao_llm')
