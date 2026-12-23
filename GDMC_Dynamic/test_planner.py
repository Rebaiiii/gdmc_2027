import unittest
from planner import *

class Tests(unittest.TestCase):
    def test_themes(self):
        for key,t in THEMES.items():
            p=plan(demo('minecraft:'+t['biomes'][0]))
            self.assertEqual(p['terrain']['theme'],key)
            self.assertGreater(len(p['buildings']),6)
    def test_reject(self):
        with self.assertRaises(Replan):
            plan(dict(origin=[0,0],heights=[[64]],biome='plains'))
    def test_revision(self):
        def policy(role,skill,ctx,options):
            return int(role=='critic' and not ctx['previous'])
        self.assertEqual(len(plan(demo('forest'),policy)['revision_history']),1)
    def test_critic_cannot_block_forever(self):
        def policy(role,skill,ctx,options):
            return int(role=='critic')
        p=plan(demo('forest'),policy)
        self.assertEqual(len(p['revision_history']),2)
        self.assertEqual(p['validation']['review'],'accepted with critic concerns')
        self.assertEqual(p['validation']['errors'],[])
    def test_collision(self):
        w=demo('forest')
        h,water,_=terrain(w,Harness())
        p=plan(w)
        p['buildings'].append(p['buildings'][0])
        self.assertTrue(validate(h,water,p['buildings'],p['roads'],False))

class RoughLand(unittest.TestCase):
    def test_oversized_program_is_trimmed(self):
        from program import shares
        self.assertEqual(shares([8,1,1],5),[3,1,1])
        self.assertEqual(shares([1,1,1],2),[1,1,0])
        self.assertEqual(shares([2,3],9),[2,3])
    def test_buildings_without_a_site_are_left_out(self):
        # A small plain surrounded by cliffs has room for some of the program only.
        h=[[64 if 20<=x<62 and 20<=z<62 else 64+5*((x+z)%2) for x in range(80)] for z in range(80)]
        p=plan(dict(origin=[0,0],heights=h,biome='savanna',blocked=[],water=[]),None,60,18)
        self.assertGreaterEqual(p['building_count'],4)
        self.assertTrue(p['skipped_buildings'] or p['revision_history'])
        self.assertEqual(p['building_count'],len({b['id'] for b in p['buildings']}))
        self.assertEqual(p['identity']['program'],[b['type'] for b in p['buildings']])
