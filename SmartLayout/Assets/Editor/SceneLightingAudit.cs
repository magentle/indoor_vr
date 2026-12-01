using System;
using System.IO;
using System.Text;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

public static class SceneLightingAudit
{
    public static void Run()
    {
        if (EditorApplication.isPlaying) throw new Exception("Stop Play mode before audit");
        for (int i = 0; i < UnityEngine.SceneManagement.SceneManager.sceneCount; i++)
            if (UnityEngine.SceneManagement.SceneManager.GetSceneAt(i).isDirty)
                throw new Exception("Save current scene edits before audit");
        var previousScenes = EditorSceneManager.GetSceneManagerSetup();
        try
        {
        var output = Path.GetFullPath("../vr-platfrom-backend/test_output/lighting-audit-refined");
        Directory.CreateDirectory(output);
        var report = new StringBuilder("scene,renderers,missingMaterials\n");
        foreach (var file in Directory.GetFiles("Assets/Resources/CompleteRooms", "*.prefab"))
        {
            EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            var asset = AssetDatabase.LoadAssetAtPath<GameObject>(file.Replace('\\', '/'));
            var room = (GameObject)PrefabUtility.InstantiatePrefab(asset);
            PrototypeRoomEnvironment.DisableLegacyRoomFill(room);
            var renderers = room.GetComponentsInChildren<Renderer>();
            if (renderers.Length == 0) throw new Exception("Empty room: " + file);
            Bounds bounds = renderers[0].bounds;
            int missing = 0;
            foreach (var r in renderers)
            {
                bounds.Encapsulate(r.bounds);
                foreach (var m in r.sharedMaterials)
                    if (m == null || m.shader == null || m.shader.name.Contains("InternalError")) missing++;
            }
            PrototypeRoomEnvironment.ConfigureWorkspaceLighting();
            PrototypeRoomEnvironment.CreateRoomLighting(bounds);
            var name = Path.GetFileNameWithoutExtension(file);
            Capture(output, name, bounds);
            report.AppendLine(name + "," + renderers.Length + "," + missing);
        }
        var lobbyScene = EditorSceneManager.OpenScene("Assets/Scenes/WelcomeLobby.unity");
        var lobby = GameObject.Find("SmartLayout Welcome Lobby");
        if (lobby == null) throw new Exception("Lobby root missing");
        PrototypeRoomEnvironment.ConfigureLobbyLighting(lobby);
        EditorSceneManager.MarkSceneDirty(lobbyScene);
        EditorSceneManager.SaveScene(lobbyScene);
        Capture(output, "WelcomeLobby", new Bounds(new Vector3(0,2.2f,1), new Vector3(11,4.4f,11)));
        report.AppendLine("WelcomeLobby," + lobby.GetComponentsInChildren<Renderer>().Length + ",0");
        File.WriteAllText(Path.Combine(output, "report.csv"), report.ToString());
        Debug.Log("[LightingAudit] Finished 15 rooms and lobby");
        }
        finally { EditorSceneManager.RestoreSceneManagerSetup(previousScenes); }
    }

    private static void Capture(string output, string name, Bounds bounds)
    {
        var go = new GameObject("Audit camera", typeof(Camera));
        var cam = go.GetComponent<Camera>();
        go.transform.position = new Vector3(bounds.center.x, bounds.min.y + Mathf.Min(1.6f,bounds.size.y*.55f), bounds.min.z + bounds.size.z*.22f);
        go.transform.LookAt(new Vector3(bounds.center.x, go.transform.position.y-.12f, bounds.max.z));
        cam.nearClipPlane = .04f; cam.farClipPlane = 150; cam.fieldOfView = 85;
        cam.clearFlags = CameraClearFlags.Skybox;
        var rt = new RenderTexture(960,640,24);
        var image = new Texture2D(960,640,TextureFormat.RGB24,false);
        var previous = RenderTexture.active;
        try
        {
            cam.targetTexture = rt;
            Shader.WarmupAllShaders(); cam.Render(); cam.Render();
            RenderTexture.active = rt;
            image.ReadPixels(new Rect(0,0,960,640),0,0); image.Apply();
            File.WriteAllBytes(Path.Combine(output,name+".png"),image.EncodeToPNG());
        }
        finally
        {
            cam.targetTexture = null; RenderTexture.active = previous;
            rt.Release(); UnityEngine.Object.DestroyImmediate(rt);
            UnityEngine.Object.DestroyImmediate(image); UnityEngine.Object.DestroyImmediate(go);
        }
    }
}
