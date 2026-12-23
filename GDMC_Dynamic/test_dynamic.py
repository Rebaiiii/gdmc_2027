import unittest
from planner import demo, plan, doors, Replan

class Designer:
    def __call__(self,*args):
        return 0

    def generate(self,skill,ctx,schema):
        self.context=ctx
        return dict(name='Orchard',groups=[dict(type='Pear shed',purpose='Store fruit',
            quantity=1,district='farm',width=7 if ctx['feedback'] else 15,depth=7,
            roof='Gable',features=['Louver'],floors=1)])

class Dynamic(unittest.TestCase):
    def test_feedback(self):
        agent=Designer()
        p=plan(dict(origin=[0,0],heights=[[63]*15 for _ in range(40)],
                    biome='plains',resources={'oak_log':10}),agent)
        self.assertEqual(agent.context['terrain']['resources'],{'oak_log':10})
        self.assertIn('No safe site',p['revision_history'][0])
        self.assertEqual(p['buildings'][0]['size'],[7,10,7])

    def test_dynamic(self):
        small=plan(demo('desert'),population=8)
        large=plan(demo('desert'),population=40)
        self.assertLess(small['building_count'],large['building_count'])
        self.assertEqual(large['building_count'],len(large['buildings']))
        self.assertEqual(large['identity']['program'],[b['type'] for b in large['buildings']])
        self.assertEqual(plan(demo('desert'),max_buildings=3)['building_count'],3)

    def test_edges(self):
        pairs=list(doors(dict(origin=[0,64,0],size=[8,12,6])))
        self.assertEqual(pairs[1],('east',(7,3),(8,3)))
        self.assertEqual(pairs[2],('south',(4,5),(4,6)))

    def test_invalid_design(self):
        class Bad(Designer):
            def generate(self,*args):
                return dict(name='Empty',groups=[])
        with self.assertRaisesRegex(Replan,'Missing building groups'):
            plan(demo('forest'),Bad())
