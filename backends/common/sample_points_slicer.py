"""FPS+Lloyd → markups in MRML (common L3/L4 tool; not nnI-specific).

Runs inside Slicer. Sets segment 3D opacity to the review alpha (0.3) so points
show through the closed surface. Does **not** keep-largest — that is an
agent/islands step before sampling.
"""
from __future__ import annotations

import math
from typing import Optional

import numpy as np

from backends.common.fps_lloyd import (
    DEFAULT_LLOYD_ITERS,
    DEFAULT_N_POINTS,
    sample_fps_lloyd_points,
)
from backends.common.overlay_defaults import EVAL_SEGMENT_ALPHA
from backends.common.slicer_affine import volume_ijk_to_ras_affine


def sample_segment_points(
    volume_id: str,
    seg_node_id: str,
    segment_name: str,
    *,
    n_points: int = DEFAULT_N_POINTS,
    lloyd_iters: int = DEFAULT_LLOYD_ITERS,
    markups_name: Optional[str] = None,
    segment_opacity_3d: float = EVAL_SEGMENT_ALPHA,
    marker_total_volume_fraction: float = 0.01,
    marker_diameter_mm: Optional[float] = None,
    marker_min_diameter_mm: float = 2.0,
    marker_max_diameter_mm: float = 15.0,
    world_space_labels: bool = True,
    label_height_mm: Optional[float] = None,
    ensure_closed_surface: bool = True,
    describe_cells: bool = True,
) -> dict:
    import slicer

    vol = slicer.mrmlScene.GetNodeByID(volume_id)
    seg = slicer.mrmlScene.GetNodeByID(seg_node_id)
    if vol is None:
        raise ValueError(f"No volume node: {volume_id}")
    if seg is None:
        raise ValueError(f"No segmentation node: {seg_node_id}")

    segmentation = seg.GetSegmentation()
    sid = segmentation.GetSegmentIdBySegmentName(segment_name)
    if not sid and segmentation.GetSegment(segment_name):
        sid = segment_name
    if not sid:
        raise ValueError(f"Segment not found: {segment_name!r}")

    # Slicer util arrays are (K,J,I); affine is IJK→RAS — same as fps_lloyd.kji_to_ras.
    mask = slicer.util.arrayFromSegmentBinaryLabelmap(seg, sid, vol) > 0
    if not mask.any():
        raise ValueError(f"segment {segment_name!r} is empty")

    affine = volume_ijk_to_ras_affine(vol)
    points = sample_fps_lloyd_points(
        mask, affine, n_points=int(n_points), lloyd_iters=int(lloyd_iters)
    )
    if not points:
        raise ValueError("FPS+Lloyd produced no points")

    voxel_volume_mm3 = abs(float(np.linalg.det(affine[:3, :3])))
    segment_volume_mm3 = float(mask.sum()) * voxel_volume_mm3
    computed_diameter_mm = marker_diameter_for_volume_budget(
        segment_volume_mm3,
        len(points),
        total_volume_fraction=float(marker_total_volume_fraction),
        min_diameter_mm=float(marker_min_diameter_mm),
        max_diameter_mm=float(marker_max_diameter_mm),
    )
    glyph_diameter_mm = (
        float(marker_diameter_mm)
        if marker_diameter_mm is not None
        else computed_diameter_mm
    )
    if glyph_diameter_mm <= 0:
        raise ValueError("marker_diameter_mm must be positive")
    glyph_label_height_mm = (
        float(label_height_mm)
        if label_height_mm is not None
        else glyph_diameter_mm
    )
    if glyph_label_height_mm <= 0:
        raise ValueError("label_height_mm must be positive")

    mk_name = markups_name or f"pts_{segment_name}"
    existing = slicer.util.getFirstNodeByClassByName(
        "vtkMRMLMarkupsFiducialNode", mk_name
    )
    if existing is not None:
        _remove_world_space_labels(
            slicer, node_id=existing.GetID(), node_name=mk_name
        )
        slicer.mrmlScene.RemoveNode(existing)
    markups = slicer.mrmlScene.AddNewNodeByClass(
        "vtkMRMLMarkupsFiducialNode", mk_name
    )
    markups.CreateDefaultDisplayNodes()
    for p in points:
        ras = p["ras"]
        markups.AddControlPoint(ras[0], ras[1], ras[2], f"p{p['id']}")

    dn = markups.GetDisplayNode()
    if dn:
        dn.SetVisibility(True)
        dn.SetVisibility3D(True)
        # Absolute world-space diameter. It changes in screen pixels with zoom,
        # but not relative to the anatomy.
        dn.SetUseGlyphScale(False)
        dn.SetGlyphSize(glyph_diameter_mm)
        n_world_labels = _replace_world_space_labels(
            slicer,
            markups,
            points if world_space_labels else [],
            marker_diameter_mm=glyph_diameter_mm,
            label_height_mm=glyph_label_height_mm,
        )
        # Native markup labels are fixed-size screen overlays. Use them only
        # when world-space text could not be installed or was disabled.
        dn.SetPointLabelsVisibility(n_world_labels == 0)
        dn.SetTextScale(2.0)
    else:
        n_world_labels = 0

    seg_dn = seg.GetDisplayNode()
    if seg_dn is None:
        seg.CreateDefaultDisplayNodes()
        seg_dn = seg.GetDisplayNode()
    seg_dn.SetOpacity3D(float(segment_opacity_3d))
    seg_dn.SetVisibility(True)
    seg_dn.SetVisibility3D(True)
    seg_dn.SetSegmentVisibility(sid, True)
    seg_dn.SetSegmentVisibility3D(sid, True)

    if ensure_closed_surface:
        closed = (
            slicer.vtkSegmentationConverter.GetSegmentationClosedSurfaceRepresentationName()
        )
        if not segmentation.ContainsRepresentation(closed):
            seg.CreateClosedSurfaceRepresentation()

    cells, cells_text = [], ""
    if describe_cells:
        from backends.common.voronoi_carve import describe_voronoi_cells
        cells, cells_text = describe_voronoi_cells(mask, affine, points)

    return {
        "status": "ok",
        "volume_id": volume_id,
        "seg_node_id": seg_node_id,
        "segment_id": sid,
        "segment_name": segment_name,
        "markups_id": markups.GetID(),
        "markups_name": mk_name,
        "n_points": len(points),
        "lloyd_iters": int(lloyd_iters),
        "marker_size_mode": "absolute",
        "marker_diameter_mm": glyph_diameter_mm,
        "marker_diameter_computed_mm": computed_diameter_mm,
        "marker_total_volume_fraction": float(marker_total_volume_fraction),
        "marker_min_diameter_mm": float(marker_min_diameter_mm),
        "marker_max_diameter_mm": float(marker_max_diameter_mm),
        "label_size_mode": "world" if n_world_labels else "screen",
        "label_height_mm": glyph_label_height_mm,
        "world_label_actor_count": n_world_labels,
        "segment_volume_mm3": segment_volume_mm3,
        "segment_opacity_3d": float(segment_opacity_3d),
        "points": points,
        "cells": cells,
        "text": cells_text,
        "signal": "points_sampled",
        "voxel_count": int(mask.sum()),
    }


def _replace_world_space_labels(
    slicer,
    markups,
    points: list[dict],
    *,
    marker_diameter_mm: float,
    label_height_mm: float,
) -> int:
    """Render world-space IDs and synchronize them with markups visibility."""
    import vtk

    store_name = "_slicer_agentkit_world_label_actors"
    store = getattr(slicer, store_name, {})
    node_id = markups.GetID()
    node_name = markups.GetName()
    _remove_world_space_labels(
        slicer, node_id=node_id, node_name=node_name
    )
    store = getattr(slicer, store_name, {})

    lm = slicer.app.layoutManager()
    if lm is None:
        setattr(slicer, store_name, store)
        return 0

    entries = []
    for view_index in range(int(lm.threeDViewCount)):
        widget = lm.threeDWidget(view_index)
        if widget is None:
            continue
        view = widget.threeDView()
        renderer = view.renderWindow().GetRenderers().GetFirstRenderer()
        if renderer is None:
            continue
        camera = renderer.GetActiveCamera()
        view_up = np.asarray(camera.GetViewUp(), dtype=float)
        view_up /= max(float(np.linalg.norm(view_up)), 1e-8)
        offset = view_up * (
            0.5 * float(marker_diameter_mm) + 0.15 * float(label_height_mm)
        )

        for point_index, point in enumerate(points):
            source = vtk.vtkVectorText()
            source.SetText(str(point["id"]))
            source.Update()
            bounds = source.GetOutput().GetBounds()

            mapper = vtk.vtkPolyDataMapper()
            mapper.SetInputConnection(source.GetOutputPort())
            actor = vtk.vtkFollower()
            actor.SetMapper(mapper)
            actor.SetCamera(camera)
            actor.SetScale(float(label_height_mm))
            actor.SetOrigin(
                0.5 * (float(bounds[0]) + float(bounds[1])),
                float(bounds[2]),
                0.0,
            )
            ras = np.asarray(point["ras"], dtype=float) + offset
            actor.SetPosition(float(ras[0]), float(ras[1]), float(ras[2]))
            actor.GetProperty().SetColor(0.05, 0.05, 0.05)
            actor.GetProperty().SetAmbient(1.0)
            actor.GetProperty().SetDiffuse(0.0)
            actor.PickableOff()
            renderer.AddActor(actor)
            entries.append((renderer, actor, point_index))

        view.forceRender()

    if entries:
        store[node_id] = _bind_world_label_record(slicer, markups, entries)
        _apply_world_label_visibility(markups, entries)
        _ensure_world_label_cleanup_observer(slicer)
    setattr(slicer, store_name, store)
    return len(entries)


def sync_world_label_visibility(slicer) -> int:
    """Recompute custom ID-actor visibility from current markups display state."""
    store = getattr(slicer, "_slicer_agentkit_world_label_actors", {})
    n_synced = 0
    for key, record in list(store.items()):
        markups, entries = _resolve_world_label_record(slicer, key, record)
        if markups is None:
            continue
        _apply_world_label_visibility(markups, entries)
        n_synced += 1
    if n_synced:
        _force_render_3d(slicer)
    return n_synced


def rebind_world_label_observers(slicer) -> int:
    """Reattach visibility observers after a hot-reload of this module."""
    store_name = "_slicer_agentkit_world_label_actors"
    store = getattr(slicer, store_name, {})
    rebound = 0
    for key, record in list(store.items()):
        if isinstance(record, dict):
            for observed, tag in record.get("observer_tags", []):
                observed.RemoveObserver(tag)
        markups, entries = _resolve_world_label_record(slicer, key, record)
        if markups is None:
            continue
        store[markups.GetID()] = _bind_world_label_record(
            slicer, markups, entries
        )
        if key != markups.GetID():
            store.pop(key, None)
        _apply_world_label_visibility(markups, entries)
        rebound += 1
    setattr(slicer, store_name, store)
    if rebound:
        _ensure_world_label_cleanup_observer(slicer)
        _force_render_3d(slicer)
    return rebound


def _resolve_world_label_record(slicer, key, record):
    if isinstance(record, dict):
        entries = record.get("entries", [])
        name = record.get("name")
    else:
        entries = record
        name = key
    markups = slicer.mrmlScene.GetNodeByID(key)
    if markups is None and name:
        markups = slicer.util.getFirstNodeByClassByName(
            "vtkMRMLMarkupsFiducialNode", name
        )
    return markups, entries


def _bind_world_label_record(slicer, markups, entries) -> dict:
    import vtk

    def sync_visibility(
        caller=None, event=None, _markups=markups, _entries=entries
    ):
        _apply_world_label_visibility(_markups, _entries)
        _force_render_3d(slicer)

    observer_tags = []
    markups_events = [int(vtk.vtkCommand.ModifiedEvent)]
    display_modified = getattr(
        slicer.vtkMRMLDisplayableNode, "DisplayModifiedEvent", None
    )
    if display_modified is not None:
        markups_events.append(int(display_modified))
    point_modified = getattr(markups, "PointModifiedEvent", None)
    if point_modified is not None:
        markups_events.append(int(point_modified))
    for event_id in markups_events:
        observer_tags.append(
            (markups, markups.AddObserver(event_id, sync_visibility))
        )

    display_node = markups.GetDisplayNode()
    if display_node is not None:
        observer_tags.append(
            (
                display_node,
                display_node.AddObserver(
                    int(vtk.vtkCommand.ModifiedEvent), sync_visibility
                ),
            )
        )
    return {
        "name": markups.GetName(),
        "entries": entries,
        "observer_tags": observer_tags,
        "callback": sync_visibility,
    }


def _apply_world_label_visibility(markups, entries) -> None:
    display_node = markups.GetDisplayNode()
    node_visible = True
    if hasattr(markups, "GetDisplayVisibility"):
        node_visible = int(markups.GetDisplayVisibility()) != 0
    if display_node is not None:
        node_visible = node_visible and bool(display_node.GetVisibility())
        if hasattr(display_node, "GetVisibility3D"):
            node_visible = node_visible and bool(display_node.GetVisibility3D())
    point_count = markups.GetNumberOfControlPoints()
    for entry in entries:
        actor = entry[1]
        point_index = entry[2] if len(entry) > 2 else 0
        point_visible = (
            bool(markups.GetNthControlPointVisibility(point_index))
            if point_index < point_count
            else False
        )
        actor.SetVisibility(bool(node_visible and point_visible))


def _force_render_3d(slicer) -> None:
    lm = slicer.app.layoutManager()
    if lm is None:
        return
    for view_index in range(int(lm.threeDViewCount)):
        widget = lm.threeDWidget(view_index)
        if widget is None:
            continue
        widget.threeDView().forceRender()


def _remove_world_space_labels(
    slicer,
    *,
    node_id: Optional[str] = None,
    node_name: Optional[str] = None,
) -> None:
    store_name = "_slicer_agentkit_world_label_actors"
    store = getattr(slicer, store_name, {})
    remove_keys = []
    for key, record in store.items():
        record_name = record.get("name") if isinstance(record, dict) else key
        if key == node_id or key == node_name or record_name == node_name:
            remove_keys.append(key)

    for key in remove_keys:
        record = store.pop(key)
        if isinstance(record, dict):
            entries = record.get("entries", [])
            for observed, tag in record.get("observer_tags", []):
                observed.RemoveObserver(tag)
        else:
            entries = record
        for entry in entries:
            renderer, actor = entry[:2]
            renderer.RemoveActor(actor)
    setattr(slicer, store_name, store)


def _ensure_world_label_cleanup_observer(slicer) -> None:
    if hasattr(slicer, "_slicer_agentkit_world_label_cleanup"):
        return
    import vtk

    @vtk.calldata_type(vtk.VTK_OBJECT)
    def on_node_removed(caller, event, removed_node):
        if removed_node is not None and removed_node.IsA("vtkMRMLMarkupsNode"):
            _remove_world_space_labels(
                slicer,
                node_id=removed_node.GetID(),
                node_name=removed_node.GetName(),
            )

    tag = slicer.mrmlScene.AddObserver(
        slicer.vtkMRMLScene.NodeRemovedEvent, on_node_removed
    )
    slicer._slicer_agentkit_world_label_cleanup = (tag, on_node_removed)


def marker_diameter_for_volume_budget(
    segment_volume_mm3: float,
    n_points: int,
    *,
    total_volume_fraction: float = 0.01,
    min_diameter_mm: float = 2.0,
    max_diameter_mm: float = 15.0,
) -> float:
    """Sphere diameter when all marker volumes sum to a segment-volume fraction."""
    if segment_volume_mm3 <= 0:
        raise ValueError("segment_volume_mm3 must be positive")
    if n_points <= 0:
        raise ValueError("n_points must be positive")
    if total_volume_fraction <= 0:
        raise ValueError("total_volume_fraction must be positive")
    if min_diameter_mm <= 0 or max_diameter_mm < min_diameter_mm:
        raise ValueError("invalid marker diameter limits")

    each_sphere_mm3 = segment_volume_mm3 * total_volume_fraction / n_points
    radius_mm = (3.0 * each_sphere_mm3 / (4.0 * math.pi)) ** (1.0 / 3.0)
    diameter_mm = 2.0 * radius_mm
    return min(max(diameter_mm, min_diameter_mm), max_diameter_mm)
