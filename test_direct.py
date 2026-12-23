import unittest,tempfile,json
from pathlib import Path
from types import SimpleNamespace
from itertools import product
from run import plan,compile_pack,demo
from direct import prepare,build_live,AIR
from test_live import Slice
from minecraft import snapshot
from blockstr import fmt
from architect import THEME

def block(name,states=None):
    return SimpleNamespace(id=name,states=states or {},data=None)

class Client(Slice):
    def __init__(self):
        super().__init__()
        self.edits={}
    def getBlockGlobal(self,p):
        if p in self.edits:
            return self.edits[p]
        if p[1]>=self.heightmaps['MOTION_BLOCKING_NO_LEAVES'][p[0]+50,p[2]-300]:
            return block(AIR)
        return block(super().getBlockGlobal(p).id)
    def send(self,batch,**kw):
        assert not kw['doBlockUpdates'] and len(batch)<=512
        self.edits.update(batch)
        return [(True,1)]*len(batch)

class DirectTests(unittest.TestCase):
    def test_matches_datapack(self):
        for key in THEME:
            world=demo(key)
            world.update(source='gdpc',y_bounds=[0,255])
            data=plan(world)
            def read(p):
                x,y,z=p
                if y>world['heights'][z+80][x-100]: return block(AIR)
                if 137<=x<=140: return block('minecraft:water')
                return block('minecraft:stone')
            view=SimpleNamespace(getBlockGlobal=read)
            got={p:fmt(name,states) for p,name,states in prepare(data,world,view)}
            expected={}
            with tempfile.TemporaryDirectory() as tmp:
                compile_pack(data,Path(tmp))
                fn=Path(tmp)/'data/settlement/function'
                names=['_'+b['id'].lower() for b in data['buildings']]+['roads']
                for name in names:
                    for line in (fn/(name+'.mcfunction')).read_text().splitlines():
                        fields=line.split()
                        if fields[0]=='setblock':
                            expected[tuple(map(int,fields[1:4]))]=fields[4]
                        else:
                            assert fields[0]=='fill'
                            x,y,z,X,Y,Z=map(int,fields[1:7])
                            for p in product(range(x,X+1),range(y,Y+1),range(z,Z+1)):
                                if len(fields)==8 or expected.get(p,read(p).id)==fields[9]:
                                    expected[p]=fields[7]
            self.assertEqual(got,{p:v for p,v in expected.items() if v!=read(p).id},key)

    def test_build(self):
        c=Client()
        world=snapshot(c)
        data=plan(world,max_buildings=2)
        with tempfile.TemporaryDirectory() as tmp:
            build_live(data,world,'fake',Path(tmp),client=(c,block,c.send))
            info=json.loads((Path(tmp)/'build_status.json').read_text())
            self.assertEqual(info['phase'],'verified')
            self.assertGreater(len(c.edits),512)

    def test_failure(self):
        c=Client()
        world=snapshot(c)
        data=plan(world,max_buildings=1)
        with tempfile.TemporaryDirectory() as tmp:
            for msg,send in [('rejected',lambda batch,**kw:[(False,'fail')]*len(batch)),
                             ('failed verification',lambda batch,**kw:[(True,1)]*len(batch))]:
                with self.assertRaisesRegex(RuntimeError,msg):
                    build_live(data,world,'fake',Path(tmp),client=(c,block,send))
            world['origin'][0]+=1
            with self.assertRaisesRegex(RuntimeError,'changed'):
                build_live(data,world,'fake',Path(tmp),client=(c,block,c.send))
            self.assertFalse(c.edits)
