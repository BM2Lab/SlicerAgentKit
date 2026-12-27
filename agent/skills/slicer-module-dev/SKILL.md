---
name: slicer-module-dev
description: >
  Extend 3D Slicer while it runs: install extensions from the Extensions Manager, and create a
  new scripted module (or wire an existing module folder) into Slicer — scaffold with the Extension
  Wizard, register and load it without a restart, keep it on the module path, reload it while
  editing, and drive it through the Bridge.
---

# Slicer extensions and scripted modules

Companion: `../slicer-agentkit-bridge/SKILL.md` (start Slicer, `module.call`, `module.call_batch`).
Actions used here: `system.install_extensions`, `system.register_module`.

## A. Install an extension (Extensions Manager)

Use when a task needs a published extension (e.g. a module named in the request is not in
`util moduleNames`/`selectModule` fails).
```bash
I="python3 infra/inject.py"
$I module.call target=util method=selectModule 'args=["<Module>"]'     # error = not available
$I system.install_extensions 'names=["<ExtensionName>"]'               # exact catalog name
```
- Names are catalog names (as in the Extensions Manager), which can differ from the module name a
  user mentions (an extension can hold several modules). Dependencies are installed too by default.
- Names are checked first against the Extensions Manager's cached catalog for this Slicer
  (`ExtensionsMetadataFromServer.json` in the extensions folder): an unknown name fails at once with a
  suggestion (`did you mean 'SlicerIGT'?`, or similar names) — fix the name and call again.
- The result lists `already_installed`, `installed`, `failed`, `timed_out`. Failed = unknown name,
  no network, or no build for this Slicer version; report it, do not retry blindly. A long download
  can outlast the Bridge's 60 s reply (`✓ None`): call again — finished ones show as already_installed.
- **New extensions load only after a restart.** Save the scene first if it matters
  (`module.call target=util method=saveScene 'args=["<path>.mrb"]'`), then rerun with `restart=True`
  (or `module.call target=app method=restart`). The Bridge comes back by itself (the restart re-runs its
  bootstrap); the scene is cleared and `store_as` handles are gone. Wait, then poll
  `scene.get_scene_state` until it answers; reload the scene with `util loadScene`.
- After the restart confirm: `selectModule` works, and the module's logic answers
  (`module.call target=logic:<Module> method=<a cheap method>` or `widget:<Module>`).
- Extensions Manager calls need the GUI session (the Bridge always runs one) and network access to the
  extension server. If the Extensions Manager window is open with a pending dialog, Bridge requests
  wait behind it — ask the user to close it.

## B. Create a scripted module

1. Scaffold with the Extension Wizard that ships with Slicer (no GUI needed):
   ```bash
   <SlicerDir>/bin/slicerExtensionWizard --create <ExtensionName> --addModule scripted:<ModuleName> <dest_dir>
   ```
   → `<dest_dir>/<ExtensionName>/<ModuleName>/<ModuleName>.py` (+ `CMakeLists.txt`, `Resources/`,
   `Testing/`). Add more modules to the same extension with `--addModule scripted:<Other> <dest_dir>/<ExtensionName>`.
   Rules: folder name = file name = module class name (case-sensitive); the template already defines
   `<ModuleName>`, `<ModuleName>Widget`, `<ModuleName>Logic`, `<ModuleName>Test`.
2. Edit `<ModuleName>.py`: put the computation in `<ModuleName>Logic` (methods that take nodes and
   parameters and return results), keep the widget thin (it calls the logic). Logic methods are what the
   agent calls later; give them plain arguments (node ids/nodes, numbers, strings).
   Keep the module's own `title`, `categories`, `helpText`, `contributors` meaningful.
3. Optional UI: the template's `Resources/UI/<ModuleName>.ui` (edit with Qt Designer or by hand) is
   loaded in `setup()`; widgets are reachable as `self.ui.<objectName>`.

## C. Wire it into Slicer

```bash
$I system.register_module path=<dest_dir>/<ExtensionName>/<ModuleName> permanent=True select=True
```
- Registers and loads the module **now** (no restart) and, with `permanent=True`, adds its folder to
  `Modules/AdditionalPaths` in `slicer.app.revisionUserSettings()` — the per-version settings file
  Slicer reads module paths from at every start (`slicer.app.userSettings()` is NOT read for this key;
  writing there silently does nothing on a fresh machine). Use `permanent=False` for a throw-away test.
- Works for any existing scripted-module folder too (e.g. a module from another repository).
- Verify: `module.call target=util method=selectModule 'args=["<ModuleName>"]'`; the factory's
  `registeredModuleNames()` lists it (`module.call target=app method=moduleManager store_as=mm` →
  `obj:mm factoryManager store_as=fm` → `obj:fm registeredModuleNames`).
- Remove later: delete the folder from `Modules/AdditionalPaths` (`revisionUserSettings` → `value` /
  `setValue` / `sync`) and restart.

## D. Iterate and use it

- After editing the `.py`: `module.call target=util method=reloadScriptedModule 'args=["<ModuleName>"]'`
  (no restart). A syntax error is reported in the call's error; fix and reload.
- Call the logic: `module.call target=logic:<ModuleName> method=<method> 'args=[...]'`, or the widget
  through `widget:<ModuleName>.ui.<objectName>` paths, or several steps with `module.call_batch`.
- Keep long work out of the GUI thread if it can exceed ~60 s (a Bridge request then returns
  `✓ None` while Slicer keeps working): run it in a subprocess or split it into steps.
- Report what was created (paths), how it is registered (session only / permanent), and how to call it.
