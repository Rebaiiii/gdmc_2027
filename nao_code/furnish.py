"""Furniture for each floor, chosen from the room names and the building's purpose.

Items stand along the walls and one table stands in the middle of larger rooms.
Every placement is undone if it would cut off part of the floor, so doors, ladders
and openings between rooms always stay usable.
"""
from collections import deque
from plan_to_roles import floor_levels, wall_cells

DIRS = dict(north=(0,-1),south=(0,1),west=(-1,0),east=(1,0))
BACK = dict(north='south',south='north',east='west',west='east')

# words -> (items along the walls, centre piece, rug colour). The first match wins.
ROOMS = [
    (('bed','sleep','dorm','upstairs home'), ['bed','chest','shelf','bed','plant','barrel'], None, 'red'),
    (('oven','bak'), ['smoker','furnace','barrel','smoker','craft','hay','barrel'], 'table', None),
    (('kitchen','cook','canteen'), ['smoker','craft','barrel','cauldron','furnace','chest'], 'table', None),
    (('smith','forge','tinker','workshop','garage','studio','sawmill'), ['smithing','anvil','blast','grindstone','craft','chest','stonecutter'], None, None),
    (('council','meeting','hall','civic','court','assembly'), ['shelf','lectern','shelf','chair','chair','plant','chest'], 'table', 'blue'),
    (('library','study','school','archive','office','museum','observ','clock'), ['shelf','shelf','lectern','shelf','map','chair'], 'table', 'green'),
    (('tavern','inn','dining','diner','feast','arcade'), ['barrel','barrel','smoker','chair','barrel','chair','plant'], 'table', 'red'),
    (('shop','market','trade','souk','bazaar','store','storage','supply','warehouse','stock'), ['barrel','chest','barrel','barrel','chest','shelf','barrel'], None, None),
    (('garden','farm','green','seed','potting','mill','barn','herb','nursery'), ['composter','hay','barrel','hay','craft','plant'], None, None),
    (('fish','boat','net','dock','water','cistern','well'), ['barrel','cauldron','barrel','craft','chest'], None, None),
    (('temple','shrine','chapel','church'), ['lectern','shelf','plant','chair','chair','plant'], None, 'white'),
    (('living','home','family','house','cottage','lodge','upper room','flat'), ['chair','shelf','plant','chest','chair','craft'], 'table', 'red'),
]
DEFAULT = (['chest','shelf','craft','barrel','plant','chair'],'table',None)

def pick(names):
    """Combine the furniture of all rooms that share one floor."""
    found = []
    for name in names:
        hit = next((r for r in ROOMS if any(k in name.lower() for k in r[0])),None)
        if hit and hit not in found:
            found.append(hit)
    if not found:
        return DEFAULT
    items,lists = [],[list(r[1]) for r in found]
    while any(lists):
        for l in lists:
            if l:
                items.append(l.pop(0))
    return items,next((r[2] for r in found if r[2]),None),next((r[3] for r in found if r[3]),None)

def block(item, wall, wood):
    """Block for an item against `wall`. Its front faces the room."""
    front = BACK[wall]
    return {'chest':f'chest[facing={front}]','furnace':f'furnace[facing={front}]','smoker':f'smoker[facing={front}]',
            'blast':f'blast_furnace[facing={front}]','lectern':f'lectern[facing={front}]','stonecutter':f'stonecutter[facing={front}]',
            'anvil':f'anvil[facing={front}]','grindstone':f'grindstone[face=floor,facing={front}]',
            'barrel':'barrel[facing=up]','craft':'crafting_table','smithing':'smithing_table','map':'cartography_table',
            'cauldron':'cauldron','composter':'composter','hay':'hay_block[axis=y]','plant':'potted_fern','shelf':'bookshelf',
            'chair':f'{wood}_stairs[facing={wall},half=bottom,shape=straight]'}[item]

def connected(free, start):
    seen,queue = {start},deque([start])
    while queue:
        x,z = queue.popleft()
        for dx,dz in DIRS.values():
            q = x+dx,z+dz
            if q in free and q not in seen:
                seen.add(q)
                queue.append(q)
    return seen==free

def furnish_room(cells, put, rect, y, keep, start, names, turn, wood):
    """rect = (x, z, width, depth) with walls, y = floor level."""
    x0,z0,w,d = rect
    inner = {(x,z) for x in range(x0+1,x0+w-1) for z in range(z0+1,z0+d-1)}
    free = {p for p in inner if all((p[0],y+i,p[1]) not in cells for i in (1,2)) and (p[0],y,p[1]) in cells}
    if start not in free or not connected(free,start):
        return
    keep = set(keep)|{start}
    items,centre,rug = pick(names)
    limit = max(2,len(inner)//4)
    walls = []
    for wall,line in (('north',[(x,z0+1) for x in range(x0+1,x0+w-1)]),('east',[(x0+w-2,z) for z in range(z0+1,z0+d-1)]),
                      ('south',[(x,z0+d-2) for x in range(x0+w-2,x0,-1)]),('west',[(x0+1,z) for z in range(z0+d-2,z0,-1)])):
        walls += [(p,wall) for p in line]
    walls = walls[turn%len(walls):]+walls[:turn%len(walls)]
    def take(ps):
        ps = set(ps)
        if not ps<=free or ps & keep or not connected(free-ps,start):
            return False
        free.difference_update(ps)
        return True
    if centre and w>=7 and d>=7:
        cx,cz = x0+w//2,z0+d//2
        seats = [(cx+1,cz,'east'),(cx-1,cz,'west')] if w>=d else [(cx,cz+1,'south'),(cx,cz-1,'north')]
        if take([(cx,cz)]):
            put(cx,y+1,cz,f'{wood}_fence')
            put(cx,y+2,cz,'white_carpet')
            for sx,sz,back in seats:
                if take([(sx,sz)]):
                    put(sx,y+1,sz,f'{wood}_stairs[facing={back},half=bottom,shape=straight]')
    placed = 0
    for item in items:
        if placed>=limit:
            break
        for p,wall in walls:
            if item=='bed':
                # Head in the corner of the wall, foot one block along it.
                done = False
                for side in (('east','west') if wall in ('north','south') else ('north','south')):
                    dx,dz = DIRS[side]
                    head = p[0]+dx,p[1]+dz
                    if (head[0]+dx,head[1]+dz) not in inner and take([p,head]):
                        put(p[0],y+1,p[1],f'red_bed[facing={side},part=foot]')
                        put(head[0],y+1,head[1],f'red_bed[facing={side},part=head]')
                        done = True
                        break
                if done:
                    break
            elif take([p]):
                dx,dz = DIRS[wall]
                behind = cells.get((p[0]+dx,y+2,p[1]+dz),{})
                put(p[0],y+1,p[1],block(item,wall,wood))
                if item=='shelf' and behind.get('shape') not in ('pane','door',None):
                    put(p[0],y+2,p[1],'bookshelf')
                break
        else:
            continue
        placed += 1
        walls = walls[3:]+walls[:3]
    if rug:
        cx,cz = x0+w//2,z0+d//2
        for x in range(cx-1,cx+2):
            for z in range(cz-1,cz+2):
                if (x,z) in free:
                    put(x,y+1,z,f'{rug}_carpet')

def furnish(cells, plan, main, extra, extra_floors, opening, roles):
    """Add furniture to a finished blueprint. Coordinates are plot-local."""
    seq = [3*10**6]
    def put(x,y,z,name):
        seq[0] += 1
        cells[x,y,z] = dict(x=x,y=y,z=z,seq=seq[0],fixed='minecraft:'+name)
    wood = roles['joinery']['door'].split(':')[1].removesuffix('_door')
    turn = sum(map(ord,plan.get('name','')))*3
    door = plan['door']
    x,z = wall_cells(plan['size']['width'],plan['size']['depth'],door['wall'])[door['position']]
    dx,dz = DIRS[BACK[door['wall']]]
    inside = (x+dx,z+dz)
    purpose = plan.get('purpose') or ''
    levels,_ = floor_levels(plan)
    many = len(levels)>1
    def ladder(rect):
        lx,lz = rect[0]+1,rect[1]+1
        return {(lx+1,lz),(lx,lz+1)}
    for i,(f,y) in enumerate(zip(plan['floors'],levels)):
        keep = set(ladder(main)) if many else set()
        if i==0:
            keep |= {inside,(inside[0]+dx,inside[1]+dz)}
            if opening:
                keep.add((opening[0]-dx,opening[1]-dz))
        start = inside if i==0 else (main[0]+2,main[1]+1)
        names = [str(r) for r in f.get('rooms') or []]
        if not any(any(k in n.lower() for k in r[0]) for n in names for r in ROOMS):
            names = [purpose]
        furnish_room(cells,put,main,y,keep,start,names,turn+7*i,wood)
    if extra:
        levels,_ = floor_levels(dict(floors=extra_floors))
        for i,y in enumerate(levels):
            keep = ladder(extra) if len(levels)>1 else set()
            start = (opening[0]+dx,opening[1]+dz) if i==0 else (extra[0]+2,extra[1]+1)
            names = ['storage'] if i==0 else ['study' if i==len(levels)-1 else 'storage']
            furnish_room(cells,put,extra,y,keep,start,names,turn+5*i+2,wood)
