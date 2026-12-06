#!/usr/bin/env python3
"""Locate KiCad's pcbnew Python module for the selected system interpreter."""

from __future__ import annotations

import glob
import os
import subprocess
import sys
from pathlib import Path

candidates = []
seen = set()


def add_candidate(path):
    if not path.exists():
        return
    value = str(path)
    if value not in seen:
        seen.add(value)
        candidates.append(value)


def add_file(path):
    if path.name == "__init__.py" and path.parent.name == "pcbnew":
        add_candidate(path.parent.parent)
    elif path.parent.name == "pcbnew":
        add_candidate(path.parent.parent)
    else:
        add_candidate(path.parent)


def is_pcbnew(path):
    name = path.name
    return (
        name == "pcbnew.py"
        or (name == "__init__.py" and path.parent.name == "pcbnew")
        or (name.endswith(".so") and (name.startswith("pcbnew") or name.startswith("_pcbnew")))
    )


def package_files(package):
    try:
        result = subprocess.run(
            ["dpkg", "-L", package], check=True, capture_output=True, text=True
        )
    except subprocess.CalledProcessError:
        return
    for raw in result.stdout.splitlines():
        path = Path(raw)
        if path.is_file() and is_pcbnew(path):
            add_file(path)


def probe(candidate=None):
    env = os.environ.copy()
    current = env.get("PYTHONPATH", "")
    if candidate:
        env["PYTHONPATH"] = candidate + (":" + current if current else "")
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import pcbnew; print(getattr(pcbnew, '__file__', '')); "
            "print(pcbnew.GetBuildVersion())",
        ],
        capture_output=True,
        text=True,
        env=env,
    )
    if result.returncode == 0:
        return True, result.stdout.splitlines()[0] if result.stdout else ""
    return False, result.stderr


# Try the interpreter's default sys.path before searching package locations.
available, module_file = probe()
if available:
    add_file(Path(module_file))
else:
    installed = subprocess.run(
        ["dpkg-query", "-W", "-f=\${Package}\n"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    for package in installed:
        if "kicad" in package.lower() or "pcbnew" in package.lower():
            package_files(package)

    patterns = [
        "/usr/lib/python3/dist-packages/pcbnew.py",
        "/usr/lib/python3/dist-packages/pcbnew*.so",
        "/usr/lib/python3/dist-packages/_pcbnew*.so",
        "/usr/lib/python3/dist-packages/pcbnew/__init__.py",
        "/usr/lib/python3/dist-packages/pcbnew/_pcbnew*.so",
        "/usr/lib/kicad*/lib/python3/dist-packages/pcbnew.py",
        "/usr/lib/kicad*/lib/python3/dist-packages/pcbnew*.so",
        "/usr/lib/kicad*/lib/python3/dist-packages/_pcbnew*.so",
        "/usr/lib/kicad*/lib/python3/dist-packages/pcbnew/__init__.py",
        "/usr/lib/kicad*/lib/python3/dist-packages/pcbnew/_pcbnew*.so",
        "/usr/lib/*/dist-packages/pcbnew.py",
        "/usr/lib/*/dist-packages/pcbnew*.so",
        "/usr/lib/*/dist-packages/_pcbnew*.so",
        "/usr/lib/*/dist-packages/pcbnew/__init__.py",
        "/usr/lib/*/dist-packages/pcbnew/_pcbnew*.so",
        "/usr/local/lib/python*/dist-packages/pcbnew.py",
        "/usr/local/lib/python*/dist-packages/pcbnew*.so",
        "/usr/local/lib/python*/dist-packages/_pcbnew*.so",
        "/usr/local/lib/python*/dist-packages/pcbnew/__init__.py",
        "/usr/local/lib/python*/dist-packages/pcbnew/_pcbnew*.so",
        "/usr/share/kicad*/scripting/pcbnew.py",
        "/usr/share/kicad*/scripting/pcbnew*.so",
        "/usr/share/kicad*/scripting/_pcbnew*.so",
        "/usr/share/kicad*/scripting/pcbnew/__init__.py",
        "/usr/share/kicad*/scripting/pcbnew/_pcbnew*.so",
    ]
    for pattern in patterns:
        for raw in glob.glob(pattern):
            path = Path(raw)
            if path.is_file() and is_pcbnew(path):
                add_file(path)

    if not candidates:
        for path in Path("/usr").rglob("*"):
            if path.is_file() and is_pcbnew(path):
                add_file(path)

working = []
for candidate in candidates:
    success, _ = probe(candidate)
    if success:
        working.append(candidate)

if not working:
    print("No importable pcbnew Python bindings found.", file=sys.stderr)
    print("Python: " + sys.executable, file=sys.stderr)
    print("Candidates checked: " + str(len(candidates)), file=sys.stderr)
    sys.exit(1)

for candidate in working:
    print("Using pcbnew from " + candidate, file=sys.stderr)
print(":".join(working))
