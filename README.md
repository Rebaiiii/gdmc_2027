# Build directly with GDPC
From the extracted GDMC_Direct directory use Python 3.10+ and install the client with python3 -m pip install -r requirements.txt. Open a backup copy of a Minecraft Java world with the GDMC HTTP Interface mod. Choose an unobstructed area, for example /buildarea set ~-48 0 ~-48 ~47 255 ~47 on ordinary Overworld terrain. Stay in the same world and dimension throughout.

With Qwen running locally or via the SSH tunnel below, generate and place the settlement in one command.

    python3 run.py --gdpc --build --out town

To try two buildings with rules and no model use the following. This also edits Minecraft.

    python3 run.py --gdpc --build --rules --max-buildings 2 --out trial

Omit --build to plan without placing blocks. A new run recomputes the plan. Choose a new output directory per run. Demo coordinates and file inputs cannot be used with --build. This mode saves the plan and datapack as usual but sends blocks through GDPC. Do not run the datapack a second time.

The program compares a fresh terrain scan against the original before placement. This is not an exhaustive structure or world identity check. Existing blocks can be cleared or replaced, including foundations up to four blocks below floors. Use a backup. Placement is batched with block updates disabled and no automatic rollback. If interrupted, the world may be partially built. Check build_status.json for progress. A verified run means the requested changed positions and explicit block states matched a fresh read. Physics or later player changes can still affect the result.

Offline tests from this directory

    python3 -m unittest test_direct
    python3 -m unittest discover -s GDMC_Dynamic

# GDMC settlement planner and Nao architect
Run from the extracted GDMC_Nao directory with Python 3.10+. Choose a fresh output directory for each run. The entry point is run.py.

## Try locally without Minecraft or a model
    python3 run.py --demo plains --rules --out trial
    python3 verify.py
    cd GDMC_Dynamic
    python3 -m unittest -v

## Use Qwen on the L40S
Start the existing vLLM server from the GPU machine with bash GDMC_Dynamic/serve.sh after installing vLLM in its own Linux GPU environment. For Minecraft on another computer use an SSH tunnel from that computer, replacing the login and address.

    ssh -N -L 8000:127.0.0.1:8000 user@gpu-host

With Minecraft Java and the GDMC HTTP Interface mod running, select a build area in the world. Install gdpc in the planner environment. Run either command on the planner computer.

    python3 run.py --gdpc --population 40 --out town
    python3 run.py --world GDMC_Dynamic/examples/world.json --out testtown

--host is the GDPC URL. --url is the vLLM endpoint, default http://127.0.0.1:8000/v1. --model defaults to Qwen/Qwen3-14B. The --rules option skips both model stages. The architect uses Nao's prompts, checker and repair feedback with the same local endpoint as the planner. It requires JSON mode. Three invalid replies for a building stop the run. There is no automatic fallback to rules.

## Handoff
The settlement planner chooses types, quantities, floors, widths along X and depths along Z. Both horizontal sides independently range from 5 through 15, and floor counts range from 1 through 3. Area is the footprint. Within these limits, Qwen can still repeat a design. Python chooses feasible sites and reserves road access. After placement Nao's architect designs each building, keeping the allocated dimensions and exact door offset. Nao's theme supplies roof shape and block tokens. Actual blueprint height including the roof replaces the provisional height before critic review. Foundations below the floor and clearance above the roof are tracked separately in construction_y_range. A failed layout may trigger a smaller settlement proposal.

One settlement_plan.json includes every building's architecture, openings, room labels, global shape, tokens and roads. Temporary individual plans are passed to settlement_build.py via --plans-dir, then removed. The resulting datapack and report.md are in the datapack subdirectory. Room labels do not generate furnishings or room partitions. The compiler uses Nao's original template geometry.

## Provisional files
nao_code/blockstr.py implements parse and fmt for plain block states without NBT. All eight styles/themes and styles/tokens pairs are inferred replacements. Swap in the real files together and run verify.py. The temporary themes use plinths, including wetlands. Nao's stilt landing extends beyond the plot and needs extra road space. The bridge rejects out-of-plot cells. The copy of settlement_build.py also escapes tellraw text and updates report wording.

## Before using a datapack
No script here runs Minecraft commands remotely. The included sample uses invented coordinates. Do not install that sample in a real world. Generate a pack from the matching world, inspect report.md and use a backup or test copy. The generated functions clear space, replace water and air under buildings with dirt, and modify terrain. The clear function cannot restore the original terrain. Check pack format against your Minecraft version. On a test copy install only the generated datapack folder in the world's datapacks directory. Use /reload, /function settlement:go and /function settlement:build. No live Minecraft or GPU inference was verified.

## Dependency files
For the Minecraft client and optional image preview run python3 -m pip install -r requirements.txt from the extracted project root. On the Linux GPU host use a separate environment with python3 -m pip install -r requirements-gpu.txt. Versions are unpinned. The demo with --rules uses the standard library only.

To test real model inference separately from Minecraft, start bash GDMC_Dynamic/serve.sh in one terminal and run python3 run.py --demo plains --max-buildings 2 --out qwen_test in another on the same machine. Inspect qwen_test/settlement_plan.json for backend and model_decisions. Use a fresh output directory for each run.

## Building variety
nao_code/variety.py varies each building on top of Nao's generator: wall and roof blocks, roof pitch, eaves, chimneys, back wings and towers for civic buildings. The choices are saved per building in architecture.variant. Edit MATERIALS there to change the blocks of a theme. Nao's plan_to_roles.py is unchanged. Roads and ground floors replace the surface block, and plots keep three free blocks between them.

nao_code/furnish.py adds furniture based on room names and building purpose. Edit ROOMS there to change it. Chests, furnaces and similar blocks cannot be built over again, so use a fresh area for each build.
