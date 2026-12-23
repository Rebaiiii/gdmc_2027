"""Per-building variety on top of Nao's generator (plan_to_roles.py is unchanged).

plan["variant"] holds the choices for one building:
  shape      overrides for the theme's shape tokens (roof pitch, parapet ...)
  materials  overrides for the theme's style tokens (wall and roof blocks)
  extra      None | {"kind": "wing"|"tower", "width": W, "depth": D, "side": "start"|"end"}
  chimney    true | false
  wood       the theme's door wood, used for tables and chairs
The extra volume stands behind the main body, so the door wall keeps its full length
and the building becomes L-shaped. Without "variant" the result is Nao's plain building.
"""
import json
from furnish import furnish
from plan_to_roles import build_roles, plan_to_blueprint, wall_cells

def family(full, stem):
    return dict(full='minecraft:'+full, stairs=f'minecraft:{stem}_stairs', slab=f'minecraft:{stem}_slab')

def wood(name):
    return family(name+'_planks', name)

BRICK = family('bricks','brick')
TILE = family('deepslate_tiles','deepslate_tile')
STONE = family('stone_bricks','stone_brick')
COPPER = family('waxed_oxidized_cut_copper','waxed_oxidized_cut_copper')
SAND = family('smooth_sandstone','smooth_sandstone')
RED = family('smooth_red_sandstone','smooth_red_sandstone')
QUARTZ = family('smooth_quartz','smooth_quartz')
PRISM = family('dark_prismarine','dark_prismarine')

# theme -> wall blocks, roof families. Neighbouring building numbers get different pairs.
MATERIALS = {
    'howl': (['white_terracotta','calcite','yellow_terracotta','bricks'], [BRICK,TILE,COPPER,wood('dark_oak')]),
    'arendelle': (['spruce_planks','white_terracotta','stone_bricks','red_terracotta'], [wood('dark_oak'),TILE,wood('spruce')]),
    'elsa': (['packed_ice','quartz_block','light_blue_terracotta','snow_block'], [QUARTZ,PRISM,family('polished_diorite','polished_diorite')]),
    'elven': (['jungle_planks','moss_block','birch_planks','stripped_jungle_wood'], [wood('jungle'),wood('dark_oak'),PRISM]),
    'laketown': (['spruce_planks','oak_planks','stripped_dark_oak_wood'], [wood('dark_oak'),wood('spruce'),TILE]),
    'agrabah': (['smooth_sandstone','cut_sandstone','white_terracotta','orange_terracotta'], [SAND,RED,COPPER]),
    'zootopia': (['orange_terracotta','white_terracotta','yellow_terracotta','bricks'], [wood('acacia'),STONE,COPPER]),
    'radiator': (['red_sandstone','orange_terracotta','white_terracotta','light_gray_terracotta'], [RED,STONE,BRICK]),
}
# Flat-roofed themes whose buildings may also get pitched roofs. Desert stays flat.
MIXED_ROOFS = ('zootopia','radiator')
LANDMARK = ('civic','landmark','government','public','religio','temple','council','hall','tower','museum','observatory')
HEARTH = ('hous','home','cottage','lodge','bak','inn','tavern','workshop','smith','forge','craft','mill','resid')

def choose(b, index, shape, theme, wood_name='oak'):
    """Deterministic choices, so a plan always compiles to the same blocks."""
    w,_,d = b['size']
    words = f"{b['type']} {b['district']} {b.get('purpose','')}".lower()
    landmark = any(k in f"{b['type']} {b['district']}".lower() for k in LANDMARK)
    walls,roofs = MATERIALS[theme]
    wall = walls[index%len(walls)]
    roof = roofs[(index+index//len(walls))%len(roofs)]
    base = shape['roof']
    kind = base['type']
    if theme in MIXED_ROOFS and (landmark or index%3!=2):
        kind = 'gable'
    if kind=='flat':
        r = [dict(parapet=1,overhang=0),dict(parapet=2,overhang=1,crenels=True),dict(parapet=1,overhang=1)][index%3]
    else:
        steep = base.get('pitch',1)==2 or landmark or index%3==1
        # Steep roofs over wide buildings would dwarf the walls.
        r = dict(type='gable',overhang=1,pitch=2 if steep and min(w,d)<=9 else 1)
    v = dict(shape=dict(roof=r),materials=dict(infill=dict(full='minecraft:'+wall),roof=roof),
             wood=wood_name,extra=None,chimney=kind!='flat' and any(k in words for k in HEARTH))
    across,deep = (w,d) if b['facing'] in ('north','south') else (d,w)
    if deep>=9 and across>=7 and (landmark or index%4!=3):
        if landmark:
            v['extra']=dict(kind='tower',width=5,depth=5)
        else:
            v['extra']=dict(kind='wing',width=min(across-2,7 if across>=11 else 5),depth=5)
        v['extra']['side']='start' if index%2 else 'end'
    return v

def fill_windows(plan, regular):
    """Keep the architect's windows and add regular ones where a wall is left blank."""
    out = list(plan['windows'])
    door = plan['door']
    for win in regular:
        near = [o for o in out if o['wall']==win['wall'] and o['floor']==win['floor']]
        if any(abs(o['position']-win['position'])<3 for o in near):
            continue
        if win['floor']==1 and win['wall']==door['wall'] and abs(win['position']-door['position'])<=1:
            continue
        out.append(win)
    return out

def merged_shape(plan, shape):
    s = json.loads(json.dumps(shape))
    for k,val in plan.get('variant',{}).get('shape',{}).items():
        s[k] = {**s.get(k,{}),**val} if isinstance(val,dict) else val
    return s

def tokens_for(plan, roles):
    out = dict(roles)
    for role,forms in plan.get('variant',{}).get('materials',{}).items():
        out[role] = {**roles.get(role,{}),**forms}
    return out

def blueprint(plan, shape, theme=None):
    v = plan.get('variant')
    if not v:
        return plan_to_blueprint(plan,shape,theme)
    s = merged_shape(plan,shape)
    w,d = plan['size']['width'],plan['size']['depth']
    door = plan['door']['wall']
    cells = {}
    extra = v['extra']
    if not extra:
        cells = build_roles(plan,s).cells
    else:
        cells = compose(plan,s,extra,w,d,door)
    if v['chimney']:
        chimney(cells,plan,extra,w,d,door)
    main,side,floors,opening = (0,0,w,d),None,None,None
    if extra:
        main,side = rects(extra,w,d,door)
        floors = extra_floors(plan,extra)
        i,k = wall_cells(side[2],side[3],door)[(side[2] if door in ('north','south') else side[3])//2]
        opening = side[0]+i,side[1]+k
    furnish(cells,plan,main,side,floors,opening,dict(joinery=dict(door=f"minecraft:{v['wood']}_door")))
    ordered = sorted(cells.values(),key=lambda c:c['seq'])
    ordered = [{**c,'seq':n} for n,c in enumerate(ordered)]
    bp = dict(building_id=plan.get('name','building'),purpose=plan.get('purpose'),plan=plan,cells=ordered)
    if theme:
        bp['theme'] = theme
    return bp

def rects(extra, w, d, door):
    """Main and extra rectangles (x, z, width, depth) inside the plot. They share one wall row."""
    ew,ed = extra['width'],extra['depth']
    across = w if door in ('north','south') else d
    at = 0 if extra['side']=='start' else across-ew
    k = ed-1
    return {'north':((0,0,w,d-k),(at,d-ed,ew,ed)),
            'south':((0,k,w,d-k),(at,0,ew,ed)),
            'west': ((0,0,w-k,d),(w-ed,at,ed,ew)),
            'east': ((k,0,w-k,d),(0,at,ed,ew))}[door]

OPPOSITE = dict(north='south',south='north',east='west',west='east')

def extra_floors(plan, extra):
    if extra['kind']!='tower':
        return [dict(height=3,rooms=[])]
    return [dict(height=f['height'],rooms=[]) for f in plan['floors']]+[dict(height=4,rooms=[])]

def compose(plan, s, extra, w, d, door):
    (mx,mz,mw,md),(ex,ez,ew,ed) = rects(extra,w,d,door)
    back = OPPOSITE[door]
    tower = extra['kind']=='tower'
    wins = []
    for win in plan['windows']:
        horizontal = win['wall'] in ('north','south')
        n = mw if horizontal else md
        p = win['position']-(mx if horizontal else mz)
        start,size = (ex-mx,ew) if horizontal else (ez-mz,ed)
        if not 1<=p<=n-2 or (win['wall']==back and start<=p<start+size):
            continue
        if win['wall']=='north' and p==1:
            continue
        wins.append({**win,'position':p})
    main = {**plan,'size':dict(width=mw,depth=md),'windows':wins}
    pos = plan['door']['position']-((mx if door in ('north','south') else mz))
    main['door'] = {**plan['door'],'position':pos}
    floors = extra_floors(plan,extra)
    sides = [x for x in OPPOSITE if x!=door]
    ewins = [dict(wall=wl,floor=i+1,position=(ew if wl in ('north','south') else ed)//2)
             for wl in sides for i in range(len(floors))]
    if tower:
        ewins.append(dict(wall=door,floor=len(floors),position=2))
    sub = dict(size=dict(width=ew,depth=ed),floors=floors,windows=ewins,
               door=dict(wall=door,position=(ew if door in ('north','south') else ed)//2))
    es = json.loads(json.dumps(s))
    if tower and es['roof']['type']!='flat':
        es['roof'].update(pitch=2)
    def moved(grid,x0,z0,first):
        return {(x+x0,y,z+z0):{**c,'x':x+x0,'z':z+z0,'seq':c['seq']+first} for (x,y,z),c in grid.cells.items()}
    a = moved(build_roles(main,s),mx,mz,0)
    b = moved(build_roles(sub,es),ex,ez,10**6)
    def inside(p,r):
        return r[0]<=p[0]<r[0]+r[2] and r[1]<=p[2]<r[1]+r[3]
    mr,er = (mx,mz,mw,md),(ex,ez,ew,ed)
    if tower:
        out = {p:c for p,c in a.items() if not inside(p,er)}
        for p,c in b.items():
            if inside(p,er) or p not in out:
                out[p] = c
    else:
        out = dict(a)
        for p,c in b.items():
            if not inside(p,mr) and p not in out:
                out[p] = c
        # Join the rooms with a plain opening where the wing's own door would be.
        x,z = wall_cells(ew,ed,door)[sub['door']['position']]
        for y in (1,2):
            out.pop((x+ex,y,z+ez),None)
    return out

def chimney(cells, plan, extra, w, d, door):
    r = rects(extra,w,d,door)[0] if extra else (0,0,w,d)
    x,z = r[0]+r[2]-2,r[1]+r[3]-2
    # Stay clear of the entrance: use the corner on the side away from the door.
    if door=='south': z = r[1]+1
    if door=='east': x = r[0]+1
    if (x-r[0],z-r[1])==(1,1):
        return
    top = max((y for (i,y,k) in cells if i==x and k==z),default=0)
    for y in range(1,top+3):
        cells[x,y,z] = dict(x=x,y=y,z=z,seq=2*10**6+y,role='stone_trim',shape='full')
