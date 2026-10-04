"""MRML glue: generic call into Slicer module logic/widgets, nodes or slicer.util (runs inside Slicer).

Lets a skill drive any installed module (e.g. an extension's logic class) through one
Bridge action, without per-module actions. Non-JSON results (vtkPolyData, tuples,
arbitrary Python objects) are kept Slicer-side under a handle and referenced later.

Targets:   "logic:<Module>"  (<Module>.<Module>Logic(), cached; else slicer.util.getModuleLogic)
           "widget:<Module>" (slicer.util.getModuleWidget; module names match case-insensitively)
           "node:<MRML id>" | "obj:<handle>" | "scene" (slicer.mrmlScene) | "util" (slicer.util)
           | "app" (slicer.app, e.g. settings)
Paths:     any target may continue with ".<attribute>" and "#<Qt objectName>" steps, e.g.
           "widget:Liver.distanceMapsWidget.ComputeDistanceMapsPushButton" or
           "widget:Liver#ResectionVolumetryGroupWidget#ReferenceVolumeSelector" ("#" searches
           the Qt children of the previous step, so a name shared by two panels is scoped).
Methods:   a non-callable attribute (Qt property such as ``value`` or ``checked``) is returned
           as is, so properties can be read with the same call.
Arguments: strings "node:<id>" / "obj:<handle>" are resolved; {"vtkVector3d": [x, y, z]}
           builds a vtk.vtkVector3d; {"ndarray": [...]} builds a numpy array (APIs that read
           .shape); everything else is passed through as JSON.
"""
from __future__ import annotations

import importlib
from typing import Any, Optional

_MAX_ARRAY = 10000  # numpy results larger than this are summarised, not returned


def _registry() -> dict:
    import slicer
    # stored on the slicer module so it survives importlib.reload of this file
    if not hasattr(slicer, "_bridge_objects"):
        slicer._bridge_objects = {}
    return slicer._bridge_objects


def _logic(module: str):
    import slicer
    cache = _registry().setdefault("__logic__", {})
    if module not in cache:
        try:
            mod = importlib.import_module(module)
            cache[module] = getattr(mod, f"{module}Logic")()
        except (ImportError, AttributeError):
            cache[module] = slicer.util.getModuleLogic(module)
    return cache[module]


def _resolve(value: Any) -> Any:
    import slicer
    import vtk
    if isinstance(value, str):
        if value.startswith("node:"):
            node = slicer.mrmlScene.GetNodeByID(value[5:])
            if node is None:
                raise ValueError(f"No MRML node: {value[5:]}")
            return node
        if value.startswith("obj:"):
            reg = _registry()
            if value[4:] not in reg:
                raise KeyError(f"No stored object: {value[4:]!r} (have {sorted(k for k in reg if not k.startswith('__'))})")
            return reg[value[4:]]
        return value
    if isinstance(value, dict):
        if set(value) == {"vtkVector3d"}:
            return vtk.vtkVector3d(*[float(v) for v in value["vtkVector3d"]])
        if set(value) == {"ndarray"}:
            import numpy as np
            return np.asarray(value["ndarray"], dtype=float)
        return {k: _resolve(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_resolve(v) for v in value]
    return value


def _module_name(name: str) -> str:
    """Exact module name, matched case-insensitively ('liver' -> 'Liver'); error if unknown."""
    import slicer
    names = list(slicer.app.moduleManager().modulesNames())
    if name in names:
        return name
    hits = [n for n in names if n.lower() == name.lower()]
    if len(hits) == 1:
        return hits[0]
    close = [n for n in names if name.lower() in n.lower()][:8]
    raise ValueError(f"No module named {name!r}" + (f"; similar: {close}" if close else ""))


def _qt_widget(obj):
    """The Qt widget behind obj (a scripted module widget exposes it as .parent)."""
    if hasattr(obj, "findChildren"):
        return obj
    parent = getattr(obj, "parent", None)
    if hasattr(parent, "findChildren"):
        return parent
    raise TypeError(f"{type(obj).__name__} is not a Qt widget; cannot search children by name")


def _step(obj, op: str, name: str):
    import slicer
    if op == ".":
        return getattr(obj, name)
    return slicer.util.findChild(_qt_widget(obj), name)


def _split_path(target: str) -> tuple[str, list[tuple[str, str]]]:
    """'widget:Liver.a#b' -> ('widget:Liver', [('.', 'a'), ('#', 'b')]); node ids keep their dots."""
    import re
    m = re.match(r"^(logic:|widget:|node:|obj:)?([^.#]*)", target)
    head = m.group(0)
    if head.startswith("obj:"):              # handles may contain dots (store_as tuple items: h.0)
        rest = target[len(head):]
        while rest[:1] == "." and rest[1:2].isdigit():
            n = re.match(r"^\.\d+", rest).group(0)
            head, rest = head + n, rest[len(n):]
    else:
        rest = target[len(head):]
    steps = re.findall(r"([.#])([^.#]+)", rest)
    return head, steps


def _target(target: str):
    head, steps = _split_path(target)
    obj = _base(head)
    for op, name in steps:
        obj = _step(obj, op, name)
    return obj


def _base(target: str):
    import slicer
    if target.startswith("logic:"):
        return _logic(target[6:])
    if target.startswith("widget:"):
        return slicer.util.getModuleWidget(_module_name(target[7:]))
    if target == "scene":
        return slicer.mrmlScene
    if target == "util":
        return slicer.util
    if target == "app":
        return slicer.app
    if target.startswith(("node:", "obj:")):
        return _resolve(target)
    raise ValueError(f"Unknown target {target!r}; use logic:/widget:/node:/obj:/scene/util/app")


def _summary(value: Any) -> Any:
    import json
    import numpy as np
    import slicer
    import vtk
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, slicer.vtkMRMLNode):
        return {"node_id": value.GetID(), "name": value.GetName(), "class": value.GetClassName()}
    if hasattr(value, "findChildren") and hasattr(value, "className"):
        return {"class": value.className(), "objectName": value.objectName}
    if isinstance(value, vtk.vtkPolyData):
        return {"class": "vtkPolyData", "n_points": value.GetNumberOfPoints(), "n_cells": value.GetNumberOfCells()}
    if isinstance(value, np.ndarray):
        if value.size <= _MAX_ARRAY:
            return value.tolist()
        return {"class": "ndarray", "shape": list(value.shape), "dtype": str(value.dtype)}
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, (list, tuple)):
        return [_summary(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _summary(v) for k, v in value.items()}
    try:
        json.dumps(value)
        return value
    except TypeError:
        out = {"class": type(value).__name__, "repr": repr(value)[:200]}
        attrs = sorted(k for k in getattr(value, "__dict__", {}) if not k.startswith("_"))
        if attrs:                          # e.g. a module's ui namespace: list its members
            out["attributes"] = attrs[:80] + (["..."] if len(attrs) > 80 else [])
        return out


def call(
    target: str,
    method: str,
    args: Optional[list] = None,
    kwargs: Optional[dict] = None,
    store_as: Optional[str] = None,
) -> dict:
    """Call ``<target>.<method>(*args, **kwargs)``; optionally keep the raw result as ``obj:<store_as>``.

    A tuple/list result stored as ``h`` also stores its elements as ``h.0``, ``h.1`` ….
    """
    import slicer
    obj = _target(target)
    args, kwargs = list(args or []), dict(kwargs or {})
    if obj is slicer.util and method == "selectModule" and args:
        args[0] = _module_name(str(args[0]))   # selectModule ignores unknown names silently
    fn = getattr(obj, method)
    if callable(fn):
        result = fn(*_resolve(args), **_resolve(kwargs))
    elif args or kwargs:
        raise TypeError(f"{method!r} is a property, not a method; read it without args, "
                        f"set it with its setter (e.g. set{method[:1].upper()}{method[1:]})")
    else:
        result = fn
    stored = []
    if store_as:
        reg = _registry()
        reg[store_as] = result
        stored.append(store_as)
        if isinstance(result, (list, tuple)):
            for i, item in enumerate(result):
                reg[f"{store_as}.{i}"] = item
                stored.append(f"{store_as}.{i}")
    return {"status": "ok", "target": target, "method": method,
            "result": _summary(result), "stored": stored}


def call_batch(calls: list, stop_on_error: bool = True) -> dict:
    """Run several ``call`` specs ({target, method, args?, kwargs?, store_as?}) in one request.

    Later calls may use handles stored by earlier ones. Stops at the first error unless
    stop_on_error=False; each entry reports ok/error so the agent sees where it stopped.
    """
    results = []
    for i, c in enumerate(calls):
        try:
            r = call(c["target"], c["method"], c.get("args"), c.get("kwargs"), c.get("store_as"))
            results.append({"i": i, "ok": True, "result": r["result"], "stored": r["stored"]})
        except Exception as e:  # noqa: BLE001 - reported back to the agent
            results.append({"i": i, "ok": False, "target": c.get("target"), "method": c.get("method"),
                            "error": f"{type(e).__name__}: {e}"})
            if stop_on_error:
                break
    n_ok = sum(r["ok"] for r in results)
    return {"status": "ok" if n_ok == len(calls) else "error", "n_calls": len(calls), "n_ok": n_ok,
            "results": results}
