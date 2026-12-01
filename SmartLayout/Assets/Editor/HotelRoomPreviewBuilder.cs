using System;
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

// Editor-only assets are not in Resources and do not inflate the Quest build.
public static class HotelRoomPreviewBuilder
{
    [MenuItem("Tools/SmartLayout/Rebuild Hotel Preview Scenes")]
    public static void Build()
    {
        if (!Application.isBatchMode && !EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
        string source = Path.GetFullPath("../vr-platfrom-backend/planner/public/assets/models");
        const string target = "Assets/HotelPreviews";
        Directory.CreateDirectory(target);
        AssetDatabase.Refresh();
        foreach (string id in new[] { "Hotel_compact", "Hotel_twin", "Hotel_suite" })
        {
            string path = target + "/" + id + ".glb";
            File.Copy(Path.Combine(source, id + ".glb"), path, true);
            AssetDatabase.ImportAsset(path, ImportAssetOptions.ForceSynchronousImport);
            var asset = AssetDatabase.LoadAssetAtPath<GameObject>(path);
            if (asset == null) throw new InvalidOperationException("GLB import failed: " + id);
            var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            var room = (GameObject)PrefabUtility.InstantiatePrefab(asset);
            room.name = id;
            var min = Find(room, "__RoomFrameMin").position;
            var max = Find(room, "__RoomFrameMax").position;
            var bounds = new Bounds();
            bounds.SetMinMax(Vector3.Min(min, max), Vector3.Max(min, max));
            PrototypeRoomEnvironment.ConfigureWorkspaceLighting();
            PrototypeRoomEnvironment.CreateHotelLighting(bounds);
            var go = new GameObject("Preview eye camera", typeof(Camera));
            go.tag = "MainCamera";
            go.transform.position = new Vector3(bounds.min.x + .7f, 1.6f, bounds.max.z - 1.7f);
            go.transform.LookAt(new Vector3(-.3f, 1.25f, bounds.min.z + .8f));
            var camera = go.GetComponent<Camera>();
            camera.nearClipPlane = .05f;
            camera.farClipPlane = 100;
            camera.fieldOfView = 75;
            camera.clearFlags = CameraClearFlags.Skybox;
            camera.useOcclusionCulling = false;
            foreach (var renderer in room.GetComponentsInChildren<MeshRenderer>())
            {
                if (renderer.name.Contains("Window_Glass") || renderer.name.Contains("Shower_Screen"))
                    renderer.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
                foreach (var mat in renderer.sharedMaterials)
                    if (mat == null || mat.shader == null || mat.shader.name.Contains("InternalError"))
                        throw new InvalidOperationException("Invalid hotel material: " + renderer.name);
            }
            EditorSceneManager.SaveScene(scene, target + "/" + id + ".unity");
            Capture(camera, id);
            Debug.Log("[HotelPreview] Saved " + id);
        }
        AssetDatabase.SaveAssets();
    }

    private static void Capture(Camera camera, string id)
    {
        var texture = new RenderTexture(1280, 900, 24);
        var previous = RenderTexture.active;
        var image = new Texture2D(1280, 900, TextureFormat.RGB24, false);
        try
        {
            camera.targetTexture = texture;
            Shader.WarmupAllShaders();
            camera.Render();
            camera.Render();
            RenderTexture.active = texture;
            image.ReadPixels(new Rect(0, 0, 1280, 900), 0, 0);
            image.Apply();
            string output = Path.GetFullPath("../vr-platfrom-backend/test_output/Unity-" + id + ".png");
            File.WriteAllBytes(output, image.EncodeToPNG());
        }
        finally
        {
            camera.targetTexture = null;
            RenderTexture.active = previous;
            texture.Release();
            UnityEngine.Object.DestroyImmediate(texture);
            UnityEngine.Object.DestroyImmediate(image);
        }
    }

    private static Transform Find(GameObject room, string name)
    {
        foreach (var node in room.GetComponentsInChildren<Transform>())
            if (node.name == name) return node;
        throw new InvalidOperationException("Room frame marker missing: " + name);
    }
}
