"""MRML glue: generic call into Slicer module logic/widgets, nodes or slicer.util (runs inside Slicer).

Lets a skill drive any installed module (e.g. an extension's logic class) through one
Bridge action, without per-module actions. Non-JSON results (vtkPolyData, tuples,
arbitrary Python objects) are kept Slicer-side under a handle and referenced later.

Targets:   "logic:<Module>"  (<Module>.<Module>Logic(), cached; else slicer.util.getModuleLogic)
           "widget:<Module>" (slicer.util.getModuleWidget)
           "node:<MRML id>" | "obj:<handle>" | "scene" (slicer.mrmlScene) | "util" (slicer.util)
           | "app" (slicer.app, e.g. settings)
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


def _target(target: str):
    import slicer
    if target.startswith("logic:"):
        return _logic(target[6:])
    if target.startswith("widget:"):
        return slicer.util.getModuleWidget(target[7:])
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
        return {"class": type(value).__name__, "repr": repr(value)[:200]}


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
    obj = _target(target)
    fn = getattr(obj, method)
    result = fn(*_resolve(list(args or [])), **_resolve(dict(kwargs or {})))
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
