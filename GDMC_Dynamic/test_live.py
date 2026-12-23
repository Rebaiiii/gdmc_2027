from types import SimpleNamespace as Obj
import unittest
from minecraft import snapshot,MAP
from planner import plan, Replan

class Slice:
    def __init__(self,ceiling=128):
        self.ceiling=ceiling
        self.heightmaps={MAP:{(x,z):65+(x==1 and z==3) for x in range(76) for z in range(62)}}
    def getBuildArea(self):
        return Obj(begin=(-50,0,300),size=(76,self.ceiling,62),toRect=lambda:'rect')
    def loadWorldSlice(self,rect,heightmapTypes):
        assert rect=='rect' and heightmapTypes==[MAP]
        return self
    def getBlockGlobal(self,pos):
        name={(-49,65,303):'water',(-50,64,300):'lava',(-48,64,304):'oak_planks'}.get(pos,'sand')
        return Obj(id='minecraft:'+name)
    def getBiomeGlobal(self,pos):
        return 'minecraft:desert'

class LiveTests(unittest.TestCase):
    def test_read(self):
        data=snapshot(Slice())
        self.assertEqual(data['heights'][3][1],65)
        self.assertEqual(data['water'],[[-49,303]])
        self.assertEqual(data['blocked'],[[-50,300],[-48,304]])
        p=plan(data)
        self.assertEqual(p['terrain']['theme'],'desert')
        self.assertEqual(p['terrain']['source'],'gdpc')
        self.assertGreater(len(p['buildings']),6)
    def test_low_ceiling(self):
        with self.assertRaises(Replan):
            plan(snapshot(Slice(71)))
