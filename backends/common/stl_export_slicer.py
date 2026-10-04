"""MRML glue: export ONE segment's closed surface to an STL file and check the written mesh.

Writes exactly ``output_path`` (binary STL). Coordinates: "LPS" (default, what Slicer's own STL export
writes and what most mesh tools / printers assume for DICOM-derived models) or "RAS". The file is read
back and checked: triangle count, watertight (no boundary / non-manifold edges), number of separate
shells, enclosed volume vs the segment's voxel volume, bounds.
"""
from __future__ import annotations

import os


def _mesh_report(poly) -> dict:
    import vtk
    tri = vtk.vtkTriangleFilter(); tri.SetInputData(poly); tri.Update()
    clean = vtk.vtkCleanPolyData(); clean.SetInputData(tri.GetOutput()); clean.Update()
    p = clean.GetOutput()
    fe = vtk.vtkFeatureEdges(); fe.SetInputData(p)
    fe.BoundaryEdgesOn(); fe.NonManifoldEdgesOn(); fe.FeatureEdgesOff(); fe.ManifoldEdgesOff(); fe.Update()
    conn = vtk.vtkPolyDataConnectivityFilter(); conn.SetInputData(p); conn.SetExtractionModeToAllRegions(); conn.Update()
    mp = vtk.vtkMassProperties(); mp.SetInputData(p); mp.Update()
    return {"n_points": int(p.GetNumberOfPoints()), "n_triangles": int(p.GetNumberOfCells()),
            "open_or_nonmanifold_edges": int(fe.GetOutput().GetNumberOfLines()),
            "watertight": fe.GetOutput().GetNumberOfLines() == 0,
            "n_shells": int(conn.GetNumberOfExtractedRegions()),
            "mesh_volume_ml": round(mp.GetVolume() / 1000.0, 3),
            "bounds": [round(v, 2) for v in p.GetBounds()]}


def export_segment_stl(seg_node_id: str, segment_name: str, output_path: str, *,
                       coordinate_system: str = "LPS") -> dict:
    import slicer
    import vtk

    seg = slicer.mrmlScene.GetNodeByID(seg_node_id)
    if seg is None:
        raise ValueError(f"No segmentation node: {seg_node_id}")
    segmentation = seg.GetSegmentation()
    sid = segmentation.GetSegmentIdBySegmentName(segment_name) or (
        segment_name if segmentation.GetSegment(segment_name) else None)
    if not sid:
        raise ValueError(f"Segment not found: {segment_name!r}")
    if coordinate_system.upper() not in ("LPS", "RAS"):
        raise ValueError("coordinate_system must be LPS or RAS")
    seg.CreateClosedSurfaceRepresentation()
    poly = vtk.vtkPolyData()
    seg.GetClosedSurfaceRepresentation(sid, poly)
    if poly.GetNumberOfPoints() == 0:
        raise ValueError(f"segment {segment_name!r} has an empty surface")
    if coordinate_system.upper() == "LPS":
        t = vtk.vtkTransform(); t.Scale(-1, -1, 1)
        tf = vtk.vtkTransformPolyDataFilter(); tf.SetTransform(t); tf.SetInputData(poly); tf.Update()
        poly = tf.GetOutput()          # det(-1,-1,1) = +1: triangle orientation is preserved
    os.makedirs(os.path.dirname(os.path.abspath(output_path)) or ".", exist_ok=True)
    w = vtk.vtkSTLWriter(); w.SetFileName(output_path); w.SetFileTypeToBinary(); w.SetInputData(poly)
    if not w.Write():
        raise RuntimeError(f"STL write failed: {output_path}")
    r = vtk.vtkSTLReader(); r.SetFileName(output_path); r.Update()
    rep = _mesh_report(r.GetOutput())
    # voxel volume of the segment, for comparison with the mesh volume
    lm = slicer.vtkOrientedImageData()
    seg.GetBinaryLabelmapRepresentation(sid, lm)
    import vtk.util.numpy_support as ns
    arr = ns.vtk_to_numpy(lm.GetPointData().GetScalars())
    lab = segmentation.GetSegment(sid).GetLabelValue()
    sp = lm.GetSpacing()
    vox_ml = float((arr == lab).sum()) * sp[0] * sp[1] * sp[2] / 1000.0
    rep.update(segment_voxel_volume_ml=round(vox_ml, 3),
               volume_ratio_mesh_to_voxels=round(rep["mesh_volume_ml"] / vox_ml, 3) if vox_ml else None)
    return {"status": "ok", "segment_name": segment_name, "output_path": os.path.abspath(output_path),
            "coordinate_system": coordinate_system.upper(), "file_bytes": os.path.getsize(output_path), **rep,
            "text": (f"STL[{segment_name}] -> {output_path} ({coordinate_system.upper()}): {rep['n_triangles']} triangles, "
                     f"watertight={rep['watertight']}, shells={rep['n_shells']}, mesh {rep['mesh_volume_ml']} mL vs "
                     f"voxels {round(vox_ml, 3)} mL"),
            "signal": "stl_exported"}
