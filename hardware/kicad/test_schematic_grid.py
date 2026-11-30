from pathlib import Path
import re
import unittest

ROOT = Path(__file__).parent
GRID_MM = 1.27
COORDINATE_RE = re.compile(r'\((?:at|xy|start|end)\s+(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)')


def block_end(source, start):
    depth = 0
    quoted = False
    escaped = False
    for index in range(start, len(source)):
        char = source[index]
        if quoted:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                quoted = False
            continue
        if char == '"':
            quoted = True
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return index + 1
    raise AssertionError("unbalanced schematic S-expression")


def on_connection_grid(value):
    return abs(value / GRID_MM - round(value / GRID_MM)) < 1e-6


def schematic_global_geometry(source):
    library_start = source.index("(lib_symbols")
    library_end = block_end(source, library_start)
    rest = source[library_end:]
    symbol_blocks = []
    cursor = 0
    while True:
        start = rest.find("(symbol\n", cursor)
        if start < 0:
            break
        end = block_end(rest, start)
        symbol_blocks.append(rest[start:end])
        cursor = end

    # Remove symbol instances; their first (at ...) is the origin and later
    # (at ...) coordinates are text fields shifted by the same symbol delta.
    non_symbol = rest
    for index, block in enumerate(symbol_blocks):
        non_symbol = non_symbol.replace(block, f"__SYMBOL_{index}__", 1)

    coordinates = [(float(x), float(y)) for x, y in COORDINATE_RE.findall(non_symbol)]
    origins = []
    for block in symbol_blocks:
        match = COORDINATE_RE.search(block)
        if not match:
            raise AssertionError("symbol instance has no origin")
        origins.append((float(match.group(1)), float(match.group(2))))
    return coordinates, origins


class SchematicConnectionGridTests(unittest.TestCase):
    def test_controller_global_geometry_is_on_50mil_grid(self):
        source = (ROOT / "rev-a-controller.kicad_sch").read_text(encoding="utf-8")
        coordinates, origins = schematic_global_geometry(source)
        for x, y in coordinates + origins:
            self.assertTrue(on_connection_grid(x), f"x={x} mm is off 1.27 mm grid")
            self.assertTrue(on_connection_grid(y), f"y={y} mm is off 1.27 mm grid")

    def test_sensor_strip_global_geometry_is_on_50mil_grid(self):
        source = (ROOT / "rev-a-sensor-strip.kicad_sch").read_text(encoding="utf-8")
        coordinates, origins = schematic_global_geometry(source)
        for x, y in coordinates + origins:
            self.assertTrue(on_connection_grid(x), f"x={x} mm is off 1.27 mm grid")
            self.assertTrue(on_connection_grid(y), f"y={y} mm is off 1.27 mm grid")


if __name__ == "__main__":
    unittest.main()
