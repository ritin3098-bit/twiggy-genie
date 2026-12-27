"""Guardrail checks, no LLM needed: python smoke_test.py"""
import os; os.environ["DB"]=":memory:"
import core
u=core.create_user({"diet":"veg","allergens":["peanuts"],"city":"Bengaluru"})
def blocked(f,*a):
    try: f(*a)
    except ValueError: return True
    return False
assert blocked(core.add,u,"D0002")                       # non-veg
assert blocked(core.place,u,"CNF-fake")                  # no preview
assert all("peanut" not in d["allergens"] and d["veg_type"]=="veg" for d in core.search(u))
d=core.search(u)[0]["id"]; core.add(u,d); p=core.preview(u); core.add(u,d,2)
assert blocked(core.place,u,p["confirmation_id"])        # cart changed
p=core.preview(u); other=core.create_user({"city":"Bengaluru"})
assert blocked(core.place,other,p["confirmation_id"])    # another user
assert core.place(u,p["confirmation_id"])["status"]=="PLACED"
assert blocked(core.place,u,p["confirmation_id"])        # reuse
core.add(u,d,50); p=core.preview(u)
assert p["needs_high_value_confirmation"] and blocked(core.place,u,p["confirmation_id"])
print("all guardrail checks passed")
