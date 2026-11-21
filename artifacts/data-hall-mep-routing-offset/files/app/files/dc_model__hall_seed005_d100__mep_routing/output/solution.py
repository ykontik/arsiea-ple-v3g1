#!/usr/bin/env python3
"""Data hall 1 (MDC-2026-014) - coordination model + under-floor MEP routing.

Builds the hall exactly as drawn on A-101/A-301/A-601/A-602/M-101/E-101/F-101
(all values below were read off those sheets and are baked in as literals)
and routes the telecom tray, power busway and chilled-water main.

Why everything is under the floor: A-602 detail 4 / A-301: sprinkler deflector
+3025, 460 mm standoff -> standoff bottom +2565, which is BELOW the 2600 minimum
clear height.  A-602 states "no overhead pathway zone in this hall"; A-301 note 3
makes the access-floor plenum (-600 .. -35, tray top >= 20 below panel underside)
available.  All three services therefore run at one tier each in the plenum.

Units: millimetres everywhere (project length unit = mm).
Usage: python3 solution.py [out.ifc]   (writes reconciliation.json alongside)
"""
import sys
import os
import json
import math
import hashlib
import uuid

import ifcopenshell
import ifcopenshell.guid

OUT_PATH = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "model.ifc")

# ----------------------------------------------------------------------------
# 1. Drawing data (literals)
# ----------------------------------------------------------------------------
TILE = 600.0
ROOM_OUTLINE = [(0, 0), (27000, 0), (27000, 15600), (18600, 15600),
                (18600, 24000), (0, 24000)]          # A-101 (27000 x 24000, 8400 x 8400 notch)
FFL = 0.0
SLAB_TOP = -600.0                                     # A-602 general construction data
PANEL_THK = 35.0
PANEL_UNDERSIDE = -35.0
SOFFIT = 3050.0
CLEAR_HEIGHT = 2600.0
DEFLECTOR = 3025.0
STANDOFF = 460.0
INAISLE_DEFLECTOR = 1890.0                            # A-301 detail 3

# Structural grid (A-101): 7050 / 7200 / 7200 both ways; 600 square columns
GRID_X = {"A": 7050.0, "B": 14250.0, "C": 21450.0}
GRID_Y = {"1": 7050.0, "2": 14250.0, "3": 21450.0}
COL_SIZE = 600.0
COLUMNS = [("A", "1"), ("B", "1"), ("C", "1"), ("A", "2"), ("B", "2"), ("C", "2"),
           ("A", "3"), ("B", "3")]                    # C/3 falls in the no-slab notch

# Cabinet types (A-601 cabinet type schedule): width, depth, RU
CAB_TYPES = {"C2": (600.0, 1070.0, 42), "C1": (600.0, 1200.0, 42),
             "N2": (800.0, 1070.0, 42), "N1": (800.0, 1200.0, 42)}
CAB_HEIGHT = 2000.0
# Rows: centreline y from A-101 chain (3000 / 2935 / 2465 / 2935), depth/facing/sequence A-601
ROWS = {
    "A": dict(yc=3000.0, depth=1200.0, facing="SOUTH", first="D05", last="AJ05", qty=26,
              seq="4C1 CU 4C1 N1 4C1 CU CA 7C1 SP CU 6C1"),
    "B": dict(yc=5935.0, depth=1070.0, facing="NORTH", first="D10", last="AI10", qty=21,
              seq="4C2 CU 3C2 2-600 2C2 2N2 CU CA 2C2 2-600 3C2 CU SP 5C2 2-600"),
    "C": dict(yc=8400.0, depth=1200.0, facing="SOUTH", first="D14", last="AH14", qty=20,
              seq="4C1 CU 3C1 2-600 2C1 CU 2C1 CA N1 2-600 4C1 SP CU 4C1 2-600"),
    "D": dict(yc=11335.0, depth=1070.0, facing="NORTH", first="D19", last="AK19", qty=27,
              seq="5C2 CU 3C2 2N2 3C2 CU CA 8C2 SP CU 6C2"),
}
ROW_X0 = 1800.0            # first tile column D on every row
CROSS_AISLE_EAST = 12600.0  # A-101 note 5: east edge common to every row
CAB_KW, CAB_LOAD = 8.0, 1363.0

# CRAH (A-601): perimeter 1200 x 900 x 2000, front north; tiles B01, P01, AC01, AQ01
PERIM_CRAH = [("CRAH-01", "B01"), ("CRAH-02", "P01"), ("CRAH-03", "AC01"), ("CRAH-04", "AQ01")]
PERIM_W, PERIM_D, CRAH_H = 1200.0, 900.0, 2000.0

# PDUs (A-601 + E-101 plan positions): 762 x 813 x 1959, front flush with row front
PDUS = [  # tag, row, tile, x0 (plan), facing
    ("PDU-01", "A", "AN05", 23400.0, "SOUTH"),
    ("PDU-02", "B", "AM10", 22800.0, "NORTH"),
    ("PDU-03", "C", "AL14", 22400.0, "SOUTH"),
    ("PDU-04", "D", "AO19", 24000.0, "NORTH"),
]
PDU_W, PDU_D, PDU_H = 762.0, 813.0, 1959.0

# Containment CAC-BC (A-602): roof 1530 wide, 55.5 thk, underside +2000, 4 panels, 4 doors 60 x 2055.5
ROOF_W, ROOF_T, ROOF_Z = 1530.0, 55.5, 2000.0
DOOR_T, DOOR_H = 60.0, 2055.5

# Sprinklers (F-101).  94 ceiling heads (grid 1250 + 2500, relocated heads as plotted)
CEIL_HEADS = []
for _y in (1250, 3750, 6250, 8750, 11250):
    for _x in range(1250, 27000, 2500):
        CEIL_HEADS.append((float(_x), float(_y)))
for _x in (1250, 3750, 6250, 8750, 11250, 13750, 16250, 21250):
    CEIL_HEADS.append((float(_x), 13750.0))
for _x in (18750, 23750, 26250):
    CEIL_HEADS.append((float(_x), 14350.0))
for _y in (16250, 18750, 21250, 23750):
    for _x in (1250, 3750, 6250, 8750, 11250, 13750, 17350):
        CEIL_HEADS.append((float(_x), float(_y)))
# 10 in-aisle heads under the containment roof (aisle centre y = 7135)
INAISLE_HEADS = [(x, 7135.0) for x in (2300.0, 4270.0, 6250.0, 7850.0, 10890.0, 13270.0,
                                       15040.0, 16850.0, 18680.0, 20490.0)]
HEAD_R = 40.0

# Services (A-602 pathway schedule, E-101, M-101)
ENTRY = (0.0, 12470.0)     # M-101 / E-101: west wall, 12470 from south wall
TRAY_W, TRAY_H = 683.0, 127.0
BUS_W, BUS_H = 128.0, 147.0
PIPE_OD_BARE, INSUL = 114.3, 25.4
PIPE_OD = 168.3            # M-101 note 4: jacketed OD (>= 114.3 + 2 x 25.4)
BUS_SUPPORT_MAX = 1500.0
BUS_SUPPORT_PITCH = 1400.0

# Under-floor tiers
TOP_LIMIT = PANEL_UNDERSIDE - 20.0          # -55  (A-301 note 3)
TRAY_TOP = TOP_LIMIT - 5.0                  # -60
BUS_TOP = TOP_LIMIT - 5.0                   # -60
Z_TRAY = TRAY_TOP - TRAY_H / 2.0            # -123.5 centreline
Z_BUS = BUS_TOP - BUS_H / 2.0               # -133.5 centreline
Z_CHW = -470.0                              # pipe centreline (jacket -554 .. -386)


# ----------------------------------------------------------------------------
# 2. Derived layout
# ----------------------------------------------------------------------------
def col_index(letters):
    if len(letters) == 1:
        return ord(letters) - 65
    return 26 * (ord(letters[0]) - 64) + (ord(letters[1]) - 65)


def col_letters(i):
    if i < 26:
        return chr(65 + i)
    return chr(64 + i // 26) + chr(65 + i % 26)


def tile_xy(addr):
    letters = "".join(c for c in addr if c.isalpha())
    num = int("".join(c for c in addr if c.isdigit()))
    return col_index(letters) * TILE, (num - 1) * TILE


def tile_of(x, y):
    return "%s%02d" % (col_letters(int(math.floor(x / TILE + 1e-6))), int(math.floor(y / TILE + 1e-6)) + 1)


def parse_seq(seq):
    out = []
    for tok in seq.split():
        if tok == "CA":
            out.append(("CA", 1))
        elif "-" in tok:
            n, w = tok.split("-")
            out.append(("GAP", int(n), float(w)))
        else:
            n = ""
            while tok[0].isdigit():
                n += tok[0]
                tok = tok[1:]
            out.append((tok, int(n) if n else 1))
    return out


RACKS, INROW_CRAH, ROW_EXT = [], [], {}
for rname, r in ROWS.items():
    toks = parse_seq(r["seq"])
    # x of the cross aisle west edge = accumulate up to CA; east edge common 12600
    x = ROW_X0
    ncab, ncu = 0, 0
    y0 = r["yc"] - r["depth"] / 2.0
    last_end = last_x0 = None
    for t in toks:
        if t[0] == "CA":
            x = CROSS_AISLE_EAST
            continue
        if t[0] == "GAP":
            x += t[1] * t[2]
            continue
        typ, n = t
        for _ in range(n):
            if typ in CAB_TYPES:
                w, d, ru = CAB_TYPES[typ]
                assert abs(d - r["depth"]) < 1e-6
                ncab += 1
                RACKS.append(dict(tag="RACK-%s%02d" % (rname, ncab), row=rname, type=typ,
                                  x0=x, y0=y0, w=w, d=d, h=CAB_HEIGHT, ru=ru, facing=r["facing"]))
                last_end, last_x0 = x + w, x
                x += w
            elif typ == "CU":
                ncu += 1
                INROW_CRAH.append(dict(tag="CRAH-%s%02d" % (rname, ncu), row=rname, x0=x, y0=y0,
                                       w=600.0, d=r["depth"], h=CRAH_H, facing=r["facing"]))
                last_end, last_x0 = x + 600.0, x
                x += 600.0
            elif typ == "SP":
                x += 600.0
            else:
                raise ValueError(typ)
    assert ncab == r["qty"], (rname, ncab)
    fx, fy = tile_xy(r["first"])
    lx, ly = tile_xy(r["last"])
    assert abs(fx - ROW_X0) < 1e-6
    assert lx <= last_x0 < lx + TILE, (rname, last_x0, lx)
    ROW_EXT[rname] = (ROW_X0, last_end)
assert len(RACKS) == 94 and len(INROW_CRAH) == 12

# Containment CAC-BC (cold aisle between row B front y=6470 and row C front y=7800)
AISLE_Y0 = ROWS["B"]["yc"] + ROWS["B"]["depth"] / 2.0      # 6470
AISLE_Y1 = ROWS["C"]["yc"] - ROWS["C"]["depth"] / 2.0      # 7800
AISLE_W = AISLE_Y1 - AISLE_Y0                              # 1330
OVERHANG = (ROOF_W - AISLE_W) / 2.0                        # 100 each side onto cabinet tops
DOORS = [1800.0, 11500.0, 12600.0, 21000.0]                # west face x of each 60 mm end door (A-101)
ROOF_SEGS = [(DOORS[0] + DOOR_T, DOORS[1]), (DOORS[2] + DOOR_T, DOORS[3])]
COL_HALF = COL_SIZE / 2.0
ROOF_PANELS = []
for (a, b) in ROOF_SEGS:
    cuts = sorted(gx for gx in GRID_X.values() if a < gx < b)
    s = a
    for gx in cuts:   # coordinator resolution: roof stops at each column face (column in aisle)
        ROOF_PANELS.append((s, gx - COL_HALF))
        s = gx + COL_HALF
    ROOF_PANELS.append((s, b))
assert len(ROOF_PANELS) == 4

# ----------------------------------------------------------------------------
# 3. Routes (centreline polylines; every corner = new segment)
#    Tray: west comb (spine x=1800); busway: entry north of tray, spine x=2560, lines
#    joined at their east end (x=19500) so tray and busway never cross in plan.
# ----------------------------------------------------------------------------
TRAY_PATHS = [
    [(0.0, 12090.0), (1800.0, 12090.0)],
    [(1800.0, 12090.0), (1800.0, 9480.0)],
    [(1800.0, 9480.0), (1800.0, 4080.0)],
    [(1800.0, 9480.0), (18732.0, 9480.0)],
    [(1800.0, 4080.0), (18732.0, 4080.0)],
]
BUS_PATHS = [
    [(0.0, 12850.0), (2560.0, 12850.0)],
    [(2560.0, 12850.0), (2560.0, 10260.0)],
    [(2560.0, 10260.0), (19500.0, 10260.0)],
    [(19500.0, 10260.0), (19500.0, 4860.0)],
    [(19500.0, 4860.0), (2560.0, 4860.0)],
]
_c4 = 1900.0 / math.sqrt(2.0)
CHW_PATHS = [
    [(0.0, 12470.0), (1200.0, 12470.0)],
    [(1200.0, 12470.0), (1200.0, 9867.5)],
    [(1200.0, 9867.5), (1200.0, 4467.5)],
    [(1200.0, 4467.5), (1200.0, 2350.0)],                 # drop to CRAH-01
    [(1200.0, 9867.5), (18732.0, 9867.5)],                # rows C + D header
    [(1200.0, 4467.5), (9600.0, 4467.5)],                 # rows A + B header ...
    [(9600.0, 4467.5), (17400.0, 4467.5)],
    [(17400.0, 4467.5), (round(25800.0 - _c4, 1), 4467.5)],
    [(9600.0, 4467.5), (9600.0, 2350.0)],                 # drop to CRAH-02
    [(17400.0, 4467.5), (17400.0, 2350.0)],               # drop to CRAH-03
    [(round(25800.0 - _c4, 1), 4467.5), (round(25800.0 - _c4, 1), round(450.0 + _c4, 1))],  # CRAH-04
]
DROP_IDX = {"CHW": {3: "CRAH-01", 8: "CRAH-02", 9: "CRAH-03", 10: "CRAH-04"}}

SERVICES = {
    "TELECOM": dict(paths=TRAY_PATHS, z=Z_TRAY, w=TRAY_W, h=TRAY_H, tag="CT-1"),
    "POWER": dict(paths=BUS_PATHS, z=Z_BUS, w=BUS_W, h=BUS_H, tag="BW-1"),
    "CHW": dict(paths=CHW_PATHS, z=Z_CHW, w=PIPE_OD, h=PIPE_OD, tag="CHW-1"),
}


def seg_box(svc, p, q):
    s = SERVICES[svc]
    z = s["z"]
    hw, hh = s["w"] / 2.0, s["h"] / 2.0
    (x0, y0), (x1, y1) = p, q
    if abs(y0 - y1) < 1e-9:   # along X
        return (min(x0, x1), y0 - hw, z - hh, max(x0, x1), y0 + hw, z + hh)
    return (x0 - hw, min(y0, y1), z - hh, x0 + hw, max(y0, y1), z + hh)


def box_gap(a, b):
    """per-axis gaps (negative = overlap depth)"""
    return [max(a[i], b[i]) - min(a[i + 3], b[i + 3]) for i in range(3)]


# ----------------------------------------------------------------------------
# 4. IFC authoring helpers
# ----------------------------------------------------------------------------
f = ifcopenshell.file(schema="IFC4")


def gid(*parts):
    h = hashlib.md5("|".join(str(p) for p in parts).encode()).hexdigest()
    return ifcopenshell.guid.compress(uuid.UUID(h).hex)


def P3(x, y, z):
    return f.createIfcCartesianPoint((float(x), float(y), float(z)))


def P2(x, y):
    return f.createIfcCartesianPoint((float(x), float(y)))


def D3(x, y, z):
    return f.createIfcDirection((float(x), float(y), float(z)))


def ax3(o, z=(0, 0, 1), x=(1, 0, 0)):
    return f.createIfcAxis2Placement3D(P3(*o), D3(*z), D3(*x))


ORIGIN2 = f.createIfcAxis2Placement2D(P2(0, 0), f.createIfcDirection((1.0, 0.0)))

units = f.createIfcUnitAssignment([
    f.createIfcSIUnit(None, "LENGTHUNIT", "MILLI", "METRE"),
    f.createIfcSIUnit(None, "AREAUNIT", None, "SQUARE_METRE"),
    f.createIfcSIUnit(None, "VOLUMEUNIT", None, "CUBIC_METRE"),
    f.createIfcSIUnit(None, "PLANEANGLEUNIT", None, "RADIAN"),
    f.createIfcSIUnit(None, "MASSUNIT", "KILO", "GRAM"),
    f.createIfcSIUnit(None, "POWERUNIT", "KILO", "WATT"),
])
ctx = f.createIfcGeometricRepresentationContext(None, "Model", 3, 1.0e-5, ax3((0, 0, 0)), None)
body_ctx = f.createIfcGeometricRepresentationSubContext("Body", "Model", None, None, None, None,
                                                        ctx, None, "MODEL_VIEW", None)
project = f.createIfcProject(gid("project"), None, "MDC-2026-014 Data Hall 1", "Coordinated MEP model",
                             None, None, None, [ctx], units)
site_pl = f.createIfcLocalPlacement(None, ax3((0, 0, 0)))
site = f.createIfcSite(gid("site"), None, "Meridian Data Center", None, None, site_pl, None, None,
                       "ELEMENT", None, None, None, None, None)
bldg_pl = f.createIfcLocalPlacement(site_pl, ax3((0, 0, 0)))
building = f.createIfcBuilding(gid("building"), None, "Phase 1", None, None, bldg_pl, None, None,
                               "ELEMENT", None, None, None)
storey_pl = f.createIfcLocalPlacement(bldg_pl, ax3((0, 0, 0)))
storey = f.createIfcBuildingStorey(gid("storey"), None, "Data Hall 1", None, None, storey_pl, None, None,
                                   "ELEMENT", 0.0)
f.createIfcRelAggregates(gid("agg", 1), None, None, None, project, [site])
f.createIfcRelAggregates(gid("agg", 2), None, None, None, site, [building])
f.createIfcRelAggregates(gid("agg", 3), None, None, None, building, [storey])

CONTAINED = []
PSETS = []   # (element, name, dict)


def shape(solid):
    rep = f.createIfcShapeRepresentation(body_ctx, "Body", "SweptSolid", [solid])
    return f.createIfcProductDefinitionShape(None, None, [rep])


def rect_solid(w, d, h):
    prof = f.createIfcRectangleProfileDef("AREA", None, ORIGIN2, float(w), float(d))
    return f.createIfcExtrudedAreaSolid(prof, ax3((0, 0, 0)), D3(0, 0, 1), float(h))


def circ_solid(r, h):
    prof = f.createIfcCircleProfileDef("AREA", None, ORIGIN2, float(r))
    return f.createIfcExtrudedAreaSolid(prof, ax3((0, 0, 0)), D3(0, 0, 1), float(h))


FACING_ROT = {"NORTH": 0.0, "SOUTH": 180.0, "EAST": -90.0, "WEST": 90.0}


def placement_box(cx, cy, z, facing="NORTH"):
    """local origin at the footprint centre; local +Y = front direction (rotation about centre)"""
    a = math.radians(FACING_ROT[facing])
    xd = (round(math.cos(a), 12), round(math.sin(a), 12), 0.0)
    return f.createIfcLocalPlacement(storey_pl, ax3((cx, cy, z), (0, 0, 1), xd))


def add(entity_cls, key, name, objtype, pl, rep, predef=None, tag=None, extra=None):
    kw = dict(GlobalId=gid(key), Name=name, ObjectPlacement=pl, Representation=rep)
    if objtype is not None:
        kw["ObjectType"] = objtype
    if tag is not None:
        kw["Tag"] = tag
    if predef is not None:
        kw["PredefinedType"] = predef
    if extra:
        kw.update(extra)
    e = f.create_entity(entity_cls, **kw)
    CONTAINED.append(e)
    return e


def pval(v):
    if isinstance(v, bool):
        return f.createIfcBoolean(v)
    if isinstance(v, int):
        return f.createIfcInteger(v)
    if isinstance(v, float):
        return f.createIfcReal(v)
    return f.createIfcLabel(str(v))


def pset(obj, name, props):
    PSETS.append((obj, name, props))


def common(obj, cat, tag, x0, y0, w, d, h, z0, facing=None, row=None):
    p = dict(Tag=tag, Category=cat, TileAddress=tile_of(x0 + 1e-3, y0 + 1e-3),
             FootprintMinX=float(x0), FootprintMinY=float(y0),
             FootprintMaxX=float(x0 + w), FootprintMaxY=float(y0 + d),
             BottomElevation=float(z0), TopElevation=float(z0 + h))
    if facing:
        p["Facing"] = facing
        p["RotationDeg"] = float(FACING_ROT[facing])
    if row:
        p["Row"] = row
    pset(obj, "Pset_DCM_Common", p)


# ----------------------------------------------------------------------------
# 5. Background: access floor, columns, racks, CRAHs, PDUs, containment, heads
# ----------------------------------------------------------------------------
BOXES = []   # (name, kind, box) for self-check / diagnostics

poly = f.createIfcPolyline([P2(x, y) for (x, y) in ROOM_OUTLINE + [ROOM_OUTLINE[0]]])
floor_prof = f.createIfcArbitraryClosedProfileDef("AREA", "Room outline", poly)
floor_solid = f.createIfcExtrudedAreaSolid(floor_prof, ax3((0, 0, 0)), D3(0, 0, 1), PANEL_THK)
floor = add("IfcCovering", "accessfloor", "Access Floor", "AccessFloor",
            f.createIfcLocalPlacement(storey_pl, ax3((0, 0, -PANEL_THK))), shape(floor_solid),
            predef="FLOORING", tag="AF-1")
pset(floor, "Pset_DCM_AccessFloor", dict(PanelThickness=PANEL_THK, TopElevation=FFL,
                                         TileSize=TILE, PlenumDepth=FFL - SLAB_TOP,
                                         TileGridOrigin="SW internal corner"))
for (x, y) in ROOM_OUTLINE:
    pass

for gx, gy in COLUMNS:
    cx, cy = GRID_X[gx], GRID_Y[gy]
    tag = "COL-%s%s" % (gx, gy)
    e = add("IfcColumn", tag, tag, "StructuralColumn", placement_box(cx, cy, FFL),
            shape(rect_solid(COL_SIZE, COL_SIZE, SOFFIT - FFL)), predef="COLUMN", tag=tag)
    common(e, "Column", tag, cx - COL_HALF, cy - COL_HALF, COL_SIZE, COL_SIZE, SOFFIT - FFL, FFL)
    pset(e, "Pset_DCM_Column", dict(GridLine="%s/%s" % (gx, gy), Width=COL_SIZE, Depth=COL_SIZE,
                                    Height=SOFFIT - FFL, GridX=cx, GridY=cy, HardObstruction=True))
    BOXES.append((tag, "column", (cx - COL_HALF, cy - COL_HALF, SLAB_TOP, cx + COL_HALF, cy + COL_HALF, SOFFIT)))

for rk in RACKS:
    cx, cy = rk["x0"] + rk["w"] / 2.0, rk["y0"] + rk["d"] / 2.0
    e = add("IfcFurniture", rk["tag"], rk["tag"], "Rack", placement_box(cx, cy, FFL, rk["facing"]),
            shape(rect_solid(rk["w"], rk["d"], rk["h"])), predef="USERDEFINED", tag=rk["tag"])
    common(e, "Rack", rk["tag"], rk["x0"], rk["y0"], rk["w"], rk["d"], rk["h"], FFL, rk["facing"], rk["row"])
    pset(e, "Pset_DCM_Rack", dict(Row=rk["row"], CabinetType=rk["type"], Width=rk["w"], Depth=rk["d"],
                                  Height=rk["h"], RU=rk["ru"], FrontFaces=rk["facing"], kWPerCabinet=CAB_KW,
                                  LoadKg=CAB_LOAD, TileAddress=tile_of(rk["x0"], rk["y0"])))
    BOXES.append((rk["tag"], "rack", (rk["x0"], rk["y0"], FFL, rk["x0"] + rk["w"], rk["y0"] + rk["d"], rk["h"])))

ALL_CRAH = []
for tag, tile in PERIM_CRAH:
    x0, y0 = tile_xy(tile)
    ALL_CRAH.append(dict(tag=tag, row="PERIMETER", x0=x0, y0=y0, w=PERIM_W, d=PERIM_D, h=CRAH_H,
                         facing="NORTH", kw=100.0, airflow=20000.0, branch="DN100"))
for c in INROW_CRAH:
    c = dict(c)
    c.update(kw=50.0, airflow=9000.0, branch="DN50")
    ALL_CRAH.append(c)
for c in ALL_CRAH:
    cx, cy = c["x0"] + c["w"] / 2.0, c["y0"] + c["d"] / 2.0
    e = add("IfcUnitaryEquipment", c["tag"], c["tag"], "CRAH", placement_box(cx, cy, FFL, c["facing"]),
            shape(rect_solid(c["w"], c["d"], c["h"])), predef="AIRHANDLER", tag=c["tag"])
    common(e, "CRAH", c["tag"], c["x0"], c["y0"], c["w"], c["d"], c["h"], FFL, c["facing"], c["row"])
    pset(e, "Pset_DCM_CRAH", dict(Placement=c["row"], CapacityKW=c["kw"], AirflowM3h=c["airflow"],
                                  FrontFaces=c["facing"], Service="CHILLED WATER " + c["branch"],
                                  Width=c["w"], Depth=c["d"], Height=c["h"]))
    BOXES.append((c["tag"], "crah", (c["x0"], c["y0"], FFL, c["x0"] + c["w"], c["y0"] + c["d"], c["h"])))

PDU_REC = []
for tag, row, tile, x0, facing in PDUS:
    r = ROWS[row]
    tx, ty = tile_xy(tile)
    if facing == "SOUTH":
        y0 = r["yc"] - r["depth"] / 2.0          # front flush with row front (south face)
    else:
        y0 = r["yc"] + r["depth"] / 2.0 - PDU_D   # front flush with row front (north face)
    assert tx <= x0 < tx + TILE and ty <= y0 < ty + TILE, tag
    cx, cy = x0 + PDU_W / 2.0, y0 + PDU_D / 2.0
    e = add("IfcElectricDistributionBoard", tag, tag, "PDU", placement_box(cx, cy, FFL, facing),
            shape(rect_solid(PDU_W, PDU_D, PDU_H)), predef="DISTRIBUTIONBOARD", tag=tag)
    common(e, "PDU", tag, x0, y0, PDU_W, PDU_D, PDU_H, FFL, facing, row)
    PDU_REC.append(dict(tag=tag, e=e, x0=x0, y0=y0, facing=facing, row=row))
    BOXES.append((tag, "pdu", (x0, y0, FFL, x0 + PDU_W, y0 + PDU_D, PDU_H)))

for i, (a, b) in enumerate(ROOF_PANELS):
    tag = "CAC-BC-R%d" % (i + 1)
    cx, cy = (a + b) / 2.0, (AISLE_Y0 + AISLE_Y1) / 2.0
    e = add("IfcBuildingElementProxy", tag, tag, "ContainmentRoof", placement_box(cx, cy, ROOF_Z),
            shape(rect_solid(b - a, ROOF_W, ROOF_T)), predef="USERDEFINED", tag=tag)
    common(e, "Containment", tag, a, cy - ROOF_W / 2.0, b - a, ROOF_W, ROOF_T, ROOF_Z)
    pset(e, "Pset_DCM_Containment", dict(ContainmentTag="CAC-BC", Contains="ROWS B / C", Part="ROOF PANEL",
                                         RoofWidth=ROOF_W, RoofThickness=ROOF_T, RoofUndersideElevation=ROOF_Z,
                                         AisleWidth=AISLE_W, Overhang=OVERHANG))
    BOXES.append((tag, "containment", (a, cy - ROOF_W / 2.0, ROOF_Z, b, cy + ROOF_W / 2.0, ROOF_Z + ROOF_T)))
for i, dx in enumerate(DOORS):
    tag = "CAC-BC-D%d" % (i + 1)
    cx, cy = dx + DOOR_T / 2.0, (AISLE_Y0 + AISLE_Y1) / 2.0
    e = add("IfcDoor", tag, tag, "ContainmentDoor", placement_box(cx, cy, FFL, "EAST"),
            shape(rect_solid(AISLE_W, DOOR_T, DOOR_H)), predef="DOOR", tag=tag,
            extra=dict(OverallHeight=DOOR_H, OverallWidth=AISLE_W))
    common(e, "Containment", tag, dx, AISLE_Y0, DOOR_T, AISLE_W, DOOR_H, FFL)
    pset(e, "Pset_DCM_Containment", dict(ContainmentTag="CAC-BC", Part="END DOOR", DoorThickness=DOOR_T,
                                         DoorHeight=DOOR_H))
    BOXES.append((tag, "containment", (dx, AISLE_Y0, FFL, dx + DOOR_T, AISLE_Y1, DOOR_H)))

HEADS = []
for i, (x, y) in enumerate(CEIL_HEADS):
    HEADS.append(dict(tag="SPK-C%03d" % (i + 1), x=x, y=y, zdef=DEFLECTOR, ztop=SOFFIT, kind="CEILING"))
for i, (x, y) in enumerate(INAISLE_HEADS):
    HEADS.append(dict(tag="SPK-A%02d" % (i + 1), x=x, y=y, zdef=INAISLE_DEFLECTOR, ztop=ROOF_Z, kind="IN-AISLE"))
assert len(HEADS) == 104
for h in HEADS:
    e = add("IfcFireSuppressionTerminal", h["tag"], h["tag"], "Sprinkler",
            placement_box(h["x"], h["y"], h["zdef"]), shape(circ_solid(HEAD_R, h["ztop"] - h["zdef"])),
            predef="SPRINKLER", tag=h["tag"])
    h["e"] = e
    BOXES.append((h["tag"], "sprinkler", (h["x"] - HEAD_R, h["y"] - HEAD_R, h["zdef"], h["x"] + HEAD_R,
                                          h["y"] + HEAD_R, h["ztop"])))

# ----------------------------------------------------------------------------
# 6. Routes
# ----------------------------------------------------------------------------
SEGS = []   # dict(svc, p, q, box, e)
systems = {}
SYS_DEF = {"TELECOM": ("IfcDistributionSystem", "COMMUNICATION", "Telecom cable tray CT-1"),
           "POWER": ("IfcDistributionSystem", "ELECTRICAL", "Power busway BW-1"),
           "CHW": ("IfcDistributionSystem", "CHILLEDWATER", "Chilled water CHW-1")}
for svc, (cls, pt, nm) in SYS_DEF.items():
    systems[svc] = f.create_entity(cls, GlobalId=gid("sys", svc), Name=nm, ObjectType=svc,
                                   PredefinedType=pt)
SYS_MEMBERS = {k: [] for k in systems}

for svc, s in SERVICES.items():
    for i, (p, q) in enumerate(s["paths"]):
        (x0, y0), (x1, y1) = p, q
        L = math.hypot(x1 - x0, y1 - y0)
        dvec = ((x1 - x0) / L, (y1 - y0) / L, 0.0)
        # local Z = travel direction, local X = horizontal normal, local Y = world up
        xdir = (-dvec[1], dvec[0], 0.0)
        pl = f.createIfcLocalPlacement(storey_pl, ax3((x0, y0, s["z"]), dvec, xdir))
        if svc == "CHW":
            prof = f.createIfcCircleProfileDef("AREA", "DN100 + 25.4 insulation (OD 168.3)", ORIGIN2, PIPE_OD / 2.0)
        else:
            prof = f.createIfcRectangleProfileDef("AREA", "%s %gx%g" % (s["tag"], s["w"], s["h"]), ORIGIN2,
                                                  float(s["w"]), float(s["h"]))
        solid = f.createIfcExtrudedAreaSolid(prof, ax3((0, 0, 0)), D3(0, 0, 1), float(L))
        is_drop = i in DROP_IDX.get(svc, {})
        name = "%s-%02d" % (s["tag"], i + 1)
        if svc == "TELECOM":
            e = add("IfcCableCarrierSegment", name, name, "CableTray", pl, shape(solid),
                    predef="CABLETRAYSEGMENT", tag=name)
        elif svc == "POWER":
            e = add("IfcCableSegment", name, name, "Busway", pl, shape(solid), predef="BUSBARSEGMENT", tag=name)
        else:
            e = add("IfcPipeSegment", name, name, "CHW Drop" if is_drop else "CHW Pipe", pl, shape(solid),
                    predef="RIGIDSEGMENT", tag=name)
        SYS_MEMBERS[svc].append(e)
        SEGS.append(dict(svc=svc, p=p, q=q, L=L, box=seg_box(svc, p, q), e=e, name=name, drop=is_drop,
                         drop_to=DROP_IDX.get(svc, {}).get(i)))

# Busway hangers (E-101 note 4: support at 1500 max) - 20 x 20 rods from busway top to panel underside
SUPPORTS = []
for sg in [s for s in SEGS if s["svc"] == "POWER"]:
    (x0, y0), (x1, y1) = sg["p"], sg["q"]
    n = int(math.ceil(sg["L"] / BUS_SUPPORT_PITCH))
    for k in range(n + 1):
        t = k / float(n)
        SUPPORTS.append((x0 + t * (x1 - x0), y0 + t * (y1 - y0)))
# de-duplicate junction supports
_u = []
for p in SUPPORTS:
    if all(math.hypot(p[0] - q[0], p[1] - q[1]) > 1.0 for q in _u):
        _u.append(p)
SUPPORTS = _u
for i, (x, y) in enumerate(SUPPORTS):
    tag = "BW-1-HGR-%02d" % (i + 1)
    e = add("IfcBuildingElementProxy", tag, tag, "Busway Hanger Support", placement_box(x, y, BUS_TOP),
            shape(rect_solid(20.0, 20.0, PANEL_UNDERSIDE - BUS_TOP)), predef="USERDEFINED", tag=tag)
    pset(e, "Pset_DCM_Support", dict(Service="POWER", SupportsSystem="BW-1", MaxSpacingRequired=BUS_SUPPORT_MAX,
                                     DesignSpacing=BUS_SUPPORT_PITCH))
    BOXES.append((tag, "support", (x - 10, y - 10, BUS_TOP, x + 10, y + 10, PANEL_UNDERSIDE)))

# ----------------------------------------------------------------------------
# 7. Diagnostics (clearances, length split, coverage) -> psets + reconciliation
# ----------------------------------------------------------------------------
def seg_pt_dist2d(p, q, x, y):
    (x0, y0), (x1, y1) = p, q
    dx, dy = x1 - x0, y1 - y0
    t = max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / (dx * dx + dy * dy)))
    return math.hypot(x0 + t * dx - x, y0 + t * dy - y)


DIAG = {"services": {}, "rows": {}, "crah": {}, "pdu": {}, "tray_busway": {}}
for svc in SERVICES:
    segs = [s for s in SEGS if s["svc"] == svc]
    tot = sum(s["L"] for s in segs)
    under = sum(s["L"] for s in segs if s["box"][5] <= FFL)
    DIAG["services"][svc] = dict(total_mm=round(tot, 1), underfloor_mm=round(under, 1),
                                 overhead_mm=round(tot - under, 1), in_clear_band_mm=0.0,
                                 top_elev_mm=round(max(s["box"][5] for s in segs), 1),
                                 bottom_elev_mm=round(min(s["box"][2] for s in segs), 1),
                                 segments=len(segs))

# Row coverage (projection of parallel segments within 2500 of the row centreline)
for rname, r in ROWS.items():
    xa, xb = ROW_EXT[rname]
    DIAG["rows"][rname] = {}
    for svc in SERVICES:
        iv = []
        for s in SEGS:
            if s["svc"] != svc:
                continue
            (x0, y0), (x1, y1) = s["p"], s["q"]
            if abs(y0 - y1) < 1e-9 and abs(y0 - r["yc"]) <= 2500.0:
                lo, hi = max(min(x0, x1), xa), min(max(x0, x1), xb)
                if hi > lo:
                    iv.append((lo, hi))
        iv.sort()
        cov, cur = 0.0, None
        for lo, hi in iv:
            if cur is None or lo > cur[1]:
                if cur:
                    cov += cur[1] - cur[0]
                cur = [lo, hi]
            else:
                cur[1] = max(cur[1], hi)
        if cur:
            cov += cur[1] - cur[0]
        DIAG["rows"][rname][svc] = round(cov / (xb - xa), 4)

for c in ALL_CRAH:
    cx, cy = c["x0"] + c["w"] / 2.0, c["y0"] + c["d"] / 2.0
    d = min(seg_pt_dist2d(s["p"], s["q"], cx, cy) for s in SEGS if s["svc"] == "CHW")
    DIAG["crah"][c["tag"]] = round(d, 1)

chw_segs = [s for s in SEGS if s["svc"] == "CHW"]
for pr in PDU_REC:
    pbox = (pr["x0"], pr["y0"], FFL, pr["x0"] + PDU_W, pr["y0"] + PDU_D, PDU_H)
    best = 1e18
    for s in chw_segs:
        g = box_gap(pbox, s["box"])
        best = min(best, math.sqrt(sum(max(0.0, v) ** 2 for v in g)))
    # vertical clearance: PDU top (+1959) to the CHW jacket top under floor
    vert = PDU_H - max(s["box"][5] for s in chw_segs)
    DIAG["pdu"][pr["tag"]] = dict(min_3d_clearance_to_chw_mm=round(best, 1),
                                  vertical_pdu_top_to_chw_top_mm=round(vert, 1),
                                  chw_in_dedicated_space=False)
    pset(pr["e"], "Pset_DCM_PDU", dict(ServesRow=pr["row"], RatingKVA=225.0, Width=PDU_W, Depth=PDU_D,
                                       Height=PDU_H, FrontFaces=pr["facing"], WorkingSpaceFront=900.0,
                                       DedicatedSpaceAbove=1800.0, MinClearanceToCHW=round(best, 1),
                                       VerticalClearanceTopToCHW=round(vert, 1)))

tray = [s for s in SEGS if s["svc"] == "TELECOM"]
bus = [s for s in SEGS if s["svc"] == "POWER"]
min_tb = 1e18
for t in tray:
    tmin = 1e18
    for b in bus:
        sep = max(box_gap(t["box"], b["box"]))
        tmin = min(tmin, sep)
        DIAG["tray_busway"]["%s|%s" % (t["name"], b["name"])] = round(sep, 1)
    t["min_sep_bus"] = tmin
    min_tb = min(min_tb, tmin)
for b in bus:
    b["min_sep_tray"] = min(max(box_gap(t["box"], b["box"])) for t in tray)

# sprinkler clearances: services whose plan footprint passes under the head
for h in HEADS:
    props = dict(Kind=h["kind"], DeflectorElevation=h["zdef"], StandoffClear=STANDOFF,
                 X=h["x"], Y=h["y"], TileAddress=tile_of(h["x"], h["y"]))
    for svc in SERVICES:
        cl = None
        for s in SEGS:
            if s["svc"] == svc:
                b = s["box"]
                if b[0] <= h["x"] <= b[3] and b[1] <= h["y"] <= b[4]:
                    v = h["zdef"] - b[5]
                    cl = v if cl is None else min(cl, v)
        props["ClearanceBelowDeflector_%s" % svc] = round(cl, 1) if cl is not None else "NONE PASSES UNDER"
    pset(h["e"], "Pset_DCM_Sprinkler", props)

for s in SEGS:
    b = s["box"]
    props = dict(Service=s["svc"], System=SERVICES[s["svc"]]["tag"], StartX=s["p"][0], StartY=s["p"][1],
                 EndX=s["q"][0], EndY=s["q"][1], CentrelineElevation=SERVICES[s["svc"]]["z"],
                 TopElevation=round(b[5], 2), BottomElevation=round(b[2], 2), Length=round(s["L"], 1),
                 Zone="UNDERFLOOR PLENUM", BelowFinishedFloor=True,
                 SectionWidth=float(SERVICES[s["svc"]]["w"]), SectionHeight=float(SERVICES[s["svc"]]["h"]))
    if s["svc"] == "TELECOM":
        props["MinSeparationToBusway"] = round(s["min_sep_bus"], 1)
    if s["svc"] == "POWER":
        props["MinSeparationToTray"] = round(s["min_sep_tray"], 1)
        props["SupportMaxSpacing"] = BUS_SUPPORT_MAX
    if s["svc"] == "CHW":
        props.update(NominalDiameter="DN100", BareOD=PIPE_OD_BARE, InsulationThickness=INSUL,
                     JacketOD=PIPE_OD)
    if s["drop"]:
        props["DropTo"] = s["drop_to"]
        props["Role"] = "Drop"
    pset(s["e"], "Pset_DCM_Route", props)

for svc, sysm in systems.items():
    d = DIAG["services"][svc]
    pset(sysm, "Pset_DCM_RouteSummary", dict(Service=svc, TotalLength=d["total_mm"],
                                             UnderfloorLength=d["underfloor_mm"], OverheadLength=d["overhead_mm"],
                                             ClearHeightBandLength=0.0, EntryX=ENTRY[0], EntryY=ENTRY[1],
                                             Segments=d["segments"],
                                             MinTrayBuswaySeparation=round(min_tb, 1)))
    f.createIfcRelAssignsToGroup(gid("grp", svc), None, None, None, SYS_MEMBERS[svc], None, sysm)
    f.createIfcRelServicesBuildings(gid("srv", svc), None, None, None, sysm, [building])

# ----------------------------------------------------------------------------
# 8. Write relationships, psets, file
# ----------------------------------------------------------------------------
f.createIfcRelContainedInSpatialStructure(gid("contain"), None, "Data hall contents", None, CONTAINED, storey)
for i, (obj, name, props) in enumerate(PSETS):
    ps = f.createIfcPropertySet(gid("pset", i, name), None, name, None,
                                [f.createIfcPropertySingleValue(k, None, pval(v), None) for k, v in props.items()])
    f.createIfcRelDefinesByProperties(gid("rdp", i, name), None, None, None, [obj], ps)

# ----------------------------------------------------------------------------
# 9. Drawing-note reconciliation log (side file, diagnostics only)
# ----------------------------------------------------------------------------
NOTES = [
    ("A-101 note 3", "access-floor tile grid 600 mm, origin SW internal corner", "tile addresses decoded A=0..Z=25, AA=26..; x=col*600, y=(row-1)*600"),
    ("A-101 chain dims", "row centrelines 3000 / 2935 / 2465 / 2935 / 12665", "rows A,B,C,D at y=3000, 5935, 8400, 11335"),
    ("A-101 structural grid", "7050 / 7200 / 7200 both ways, 150 mm off the tile grid", "columns at x,y in {7050,14250,21450}, 600 sq (measured), 0 to +3050"),
    ("A-101 keyed note 1 / dims", "room 27000 x 24000, 8400 x 8400 no-slab notch NE", "access floor outline L-shape"),
    ("A-101 note 4", "cold aisle 1200 clear, hot 1800 clear; contained aisle is the wider", "B-C contained cold aisle = 1330 (6470..7800); hot aisles 1800 verified"),
    ("A-101 note 5", "cross aisle, east edge common", "east edge 12600 from last-tile check of all four rows"),
    ("A-601 cabinet schedule", "bay sequences, depths 1200/1070, qty 26/21/20/27", "94 racks built bay by bay; '2-600' gaps and SP left empty"),
    ("A-601 CRAH schedule", "perimeter 1200x900x2000 at B01,P01,AC01,AQ01; in-row 600 x row depth", "16 CRAHs built"),
    ("A-601 PDU schedule", "762 x 813 x 1959, front flush with row front", "PDU-03 x0=22400 read from E-101 (tile AL14)"),
    ("A-602 containment", "roof 1530 wide x 55.5, underside +2000, 4 panels, 4 doors 60 x 2055.5", "roof split at columns A/1 and B/1 that stand in the contained aisle -> 4 panels; doors at x=1800, 11500, 12600, 21000"),
    ("A-602 pathway schedule", "CT-1 683x127, BW-1 128x147, CHW-1 OD 114.3 insul 25", "sections modelled exactly; CHW jacket OD 168.3 per M-101 note 4"),
    ("A-602 detail 4", "deflector +3025, standoff 460 -> +2565 below 2600 clear height: no overhead pathway zone", "all services routed in the access-floor plenum"),
    ("A-602 general data", "slab -600, panel 35, soffit +3050, clear height 2600, standoff 460", "used as vertical datums; headroom met (nothing overhead)"),
    ("A-301 note 3", "under-floor tray top >= 20 below panel underside", "tray and busway tops at -60 (panel underside -35)"),
    ("A-301 detail 3", "in-aisle head +1890 under roof", "10 in-aisle heads modelled 1890..2000"),
    ("E-101 note 4", "busway support 1500 max", "20x20 hangers at <=1400 centres along every busway segment"),
    ("E-101 note 6", "300 mm tray-busway clearance on one axis", "plan separation >= %.1f mm everywhere (topology chosen so they never cross)" % min_tb),
    ("E-101 note 7", "1800 dedicated space above PDU, no piping", "CHW stays under the floor; never above a PDU"),
    ("E-101 note 8", "900 working space at PDU front", "kept clear (nothing modelled there)"),
    ("M-101 note 3", "CHW to every CRAH, header along every row", "CHW within %.0f mm (plan, centroid) of every CRAH" % max(DIAG["crah"].values())),
    ("M-101 note 4", "DN100 main, OD 168.3 over insulation", "pipe solid modelled at 168.3 OD"),
    ("F-101", "94 ceiling + 10 in-aisle heads; 1250 + 2500 grid, relocated heads", "104 heads at plotted positions"),
    ("F-101 note 5", "460 clear below every deflector", "no service above floor -> clearances >= 3085 (ceiling) / 1950 (in-aisle)"),
    ("E-101 / M-101", "service entry west wall 12470 from south wall", "CHW at y=12470; tray at 12090 and busway at 12850 (+-380) to keep 300 mm clear"),
]
os.makedirs(os.path.dirname(os.path.abspath(OUT_PATH)) or '.', exist_ok=True)
recon = dict(notes=[dict(source=a, note=b, applied=c) for a, b, c in NOTES], diagnostics=DIAG)
try:
    with open(os.path.join(os.path.dirname(os.path.abspath(OUT_PATH)), "reconciliation.json"), "w") as fh:
        json.dump(recon, fh, indent=1)
except OSError:
    pass

# IFC written last
os.makedirs(os.path.dirname(os.path.abspath(OUT_PATH)) or ".", exist_ok=True)
try:
    f.header.file_name.time_stamp = "2026-07-27T00:00:00"
    f.header.file_name.name = os.path.basename(OUT_PATH)
except Exception:
    pass
f.write(OUT_PATH)

