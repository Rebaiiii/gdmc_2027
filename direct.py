"""Direct GDPC block placement. No function installation or Minecraft chat commands."""
import json
from itertools import product

from architect import nao, variety
from blockstr import parse
from minecraft import snapshot,MAP

AIR = 'minecraft:air'

def prepare(data, world, view):
    """Resolve the same fill/setblock operations as the datapack into final block states."""
    if data['status'] != 'approved' or world.get('source') != 'gdpc':
        raise ValueError('Direct build requires an approved live plan')
    x0,z0=world['origin']
    low,high=world['y_bounds']
    depth,width=len(world['heights']),len(world['heights'][0])
    blocked=set(map(tuple,world['blocked']))
    edits={}
    def check(x,y,z):
        if not (x0<=x<x0+width and z0<=z<z0+depth and low<=y<=high) or (x,z) in blocked:
            raise ValueError(f'Outside permitted terrain at {(x,y,z)}')

    arch=data['global_architecture']
    roles=arch['roles']
    for b in data['buildings']:
        x,y,z=b['origin']
        X,Y,Z=b['max_corner']
        for i,k in product(range(x,X+1),range(z,Z+1)):
            check(i,y-4,k)
            for j in range(y-4,y):
                p=i,j,k
                if view.getBlockGlobal(p).id in (AIR,'minecraft:water'):
                    edits[p]='minecraft:dirt'
        plan=b['architecture']
        bp=variety.blueprint(plan,arch['shape'],arch['theme'])
        ox,oy,oz=nao.place(b,plan,bp)
        # Eaves may reach one block past the plot. Clear the same box as the datapack.
        xs=[ox+c['x'] for c in bp['cells']]+[x,X]
        zs=[oz+c['z'] for c in bp['cells']]+[z,Z]
        for i,k in product(range(min(xs),max(xs)+1),range(min(zs),max(zs)+1)):
            check(i,Y+2,k)
            for j in range(y+1,Y+3):
                edits[i,j,k]=AIR
        for (dx,dy,dz),(_,block) in nao.build(bp,variety.tokens_for(plan,roles)).items():
            p=ox+dx,oy+dy,oz+dz
            i,j,k=p
            if not (x-1<=i<=X+1 and y-4<=j<=Y and z-1<=k<=Z+1):
                raise ValueError(f"Block outside {b['id']} at {p}")
            edits[p]=block
    for road in data['roads']:
        x,y,z=road['position']
        check(x,y,z)
        check(x,y+2,z)
        edits[x,y,z]='minecraft:dirt_path' if road['kind']=='path' else roles['floor']['full']
        edits[x,y+1,z]=edits[x,y+2,z]=AIR

    # Skip unchanged blocks, preserve explicitly requested states, and protect block entities.
    changes=[]
    for pos,raw in edits.items():
        name,states=parse(raw)
        old=view.getBlockGlobal(pos)
        if not old.id or old.id=='minecraft:void_air':
            raise ValueError(f'Unavailable world data at {pos}')
        if old.id==name and all(old.states.get(k)==v for k,v in states.items()):
            continue
        if getattr(old,'data',None):
            raise ValueError(f'Block entity at {pos}. Choose a clear site.')
        changes.append((pos,name,states))
    return changes

def build_live(data,world,host,out,*,client=None):
    if client is None:
        from gdpc import Editor,Block,interface
        editor=Editor(host=host,retries=0,timeout=90)
        client=editor,Block,interface.placeBlocks
    editor,Block,send=client
    status=out/'build_status.json'
    info=dict(phase='preflight',acknowledged=0,changed=0)
    def save():
        status.write_text(json.dumps(info,indent=2))
    save()
    try:
        fresh,view=snapshot(editor,return_view=True)
        if fresh!=world:
            raise RuntimeError('Terrain or build area changed during planning. Run again.')
        changes=prepare(data,world,view)
        blocks=[(p,Block(name,states)) for p,name,states in changes]
        info.update(phase='placing',planned=len(blocks))
        save()
        for start in range(0,len(blocks),512):
            batch=blocks[start:start+512]
            results=send(batch,host=host,doBlockUpdates=False,spawnDrops=False,
                         retries=0,timeout=90)
            if len(results)!=len(batch):
                raise RuntimeError('Incomplete GDPC response')
            failures=[]
            for (pos,_),(ok,value) in zip(batch,results):
                if ok:
                    info['acknowledged']+=1
                    info['changed']+=int(value)
                else:
                    failures.append((pos,value))
            if failures:
                raise RuntimeError(f'GDPC rejected {len(failures)} blocks. First: {failures[0]}')
            save()
            print(f"GDPC accepted {info['acknowledged']}/{len(blocks)}",flush=True)
        info['phase']='verifying'
        save()
        after=editor.loadWorldSlice(editor.getBuildArea().toRect(),heightmapTypes=[MAP])
        mismatches=[]
        for pos,name,states in changes:
            actual=after.getBlockGlobal(pos)
            if actual.id!=name or any(actual.states.get(k)!=v for k,v in states.items()):
                mismatches.append(pos)
        if mismatches:
            raise RuntimeError(f'{len(mismatches)} changed positions failed verification. First: {mismatches[0]}')
        info['phase']='verified'
        save()
        print(f"Verified {len(blocks)} requested edits. Report: {status}")
    except Exception as exc:
        info.update(error=str(exc),failed_phase=info['phase'],phase='failed')
        save()
        raise
