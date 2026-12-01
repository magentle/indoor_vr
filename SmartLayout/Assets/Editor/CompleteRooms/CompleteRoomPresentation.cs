using System;
using System.Linq;
using System.Collections.Generic;
using UnityEditor;
using UnityEngine;

/// <summary>Closes only exits of an isolated demo room, using the original door asset.</summary>
public static class CompleteRoomPresentation
{
    public static string Apply(GameObject root, CompleteHouseRoomExporter.Room room)
    {
        var structure = root.transform.Find("OriginalStructure");
        if (structure == null) throw new InvalidOperationException("Missing original structure: " + room.name);
        var donorRoot = AssetDatabase.LoadAssetAtPath<GameObject>(CompleteHouseRoomExporter.Destination + "/Bedroom_girl.prefab");
        var donor = donorRoot.GetComponentsInChildren<MeshRenderer>().First(r => r.name == "Wall_Door_mesh_A_R");
        var mesh = donor.GetComponent<MeshFilter>().sharedMesh;
        var anchor = new Vector3(room.Frame.center.x, room.floor, room.Frame.center.z);
        int filled = 0, closed = 0, internalDoors = 0;
        var frames = structure.GetComponentsInChildren<MeshRenderer>().Where(r => r.name.StartsWith("Wall_Doorframe_")).ToArray();
        var leaves = structure.GetComponentsInChildren<MeshRenderer>().Where(r => r.name.StartsWith("Wall_Door_mesh_")).ToArray();
        Physics.SyncTransforms();
        foreach (var frame in frames)
        {
            var sourcePoint = root.transform.InverseTransformPoint(frame.transform.position) + anchor;
            var normal = root.transform.InverseTransformDirection(frame.transform.forward).normalized;
            bool front = room.Contains(sourcePoint + normal * .45f, 0f);
            bool back = room.Contains(sourcePoint - normal * .45f, 0f);
            if (front && back) { internalDoors++; continue; }
            // Only repair actual room boundaries, not unrelated nearby frames.
            if (!front && !back) continue;
            bool doubleDoor = frame.name.Contains("double");
            float width = doubleDoor ? 2.10f : 1.06f;
            var nearby = leaves.Where(r => {
                if (r == null) return false;
                var p = frame.transform.InverseTransformPoint(r.bounds.center);
                return Mathf.Abs(p.x) < width * .5f + .55f && Mathf.Abs(p.z) < .85f && p.y > .5f && p.y < 1.6f;
            }).ToArray();
            // Put the handles of paired replacement leaves next to the centre seam.
            if (doubleDoor)
                foreach (var leaf in nearby.Where(r => r.name.Contains("BoundaryClosed")))
                {
                    var center = leaf.bounds.center;
                    bool left = frame.transform.InverseTransformPoint(center).x < 0;
                    leaf.transform.rotation = frame.transform.rotation * Quaternion.Euler(0, left ? 180 : 0, 0);
                    leaf.transform.position = center - leaf.transform.TransformVector(mesh.bounds.center);
                }
            Physics.SyncTransforms();
            // A closed original leaf stays untouched, including its material and handle.
            bool complete = nearby.Length == (doubleDoor ? 2 : 1) && nearby.All(r =>
                Mathf.Abs(Vector3.Dot(r.transform.forward, frame.transform.forward)) > .999f);
            // Some source C/B doors have open glass cut-outs. At an isolated
            // interior exit use a solid leaf; retain intentional exterior glazing.
            if (complete && !frame.name.Contains("windows"))
            {
                var samples = doubleDoor ? new[] { -.75f, -.25f, .25f, .75f } : new[] { -.25f, .25f };
                foreach (var x in samples) foreach (var y in new[] { .3f, 1.1f, 1.9f })
                {
                    var ray = new Ray(frame.transform.TransformPoint(new Vector3(x, y, -.6f)), frame.transform.forward);
                    var reverse = new Ray(ray.GetPoint(1.2f), -ray.direction);
                    if (!nearby.Any(r => r.GetComponent<Collider>() != null &&
                        (r.GetComponent<Collider>().Raycast(ray, out var hit, 1.2f) || r.GetComponent<Collider>().Raycast(reverse, out hit, 1.2f)))) complete = false;
                }
            }
            if (complete) continue;
            foreach (var old in nearby) UnityEngine.Object.DestroyImmediate(old.gameObject);
            int count = doubleDoor ? 2 : 1;
            for (int i = 0; i < count; i++)
            {
                var go = new GameObject("Wall_Door_mesh_BoundaryClosed_" + i);
                go.transform.SetParent(structure, false);
                go.transform.rotation = frame.transform.rotation * Quaternion.Euler(0, doubleDoor && i == 0 ? 180 : 0, 0);
                go.transform.localScale = Vector3.one;
                var target = frame.transform.TransformPoint(new Vector3(doubleDoor ? (i == 0 ? -.525f : .525f) : 0, 1.08f, 0));
                go.transform.position = target - go.transform.TransformVector(mesh.bounds.center);
                go.AddComponent<MeshFilter>().sharedMesh = mesh;
                var renderer = go.AddComponent<MeshRenderer>();
                renderer.sharedMaterials = donor.sharedMaterials;
                renderer.receiveShadows = true;
                go.AddComponent<MeshCollider>().sharedMesh = mesh;
            }
            if (nearby.Length == 0) filled++; else closed++;
        }
        // Soft, local illumination; no per-frame updates or extra shadow maps.
        var fill = root.transform.Find("RoomInteriorFill");
        if (fill != null)
        {
            var light = fill.GetComponent<Light>();
            light.enabled = false; // Runtime environment now owns room fill.
            light.color = new Color(1f, .97f, .93f);
            light.intensity = 1.6f;
            light.range = Mathf.Max(room.Frame.size.x, room.Frame.size.z) * 1.5f;
            light.shadows = LightShadows.None;
        }
        return room.name + ": filled=" + filled + ", closed=" + closed + ", internal preserved=" + internalDoors;
    }

    [MenuItem("SmartLayout/Rooms/Repair boundary doors and lighting")]
    public static void RepairAll()
    {
        if (EditorApplication.isPlaying) throw new InvalidOperationException("Stop Play Mode before editing room assets.");
        var report = new List<string>();
        foreach (var room in CompleteHouseRoomExporter.Rooms)
        {
            var path = CompleteHouseRoomExporter.Destination + "/" + room.name + ".prefab";
            var root = PrefabUtility.LoadPrefabContents(path);
            try { report.Add(Apply(root, room)); PrefabUtility.SaveAsPrefabAsset(root, path); }
            finally { PrefabUtility.UnloadPrefabContents(root); }
        }
        Debug.Log("ROOM_PRESENTATION_REPAIR\n" + string.Join("\n", report));
    }
}
