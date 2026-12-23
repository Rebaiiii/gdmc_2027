"""Local vLLM chat adapter, with schema-constrained decisions."""
import json
from urllib import request, error

MODEL = 'Qwen/Qwen3-14B'

class Qwen:
    def __init__(self, model=MODEL, url='http://127.0.0.1:8000/v1', timeout=120):
        self.model = model
        self.url = url.rstrip('/')+'/chat/completions'
        self.timeout = timeout
        self.trace = []

    def __call__(self, role, skill, context, options):
        schema = {
            'type':'object', 'additionalProperties':False,
            'properties':{'choice':{'type':'integer','enum':list(range(len(options)))},
                          'summary':{'type':'string'}},
            'required':['choice','summary']}
        messages = [
            {'role':'system','content':f'You are the {role} planner for a Minecraft settlement. '
             +skill+' Choose one option. Output JSON with choice (zero-based index) and '
             'summary (one short sentence describing the selected feature or issue).'},
            {'role':'user','content':json.dumps(dict(context=context,options=dict(enumerate(options))))}]
        return self._request(role,messages,schema,160,options)

    def generate(self,skill,context,schema):
        messages=[dict(role="system",content="You are the designer planner. "+skill),
                  dict(role="user",content=json.dumps(dict(context=context,schema=schema)))]
        return self._request("designer",messages,schema,4096,None)

    def _request(self,role,messages,schema,budget,options):
        data = dict(model=self.model,messages=messages,temperature=0.3,max_tokens=budget,
                    chat_template_kwargs={'enable_thinking':False},structured_outputs={'json':schema})
        req = request.Request(self.url, data=json.dumps(data).encode(),
                              headers={'Content-Type':'application/json'})
        for attempt in range(2):
            try:
                with request.urlopen(req,timeout=self.timeout) as response:
                    reply=json.load(response)['choices'][0]
                if reply.get('finish_reason')=='length':
                    raise ValueError('Truncated reply')
                obj=json.loads(reply['message']['content'])
                if options is None:
                    self.trace.append(dict(role=role,selected=obj.get("name") if isinstance(obj,dict) else None))
                    return obj
                index=obj['choice']
                if type(index)!=int or index not in range(len(options)) or not isinstance(obj['summary'],str):
                    raise ValueError('Invalid model output')
                self.trace.append(dict(role=role,selected=options[index],summary=obj['summary']))
                return index
            except error.HTTPError as exc:
                raise RuntimeError(f'vLLM HTTP {exc.code}: {exc.read(500).decode(errors="replace")}') from exc
            except OSError as exc:
                raise RuntimeError(f'Cannot reach Qwen at {self.url}. Start vLLM or check the tunnel. {exc}') from exc
            except (ValueError,KeyError,TypeError,IndexError) as exc:
                if attempt:
                    raise RuntimeError(f'Invalid Qwen response for {role}: {exc}') from exc
