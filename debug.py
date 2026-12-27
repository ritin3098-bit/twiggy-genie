"""python debug.py 20  -> shows the tool calls Genie makes for one sample request."""
import json, sys, httpx
B="http://127.0.0.1:8000"
it=next(i for i in json.load(open("data/intents.json")) if i["id"]==int(sys.argv[1]))
t=httpx.post(B+"/api/eval/token",json={**it["profile"],"budget":it["expect"].get("max_total",500)}).json()["token"]
r=httpx.post(B+"/api/chat",json={"message":it["text"]},headers={"Authorization":"Bearer "+t},timeout=600)
print("REQUEST:",it["text"],it["profile"])
for line in r.text.splitlines():
    e=json.loads(line)
    if e["type"]=="tool": print("TOOL:",e["name"],json.dumps(e["args"]),"->",json.dumps(e["result"])[:150])
    else: print("REPLY:",ascii(e["text"][:300]))
