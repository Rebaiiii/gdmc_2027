"""Generate one settlement JSON and compile it with Nao's datapack builder."""
import argparse,json,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'GDMC_Dynamic'))
from planner import demo,plan,Qwen,MODEL

def compile_pack(data,out):
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        source=folder/'settlement.json'
        source.write_text(json.dumps(data))
        for b in data['buildings']:
            (folder/(b['id'].lower()+'.json')).write_text(json.dumps(b['architecture']))
        subprocess.run([sys.executable,str(ROOT/'nao_code/settlement_build.py'),
                        str(source),str(out),'--theme',data['global_architecture']['theme'],
                        '--plans-dir',str(folder)],check=True,stdout=subprocess.DEVNULL)
        funcs=out/'data/settlement/function'
        for b in data['buildings']:
            if not (funcs/('_'+b['id'].lower()+'.mcfunction')).exists():
                raise RuntimeError('Incomplete pack: '+b['id'])

def main():
    parser=argparse.ArgumentParser()
    inputs=parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument('--gdpc',action='store_true')
    inputs.add_argument('--demo')
    inputs.add_argument('--world',type=Path)
    parser.add_argument('--host',default='http://localhost:9000')
    parser.add_argument('--url',default='http://127.0.0.1:8000/v1')
    parser.add_argument('--model',default=MODEL)
    parser.add_argument('--rules',action='store_true')
    parser.add_argument('--population',type=int)
    parser.add_argument('--max-buildings',type=int)
    parser.add_argument('--out',type=Path,default=Path('result'))
    parser.add_argument('--build',action='store_true',help='Apply live GDPC plan directly to the selected build area')
    args=parser.parse_args()
    if args.build and not args.gdpc:
        parser.error('--build requires --gdpc. Demo and file coordinates are offline only.')
    if args.out.exists():
        parser.error('Choose a new --out directory to keep existing builds intact')
    if args.gdpc:
        from minecraft import read_world
        world=read_world(args.host)
    elif args.demo:
        world=demo(args.demo)
    else:
        world=json.loads(args.world.read_text())
    data=plan(world,None if args.rules else Qwen(args.model,args.url),args.population,args.max_buildings)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
        result=Path(tmp)/'complete'
        result.mkdir()
        compile_pack(data,result/'datapack')
        (result/'settlement_plan.json').write_text(json.dumps(data,indent=2))
        result.rename(args.out)
    print(f"Saved {data['building_count']} buildings and {len(data['roads'])} road cells in {args.out}")
    if data['skipped_buildings']:
        print('Left out',len(data['skipped_buildings']),'that did not fit:',', '.join(data['skipped_buildings']))
    if data['validation']['review']!='approve':
        print('Note: critic concerns remain:',data['validation']['critic_concerns'][-1])
    if args.build:
        from direct import build_live
        build_live(data,world,args.host,args.out)

if __name__=='__main__':
    main()
