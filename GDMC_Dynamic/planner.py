"""Single-settlement planning. All internal coordinates are global X,Z."""
import argparse, json
from collections import Counter, deque
from pathlib import Path
from qwen import Qwen, MODEL
from themes import THEMES, classify

from program import design
from architect import finalize, GeometryError
DIR = {'north':(0,-1),'east':(1,0),'south':(0,1),'west':(-1,0)}

class Replan(Exception):
    pass

class Harness:
    """Optional policy(role, skill, context, options) returns a zero-based index."""
    def __init__(self, policy=None):
        self.policy, self.log = policy, []

    def choose(self, role, context, options):
        skill = (Path(__file__).parent/'skills'/role/'SKILL.md').read_text()
        index = self.policy(role, skill, context, options) if self.policy else 0
        if type(index) is not int or not 0 <= index < len(options):
            raise ValueError(f'Invalid {role} decision')
        self.log.append(dict(agent=role,choice=index,options=len(options)))
        return options[index]

def demo(biome):
    return dict(origin=[100,-80],biome=biome,
        heights=[[64+x//32 for x in range(80)] for z in range(72)],
        water=[[x,-80+z] for x in range(137,141) for z in range(72)], blocked=[])

def terrain(w,harness):
    x0,z0 = w['origin']
    rows = w['heights']
    if not rows or not rows[0] or any(len(r)!=len(rows[0]) for r in rows):
        raise ValueError('Expected rectangular heights[z][x]')
    h = {(x0+x,z0+z):y for z,row in enumerate(rows) for x,y in enumerate(row)}
    if any(type(y)!=int for y in h.values()):
        raise ValueError('Expected integer surface heights')
    water,blocked = ({tuple(p) for p in w.get(k,[])} for k in ('water','blocked'))
    if not (water|blocked)<=h.keys():
        raise ValueError('Mask outside world')
    for p in blocked:
        del h[p]
    if not h:
        raise Replan('No usable land')
    counts = Counter(classify(w['biomes'][z-z0][x-x0] if 'biomes' in w else w['biome']) for x,z in h)
    counts.pop(None,None)
    if not counts:
        raise ValueError('Unknown biome. Supply a supported biome or theme key.')
    report = dict(biome_counts=dict(counts),surface_range=[min(h.values()),max(h.values())],
                  water_cells=len(water & h.keys()),usable_cells=len(h))
    report['theme'] = counts.most_common(1)[0][0]
    if 'y_bounds' in w:
        report['y_bounds']=w['y_bounds']
    report['source']=w.get('source','json')
    strategies=['compact','level']
    if report['water_cells']:
        strategies.append('waterfront')
    report['strategy']=harness.choose('terrain',report,strategies)
    return h,water,report

def rect(x,z,w,d):
    return {(i,j) for i in range(x,x+w) for j in range(z,z+d)}

def point(p,y):
    return [p[0],y,p[1]]

def xz(v):
    return v[0],v[2]

def find_sites(h,water,report,center,shore,occupied,size,bounds,step,attempt):
    w,d=size
    x0,x1,z0,z1=bounds
    wet=report['theme']=='wetlands'
    slope_weight=20 if report['strategy']=='level' else 6
    sites=[]
    for x in range(x0+1+attempt%2,x1-w+1,step):
        for z in range(z0+1+attempt//2,z1-d+1,step):
            box = rect(x,z,w,d)
            if not box<=h.keys() or box & occupied or (not wet and box & water):
                continue
            ys = [h[p] for p in box]
            if max(ys)-min(ys)>2:
                continue
            ring = rect(x-1,z-1,w+2,d+2)
            if not ring<=h.keys() or max(h[p] for p in ring)>max(ys)+1:
                continue
            mid = (x+w//2,z+d//2)
            distance = abs(mid[0]-center[0])+abs(mid[1]-center[1])
            score = distance + slope_weight*(max(ys)-min(ys)) - (12 if box & water else 0)
            if report['strategy']=='waterfront' and box & shore:
                score-=16
            sites.append((score,x,z,max(ys)))
    return sites

def enough(buildings,specs,skipped,attempt):
    """Leave out a few buildings that do not fit. Ask for a smaller program if most do not."""
    if not buildings or (attempt<3 and len(buildings)*2<len(specs)):
        raise Replan(skipped[-1])

def zoning(h,water,report,concept,specs,agent,attempt,skipped):
    xs,zs = zip(*h)
    center = ((min(xs)+max(xs))//2,(min(zs)+max(zs))//2)
    shore=set(water)
    if report['strategy']=='waterfront':
        for _ in range(3):
            shore |= {(x+dx,z+dz) for x,z in shore for dx,dz in DIR.values()}
    occupied,buildings = set(),[]
    # Leave three free blocks between plots for eaves and roads.
    for spec in specs:
        kind=spec['type']
        w,height,d=spec['size']
        # A coarse grid first, then a finer one before giving up on this building.
        for step in (4,2):
            sites = find_sites(h,water,report,center,shore,occupied,(w,d),(min(xs),max(xs),min(zs),max(zs)),step,attempt)
            if sites:
                break
        else:
            skipped.append(f'No safe site for {kind}')
            continue
        options = [dict(x=x,z=z,floor=y,score=s) for s,x,z,y in sorted(sites)[:4]]
        site = agent.choose('zoning',dict(building=kind,role=spec["district"],center=center,strategy=report['strategy'],style=concept['style'],placed=[(b['type'],b['origin']) for b in buildings[-40:]],feedback=agent.feedback),options)
        x,z,y = site['x'],site['z'],site['floor']
        occupied |= rect(x-3,z-3,w+6,d+6)
        buildings.append(dict(**spec,id=f'B{len(buildings)+1:03}',
            origin=[x,y,z],foundation='stilts' if rect(x,z,w,d)&water else 'level',
            max_corner=[x+w-1,y+height-1,z+d-1]))
    enough(buildings,specs,skipped,attempt)
    return buildings

def footprint(b):
    x,_,z=b['origin']
    w,_,d=b['size']
    return rect(x,z,w,d)

def doors(b):
    x,y,z=b['origin']
    w,_,d=b['size']
    for side,(dx,dz) in DIR.items():
        door=(x+(0 if dx<0 else w-1 if dx else w//2), z+(0 if dz<0 else d-1 if dz else d//2))
        yield side,door,(door[0]+dx,door[1]+dz)

def infrastructure(h,water,buildings,agent,specs,attempt,skipped):
    free=h.keys()-set().union(*(footprint(b) for b in buildings))
    roads=set()
    for b in list(buildings):
        # Multi-source BFS from the existing network, enforcing step height.
        parent={p:None for p in sorted(roads)}
        dist={p:0 for p in parent}
        queue=deque(parent)
        while queue:
            p=queue.popleft()
            for dx,dz in DIR.values():
                q=(p[0]+dx,p[1]+dz)
                if q in free and q not in parent and abs(h[q]-h[p])<=1:
                    parent[q]=p
                    dist[q]=dist[p]+1
                    queue.append(q)
        choices=[]
        for side,door,p in doors(b):
            if p in free and (not roads or p in parent) and abs(h[p]-b['origin'][1])<=1:
                choices.append(dict(side=side,door=door,access=p,length=dist.get(p,0)))
        if not choices:
            skipped.append(f"No road access for {b['type']}")
            buildings.remove(b)
            continue
        c=agent.choose('infrastructure',dict(building=b['type'],origin=b['origin'],feedback=agent.feedback),sorted(choices,key=lambda c:c['length']))
        p=c['access']
        b.update(facing=c['side'],entrance=point(c['door'],b['origin'][1]),access=point(p,h[p]))
        while p is not None:
            roads.add(p)
            p=parent.get(p)
    enough(buildings,specs,skipped,attempt)
    return [dict(position=point(p,h[p]),kind='boardwalk' if p in water else 'path') for p in sorted(roads)]

def validate(h,water,buildings,roads,wet):
    plots=set()
    network={xz(r['position']) for r in roads}
    issues=[]
    for r in roads:
        p=xz(r['position'])
        if p not in h or r['position'][1]!=h[p] or (r['kind']=='boardwalk')!=(p in water):
            issues.append('Invalid road cell')
    if issues or not network:
        return issues or ['No roads']
    connected={min(network)}
    queue=deque(connected)
    while queue:
        x,z=queue.popleft()
        for dx,dz in DIR.values():
            q=x+dx,z+dz
            if q in network and q not in connected and abs(h[q]-h[x,z])<=1:
                connected.add(q)
                queue.append(q)
    if connected!=network:
        issues.append('Disconnected roads')
    for b in buildings:
        box=footprint(b)
        if not box<=h.keys() or box & (network|plots) or (not wet and box & water):
            issues.append('Invalid plot '+b['id'])
        else:
            ys=[h[p] for p in box]
            if max(ys)-min(ys)>2 or b['origin'][1]!=max(ys):
                issues.append('Invalid foundation '+b['id'])
        plots |= box
        p=xz(b['access'])
        if (b['facing'],xz(b['entrance']),p) not in list(doors(b)) or p not in connected or b['access'][1]!=h[p] or b['entrance'][1]!=b['origin'][1] or abs(b['entrance'][1]-b['access'][1])>1:
            issues.append('Invalid entrance '+b['id'])
    return issues

def plan(world,policy=None,population=None,max_buildings=None):
    start=len(policy.trace) if isinstance(policy,Qwen) else 0
    agent=Harness(policy)
    h,water,report=terrain(world,agent)
    report['resources']=world.get('resources',{})
    area=len(h) if report['theme']=='wetlands' else len(h.keys()-water)
    limit=max(1,area//180)
    if max_buildings is not None:
        limit=min(limit,max_buildings)
    if population is None:
        population=world.get('population',max(4,area//150))
    if type(population)!=int or population<1 or limit<1:
        raise ValueError('Population and building limit must be positive integers')
    concept=None
    revisions=[]
    concerns=[]
    for attempt in range(4):
        agent.feedback=revisions[-1:]
        try:
            if concept is None:
                try:
                    concept,specs=design(report,agent,limit,population)
                except ValueError as exc:
                    raise Replan(str(exc)) from exc
            skipped=[]
            buildings=zoning(h,water,report,concept,specs,agent,attempt,skipped)
            roads=infrastructure(h,water,buildings,agent,specs,attempt,skipped)
            errors=validate(h,water,buildings,roads,report['theme']=='wetlands')
            if errors:
                raise Replan(', '.join(errors))
            try:
                architecture=finalize(buildings,report,agent.policy if isinstance(agent.policy,Qwen) else None)
            except GeometryError as exc:
                raise Replan('No safe site: '+str(exc)) from exc
            summary=[{k:b[k] for k in ('id','type','origin','size','facing')} for b in buildings[:40]]
            review=agent.choose('critic',dict(style=concept['style'],buildings=summary,total=len(buildings),
                road_cells=len(roads),building_limit=limit,geometry_checks='passed',
                previous=revisions.copy()),['approve','revise layout'])
            if review!='approve':
                concerns.append(policy.trace[-1]['summary'] if isinstance(policy,Qwen) else 'Critic requested new layout')
                # The critic can ask for two new layouts. After that a plan that passes every geometric check is kept.
                if len(concerns)<=2 and attempt<3:
                    raise Replan(concerns[-1])
                review='accepted with critic concerns'
            return dict(settlement_id=world.get('id','settlement_001'),version=3,status='approved',
                coordinates='absolute XYZ, origin = minimum XZ at floor block, size = width height depth',
                name=concept['name'],population=population,biome=report['theme'],theme=concept['reference'],
                global_architecture=architecture,
                terrain=report,identity={**concept,'program':[b['type'] for b in buildings]},skipped_buildings=skipped,buildings=buildings,building_count=len(buildings),
                road_network=dict(id='R001',width=1,connects=[b['id'] for b in buildings]),
                districts={role:[b['id'] for b in buildings if b['district']==role] for role in sorted({b['district'] for b in buildings})},
                roads=roads,validation=dict(errors=[],review=review,critic_concerns=concerns),revision_history=revisions,
                decisions=agent.log,backend=policy.model if isinstance(policy,Qwen) else ('custom' if policy else 'rules'),
                model_decisions=policy.trace[start:] if isinstance(policy,Qwen) else [])
        except Replan as e:
            revisions.append(str(e))
            if str(e).startswith(('No safe site','No road access')):
                concept=None
                limit=max(1,min(limit,len(specs)*3//4))
    raise Replan('No approved plan after four attempts: '+' / '.join(revisions))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--demo',metavar='BIOME')
    group.add_argument('--world',type=Path)
    group.add_argument('--gdpc',action='store_true',help='Read current Minecraft build area')
    parser.add_argument('--host',default='http://localhost:9000')
    parser.add_argument('--save-world',type=Path,help='Save raw GDPC input for reuse')
    parser.add_argument('--scan-only',action='store_true')
    parser.add_argument('--out',type=Path,default=Path('settlement_plan.json'))
    parser.add_argument('--rules',action='store_true',help='Disable model calls')
    parser.add_argument('--model',default=MODEL)
    parser.add_argument('--url',default='http://127.0.0.1:8000/v1')
    parser.add_argument('--population',type=int)
    parser.add_argument('--max-buildings',type=int)
    args=parser.parse_args()
    if (args.save_world or args.scan_only) and not args.gdpc:
        parser.error('Use --gdpc with --save-world or --scan-only')
    if args.scan_only and not args.save_world:
        parser.error('--scan-only requires --save-world FILE')
    if args.save_world and args.save_world.resolve()==args.out.resolve():
        parser.error('Choose different snapshot and output files')
    if args.world and args.world.resolve()==args.out.resolve():
        parser.error('Input and output must be different files')
    try:
        if args.gdpc:
            from minecraft import read_world
            world=read_world(args.host)
            print('Read',len(world['heights'][0]),'x',len(world['heights']),'at',world['origin'])
            if args.save_world:
                args.save_world.write_text(json.dumps(world))
            if args.scan_only:
                raise SystemExit(0)
        else:
            world=demo(args.demo) if args.demo else json.loads(args.world.read_text())
        result=plan(world,None if args.rules else Qwen(args.model,args.url),args.population,args.max_buildings)
    except (Replan,ValueError,RuntimeError) as e:
        parser.error(str(e))
    args.out.write_text(json.dumps(result,indent=2)+'\n')
    print(result['identity']['reference'],len(result['buildings']),'buildings,',len(result['roads']),'road cells')
