"""Ask an LLM to write a building plan, check it, and send errors back until it passes.

Works with any model:
  --provider openai     any OpenAI-style API (OpenAI, Gemini, Groq, OpenRouter, DeepSeek,
                        and local servers such as Ollama or LM Studio). Set:
                          LLM_API_KEY   your key ("none" for local servers)
                          LLM_BASE_URL  e.g. https://api.openai.com/v1 (default),
                                        https://generativelanguage.googleapis.com/v1beta/openai,
                                        http://localhost:11434/v1 (Ollama)
  --provider anthropic  Claude API. Set LLM_API_KEY.
  --provider manual     no API: writes the prompt to a text file. Paste it into any chat
                        (ChatGPT, Gemini, Claude ...), save the answer to a file, and run
                        again with --reply that_file. If the plan has errors, a repair
                        prompt is written for you to paste next.

Usage:
  python llm_plan.py request.json --provider openai --model MODEL_NAME
  python llm_plan.py request.json --provider manual
  python llm_plan.py request.json --provider manual --reply answer.txt

request.json (what the planner sends):
  {"name": "baker", "purpose": "bakery with the family living upstairs",
   "biome": "temperate plains", "max_width": 9, "max_depth": 9, "entrance": "south"}

On success the plan is saved to ../plans/<name>.json and its role blueprint to
../blueprints/<name>_roles.json.
"""
import argparse, json, os, re, sys, urllib.request
sys.path.insert(0, os.path.dirname(__file__))
from plan_check import check_plan, LIMITS
from plan_to_roles import plan_to_blueprint

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

EXAMPLE = {
    "name": "weaver_house", "purpose": "home",
    "size": {"width": 7, "depth": 9},
    "floors": [{"height": 4, "rooms": ["kitchen", "living room"]},
               {"height": 3, "rooms": ["bedroom"]}],
    "door": {"wall": "south", "position": 3},
    "windows": [{"wall": "east", "floor": 1, "position": 4},
                {"wall": "south", "floor": 2, "position": 2}],
    "roof": "gable",
}

SYSTEM = f"""You design one building for a Minecraft village. You do not place blocks.
You write a short building plan as JSON, and a program builds it.

Reply with ONE JSON object only, no other text. Keys:
- "name": short id (letters, digits, _)
- "purpose": what the building is for
- "size": {{"width": W, "depth": D}}  whole numbers {LIMITS['min_side']}-{LIMITS['max_side']}, walls included.
  width runs west->east, depth runs north->south. Stay within the plot size you are given.
- "floors": list from the ground up, 1-{LIMITS['max_floors']} floors.
  Each {{"height": H, "rooms": [names]}}, H = free blocks above the floor, {LIMITS['min_height']}-{LIMITS['max_height']}.
- "door": {{"wall": W, "position": P}} on the ground floor, on the entrance wall you are given.
- "windows": list of {{"wall": W, "floor": F, "position": P}}, at least one.
- "roof": "gable" or "flat".
Walls are "north", "south", "east", "west". "position" counts blocks along the wall
from its west end (north/south walls) or north end (east/west walls), starting at 0.
0 and the last block are corner posts, so use 1 .. length-2.
If there is more than one floor, a ladder stands against the north wall at position 1:
put no window there. Doors and windows must not share a place.

Example:
{json.dumps(EXAMPLE)}
"""


def user_prompt(req):
    lines = [f"Design: {req['purpose']}.",
             f"Biome / style: {req.get('biome', 'any')} (materials are chosen later; choose sizes, floors, rooms, openings and roof).",
             f"Plot: at most {req.get('max_width', LIMITS['max_side'])} wide and {req.get('max_depth', LIMITS['max_side'])} deep.",
             f"The path reaches the plot from the {req.get('entrance', 'south')}: put the door on the {req.get('entrance', 'south')} wall.",
             f'Use "name": "{req["name"]}".']
    if req.get("notes"):
        lines.append("Notes: " + req["notes"])
    return "\n".join(lines)


def repair_prompt(errors):
    return ("Your plan has these problems:\n" + "\n".join("- " + e for e in errors) +
            "\nFix them and reply with the whole corrected JSON object only.")


def extract_json(text):
    text = re.sub(r"```(?:json)?", "", text)
    start = text.find("{")
    if start < 0:
        raise ValueError("no JSON object in the reply")
    depth = 0
    for i, ch in enumerate(text[start:], start):
        depth += ch == "{"
        depth -= ch == "}"
        if depth == 0:
            return json.loads(text[start:i + 1])
    raise ValueError("the JSON object in the reply is not closed")


def call_openai(messages, model):
    base = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    body = {"model": model, "messages": messages, "temperature": 0.4}
    req = urllib.request.Request(base + "/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json",
                                          "Authorization": "Bearer " + os.environ.get("LLM_API_KEY", "none")})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.load(r)["choices"][0]["message"]["content"]


def call_anthropic(messages, model):
    system = messages[0]["content"]
    body = {"model": model, "max_tokens": 2000, "system": system, "messages": messages[1:]}
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json",
                                          "x-api-key": os.environ["LLM_API_KEY"],
                                          "anthropic-version": "2023-06-01"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return "".join(b.get("text", "") for b in json.load(r)["content"])


def check_reply(text, site):
    try:
        plan = extract_json(text)
    except (ValueError, json.JSONDecodeError) as ex:
        return None, [f"The reply is not valid JSON ({ex})."]
    return plan, check_plan(plan, site)


def save(plan, req):
    plan["name"] = req["name"]
    os.makedirs(os.path.join(ROOT, "plans"), exist_ok=True)
    os.makedirs(os.path.join(ROOT, "blueprints"), exist_ok=True)
    p = os.path.join(ROOT, "plans", req["name"] + ".json")
    b = os.path.join(ROOT, "blueprints", req["name"] + "_roles.json")
    json.dump(plan, open(p, "w"), indent=2)
    json.dump(plan_to_blueprint(plan), open(b, "w"), indent=1)
    print("plan OK ->", p)
    print("blueprint ->", b)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("request")
    ap.add_argument("--provider", choices=["openai", "anthropic", "manual"], required=True)
    ap.add_argument("--model")
    ap.add_argument("--reply", help="manual mode: file with the chat's answer")
    ap.add_argument("--tries", type=int, default=3)
    a = ap.parse_args()

    req = json.load(open(a.request))
    site = {"max_width": req.get("max_width", 99), "max_depth": req.get("max_depth", 99),
            "entrance": req.get("entrance")}
    log_path = os.path.join(ROOT, "plans", req["name"] + "_log.json")
    os.makedirs(os.path.dirname(log_path), exist_ok=True)

    if a.provider == "manual":
        if not a.reply:
            out = os.path.join(ROOT, "plans", req["name"] + "_prompt.txt")
            open(out, "w").write(SYSTEM + "\n\n" + user_prompt(req) + "\n")
            print("Paste this file into the chat, save the answer, then run again with --reply:\n ", out)
            return
        plan, errors = check_reply(open(a.reply, encoding="utf-8").read(), site)
        if not errors:
            save(plan, req)
            return
        out = os.path.join(ROOT, "plans", req["name"] + "_repair_prompt.txt")
        open(out, "w").write(repair_prompt(errors) + "\n")
        print("The plan has problems:")
        print("\n".join("- " + e for e in errors))
        print("Paste this into the same chat, save the new answer, and run with --reply again:\n ", out)
        return

    if not a.model:
        sys.exit("--model is needed with --provider " + a.provider)
    call = call_openai if a.provider == "openai" else call_anthropic
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user_prompt(req)}]
    log = []
    for attempt in range(1, a.tries + 1):
        text = call(messages, a.model)
        plan, errors = check_reply(text, site)
        log.append({"attempt": attempt, "reply": text, "errors": errors})
        print(f"attempt {attempt}: " + ("OK" if not errors else f"{len(errors)} problem(s)"))
        for e in errors:
            print("  -", e)
        if not errors:
            save(plan, req)
            break
        messages += [{"role": "assistant", "content": text},
                     {"role": "user", "content": repair_prompt(errors)}]
    else:
        print(f"No valid plan after {a.tries} tries.")
    json.dump(log, open(log_path, "w"), indent=2)
    print("log ->", log_path)


if __name__ == "__main__":
    main()
