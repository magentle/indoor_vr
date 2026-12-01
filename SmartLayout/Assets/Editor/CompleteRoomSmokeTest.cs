using System;
using System.Linq;
using System.Reflection;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

public static class CompleteRoomSmokeTest
{
    public static void Run()
    {
        try
        {
            foreach (var definition in CompleteHouseRoomExporter.Rooms)
            {
                var scene = EditorSceneManager.NewPreviewScene();
                var host = new GameObject("Complete room loader verification");
                UnityEngine.SceneManagement.SceneManager.MoveGameObjectToScene(host, scene);
                try
                {
                    var loader = host.AddComponent<ObjLoaderManager>();
                    var prefab = Resources.Load<GameObject>("CompleteRooms/" + definition.name);
                    if (prefab == null) throw new Exception("Missing runtime room: " + definition.name);
                    // Mirror LoadModelRemote's demo branch: the prefab root plays
                    // the glTF scene-root role, so it sits one level below a
                    // holder and locator child-index paths start at the holder.
                    var holder = new GameObject("room-shell-demo-" + definition.name);
                    holder.transform.SetParent(host.transform, false);
                    var room = UnityEngine.Object.Instantiate(prefab, holder.transform);
                    typeof(ObjLoaderManager).GetField("pendingSceneRoot", BindingFlags.Instance | BindingFlags.NonPublic)
                        .SetValue(loader, holder.transform);
                    typeof(ObjLoaderManager).GetMethod("PrepareRoomModel", BindingFlags.Instance | BindingFlags.NonPublic)
                        .Invoke(loader, new object[] { holder, "demo-" + definition.name });
                    // The web client resolves baked props from the GLB, where
                    // OriginalFurniture is child 1 and OriginalLamps child 2 of
                    // the scene root (exporter group order). The same paths must
                    // resolve against the bundled prefab or VR props cannot be
                    // detached from the shell.
                    if (!loader.TryResolveDemoNode("demopart:" + definition.name + ":0.1.0", out var furnitureNode)
                        || furnitureNode.parent.name != "OriginalFurniture")
                        throw new Exception("Demo furniture locator does not resolve: " + definition.name);
                    var lamps = room.transform.Find("OriginalLamps");
                    if (lamps != null && lamps.childCount > 0
                        && (!loader.TryResolveDemoNode("demopart:" + definition.name + ":0.2.0", out var lampNode)
                            || lampNode.parent.name != "OriginalLamps"))
                        throw new Exception("Demo lamp locator does not resolve: " + definition.name);
                    if (!loader.HasActiveRoomBounds || Vector3.Distance(loader.ActiveRoomBounds.size, definition.Frame.size) > 0.001f)
                        throw new Exception("Incorrect room bounds: " + definition.name);
                    var nodes = holder.GetComponentsInChildren<Transform>(true);
                    if (nodes.Any(t => t.name.StartsWith("Generated") || t.name.Contains("visualizationhelper")))
                        throw new Exception("Generated/overlapping shell remains: " + definition.name);
                    if (nodes.Sum(t => GameObjectUtility.GetMonoBehavioursWithMissingScriptCount(t.gameObject)) != 0)
                        throw new Exception("Missing script: " + definition.name);
                    var min = nodes.Single(t => t.name == "__RoomFrameMin");
                    if (Mathf.Abs(min.position.y) > 0.001f) throw new Exception("Floor not at zero: " + definition.name);
                    if (room.GetComponentsInChildren<MeshRenderer>().Any(r => r.sharedMaterials.Any(m => m == null)))
                        throw new Exception("Missing material: " + definition.name);
                    Debug.Log("COMPLETE_ROOM_PASS " + definition.name + " " + loader.ActiveRoomBounds.size);
                }
                finally { UnityEngine.Object.DestroyImmediate(host); EditorSceneManager.ClosePreviewScene(scene); }
            }
            Debug.Log("COMPLETE_ROOMS_SMOKE_PASS 15");
            EditorApplication.Exit(0);
        }
        catch (Exception error) { Debug.LogException(error); EditorApplication.Exit(1); }
    }
}
