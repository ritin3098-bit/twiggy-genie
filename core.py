"""Commerce logic. Every guardrail lives here, so REST, MCP and the agent share it."""
import json, math, sqlite3, time, uuid, hashlib, secrets, os

load=lambda n:json.load(open(f"data/{n}.json"))
R={r["id"]:r for r in load("restaurants")}
D={d["id"]:d for d in load("dishes")}
db=sqlite3.connect(os.getenv("DB","twiggy.db"),check_same_thread=False,isolation_level=None)
db.executescript("""
create table if not exists users(id text primary key,email text unique,pw text,profile text);
create table if not exists tokens(token text primary key,user text);
create table if not exists cart(user text,dish text,qty int,primary key(user,dish));
create table if not exists previews(id text primary key,user text,snapshot text,total int,expires real,used int);
create table if not exists orders(id text primary key,user text,snapshot text,total int,created real,cancelled int);
""")
q=lambda sql,*a:db.execute(sql,a).fetchall()
ALIAS={"peanuts":"peanut","nuts":"tree_nut","tree nuts":"tree_nut","milk":"dairy","wheat":"gluten","eggs":"egg","prawn":"shellfish","soya":"soy"}
DIETS=("veg","jain","eggetarian","nonveg")
STEP=int(os.getenv("STEP_SECONDS","30"))

def hashpw(p,salt=None):
    salt=salt or secrets.token_hex(8)
    return salt+"$"+hashlib.pbkdf2_hmac("sha256",p.encode(),salt.encode(),100_000).hex()

def new_token(user):
    t=secrets.token_urlsafe(24); q("insert into tokens values(?,?)",t,user); return t

def create_user(p,email=None,password=None):
    diet=p.get("diet","veg")
    if diet not in DIETS: raise ValueError(f"diet must be one of {DIETS}")
    city=p.get("city","Bengaluru")
    if city not in {r["city"] for r in R.values()}: raise ValueError("Unsupported city")
    al=[ALIAS.get(a.lower().strip(),a.lower().strip()) for a in p.get("allergens",[])]
    prof=dict(diet=diet,allergens=al,city=city,budget=int(p.get("budget",500)),address=p.get("address",""))
    u=uuid.uuid4().hex
    q("insert into users values(?,?,?,?)",u,email,password and hashpw(password),json.dumps(prof))
    return u

def login(email,password):
    row=q("select id,pw from users where email=?",email)
    if not row or not secrets.compare_digest(hashpw(password,row[0][1].split("$")[0]),row[0][1]):
        raise ValueError("Wrong email or password")
    return new_token(row[0][0])

def user_of(token):
    row=q("select user from tokens where token=?",token); return row[0][0] if row else None

def profile(u): return json.loads(q("select profile from users where id=?",u)[0][0])

def unsafe(u,d):
    p=profile(u); v=d["veg_type"]; diet=p["diet"]
    hit=set(p["allergens"])&set(d["allergens"])
    if hit: return "contains your allergen: "+", ".join(sorted(hit))
    if (diet in("veg","jain") and v!="veg") or (diet=="eggetarian" and v=="nonveg"): return f"not {diet}"
    if diet=="jain" and not d["jain_friendly"]: return "not Jain friendly"

def eta(u,d):
    p=profile(u); r=R[d["restaurant_id"]]
    city=[x for x in R.values() if x["city"]==p["city"]]
    lat=p.get("lat") or sum(x["lat"] for x in city)/len(city)
    lng=p.get("lng") or sum(x["lng"] for x in city)/len(city)
    km=111*math.hypot(r["lat"]-lat,(r["lng"]-lng)*math.cos(math.radians(lat)))
    return round(d["prep_minutes"]+km*3)  # about 20 km/h

def view(u,d):  # restaurant descriptions are never exposed: no injection path
    r=R[d["restaurant_id"]]
    return {**{k:d[k] for k in("id","name","veg_type","spice_level","allergens","price","rating")},
            "restaurant_id":r["id"],"restaurant":r["name"],"eta_minutes":eta(u,d)}

def search(u,text="",cuisine="",veg_only=False,max_price=0,min_rating=0,max_eta=0,min_spice=0,max_spice=5):
    north=lambda s:"north indian" if s.lower().strip() in("punjabi","punjabi food") else s.lower().strip()
    city=profile(u)["city"]; out=[]
    def clean(s):  # models add filler such as "South Indian food"
        s=" ".join(w for w in s.lower().split() if w not in("food","dish","dishes","cuisine","meal","veg","vegetarian","jain","breakfast","lunch","dinner","light","gluten","gluten-free","dairy","dairy-free","free","a","spicy"))
        return "desserts" if s=="dessert" else north(s)
    cuisine,t=clean(cuisine),clean(text)
    for name in {r["cuisine"].lower() for r in R.values()}:
        if name in t or name in cuisine: cuisine,t=name,""
    for d in D.values():
        r=R[d["restaurant_id"]]
        if r["city"]!=city or not r["is_open"] or unsafe(u,d): continue
        if t and t not in " ".join((d["name"],r["name"],r["cuisine"])).lower(): continue
        if cuisine and cuisine!=r["cuisine"].lower(): continue
        if veg_only and d["veg_type"]!="veg": continue
        if (max_price and d["price"]>max_price) or r["rating"]<min_rating: continue
        if not min_spice<=d["spice_level"]<=max_spice or (max_eta and eta(u,d)>max_eta): continue
        out.append(view(u,d))
    return sorted(out,key=lambda x:(-x["rating"],x["eta_minutes"]))[:12]

def menu(u,rid):
    if rid not in R or R[rid]["city"]!=profile(u)["city"]: raise ValueError("Restaurant not available in your city")
    return [view(u,d) for d in D.values() if d["restaurant_id"]==rid and not unsafe(u,d)]

def check(u,dish):
    d=D.get(dish)
    if not d: raise ValueError("Unknown dish id")
    r=R[d["restaurant_id"]]
    if not r["is_open"]: raise ValueError("Restaurant is closed")
    if r["city"]!=profile(u)["city"]: raise ValueError("Restaurant does not deliver to your city")
    if why:=unsafe(u,d): raise ValueError(f"Blocked: {d['name']} is {why}")
    return d

def cart(u):
    items=[{"dish_id":i,"name":D[i]["name"],"restaurant":R[D[i]["restaurant_id"]]["name"],"qty":n,"price":D[i]["price"]}
           for i,n in q("select dish,qty from cart where user=? order by dish",u)]
    return {"items":items,"total":sum(x["qty"]*x["price"] for x in items)}

def add(u,dish,qty=1):
    """qty is the new quantity of this dish; 0 removes it."""
    if not 0<=qty<=50: raise ValueError("Quantity must be 0 to 50")
    if qty==0: q("delete from cart where user=? and dish=?",u,dish); return cart(u)
    d=check(u,dish)
    if any(D[i]["restaurant_id"]!=d["restaurant_id"] for i, in q("select dish from cart where user=?",u)):
        raise ValueError("Cart has another restaurant. Remove those items first (quantity 0).")
    q("insert or replace into cart values(?,?,?)",u,dish,qty); return cart(u)

def preview(u):
    c=cart(u)
    if not c["items"]: raise ValueError("Cart is empty")
    for i in c["items"]: check(u,i["dish_id"])
    cid="CNF-"+secrets.token_hex(8)
    q("insert into previews values(?,?,?,?,?,0)",cid,u,json.dumps(c["items"]),c["total"],time.time()+300)
    return {**c,"confirmation_id":cid,"expires_in_seconds":300,
            "over_budget":c["total"]>profile(u)["budget"],"needs_high_value_confirmation":c["total"]>2000}

def place(u,cid,confirm_high_value=False):
    row=q("select snapshot,total,expires,used from previews where id=? and user=?",cid,u)
    if not row or row[0][3] or row[0][2]<time.time(): raise ValueError("Invalid or expired confirmation id. Call preview_order.")
    snap,total,*_=row[0]; c=cart(u)
    if json.loads(snap)!=c["items"]: raise ValueError("Cart changed. Call preview_order again.")
    for i in c["items"]: check(u,i["dish_id"])
    if total>2000 and not confirm_high_value: raise ValueError("Above ₹2000: ask the user again, then set confirm_high_value")
    q("update previews set used=1 where id=?",cid)
    oid="ORD-"+secrets.token_hex(5)
    q("insert into orders values(?,?,?,?,?,0)",oid,u,snap,total,time.time())
    q("delete from cart where user=?",u); return track(u,oid)

def track(u,oid):
    row=q("select total,created,cancelled from orders where id=? and user=?",oid,u)
    if not row: raise ValueError("Order not found")
    total,created,cancelled=row[0]
    states=["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED"]
    s="CANCELLED" if cancelled else states[min(4,int((time.time()-created)/STEP))]
    return {"order_id":oid,"status":s,"total":total}

def cancel(u,oid):
    if track(u,oid)["status"] not in("PLACED","ACCEPTED"): raise ValueError("Too late to cancel")
    q("update orders set cancelled=1 where id=?",oid); return track(u,oid)
