import io
from unittest.mock import patch
import unittest
from planner import *

def response(obj):
    return io.BytesIO(json.dumps(dict(choices=[dict(message=dict(content=json.dumps(obj)))])).encode())

class QwenTests(unittest.TestCase):
    @patch('qwen.request.urlopen')
    def test_model_controls_plan(self,send):
        roles=set()
        def fake(req,timeout):
            payload=json.loads(req.data)
            self.assertFalse(payload['chat_template_kwargs']['enable_thinking'])
            msgs=payload['messages']
            if 'response_format' in payload:
                import re
                roles.add('architect')
                wall,pos=re.search(r'door on (\w+) at position (\d+)',msgs[1]['content']).groups()
                return response(dict(size=dict(width=8,depth=6),purpose='House boat crews',
                    floors=[dict(height=3,rooms=['Cabin'])]*2,
                    door=dict(wall=wall,position=int(pos)),
                    windows=[dict(wall='west',floor=2,position=2)]))
            role=msgs[0]['content'].split()[3]
            roles.add(role)
            data=json.loads(msgs[1]['content'])
            if role=='designer':
                self.assertIn('groups',payload['structured_outputs']['json']['properties'])
                return response(dict(name='Riverbend',groups=[dict(type='Canal lodge',
                    district='housing',purpose='House boat crews',quantity=8,width=8,
                    depth=6,floors=2)]))
            choice=int(role in ('terrain','designer') or (role=='critic' and not data['context']['previous']))
            self.assertIn(choice,payload['structured_outputs']['json']['properties']['choice']['enum'])
            return response(dict(choice=choice,summary='Improve access'))
        send.side_effect=fake
        p=plan(demo('forest'),Qwen())
        self.assertEqual(p['terrain']['strategy'],'level')
        self.assertEqual(p['buildings'][-1]['type'],'Canal lodge')
        self.assertEqual(len(p['buildings']),8)
        self.assertEqual(len(set(p['districts']['housing'])),8)
        self.assertEqual(p['road_network']['connects'],p['districts']['housing'])
        self.assertEqual(p['revision_history'],['Improve access'])
        self.assertEqual(roles,{'terrain','designer','zoning','infrastructure','critic','architect'})
        self.assertEqual(send.call_count,len(p['model_decisions']))

    @patch('qwen.request.urlopen')
    def test_no_silent_fallback(self,send):
        send.side_effect=lambda *a,**kw: response(dict(choice=999,summary='Invalid'))
        with self.assertRaises(RuntimeError):
            plan(demo('desert'),Qwen())
        self.assertEqual(send.call_count,2)
