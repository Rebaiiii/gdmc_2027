from collections import Counter
"""Read only. No commands, block placement or build-area changes."""
MAP = "MOTION_BLOCKING_NO_LEAVES"
GROUND = set(("grass_block dirt coarse_dirt rooted_dirt podzol mycelium moss_block mud clay "
              "sand red_sand sandstone red_sandstone gravel stone granite andesite diorite "
              "snow_block snow ice packed_ice blue_ice calcite tuff deepslate terracotta").split())
WATER = {"water","kelp","kelp_plant","seagrass","tall_seagrass","bubble_column"}

def snapshot(editor,return_view=False):
    box = editor.getBuildArea()
    x0,y0,z0 = map(int,box.begin)
    width,height,depth = map(int,box.size)
    view = editor.loadWorldSlice(box.toRect(),heightmapTypes=[MAP])
    hm = view.heightmaps[MAP]
    result = dict(origin=[x0,z0],heights=[],biomes=[],water=[],blocked=[],
                  source='gdpc',y_bounds=[y0,y0+height-1])
    materials=Counter()
    for dz in range(depth):
        levels,biomes=[],[]
        for dx in range(width):
            x,z=x0+dx,z0+dz
            y=int(hm[dx,dz])-1
            levels.append(y)
            if y+1 < y0 or y+3 >= y0+height:
                result['blocked'].append([x,z])
                biomes.append('out_of_bounds')
                continue
            pos=(x,y,z)
            biomes.append(view.getBiomeGlobal(pos))
            name=(view.getBlockGlobal(pos).id or '').removeprefix('minecraft:')
            materials[name]+=1
            if name in WATER:
                result['water'].append([x,z])
            elif name not in GROUND and not name.endswith('_terracotta'):
                result['blocked'].append([x,z])
        result['heights'].append(levels)
        result['biomes'].append(biomes)
    result["resources"]=dict(materials.most_common(16))
    return (result,view) if return_view else result

def read_world(host):
    try:
        from gdpc import Editor
    except ImportError as exc:
        raise RuntimeError('Install GDPC with python3 -m pip install gdpc. '+str(exc)) from exc
    try:
        return snapshot(Editor(host=host,timeout=90,retries=1))
    except Exception as exc:
        raise RuntimeError(f'GDPC read failed at {host}. Check the HTTP mod, open world and /buildarea set. {exc}') from exc
