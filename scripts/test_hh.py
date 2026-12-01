import sys, time
sys.path.insert(0, ".")
from app.sources import hhlike
t0 = time.time()
items = hhlike.hh.search("python", region={"areas": ["1"]}, budget=400, detail_limit=0)
print("Москва: собрано", len(items), "за", round(time.time() - t0), "сек", flush=True)
