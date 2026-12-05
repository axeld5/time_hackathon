"""
Bill of materials as data: items + edges (output_code <- input_code, ratio), and requirement
explosion by back-propagating demand through the tree (a DAG: shared sub-assemblies are allowed).

- `ratio` = quantity of input per 1 unit of output (here a mass fraction: kg of input per kg of output),
  losses and yields included.
- Leaves are purchased materials (master/materials.csv); internal nodes are manufactured items (items.csv).
- Quantities propagate in the unit of the item whose demand is exploded (tonnes of finished product);
  `refdata.convert` turns them into each material's purchase unit (kg).
- Master data lives in biscuitpilot/master/*.csv; it seeds the `items` and `bom` tables. Runtime code
  reads the tables (`load_edges()`), falling back to the CSV when the table is empty.

Explosion: walk items in topological order (finished goods first); each item pushes its gross
requirement to its inputs: req[input] += req[output] * ratio. One pass is exact for any DAG because
an item is processed only after all of its parents.
"""

from __future__ import annotations

from collections import defaultdict, deque
from pathlib import Path

import numpy as np
import pandas as pd

from .. import refdata

MASTER_DIR = Path(__file__).resolve().parents[1] / "master"
EDGE_COLUMNS = ["output_code", "input_code", "ratio"]


class BomError(ValueError):
    pass


# --------------------------------------------------------------------------- master data
def items_frame() -> pd.DataFrame:
    """Manufactured items from items.csv + purchased materials from materials.csv."""
    made = pd.read_csv(MASTER_DIR / "items.csv", dtype=str)
    mats = pd.DataFrame([{"item_code": m.material_id, "name": m.name, "unit": m.unit, "item_type": "material"}
                         for m in refdata.materials()])
    return pd.concat([made, mats], ignore_index=True)


def edges_from_csv() -> pd.DataFrame:
    df = pd.read_csv(MASTER_DIR / "bom.csv", dtype={"output_code": str, "input_code": str, "comment": str})
    df["ratio"] = df["ratio"].astype(float)
    df["comment"] = df["comment"].fillna("")
    return df


def load_edges() -> pd.DataFrame:
    """BOM edges from the database (falls back to the CSV master data if the table is empty)."""
    from .. import db

    try:
        df = db.query_df("SELECT output_code, input_code, ratio FROM {db}.bom FINAL")
    except Exception:  # noqa: BLE001 - table missing / DB unavailable: use master data
        df = pd.DataFrame()
    return df[EDGE_COLUMNS] if len(df) else edges_from_csv()[EDGE_COLUMNS]


# --------------------------------------------------------------------------- graph
def validate(edges: pd.DataFrame, items: pd.DataFrame | None = None) -> None:
    """Ratios > 0, no self-loop, no cycle, leaves are purchased materials, known item codes."""
    if (edges["ratio"] <= 0).any():
        raise BomError(f"ratios must be > 0: {edges[edges['ratio'] <= 0].to_dict('records')}")
    if (edges["output_code"] == edges["input_code"]).any():
        raise BomError("self-loop in BOM")
    if edges.duplicated(["output_code", "input_code"]).any():
        raise BomError("duplicate BOM edge")
    topological_order(edges)  # raises on cycles
    items = items if items is not None else items_frame()
    known = set(items["item_code"])
    unknown = (set(edges["output_code"]) | set(edges["input_code"])) - known
    if unknown:
        raise BomError(f"unknown item codes in BOM: {sorted(unknown)}")
    materials = set(items.loc[items["item_type"] == "material", "item_code"])
    leaves = set(edges["input_code"]) - set(edges["output_code"])
    if leaves - materials:
        raise BomError(f"BOM leaves must be purchased materials: {sorted(leaves - materials)}")
    if set(edges["output_code"]) & materials:
        raise BomError("a purchased material cannot have inputs")


def topological_order(edges: pd.DataFrame) -> list[str]:
    """Items ordered so that every output comes before its inputs (Kahn). Raises on cycles."""
    children = defaultdict(list)
    indeg: dict[str, int] = defaultdict(int)
    nodes = set(edges["output_code"]) | set(edges["input_code"])
    for out, inp in zip(edges["output_code"], edges["input_code"]):
        children[out].append(inp)
        indeg[inp] += 1
    queue = deque(sorted(n for n in nodes if indeg[n] == 0))
    order = []
    while queue:
        n = queue.popleft()
        order.append(n)
        for c in children[n]:
            indeg[c] -= 1
            if indeg[c] == 0:
                queue.append(c)
    if len(order) != len(nodes):
        raise BomError(f"cycle in BOM among: {sorted(nodes - set(order))}")
    return order


# --------------------------------------------------------------------------- explosion
def explode(demand: dict[str, np.ndarray | float], edges: pd.DataFrame | None = None,
            leaves_only: bool = True) -> dict[str, np.ndarray]:
    """Back-propagate gross requirements through the BOM.

    demand: {item_code: quantity or array of quantities (e.g. one per period)} for any items
    (usually finished goods). Returns {item_code: requirement} for leaves (purchased materials) or,
    with leaves_only=False, for every item reached.
    """
    edges = load_edges() if edges is None else edges
    order = topological_order(edges)
    inputs = defaultdict(list)
    for out, inp, r in zip(edges["output_code"], edges["input_code"], edges["ratio"]):
        inputs[out].append((inp, float(r)))
    req: dict[str, np.ndarray] = {k: np.asarray(v, dtype=float) for k, v in demand.items()}
    for item in order:                       # parents before children
        if item not in req:
            continue
        for inp, ratio in inputs[item]:
            req[inp] = req.get(inp, 0.0) + req[item] * ratio
    if leaves_only:
        outputs = set(edges["output_code"])
        return {k: v for k, v in req.items() if k not in outputs}
    return req


def unit_requirements(item_code: str, edges: pd.DataFrame | None = None) -> dict[str, float]:
    """Purchased-material quantity per 1 unit of `item_code` (the flattened BOM), in the item's unit."""
    return {k: float(v) for k, v in explode({item_code: 1.0}, edges).items()}


def frames_for_db() -> dict[str, pd.DataFrame]:
    """`items` and `bom` table contents from master data (validated)."""
    items, edges = items_frame(), edges_from_csv()
    validate(edges, items)
    return {"items": items, "bom": edges[["output_code", "input_code", "ratio", "comment"]]}
