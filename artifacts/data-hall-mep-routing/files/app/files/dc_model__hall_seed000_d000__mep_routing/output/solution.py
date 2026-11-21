"""Data hall 1 (MDC-2026-014, dc_model hall_seed000_d000) - coordination model + overhead MEP routing.

Builds the background (access floor, columns, racks, in-row and perimeter CRAHs, PDUs,
cold-aisle containment, ceiling and in-aisle sprinkler heads) exactly as read from the
seven-sheet drawing set, then routes telecom tray CT-1, busway BW-1 and chilled water CHW-1
as straight axis-aligned segments in the overhead pathway zone (+2600 .. +3115 AFF).

All values below were read off the drawings (A-101, A-301, A-601, A-602, M-101, E-101, F-101)
and are baked in as literals. Units: millimetres. Plan origin = south-west internal corner,
+X east, +Y north, Z = 0 at finished floor (top of access-floor panel).

Usage: python3 solution.py [out.ifc]
"""
import sys
import os
import json

import numpy as np
import ifcopenshell
import ifcopenshell.api
import ifcopenshell.api.project
import ifcopenshell.guid

import uuid as _uuid
_GUID_COUNTER = [0]


def _det_guid():
    _GUID_COUNTER[0] += 1
    return ifcopenshell.guid.compress(
        _uuid.uuid5(_uuid.NAMESPACE_URL, "mdc-2026-014/hall_seed000_d000/%d" % _GUID_COUNTER[0]).hex)


ifcopenshell.guid.new = _det_guid   # deterministic GlobalIds

OUT_PATH = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "model.ifc")

# ----------------------------------------------------------------------------------------
# Drawing data (literals)
# ----------------------------------------------------------------------------------------
TILE = 600.0
ROOM_X, ROOM_Y = 27000.0, 21000.0             # A-101 overall dims
SOFFIT = 3600.0                                # A-301 / A-602
FLOOR_PANEL = 35.0                             # A-602 access floor 35 thk
SLAB_TOP = -900.0
DEFLECTOR = 3575.0                             # A-602 (deflector +3575)
STANDOFF = 460.0                               # A-602 sprinkler standoff
MIN_CLEAR = 2600.0                             # A-602 minimum clear height
CAB_H = 2000.0                                 # A-601 cabinet height
CRAH_H = 2000.0                                # A-601 CRAH height
PDU_W, PDU_D, PDU_H = 762.0, 813.0, 1959.0     # A-601 PDU schedule
ROOF_W, ROOF_T, ROOF_UNDERSIDE = 1400.0, 55.5, 2000.0   # A-602 containment
DOOR_T, DOOR_H = 60.0, 2055.5
INAISLE_DEFLECTOR = 1890.0                     # A-301 detail 3

CAB_TYPES = {"C1": (600.0, "SERVER CABINET, 600 WIDE"),
             "N1": (800.0, "DISTRIBUTOR CABINET, 800 WIDE")}
CAB_DEPTH = 1200.0
CU_W, CU_D = 600.0, 1200.0                     # in-row CRAH 600 x 1200

# Rows: centreline y (A-101), facing (A-601), start x = tile D (A-601 first tile), bay sequence.
# CA = cross aisle; its east edge is common to all rows at x = 11400 (A-101 note 5, verified
# against first/last tile addresses of every row).
CA_EAST = 11400.0
ROWS = [
    ("A", 3000.0, "SOUTH", "4C1 CU 3C1 N1 3C1 CU CA 6C1 SP CU 5C1"),
    ("B", 6000.0, "NORTH", "4C1 CU 5C1 2N1 CU CA 7C1 SP CU 5C1"),
    ("C", 8400.0, "SOUTH", "3C1 CU 6C1 2G600 CU CA N1 4C1 CU SP C1 2G600 3C1"),
    ("D", 11400.0, "NORTH", "4C1 CU 3C1 2N1 2C1 CU CA 7C1 SP CU 5C1"),
    ("E", 13800.0, "SOUTH", "4C1 CU 5C1 N1 C1 CU CA 6C1 SP CU 5C1"),
    ("F", 16800.0, "NORTH", "4C1 CU 5C1 2G600 CU CA 2N1 5C1 SP G600 CU 4C1"),
]
ROW_START_X = 1800.0

COLUMN_SIZE = 600.0
COLUMNS = [(x, y) for y in (8400.0, 16800.0) for x in (8400.0, 16800.0, 25200.0)]
COLUMN_TAGS = {(8400.0, 8400.0): "A1", (16800.0, 8400.0): "B1", (25200.0, 8400.0): "C1",
               (8400.0, 16800.0): "A2", (16800.0, 16800.0): "B2", (25200.0, 16800.0): "C2"}

# Perimeter CRAHs (A-601 tiles B01, P01, AC01, AQ01; plan 1200 x 900; face north)
PERIM_CRAH = [("CRAH-01", 600.0), ("CRAH-02", 9000.0), ("CRAH-03", 16800.0), ("CRAH-04", 25200.0)]
PERIM_W, PERIM_D = 1200.0, 900.0

# PDUs: SW corner x from E-101 plan (tile per A-601), front flush with row front face
PDUS = [("PDU-01", "A", 21000.0), ("PDU-02", "B", 21600.0), ("PDU-03", "C", 21200.0),
        ("PDU-04", "D", 21600.0), ("PDU-05", "E", 21000.0), ("PDU-06", "F", 22000.0)]

# Containment (A-602): two roof panels per aisle, west 1800-10200, east 11400-19800
CONTAINMENT = [("CAC-BC", 7200.0), ("CAC-DE", 12600.0)]
CONT_SEGMENTS = [(1800.0, 10200.0), (11400.0, 19800.0)]
AISLE_W = 1200.0

# Sprinklers (F-101): 9 x 7 ceiling grid 1500 + 3000 typ; two relocated at columns B2 / C2
CEILING_HEADS = []
for j in range(7):
    for i in range(9):
        x, y = 1500.0 + 3000.0 * i, 1500.0 + 3000.0 * j
        if (x, y) == (16500.0, 16500.0):
            x = 16430.0
        if (x, y) == (25500.0, 16500.0):
            y = 16445.0
        CEILING_HEADS.append((x, y))
INAISLE_X = []
for (a, b) in CONT_SEGMENTS:
    INAISLE_X += [a + 500.0 + k * (b - a - 1000.0) / 3.0 for k in range(4)]
HEAD_SIZE = 50.0

# Service entries (M-101 / E-101): west wall, y = 9900
ENTRY = (0.0, 9900.0)

# Services (A-602 pathway schedule)
TRAY_W, TRAY_H = 683.0, 127.0
BUS_W, BUS_H = 128.0, 147.0
CHW_OD, CHW_INS = 114.3, 25.4
CHW_JACKET_OD = 168.3

Z_LOW_BOTTOM = 2605.0                      # tray / busway tier (>= 2600 clear height)
Z_TRAY = Z_LOW_BOTTOM + TRAY_H / 2.0       # centreline
Z_BUS = Z_LOW_BOTTOM + BUS_H / 2.0
Z_CHW = 3000.0                             # top incl. 25.4 insulation 3082.55 / worst 3109.55 < 3115

TRAY_ROUTE = [  # polylines (centreline vertices), plan (x, y)
    [(0, 9560), (800, 9560), (16400, 9560)],          # feeder + C/D header
    [(800, 4100), (800, 9560), (800, 14600)],         # west spine
    [(800, 4100), (16400, 4100)],                     # A/B header
    [(800, 14600), (16720, 14600)],                   # E/F header
]
BUS_ROUTE = [
    [(64, 10230), (64, 15400), (17430, 15400)],       # wall run + E/F header
    [(17430, 4900), (17430, 10300), (17430, 15400)],  # east spine
    [(2830, 10300), (17430, 10300)],                  # C/D header
    [(2830, 4900), (17430, 4900)],                    # A/B header
]
CHW_ROUTE = [
    [(0, 9900), (2000, 9900), (16400, 9900)],         # entry + C/D header
    [(2000, 2000), (2000, 4500), (2000, 9900), (2000, 15300)],  # spine
    [(2000, 4500), (16600, 4500)],                    # A/B header
    [(2000, 15300), (16920, 15300)],                  # E/F header
    [(2000, 2000), (24200, 2000)],                    # perimeter CRAH gallery branch
]


def col_letters(i):
    s = ""
    i0 = i
    while True:
        s = chr(ord("A") + i0 % 26) + s
        i0 = i0 // 26 - 1
        if i0 < 0:
            return s


def tile_addr(x, y):
    return "%s%02d" % (col_letters(int(x // TILE)), int(y // TILE) + 1)


def expand(seq):
    out = []
    for term in seq.split():
        n = 1
        k = 0
        while k < len(term) and term[k].isdigit():
            k += 1
        if k and term[k:] not in ("",):
            n = int(term[:k])
            term = term[k:]
        out += [term] * n
    return out


def layout_rows():
    racks, crahs = [], []
    rows = {}
    for (row, yc, facing, seq) in ROWS:
        x = ROW_START_X
        n_rack = 0
        n_cu = 0
        terms = expand(seq)
        ca_idx = terms.index("CA")
        for idx, t in enumerate(terms):
            if t == "CA":
                x = CA_EAST
                continue
            if t in CAB_TYPES:
                w = CAB_TYPES[t][0]
                n_rack += 1
                racks.append(dict(tag="RACK-%s%02d" % (row, n_rack), row=row, type=t, x0=x, w=w,
                                  yc=yc, d=CAB_DEPTH, facing=facing))
            elif t == "CU":
                w = CU_W
                n_cu += 1
                crahs.append(dict(tag="CRAH-%s%02d" % (row, n_cu), row=row, x0=x, w=w, yc=yc,
                                  d=CU_D, facing=facing, placement="IN ROW"))
            elif t == "SP":
                w = 600.0
            elif t.startswith("G"):
                w = float(t[1:])
            else:
                raise ValueError(t)
            x += w
        rows[row] = dict(yc=yc, x0=ROW_START_X, x1=x, facing=facing)
    return racks, crahs, rows


# ----------------------------------------------------------------------------------------
# IFC scaffolding
# ----------------------------------------------------------------------------------------
api = ifcopenshell.api
f = ifcopenshell.api.project.create_file(version="IFC4")
project = api.run("root.create_entity", f, ifc_class="IfcProject", name="MDC-2026-014 Data Hall 1")
lu = api.run("unit.add_si_unit", f, unit_type="LENGTHUNIT", prefix="MILLI")
au = api.run("unit.add_si_unit", f, unit_type="AREAUNIT")
vu = api.run("unit.add_si_unit", f, unit_type="VOLUMEUNIT")
project.UnitsInContext = f.createIfcUnitAssignment([lu, au, vu])   # fixed order (deterministic)
model_ctx = api.run("context.add_context", f, context_type="Model")
body = api.run("context.add_context", f, context_type="Model", context_identifier="Body",
               target_view="MODEL_VIEW", parent=model_ctx)

site = api.run("root.create_entity", f, ifc_class="IfcSite", name="Meridian Data Center")
building = api.run("root.create_entity", f, ifc_class="IfcBuilding", name="Phase 1")
storey = api.run("root.create_entity", f, ifc_class="IfcBuildingStorey", name="Data Hall Level")
space = api.run("root.create_entity", f, ifc_class="IfcSpace", name="DATA HALL 1")
api.run("aggregate.assign_object", f, relating_object=project, products=[site])
api.run("aggregate.assign_object", f, relating_object=site, products=[building])
api.run("aggregate.assign_object", f, relating_object=building, products=[storey])
api.run("aggregate.assign_object", f, relating_object=storey, products=[space])
for sp in (site, building, storey, space):
    api.run("geometry.edit_object_placement", f, product=sp, matrix=np.eye(4), is_si=True)
storey.Elevation = 0.0
space.LongName = "Data Hall 1 (27000 x 21000)"

STOREY_PL = storey.ObjectPlacement
ORIGIN2D = f.createIfcAxis2Placement2D(f.createIfcCartesianPoint((0.0, 0.0)), None)
contained = []


def pt3(p):
    return f.createIfcCartesianPoint(tuple(float(v) for v in p))


def dir3(d):
    return f.createIfcDirection(tuple(float(v) for v in d))


def local_placement(loc, xdir=(1.0, 0.0, 0.0)):
    ax = f.createIfcAxis2Placement3D(pt3(loc), dir3((0, 0, 1)), dir3(xdir))
    return f.createIfcLocalPlacement(STOREY_PL, ax)


def shape(solid):
    rep = f.createIfcShapeRepresentation(body, "Body", "SweptSolid", [solid])
    return f.createIfcProductDefinitionShape(None, None, [rep])


def add_pset(el, name, props):
    ps = api.run("pset.add_pset", f, product=el, name=name)
    api.run("pset.edit_pset", f, pset=ps, properties=props)


def make(ifc_class, name, predef=None, object_type=None):
    el = api.run("root.create_entity", f, ifc_class=ifc_class, name=name,
                 predefined_type=predef)
    if object_type is not None:
        el.ObjectType = object_type
    contained.append(el)
    return el


ROT = {"NORTH": 0.0, "SOUTH": 180.0, "EAST": -90.0, "WEST": 90.0}


def box_element(el, cx, cy, z0, w, d, h, facing="NORTH"):
    """Rectangular body w (local X) x d (local Y) x h, centred on footprint centre (cx, cy),
    rotated about that centre so local +Y points to the front face."""
    a = np.radians(ROT[facing])
    xdir = (round(np.cos(a), 12), round(np.sin(a), 12), 0.0)
    el.ObjectPlacement = local_placement((cx, cy, z0), xdir)
    prof = f.createIfcRectangleProfileDef("AREA", None, ORIGIN2D, float(w), float(d))
    solid = f.createIfcExtrudedAreaSolid(prof, f.createIfcAxis2Placement3D(pt3((0, 0, 0)), None, None),
                                         dir3((0, 0, 1)), float(h))
    el.Representation = shape(solid)


# ----------------------------------------------------------------------------------------
# Background
# ----------------------------------------------------------------------------------------
racks, inrow, rows = layout_rows()

floor = make("IfcCovering", "ACCESS FLOOR", "FLOORING", None)
box_element(floor, ROOM_X / 2, ROOM_Y / 2, -FLOOR_PANEL, ROOM_X, ROOM_Y, FLOOR_PANEL)
add_pset(floor, "Pset_DCM_AccessFloor", {"TileSize": TILE, "PanelThickness": FLOOR_PANEL,
                                         "TopElevation": 0.0, "PlenumDepth": 865.0,
                                         "StructuralSlabElevation": SLAB_TOP})

for (cx, cy) in COLUMNS:
    c = make("IfcColumn", "COLUMN %s" % COLUMN_TAGS[(cx, cy)], "COLUMN")
    box_element(c, cx, cy, 0.0, COLUMN_SIZE, COLUMN_SIZE, SOFFIT)
    add_pset(c, "Pset_DCM_Column", {"GridRef": COLUMN_TAGS[(cx, cy)], "Width": COLUMN_SIZE,
                                     "Depth": COLUMN_SIZE, "BaseElevation": 0.0, "TopElevation": SOFFIT})

for r in racks:
    el = make("IfcFurniture", r["tag"], "USERDEFINED", "Rack")
    cx = r["x0"] + r["w"] / 2
    box_element(el, cx, r["yc"], 0.0, r["w"], r["d"], CAB_H, r["facing"])
    add_pset(el, "Pset_DCM_Rack", {
        "Tag": r["tag"], "Row": r["row"], "CabinetType": r["type"],
        "Description": CAB_TYPES[r["type"]][1], "Width": r["w"], "Depth": r["d"], "Height": CAB_H,
        "RackUnits": 42, "FrontFacing": r["facing"], "RotationDeg": ROT[r["facing"]],
        "Tile": tile_addr(r["x0"], r["yc"] - r["d"] / 2), "DesignLoadkW": 8.0, "LoadKg": 1363.0})

crah_list = []
for c in inrow:
    el = make("IfcUnitaryEquipment", c["tag"], "USERDEFINED", "CRAH")
    cx = c["x0"] + c["w"] / 2
    box_element(el, cx, c["yc"], 0.0, c["w"], c["d"], CRAH_H, c["facing"])
    add_pset(el, "Pset_DCM_CRAH", {"Tag": c["tag"], "Placement": "IN ROW", "Row": c["row"],
                                   "Width": c["w"], "Depth": c["d"], "Height": CRAH_H,
                                   "CapacitykW": 50.0, "Airflow_m3h": 9000.0,
                                   "FrontFacing": c["facing"], "Service": "CHILLED WATER, DN50",
                                   "Tile": tile_addr(c["x0"], c["yc"] - c["d"] / 2)})
    crah_list.append((c["tag"], c["x0"], c["yc"] - c["d"] / 2, c["x0"] + c["w"], c["yc"] + c["d"] / 2))
for tag, x0 in PERIM_CRAH:
    el = make("IfcUnitaryEquipment", tag, "USERDEFINED", "CRAH")
    box_element(el, x0 + PERIM_W / 2, PERIM_D / 2, 0.0, PERIM_W, PERIM_D, CRAH_H, "NORTH")
    add_pset(el, "Pset_DCM_CRAH", {"Tag": tag, "Placement": "PERIMETER", "Row": "",
                                   "Width": PERIM_W, "Depth": PERIM_D, "Height": CRAH_H,
                                   "CapacitykW": 100.0, "Airflow_m3h": 20000.0,
                                   "FrontFacing": "NORTH", "Service": "CHILLED WATER, DN100",
                                   "Tile": tile_addr(x0, 0.0)})
    crah_list.append((tag, x0, 0.0, x0 + PERIM_W, PERIM_D))

pdu_list = []
for tag, row, x0 in PDUS:
    rr = rows[row]
    if rr["facing"] == "SOUTH":
        y0 = rr["yc"] - CAB_DEPTH / 2
    else:
        y0 = rr["yc"] + CAB_DEPTH / 2 - PDU_D
    el = make("IfcElectricDistributionBoard", tag, "USERDEFINED", "PDU")
    box_element(el, x0 + PDU_W / 2, y0 + PDU_D / 2, 0.0, PDU_W, PDU_D, PDU_H, rr["facing"])
    add_pset(el, "Pset_DCM_PDU", {"Tag": tag, "ServesRow": row, "Width": PDU_W, "Depth": PDU_D,
                                  "Height": PDU_H, "RatingkVA": 225.0, "FrontFacing": rr["facing"],
                                  "WorkingSpace": 900.0, "DedicatedSpaceHeight": 1800.0,
                                  "Tile": tile_addr(x0, y0)})
    pdu_list.append((tag, x0, y0, x0 + PDU_W, y0 + PDU_D))

for ctag, yc in CONTAINMENT:
    for si, (a, b) in enumerate(CONT_SEGMENTS):
        roof = make("IfcBuildingElementProxy", "%s ROOF %d" % (ctag, si + 1), "USERDEFINED",
                    "Containment Roof")
        box_element(roof, (a + b) / 2, yc, ROOF_UNDERSIDE, (b - a) - 2 * DOOR_T, ROOF_W, ROOF_T)
        add_pset(roof, "Pset_DCM_Containment", {"Tag": ctag, "Component": "ROOF",
                                                "RoofWidth": ROOF_W, "RoofThickness": ROOF_T,
                                                "RoofUnderside": ROOF_UNDERSIDE,
                                                "AisleWidth": AISLE_W})
        for di, xd in enumerate((a, b - DOOR_T)):
            door = make("IfcBuildingElementProxy", "%s DOOR %d" % (ctag, 2 * si + di + 1),
                        "USERDEFINED", "Containment Door")
            box_element(door, xd + DOOR_T / 2, yc, 0.0, DOOR_T, AISLE_W, DOOR_H)
            add_pset(door, "Pset_DCM_Containment", {"Tag": ctag, "Component": "END DOOR",
                                                    "DoorThickness": DOOR_T, "DoorHeight": DOOR_H})

head_list = []
for k, (x, y) in enumerate(CEILING_HEADS):
    h = make("IfcFireSuppressionTerminal", "SPK-C%02d" % (k + 1), "SPRINKLER")
    box_element(h, x, y, DEFLECTOR, HEAD_SIZE, HEAD_SIZE, SOFFIT - DEFLECTOR)
    add_pset(h, "Pset_DCM_Sprinkler", {"Tag": "SPK-C%02d" % (k + 1), "Location": "CEILING",
                                       "DeflectorElevation": DEFLECTOR, "KeepClearBelow": STANDOFF,
                                       "Orientation": "PENDENT"})
    head_list.append(("SPK-C%02d" % (k + 1), x, y, DEFLECTOR))
n = 0
for ctag, yc in CONTAINMENT:
    for x in INAISLE_X:
        n += 1
        h = make("IfcFireSuppressionTerminal", "SPK-A%02d" % n, "SPRINKLER")
        box_element(h, x, yc, INAISLE_DEFLECTOR, HEAD_SIZE, HEAD_SIZE,
                    ROOF_UNDERSIDE - INAISLE_DEFLECTOR)
        add_pset(h, "Pset_DCM_Sprinkler", {"Tag": "SPK-A%02d" % n, "Location": "IN-AISLE " + ctag,
                                           "DeflectorElevation": INAISLE_DEFLECTOR,
                                           "KeepClearBelow": STANDOFF, "Orientation": "PENDENT"})
        head_list.append(("SPK-A%02d" % n, x, yc, INAISLE_DEFLECTOR))

# ----------------------------------------------------------------------------------------
# Services
# ----------------------------------------------------------------------------------------
SERVICES = {
    "CT-1": dict(cls="IfcCableCarrierSegment", pre="CABLETRAYSEGMENT", ot="Cable Tray",
                 service="TELECOM", z=Z_TRAY, w=TRAY_W, h=TRAY_H, route=TRAY_ROUTE),
    "BW-1": dict(cls="IfcCableSegment", pre="BUSBARSEGMENT", ot="Busway",
                 service="POWER", z=Z_BUS, w=BUS_W, h=BUS_H, route=BUS_ROUTE),
    "CHW-1": dict(cls="IfcPipeSegment", pre="RIGIDSEGMENT", ot="Chilled Water Pipe",
                  service="CHILLED WATER", z=Z_CHW, w=CHW_OD, h=CHW_OD, route=CHW_ROUTE),
}
segments = []
for stag, s in SERVICES.items():
    systm = api.run("root.create_entity", f, ifc_class="IfcDistributionSystem",
                    name=stag, predefined_type={"CT-1": "COMMUNICATION", "BW-1": "ELECTRICAL",
                                                "CHW-1": "CHILLEDWATER"}[stag])
    members = []
    k = 0
    for poly in s["route"]:
        for p0, p1 in zip(poly[:-1], poly[1:]):
            p0 = (float(p0[0]), float(p0[1]))
            p1 = (float(p1[0]), float(p1[1]))
            if (p1[0] < p0[0]) or (p1[1] < p0[1]):
                p0, p1 = p1, p0
            dx, dy = p1[0] - p0[0], p1[1] - p0[1]
            assert (dx == 0) != (dy == 0), (stag, p0, p1)
            L = abs(dx) + abs(dy)
            k += 1
            name = "%s-%02d" % (stag, k)
            el = make(s["cls"], name, s["pre"])
            el.ObjectType = s["ot"]
            if dx:
                axis, ref = (1, 0, 0), (0, 1, 0)
            else:
                axis, ref = (0, 1, 0), (-1, 0, 0)
            el.ObjectPlacement = local_placement((p0[0], p0[1], s["z"]))
            if stag == "CHW-1":
                prof = f.createIfcCircleProfileDef("AREA", None, ORIGIN2D, CHW_OD / 2)
            else:
                prof = f.createIfcRectangleProfileDef("AREA", None, ORIGIN2D, float(s["w"]), float(s["h"]))
            solid = f.createIfcExtrudedAreaSolid(
                prof, f.createIfcAxis2Placement3D(pt3((0, 0, 0)), dir3(axis), dir3(ref)),
                dir3((0, 0, 1)), float(L))
            el.Representation = shape(solid)
            half_h = (CHW_OD / 2 + CHW_INS) if stag == "CHW-1" else s["h"] / 2
            props = {"SystemTag": stag, "Service": s["service"], "Zone": "OVERHEAD",
                     "Tier": "UPPER" if stag == "CHW-1" else "LOWER",
                     "CentrelineElevation": float(s["z"]),
                     "BottomElevation": float(s["z"] - half_h), "TopElevation": float(s["z"] + half_h),
                     "Length": float(L), "StartX": p0[0], "StartY": p0[1], "EndX": p1[0], "EndY": p1[1],
                     "Width": float(s["w"]), "Height": float(s["h"])}
            if stag == "CHW-1":
                props.update({"NominalSize": "DN100", "OuterDiameter": CHW_OD,
                              "InsulationThickness": CHW_INS, "JacketOuterDiameter": CHW_JACKET_OD})
            add_pset(el, "Pset_DCM_Route", props)
            members.append(el)
            segments.append(dict(tag=stag, name=name, p0=p0, p1=p1, z=s["z"], w=s["w"], h=s["h"],
                                 L=L))
    api.run("system.assign_system", f, products=members, system=systm)

f.createIfcRelContainedInSpatialStructure(ifcopenshell.guid.new(), None, "Data hall contents", None,
                                          contained, storey)
f.header.file_name.time_stamp = "2026-07-27T00:00:00"

f.write(OUT_PATH)

# Optional side file: drawing-note reconciliation log (next to the IFC)
try:
    totals = {}
    for sg in segments:
        totals[sg["tag"]] = totals.get(sg["tag"], 0.0) + sg["L"]
    recon = {
        "notes": [
            {"sheet": "A-602", "note": "Sprinkler standoff 460 below deflector +3575", "applied": "all service tops <= 3115 (CHW incl. 25.4 insulation top 3109.55 worst case)"},
            {"sheet": "A-602", "note": "Minimum clear height 2600", "applied": "tray/busway bottom at 2605; CHW insulated bottom 2890"},
            {"sheet": "A-301", "note": "Deflector 25.4 below soffit +3600 (=3574.6)", "applied": "A-602 governs (+3575); routes clear both"},
            {"sheet": "E-101 n6", "note": "300 mm tray-busway separation on one axis", "applied": "plan separation >= 300 everywhere; tray and busway never cross"},
            {"sheet": "E-101 n7 / M-101 n5", "note": "1800 dedicated space above PDU, no piping", "applied": "no CHW over any PDU footprint (CHW east limit near PDUs is y=2000 line, PDU-01 starts y=2400)"},
            {"sheet": "M-101 n4", "note": "DN100 OD 114.3 + 25 insulation, jacket 168.3", "applied": "modelled OD 114.3; clearance checked with 168.3 and 165.1+25.4 worst case"},
            {"sheet": "E-101 n4", "note": "Busway support 1500 max", "applied": "supports not modelled (optional)"},
            {"sheet": "A-602", "note": "Containment roof 1400 wide, 55.5 thk, underside 2000; doors 60 x 2055.5", "applied": "roof panels between end doors; doors at 1800/10200/11400/19800"},
            {"sheet": "F-101", "note": "Ceiling heads 1500 + 3000 typ; relocated at columns B2, C2", "applied": "(16430,16500) and (25500,16445) from plan"},
            {"sheet": "F-101 n8 / A-301 d3", "note": "In-aisle heads deflector +1890 beneath roofs", "applied": "8 per aisle"},
        ],
        "route_lengths_mm": totals,
    }
    with open(os.path.join(os.path.dirname(os.path.abspath(OUT_PATH)), "reconciliation.json"), "w") as fh:
        json.dump(recon, fh, indent=1)
except Exception:
    pass
