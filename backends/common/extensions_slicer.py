"""MRML/app glue: install extensions from the Extensions Manager and register scripted modules (runs inside Slicer).

Bridge `system.install_extensions` / `system.register_module`.
- Extensions install through `slicer.app.extensionsManagerModel()` (GUI session only — it never returns
  without a main window) and load only after a restart; the restart re-runs the Bridge bootstrap, so the
  Bridge comes back by itself, but the scene is cleared (save it first).
- Modules are registered for this session through the module factory (no restart) and, if permanent,
  added to `Modules/AdditionalPaths` in `slicer.app.revisionUserSettings()` — the per-version .ini that
  Slicer reads module paths from (`userSettings()` is not read for this key).
"""
from __future__ import annotations

import os
import time
from typing import Sequence


def install_extensions(
    names: Sequence[str],
    *,
    install_dependencies: bool = True,
    timeout_s: float = 600.0,
    restart: bool = False,
) -> dict:
    """Download and install extensions by name; skip installed ones. Optionally restart Slicer after.

    The wait happens here (event loop pumped), bounded by timeout_s. The Bridge request itself returns
    `None` after ~60 s while this keeps running — call again: finished ones are then already_installed.
    """
    import qt
    import slicer

    if slicer.util.mainWindow() is None:
        raise RuntimeError("extensionsManagerModel() needs the GUI (no main window in this session)")
    em = slicer.app.extensionsManagerModel()
    names = [str(n) for n in names]
    already = [n for n in names if em.isExtensionInstalled(n)]
    pending = [n for n in names if n not in already]
    started, failed = [], {}
    # Check names against the Extensions Manager's cached server catalog first: asking the server for an
    # unknown name blocks Slicer's main thread (and every later Bridge request).
    catalog = _catalog_names(str(em.extensionsInstallPath()))
    if catalog:
        lower = {c.lower(): c for c in catalog}
        for name in list(pending):
            if name in catalog:
                continue
            pending.remove(name)
            if name.lower() in lower:
                failed[name] = f"not in the catalog; did you mean {lower[name.lower()]!r}?"
            else:
                close = [c for c in catalog if name.lower() in c.lower() or c.lower() in name.lower()][:8]
                failed[name] = "not in the extension catalog for this Slicer" + (f"; similar: {close}" if close else "")
    for name in pending:
        try:
            # waitForCompletion=False: with True the call waits inside Slicer's main thread and never
            # returns when a download cannot finish (e.g. an unknown name), blocking every later request.
            ok = em.downloadAndInstallExtensionByName(name, bool(install_dependencies), False)
        except Exception as e:  # noqa: BLE001 - reported back
            failed[name] = f"{type(e).__name__}: {e}"
            continue
        if ok is False and not em.isExtensionInstalled(name):
            failed[name] = "Extensions Manager reported failure (unknown name, no network, or no build for this Slicer)"
        else:
            started.append(name)
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout_s and any(not em.isExtensionInstalled(n) for n in started):
        slicer.app.processEvents()
        time.sleep(0.2)
    installed = [n for n in started if em.isExtensionInstalled(n)]
    timed_out = [n for n in started if n not in installed]
    restart_needed = bool(installed)
    if restart and restart_needed and not failed and not timed_out:
        qt.QTimer.singleShot(1000, slicer.app.restart)            # after this reply has been sent
    return {
        "status": "ok" if not failed and not timed_out else "error",
        "already_installed": already,
        "installed": installed,
        "failed": failed,
        "timed_out": timed_out,
        "install_path": str(em.extensionsInstallPath()),
        "restart_needed": restart_needed,
        "restarting": bool(restart and restart_needed and not failed and not timed_out),
        "note": ("new extensions load after a restart; the Bridge comes back by itself but the scene is "
                 "cleared — save it first") if restart_needed else "",
    }


def _catalog_names(install_path: str) -> set:
    """Extension names from the Extensions Manager's cached catalog (empty if never fetched)."""
    import json
    f = os.path.join(install_path, "ExtensionsMetadataFromServer.json")
    try:
        data = json.load(open(f))
    except (OSError, ValueError):
        return set()
    return set(data) if isinstance(data, dict) else set()


def _module_file(path: str) -> tuple[str, str]:
    """(module .py file, module name) from a module folder or its .py file."""
    p = os.path.abspath(os.path.expanduser(path))
    if os.path.isdir(p):
        name = os.path.basename(p.rstrip("/"))
        py = os.path.join(p, f"{name}.py")
    else:
        py, name = p, os.path.splitext(os.path.basename(p))[0]
    if not os.path.isfile(py):
        raise ValueError(f"No module file {py} (a scripted module folder must contain <FolderName>.py)")
    return py, name


def register_module(path: str, *, permanent: bool = True, select: bool = False) -> dict:
    """Register and load a scripted module now (no restart); optionally keep its folder on the module path."""
    import qt
    import slicer

    py, name = _module_file(path)
    folder = os.path.dirname(py)
    settings_file = None
    added = False
    if permanent:
        settings = slicer.app.revisionUserSettings()
        settings_file = settings.fileName()
        raw = settings.value("Modules/AdditionalPaths")
        current = [] if not raw else [raw] if isinstance(raw, str) else list(raw)
        absolute = [os.path.normpath(os.path.join(slicer.app.slicerHome, c)) for c in current]
        if os.path.normpath(folder) not in absolute:
            current = list(current) + list(slicer.app.toSlicerHomeRelativePaths([folder]))
            settings.setValue("Modules/AdditionalPaths", current)
            settings.sync()
            added = True
    factory = slicer.app.moduleManager().factoryManager()
    if not factory.isRegistered(name):
        factory.registerModule(qt.QFileInfo(py))
    registered = bool(factory.isRegistered(name))
    loaded = bool(factory.isLoaded(name)) or (registered and bool(factory.loadModules([name])))
    if loaded and select:
        slicer.util.selectModule(name)
    return {
        "status": "ok" if loaded else "error",
        "module": name,
        "file": py,
        "registered": registered,
        "loaded": loaded,
        "permanent": bool(permanent),
        "added_to_module_paths": added,
        "settings_file": settings_file,
        "note": "" if loaded else "registration/loading failed — check the module class name matches the "
                                  "file name and look at the Python console / Slicer log for the error",
    }
