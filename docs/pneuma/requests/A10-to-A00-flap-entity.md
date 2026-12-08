# Richiesta A10 → A00: entità "lembo fra due camere" (flap)

**Data:** 2026-12-08 · **Da:** A10 (prototipo UI) · **Contratto:** C2 Design · **Stato:** aperta

## Problema
U7 (caso guida) è fatto di camere collegate da lembi di tessuto. In C2 un lembo si esprime solo come
`Panel` + due `Seam` con `EdgeRef` ai bordi di altri pannelli. Ma una `Rib` (tubo) non ha bordi
espliciti nel Design: il "lato del tubo rivolto verso l'altro tubo" esiste solo dopo la compilazione (A02).
La UI non può quindi creare un lembo senza conoscere la mesh.

## Proposta
Aggiungere a C2 un'entità di alto livello, compilata da A02 in `Panel` + 2 `Seam`:

```python
@dataclass
class FlapEdge:
    rib: str                        # id della Rib
    span: tuple[float, float]       # tratto in frazione della lunghezza d'arco della spina, 0 ≤ s0 < s1 ≤ 1
    side: Literal["facing"] | float = "facing"   # "facing" = verso l'altro tubo, oppure angolo (rad) attorno alla spina

@dataclass
class Flap:
    id: str; fabric_id: str
    a: FlapEdge; b: FlapEdge
    ease: float = 0.0               # larghezza in più rispetto alla distanza fra le superfici dei tubi
    grain_angle: float = 0.0        # rad, ordito rispetto alla direzione a→b
    pretension: float = 0.0         # N/m
    seam_kind: Literal["sew", "weld", "zip"] = "sew"
```

Validazione proposta (già nel prototipo, `pneuma_app/ui/model.py`): `E-DOC-0301` costa mancante,
`E-DOC-0302` tratto vuoto, `E-DOC-0303` lembo su una sola costa, `E-DOC-0304` tessuto mancante.

## Aggiornamento (modalità Advanced)
Il prototipo aggiunge anche: `Flap.attach = {mode: "continuous"|"points", count}`, `Flap.free_edge = {shape: "straight"|"scallop", depth}`,
`FlapEdge.side` numerico (rad). E sulla `Rib`: `section = {shape: "circle"|"ellipse"|"pillow"|"rounded_rect", aspect, roll, corner}`
(superellisse; `radius` = semi-altezza) e, solo lato UI, `ui = {points: [[x, y, z, r]], mode: "arch"|"free", smooth, arch_height}`
da cui si ricavano `spine` e `radius` campionati di C2. Proposta: aggiungere `section` a C2 `Rib`.

## Adattatore locale nel frattempo
Il prototipo tiene una sezione `flaps` nel documento con esattamente questi campi (`side` implicito = "facing").
