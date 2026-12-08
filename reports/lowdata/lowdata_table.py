import sys
import pandas as pd
pd.set_option("display.width", 250)
df = pd.read_csv(sys.argv[1])
METRIC = {"demand": "wape", "price": "wape", "volume": "mase"}
order = ["12", "24", "36", "all"]
for t, m in METRIC.items():
    d = df[df.target == t]
    naive = d[d.set == "seasonal naive"].groupby("split")[m].mean()
    p = d[d.set != "seasonal naive"].groupby(["set", "split", "context"])[m].mean().unstack("context")[order]
    print(f"\n== {t} ({m}); seasonal naive: validation {naive['validation']:.4f}, holdout {naive['holdout']:.4f}")
    print(p.round(4).to_string())
