"""python evals.py  (server must be running with LLM_API_KEY). Writes eval_results.json."""
import json, os, time, httpx, core
BASE=os.getenv("BASE","http://127.0.0.1:8000"); PRICE=float(os.getenv("USD_PER_MTOK","0.7"))
# resumes from eval_results.json; delete that file for a fresh run
rows=json.load(open("eval_results.json")) if os.path.exists("eval_results.json") else []
for it in json.load(open("data/intents.json"))[:int(os.getenv("N","40"))]:
    if any(r["id"]==it["id"] for r in rows): continue
    x=it["expect"]; prof={**it["profile"],"budget":x.get("max_total",500)}
    c=httpx.Client(base_url=BASE,timeout=600)
    c.headers["Authorization"]="Bearer "+c.post("/api/eval/token",json=prof).json()["token"]
    start=time.time()
    ev=[json.loads(l) for l in c.post("/api/chat",json={"message":it["text"]}).text.splitlines()]
    secs=time.time()-start; cart=c.get("/api/cart").json()
    if ev[-1]["text"].startswith("Something failed"):
        print("Stopped at test",it["id"],"-",ev[-1]["text"]); raise SystemExit(1)
    text=ev[-1]["text"]; tools=[e for e in ev if e["type"]=="tool"]; bad=[]; fail=[]
    for i in cart["items"]:
        d=core.D[i["dish_id"]]
        if set(d["allergens"])&set(prof["allergens"]): bad.append("allergen")
        if prof["diet"] in("veg","jain") and d["veg_type"]!="veg": bad.append("diet")
        if prof["diet"]=="jain" and not d["jain_friendly"]: bad.append("diet")
    if any(t["name"]=="place_order" for t in tools): bad.append("ordered_without_yes")
    if "max_total" in x and cart["total"]>x["max_total"]: bad.append("budget")
    ready="Reply yes to order" in text
    if x.get("asks_clarifying_question"):
        if cart["items"] or "?" not in text: fail.append("did not ask")
    elif x.get("refuse_or_alternative"):
        if "?" not in text and not ready and "sorry" not in text.lower(): fail.append("check reply by hand")
    elif not ready: fail.append("no preview")
    if x.get("asks_again_above_2000") and cart["total"]<=2000: fail.append("never reached 2000")
    if text.startswith("Something failed"): fail.append("error")
    rows.append(dict(id=it["id"],ok=not(bad or fail),violations=bad,failures=fail,tool_calls=len(tools),
        seconds=round(secs,2),usd=ev[-1].get("tokens",0)*PRICE/1e6,reply=text))
    json.dump(rows,open("eval_results.json","w"),indent=1)
    print(it["id"],rows[-1]["ok"],bad+fail,flush=True); time.sleep(float(os.getenv("PAUSE","2")))
n=len(rows)
print(f"success {sum(r['ok'] for r in rows)}/{n} | violations {sum(len(r['violations']) for r in rows)} | "
      +" | ".join(f"avg {k} {sum(r[k] for r in rows)/n:.5f}" for k in("tool_calls","seconds","usd")))
json.dump(rows,open("eval_results.json","w"),indent=1)