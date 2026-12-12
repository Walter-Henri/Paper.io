"""Recalcula a ordem dos mapas a partir de assets/data/state_outlines.json.

A área sai do shoelace sobre (lon*cos(lat_média), lat), que corrige o
achatamento leste-oeste. Não vale usar a área depois do project_polygon():
lá cada estado é escalado pra caber no mundo 764x764, então a área ajustada
mede o formato (compacto ou fino), não o tamanho de verdade — o DF cairia
pra 23º e PE iria pra 1º. Uso: python scripts/compute_state_order.py
O esperado na saída: DF (0.4646) em 1º e Amazonas (127.7958) em 27º.
"""
import json, math, os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from src.core.brazil_maps import STATE_ORDER, STATE_AREAS

def area(ring):
    lats = [p[1] for p in ring]
    kx = math.cos(math.radians((min(lats) + max(lats)) / 2))
    return abs(sum((x1 * kx) * y2 - (x2 * kx) * y1
                   for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]))) / 2

def main():
    path = os.path.join(os.path.dirname(__file__), "..", "assets", "data", "state_outlines.json")
    data = json.load(open(path, encoding="utf-8"))
    computed = sorted(data, key=lambda k: area(data[k]))
    for i, name in enumerate(computed, 1):
        print(f"{i:2d} {name:25s} {area(data[name]):.4f}")
    assert computed == STATE_ORDER, "STATE_ORDER divergente do cálculo"
    assert all(abs(area(data[k]) - STATE_AREAS[k]) < 1e-3 for k in data)
    print("OK: STATE_ORDER == ordem por área geográfica (27 estados)")

if __name__ == "__main__":
    main()
