#if UNITY_EDITOR
using System;
using System.IO;
using System.Text;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.UI;

/// <summary>Read-only asset checks and a depth regression render in an isolated preview scene.</summary>
[InitializeOnLoad]
public static class VRExperienceValidation
{
    static VRExperienceValidation() { EditorApplication.delayCall += CheckRequested; }
    private static void CheckRequested()
    {
        if (File.Exists("Logs/vr-experience-check.request")) Validate();
    }

    [MenuItem("Tools/SmartLayout/Validate VR Experience Fixes")]
    public static void Validate()
    {
        var report = new StringBuilder();
        var folder = Path.GetFullPath("Logs/VRExperience"); Directory.CreateDirectory(folder);
        try
        {
            var assets = Resources.Load<FurnitureCatalogAssets>("SmartLayout/FurnitureCatalog");
            if (assets == null || assets.browserPrefab == null) throw new Exception("Original catalog reference missing");
            var browser = assets.browserPrefab.GetComponent<FurnitureSearchController>();
            if (browser == null || browser.inputField == null || browser.furnitureScrollView == null)
                throw new Exception("Search / scroll bindings missing");
            var scroll = browser.furnitureScrollView.GetComponent<ScrollRect>();
            if (scroll == null || scroll.content == null || scroll.viewport == null || browser.furnitureScrollView.furnitureButtonPrefab == null)
                throw new Exception("Original image grid is incomplete");
            foreach (var node in assets.browserPrefab.GetComponentsInChildren<Transform>(true))
                if (GameObjectUtility.GetMonoBehavioursWithMissingScriptCount(node.gameObject) > 0)
                    throw new Exception("Missing catalog script: " + node.name);
            report.AppendLine("PASS: original Image.prefab, search, pooled picture cards and scroll bindings");
            var shader = Resources.Load<Shader>("SmartLayout/WorldTextDepth");
            if (shader == null || ShaderUtil.ShaderHasError(shader)) throw new Exception("Depth text shader failed to import");
            report.AppendLine("PASS: depth text shader imported");
            RenderDepthCheck(shader, folder, report);
        }
        catch (Exception error) { report.AppendLine("FAIL: " + error); }
        File.WriteAllText(Path.Combine(folder, "validation.txt"), DateTime.Now.ToString("O") + "\n" + report);
        if (File.Exists("Logs/vr-experience-check.request")) File.Delete("Logs/vr-experience-check.request");
        Debug.Log("[VRExperienceValidation] " + report);
    }

    private static void RenderDepthCheck(Shader shader, string folder, StringBuilder report)
    {
        var scene = EditorSceneManager.NewPreviewScene();
        RenderTexture target = null; Texture2D pixels = null; Material textMat = null, handMat = null;
        var previous = RenderTexture.active;
        try
        {
            var cameraObject = new GameObject("Depth check camera", typeof(Camera));
            UnityEngine.SceneManagement.SceneManager.MoveGameObjectToScene(cameraObject, scene);
            var camera = cameraObject.GetComponent<Camera>(); camera.enabled = false;
            camera.scene = scene; camera.clearFlags = CameraClearFlags.SolidColor; camera.backgroundColor = Color.black;
            camera.transform.position = new Vector3(0, 0, -3); camera.orthographic = true; camera.orthographicSize = 1;
            target = new RenderTexture(256, 128, 24); camera.targetTexture = target;
            var labelObject = new GameObject("Depth check text", typeof(TextMesh));
            UnityEngine.SceneManagement.SceneManager.MoveGameObjectToScene(labelObject, scene);
            var text = labelObject.GetComponent<TextMesh>();
            text.font = Resources.Load<Font>("SmartLayout/InterfaceFont"); text.fontSize = 64;
            text.characterSize = .12f; text.anchor = TextAnchor.MiddleCenter; text.color = Color.green; text.text = "MMMM";
            text.font.RequestCharactersInTexture(text.text, 64);
            textMat = new Material(shader) { mainTexture = text.font.material.mainTexture };
            labelObject.GetComponent<Renderer>().sharedMaterial = textMat;
            pixels = new Texture2D(256, 128, TextureFormat.RGB24, false);
            int visible = Capture(camera, target, pixels, Path.Combine(folder, "text-visible.png"));
            var hand = GameObject.CreatePrimitive(PrimitiveType.Cube);
            UnityEngine.SceneManagement.SceneManager.MoveGameObjectToScene(hand, scene);
            hand.transform.position = new Vector3(0, 0, -.5f); hand.transform.localScale = new Vector3(8, 4, .1f);
            handMat = new Material(Shader.Find("Universal Render Pipeline/Unlit")); handMat.color = Color.red;
            hand.GetComponent<Renderer>().sharedMaterial = handMat;
            int occluded = Capture(camera, target, pixels, Path.Combine(folder, "text-occluded.png"));
            if (visible < 10 || occluded != 0) throw new Exception($"Depth regression: visible green={visible}, occluded green={occluded}");
            report.AppendLine($"PASS: text green pixels {visible} -> {occluded} behind a closer opaque object");
        }
        finally
        {
            RenderTexture.active = previous;
            EditorSceneManager.ClosePreviewScene(scene);
            if (target != null) { target.Release(); UnityEngine.Object.DestroyImmediate(target); }
            if (pixels != null) UnityEngine.Object.DestroyImmediate(pixels);
            if (textMat != null) UnityEngine.Object.DestroyImmediate(textMat);
            if (handMat != null) UnityEngine.Object.DestroyImmediate(handMat);
        }
    }
    private static int Capture(Camera camera, RenderTexture target, Texture2D pixels, string path)
    {
        camera.Render(); RenderTexture.active = target;
        pixels.ReadPixels(new Rect(0, 0, 256, 128), 0, 0); pixels.Apply();
        File.WriteAllBytes(path, pixels.EncodeToPNG());
        int count = 0; foreach (var c in pixels.GetPixels32()) if (c.g > 100 && c.g > c.r * 2 && c.g > c.b * 2) count++;
        return count;
    }
}
#endif
