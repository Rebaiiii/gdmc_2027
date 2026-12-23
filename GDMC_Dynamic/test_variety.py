import unittest
from collections import deque
from architect import nao, variety, THEME
from planner import demo, plan, xz

class VarietyTests(unittest.TestCase):
    def test_roads_replace_the_surface(self):
        w=demo('forest')
        x0,z0=w['origin']
        p=plan(w)
        for r in p['roads']:
            x,y,z=r['position']
            self.assertEqual(y,w['heights'][z-z0][x-x0])
        for b in p['buildings']:
            self.assertLessEqual(abs(b['entrance'][1]-b['access'][1]),1)

    def test_buildings_differ(self):
        p=plan(demo('forest'))
        looks={str(b['architecture']['variant']) for b in p['buildings']}
        self.assertGreater(len(looks),len(p['buildings'])//2)

    def test_blank_walls_get_windows(self):
        door=dict(wall='north',position=4)
        p=dict(door=door,windows=[dict(wall='south',floor=1,position=4)])
        out=variety.fill_windows(p,nao.make_windows(9,9,2,door,False))
        self.assertIn(p['windows'][0],out)
        self.assertEqual({(o['wall'],o['floor']) for o in out},{(s,f) for s in ('north','south','east','west') for f in (1,2)})
        plan_=dict(purpose='x',size=dict(width=9,depth=9),floors=[dict(height=4)]*2,door=door,windows=out)
        self.assertEqual(nao.check_plan(plan_),[])

    def test_beds_are_whole(self):
        beds=0
        for key in THEME:
            p=plan(demo(key))
            arch=p['global_architecture']
            for b in p['buildings']:
                cells={(c['x'],c['y'],c['z']):c.get('fixed','') for c in variety.blueprint(b['architecture'],arch['shape'],arch['theme'])['cells']}
                for (x,y,z),name in cells.items():
                    if 'part=foot' in name:
                        side=name.split('facing=')[1].split(',')[0]
                        dx,dz=dict(north=(0,-1),south=(0,1),west=(-1,0),east=(1,0))[side]
                        self.assertEqual(cells[x+dx,y,z+dz],name.replace('foot','head'))
                        beds+=1
        self.assertGreater(beds,20)

    def test_rooms_are_reachable(self):
        kinds=set()
        for key in THEME:
            p=plan(demo(key))
            arch=p['global_architecture']
            for b in p['buildings']:
                a=b['architecture']
                extra=a['variant']['extra']
                w,_,d=b['size']
                door=a['door']
                cells={(c['x'],c['y'],c['z']):c for c in variety.blueprint(a,arch['shape'],arch['theme'])['cells']}
                x,z=nao.wall_cells(w,d,door['wall'])[door['position']]
                self.assertEqual([cells[x,y,z]['shape'] for y in (1,2)],['door','door'])
                dx,dz=dict(north=(0,1),south=(0,-1),west=(1,0),east=(-1,0))[door['wall']]
                free=lambda i,k: all((i,y,k) not in cells or cells[i,y,k].get('shape')=='door'
                                     or any(n in cells[i,y,k].get('fixed','') for n in ('ladder','_carpet')) for y in (1,2))
                start=(x+dx,z+dz)
                self.assertTrue(free(*start),(key,b['id']))
                seen,queue={start},deque([start])
                while queue:
                    i,k=queue.popleft()
                    for q in ((i+1,k),(i-1,k),(i,k+1),(i,k-1)):
                        if q not in seen and q!=(x,z) and 0<=q[0]<w and 0<=q[1]<d and free(*q):
                            seen.add(q)
                            queue.append(q)
                if len(a['floors'])>1:
                    self.assertTrue(any((i,1,k) in cells and 'ladder' in cells[i,1,k].get('fixed','') for i,k in seen),(key,b['id']))
                self.assertTrue(any(any(n in c.get('fixed','') for n in ('chest','barrel','bookshelf','crafting','smoker','smithing','composter')) for c in cells.values()),(key,b['id']))
                if extra:
                    kinds.add(extra['kind'])
                    ex,ez,ew,ed=variety.rects(extra,w,d,door['wall'])[1]
                    self.assertTrue(any(ex<i<ex+ew-1 and ez<k<ez+ed-1 for i,k in seen),(key,b['id'],extra))
        self.assertEqual(kinds,{'wing','tower'})
