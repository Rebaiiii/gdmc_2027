import unittest,json
from unittest.mock import patch
import architect
from blockstr import fmt,parse
from planner import Qwen

class TestArchitect(unittest.TestCase):
    def test_codec(self):
        block='minecraft:oak_stairs[facing=south,half=top]'
        self.assertEqual(fmt(*parse(block)),block)

    @patch('architect.ask')
    def test_repair(self,ask):
        b=dict(id='B001',size=[7,1,9],origin=[0,65,0],max_corner=[6,65,8],
               entrance=[3,65,0],floors=1,type='Inn',purpose='Shelter')
        shape={'roof':dict(type='gable',overhang=0)}
        p=architect.nao.rule_plan(b,shape,100)
        bad=dict(p,door=dict(wall='north',position=2))
        ask.side_effect=[json.dumps(bad),json.dumps(p)]
        model=Qwen()
        result=architect.design_one(b,'howl',shape,model)
        self.assertEqual(result['door']['position'],3)
        self.assertEqual(model.trace[0]['attempts'],2)
