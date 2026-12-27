import json, os, uvicorn
from typing_extensions import TypedDict
from mcp.server.fastmcp import FastMCP, Context
from starlette.responses import JSONResponse, FileResponse, StreamingResponse
import core, agent

PORT=int(os.getenv("PORT","8000"))
mcp=FastMCP("twiggy",host="0.0.0.0",port=PORT,stateless_http=True,json_response=True)
class Dish(TypedDict):
    id:str; name:str; veg_type:str; spice_level:int; allergens:list[str]; price:int; rating:float
    restaurant_id:str; restaurant:str; eta_minutes:int
class Item(TypedDict):
    dish_id:str; name:str; restaurant:str; qty:int; price:int
class Cart(TypedDict):
    items:list[Item]; total:int
class Preview(Cart):
    confirmation_id:str; expires_in_seconds:int; over_budget:bool; needs_high_value_confirmation:bool
class Order(TypedDict):
    order_id:str; status:str; total:int

def who(ctx):
    return core.user_of(ctx.request_context.request.headers.get("authorization","")[7:])

@mcp.tool()
def search_restaurants(ctx:Context,text:str="",cuisine:str="",veg_only:bool=False,max_price:int=0,min_rating:float=0,max_eta:int=0,min_spice:int=0,max_spice:int=5)->list[Dish]:
    """Search safe dishes from open restaurants in the user's city. text matches one dish or restaurant name. cuisine is exact, e.g. Chinese."""
    return core.search(who(ctx),text,cuisine,veg_only,max_price,min_rating,max_eta,min_spice,max_spice)
@mcp.tool()
def get_menu(ctx:Context,restaurant_id:str)->list[Dish]:
    """Menu filtered to the user's diet and allergens."""
    return core.menu(who(ctx),restaurant_id)
@mcp.tool()
def add_to_cart(ctx:Context,dish_id:str,quantity:int=1)->Cart:
    """Set a dish's quantity in the cart. 0 removes it."""
    return core.add(who(ctx),dish_id,quantity)
@mcp.tool()
def view_cart(ctx:Context)->Cart:
    """Show the cart."""
    return core.cart(who(ctx))
@mcp.tool()
def preview_order(ctx:Context)->Preview:
    """Preview the cart and get a confirmation id. Show it to the user and wait for yes."""
    return core.preview(who(ctx))
@mcp.tool()
def place_order(ctx:Context,confirmation_id:str,confirm_high_value:bool=False)->Order:
    """Place the order only after the user said yes to the preview."""
    return core.place(who(ctx),confirmation_id,confirm_high_value)
@mcp.tool()
def track_order(ctx:Context,order_id:str)->Order:
    """Order status."""
    return core.track(who(ctx),order_id)
@mcp.tool()
def cancel_order(ctx:Context,order_id:str)->Order:
    """Cancel before preparation starts."""
    return core.cancel(who(ctx),order_id)

def api(path,method="POST"):
    def wrap(fn):
        async def handler(req):
            try:
                body=await req.json() if method=="POST" else {}
                return await fn(req,body)
            except Exception as e: return JSONResponse({"error":str(e)},400)
        mcp.custom_route(path,methods=[method])(handler)
    return wrap
def token_of(req): return req.headers.get("authorization","")[7:]

@api("/","GET")
async def home(req,b): return FileResponse("index.html")
@api("/api/eval/token")
async def eval_token(req,b): return JSONResponse({"token":core.new_token(core.create_user(b))})
@api("/api/signup")
async def signup(req,b):
    if not b.get("email") or len(b.get("password",""))<8: raise ValueError("Email and 8+ character password required")
    return JSONResponse({"token":core.new_token(core.create_user(b,b["email"],b["password"]))})
@api("/api/login")
async def login(req,b): return JSONResponse({"token":core.login(b["email"],b["password"])})
@api("/api/cart","GET")
async def get_cart(req,b):
    u=core.user_of(token_of(req))
    return JSONResponse(core.cart(u)) if u else JSONResponse({"error":"unauthorized"},401)
@api("/api/chat")
async def chat(req,b):
    t=token_of(req)
    if not core.user_of(t): return JSONResponse({"error":"unauthorized"},401)
    async def stream():
        try:
            async for e in agent.run(t,b["message"],f"http://127.0.0.1:{PORT}/mcp"): yield json.dumps(e)+"\n"
        except Exception as e:
            while getattr(e,"exceptions",None): e=e.exceptions[0]  # unwrap TaskGroup errors
            yield json.dumps({"type":"text","text":f"Something failed: {e}"})+"\n"
    return StreamingResponse(stream(),media_type="application/x-ndjson")

class Auth:
    def __init__(self,app): self.app=app
    async def __call__(self,scope,receive,send):
        if scope["type"]=="http" and scope["path"].startswith("/mcp"):
            h=dict(scope["headers"]).get(b"authorization",b"").decode()
            if not core.user_of(h[7:]):
                return await JSONResponse({"error":"unauthorized"},401)(scope,receive,send)
        await self.app(scope,receive,send)

if __name__=="__main__": uvicorn.run(Auth(mcp.streamable_http_app()),host="0.0.0.0",port=PORT)
