"""Offline end-to-end check against the generated Minecraft commands."""
from run import *
from architect import THEME
from blockstr import parse

def verify():
    total=0
    for key in THEME:
        data=plan(demo(key))
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'pack'
            compile_pack(data,path)
            for b in data['buildings']:
                func=path/'data/settlement/function'/('_'+b['id'].lower()+'.mcfunction')
                points=[]
                for line in func.read_text().splitlines():
                    if line.startswith('setblock '):
                        _,x,y,z,block=line.split()
                        x,y,z=map(int,(x,y,z))
                        parse(block)
                        assert b['origin'][0]-1<=x<=b['max_corner'][0]+1
                        assert b['origin'][2]-1<=z<=b['max_corner'][2]+1
                        points.append(y)
                assert max(points)==b['max_corner'][1]
                total+=1
    print(total,'buildings compiled within plots')
if __name__=='__main__':
    verify()
