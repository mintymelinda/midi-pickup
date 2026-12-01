#!/usr/bin/env python3
"""Build the Rev A breakaway panel from the accepted sensor and controller layouts.

Run with KiCad's bundled Python (pcbnew).  The result is a single panel PCB:
the nine-sensor bridge, a compact controller PCB, and sacrificial side/bottom
rails.  Mouse-bite tabs are the only material joining the finished boards.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pcbnew

ROOT = Path(__file__).resolve().parent
SENSOR = ROOT / "ads9308v8i-sensor-acquisition-study.kicad_pcb"
CONTROLLER = ROOT / "rev-a-controller.kicad_pcb"
OUTPUT = ROOT / "rev-a.kicad_pcb"
REPORT = ROOT / "rev-a-breakaway-panel.json"

MM = pcbnew.FromMM
TO_MM = pcbnew.ToMM

PANEL_W = 95.55
PANEL_H = 91.55
BRIDGE_H = 20.0
GAP_TOP = 4.0
CTRL_X0 = 3.0
CTRL_X1 = 92.55
CTRL_Y0 = BRIDGE_H + GAP_TOP
CTRL_Y1 = 88.55
PACK_MARGIN = 2.0
PACK_GAP = 1.2
MOUSEBITE_DIA = 0.50
MOUSEBITE_PITCH = 0.80
MOUSEBITE_COUNT = 3
TAB_SPAN = MOUSEBITE_PITCH * (MOUSEBITE_COUNT - 1) + MOUSEBITE_DIA + 0.6

# ADS131M08 and the complete seven-string analog front end are retired.
# The bridge now digitizes the Hall array.  Keep controller-side power,
# Teensy, UI, witness/TRRS, ESD, source selection, VCM and calibration.
REMOVE_REFS = {"U1", "J1"}
for prefix, first, last in (("C", 100, 131), ("R", 100, 132)):
    REMOVE_REFS.update(f"{prefix}{n}" for n in range(first, last + 1))

# The bridge owns J2.  Preserve the controller's two Teensy headers but
# assign unique assembly references in the combined panel.
RENAME_REFS = {"J2": "J8", "J3": "J9"}


def mm_point(x: float, y: float):
    return pcbnew.VECTOR2I(MM(x), MM(y))


def remove_edge_cuts(board):
    for item in list(board.GetDrawings()):
        if item.GetLayer() == pcbnew.Edge_Cuts:
            board.Remove(item)


def add_edge(board, x1, y1, x2, y2, layer=pcbnew.Edge_Cuts):
    shape = pcbnew.PCB_SHAPE()
    shape.SetShape(pcbnew.SHAPE_T_SEGMENT)
    shape.SetStart(mm_point(x1, y1))
    shape.SetEnd(mm_point(x2, y2))
    shape.SetLayer(layer)
    shape.SetWidth(MM(0.05 if layer == pcbnew.Edge_Cuts else 0.15))
    board.Add(shape)


def add_hole(board, x, y, reference):
    fp = pcbnew.FOOTPRINT(board)
    fp.SetReference(reference)
    fp.SetValue("MOUSEBITE_0.5MM")
    fp.Reference().SetVisible(False)
    fp.Value().SetVisible(False)
    pad = pcbnew.PAD(fp)
    pad.SetAttribute(pcbnew.PAD_ATTRIB_NPTH)
    pad.SetShape(pcbnew.PAD_SHAPE_CIRCLE)
    pad.SetSize(mm_point(MOUSEBITE_DIA, MOUSEBITE_DIA))
    pad.SetDrillSize(mm_point(MOUSEBITE_DIA, MOUSEBITE_DIA))
    pad.SetPosition(mm_point(x, y))
    fp.Add(pad)
    board.Add(fp)


def add_tab_holes(board, x, y, axis, next_ref):
    refs = []
    for index in range(MOUSEBITE_COUNT):
        offset = (index - (MOUSEBITE_COUNT - 1) / 2) * MOUSEBITE_PITCH
        hx = x + (offset if axis == "x" else 0)
        hy = y + (offset if axis == "y" else 0)
        ref = f"MB{next_ref + index}"
        add_hole(board, hx, hy, ref)
        refs.append(ref)
    return refs


def net_code(board, name):
    if not name:
        return 0
    nets = board.GetNetsByName()
    if name in nets:
        return nets[name].GetNetCode()
    net = pcbnew.NETINFO_ITEM(board, name)
    board.Add(net)
    return net.GetNetCode()


def normalize_assembly_text(fp):
    fab_layer = pcbnew.B_Fab if fp.GetLayer() == pcbnew.B_Cu else pcbnew.F_Fab
    fp.Reference().SetLayer(fab_layer)
    if fab_layer == pcbnew.B_Fab:
        fp.Reference().SetMirrored(True)
    fp.Reference().SetTextSize(mm_point(0.8, 0.8))
    fp.Reference().SetTextThickness(MM(0.12))
    fp.Value().SetVisible(False)


def transfer_sensor_footprints(panel, sensor):
    sensor_nets = sensor.GetNetsByName()
    sensor_net_names = {net.GetNetCode(): name for name, net in sensor_nets.items()}
    for name in sensor_nets:
        net_code(panel, name)
    transferred = list(sensor.GetFootprints())
    for fp in transferred:
        if fp.GetReference() in {"C110", "C111", "C112", "C113", "C114", "C115", "C116", "C117"}:
            direction = -1 if TO_MM(fp.GetPosition().x) < 52.875 else 1
            fp.Move(pcbnew.VECTOR2I(MM(direction * 0.9), 0))
        for pad in fp.Pads():
            name = sensor_net_names.get(pad.GetNetCode(), "")
            pad.SetNetCode(net_code(panel, name))
        normalize_assembly_text(fp)
        sensor.Remove(fp)
        panel.Add(fp)
    return len(transferred)


def transfer_controller_footprints(panel, controller):
    source_nets = controller.GetNetsByName()
    controller_net_names = {net.GetNetCode(): name for name, net in source_nets.items()}
    for footprint in list(controller.GetFootprints()):
        ref = footprint.GetReference()
        if ref in REMOVE_REFS:
            controller.Remove(footprint)
            continue
        if ref in RENAME_REFS:
            footprint.SetReference(RENAME_REFS[ref])

        # The old controller PCB was unrouted.  Pack the retained circuitry
        # into a compact 89.55 x 64.55 mm daughterboard while preserving each
        # footprint's orientation and pad/net assignments.
        bbox = footprint.GetBoundingBox(False, False)
        width = TO_MM(bbox.GetWidth())
        height = TO_MM(bbox.GetHeight())
        if width <= 0 or height <= 0:
            raise RuntimeError(f"Invalid footprint bounds for {ref}: {width} x {height}")

    retained = list(controller.GetFootprints())
    bounds = []
    for fp in retained:
        box = fp.GetBoundingBox(False, False)
        bounds.append((fp, TO_MM(box.GetWidth()), TO_MM(box.GetHeight())))

    min_x = CTRL_X0 + PACK_MARGIN
    max_x = CTRL_X1 - PACK_MARGIN
    min_y = CTRL_Y0 + PACK_MARGIN
    max_y = CTRL_Y1 - PACK_MARGIN
    x = min_x
    y = min_y
    row_h = 0.0
    # Largest bodies first reduces wasted shelf space; stable ref tie-break
    # makes the generated board deterministic.
    bounds.sort(key=lambda item: (-max(item[1], item[2]), -(item[1] * item[2]), item[0].GetReference()))
    placements = []
    for fp, width, height in bounds:
        if width > (max_x - min_x) or height > (max_y - min_y):
            raise RuntimeError(f"Footprint {fp.GetReference()} cannot fit controller board: {width:.2f} x {height:.2f} mm")
        if x + width > max_x:
            x = min_x
            y += row_h + PACK_GAP
            row_h = 0.0
        if y + height > max_y:
            raise RuntimeError(
                f"Controller packing overflow at {fp.GetReference()}; "
                f"available {max_x-min_x:.2f} x {max_y-min_y:.2f} mm"
            )
        old_box = fp.GetBoundingBox(False, False)
        dx = MM(x) - old_box.GetX()
        dy = MM(y) - old_box.GetY()
        fp.Move(pcbnew.VECTOR2I(dx, dy))
        placements.append({"ref": fp.GetReference(), "x": round(x, 3), "y": round(y, 3),
                           "width": round(width, 3), "height": round(height, 3)})
        x += width + PACK_GAP
        row_h = max(row_h, height)

    # Transfer nets by name, not by source-board integer code.
    for name in source_nets:
        net_code(panel, name)
    for fp in retained:
        for pad in fp.Pads():
            name = controller_net_names.get(pad.GetNetCode(), "")
            pad.SetNetCode(net_code(panel, name))
        normalize_assembly_text(fp)
        controller.Remove(fp)
        panel.Add(fp)
    return placements


def add_panel_outline_and_tabs(panel):
    # The outside panel is a rectangle 95.55 x 91.55 mm.  The bridge remains
    # exactly 95.55 x 20 mm.  The controller daughterboard is 89.55 x 64.55 mm;
    # blank side and bottom rails are sacrificial handling material.
    add_edge(panel, 0, 0, PANEL_W, 0)
    add_edge(panel, PANEL_W, 0, PANEL_W, PANEL_H)
    add_edge(panel, PANEL_W, PANEL_H, 0, PANEL_H)
    add_edge(panel, 0, PANEL_H, 0, 0)
    route_layer = pcbnew.Dwgs_User

    # Bridge perimeter, interrupted only where its three breakaway tabs join
    # the controller.  The bridge's long axis is the panel's long axis.
    bridge_tab_x = [16.0, 47.775, 79.55]
    cursor = 0.0
    for center in bridge_tab_x:
        half = TAB_SPAN / 2
        add_edge(panel, cursor, BRIDGE_H, center - half, BRIDGE_H, route_layer)
        cursor = center + half
    add_edge(panel, cursor, BRIDGE_H, PANEL_W, BRIDGE_H, route_layer)

    # Controller perimeter; gaps in the upper edge match the bridge tabs.
    cursor = CTRL_X0
    for center in bridge_tab_x:
        half = TAB_SPAN / 2
        add_edge(panel, cursor, CTRL_Y0, center - half, CTRL_Y0, route_layer)
        cursor = center + half
    add_edge(panel, cursor, CTRL_Y0, CTRL_X1, CTRL_Y0, route_layer)

    # Breakaway edges to sacrificial side rails and bottom rail.  Two tabs on
    # each side and three along the bottom keep the small daughterboard stable.
    side_tab_y = [43.0, 68.0]
    cursor = CTRL_Y0
    for center in side_tab_y:
        half = TAB_SPAN / 2
        add_edge(panel, CTRL_X0, cursor, CTRL_X0, center - half, route_layer)
        add_edge(panel, CTRL_X1, cursor, CTRL_X1, center - half, route_layer)
        cursor = center + half
    add_edge(panel, CTRL_X0, cursor, CTRL_X0, CTRL_Y1, route_layer)
    add_edge(panel, CTRL_X1, cursor, CTRL_X1, CTRL_Y1, route_layer)

    bottom_tab_x = [24.0, 47.775, 71.55]
    cursor = CTRL_X0
    for center in bottom_tab_x:
        half = TAB_SPAN / 2
        add_edge(panel, cursor, CTRL_Y1, center - half, CTRL_Y1, route_layer)
        cursor = center + half
    add_edge(panel, cursor, CTRL_Y1, CTRL_X1, CTRL_Y1, route_layer)

    next_ref = 1
    for center in bridge_tab_x:
        add_tab_holes(panel, center, BRIDGE_H + GAP_TOP / 2, "y", next_ref)
        next_ref += MOUSEBITE_COUNT
    for center in side_tab_y:
        add_tab_holes(panel, (CTRL_X0 + 0.0) / 2, center, "y", next_ref)
        next_ref += MOUSEBITE_COUNT
        add_tab_holes(panel, (CTRL_X1 + PANEL_W) / 2, center, "y", next_ref)
        next_ref += MOUSEBITE_COUNT
    for center in bottom_tab_x:
        add_tab_holes(panel, center, (CTRL_Y1 + PANEL_H) / 2, "x", next_ref)
        next_ref += MOUSEBITE_COUNT


def main():
    if not SENSOR.exists() or not CONTROLLER.exists():
        raise FileNotFoundError("Expected sensor-study and Rev A controller PCB inputs beside this script")
    sensor = pcbnew.LoadBoard(str(SENSOR))
    controller = pcbnew.LoadBoard(str(CONTROLLER))
    # Start from a clean board so the study's original rectangular Edge.Cuts
    # outline is not carried through; all board contours below are explicit.
    panel = pcbnew.BOARD()
    bridge_footprints = transfer_sensor_footprints(panel, sensor)
    placements = transfer_controller_footprints(panel, controller)
    add_panel_outline_and_tabs(panel)

    # Explicit panel metadata helps downstream reviewers distinguish this
    # manufacturing panel from either finished daughterboard.
    panel.GetDesignSettings().SetBoardThickness(MM(1.6))
    pcbnew.SaveBoard(str(OUTPUT), panel)

    report = {
        "output": OUTPUT.name,
        "panel_mm": [PANEL_W, PANEL_H],
        "bridge_mm": [PANEL_W, BRIDGE_H],
        "controller_mm": [CTRL_X1 - CTRL_X0, CTRL_Y1 - CTRL_Y0],
        "bridge_footprints": bridge_footprints,
        "controller_footprints": len(placements),
        "mousebite_holes": MOUSEBITE_COUNT * (len([16.0, 47.775, 79.55]) + 2 * 2 + 3),
        "breakaway_tabs": 10,
        "profile_layer": "Edge.Cuts",
        "internal_route_layer": "Dwgs.User",
        "mousebite_diameter_mm": MOUSEBITE_DIA,
        "mousebite_pitch_mm": MOUSEBITE_PITCH,
        "sacrificial_material": ["left rail", "right rail", "bottom rail"],
        "controller_placements": placements,
    }
    REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "controller_placements"}, indent=2))


if __name__ == "__main__":
    main()
