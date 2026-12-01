using System;
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.Build.Reporting;
using UnityEditor.Rendering;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;

// Runtime-loaded furniture has no scene material reference for Unity's build collector.
public sealed class RuntimeShaderBuildGuard : IPreprocessBuildWithReport
{
    public int callbackOrder => -1000;
    public void OnPreprocessBuild(BuildReport report) => EnsureIncluded();

    public static void EnsureIncluded()
    {
        var graphics = new SerializedObject(AssetDatabase.LoadAllAssetsAtPath("ProjectSettings/GraphicsSettings.asset")[0]);
        var shaders = graphics.FindProperty("m_AlwaysIncludedShaders");
        // Internal-Colored is an editor-owned DontSave resource, not a shippable asset.
        for (int i = shaders.arraySize - 1; i >= 0; i--)
        {
            var existing = shaders.GetArrayElementAtIndex(i).objectReferenceValue as Shader;
            if (existing == null || existing.name != "Hidden/Internal-Colored") continue;
            shaders.GetArrayElementAtIndex(i).objectReferenceValue = null;
            shaders.DeleteArrayElementAtIndex(i);
        }
        var required = new[] {
            Shader.Find("Universal Render Pipeline/Unlit"),
            Shader.Find("Universal Render Pipeline/Lit"),
            Shader.Find("UI/Default"),
            AssetDatabase.LoadAssetAtPath<Shader>("Packages/com.unity.cloud.gltfast/Runtime/Shader/glTF-pbrMetallicRoughness.shadergraph"),
            AssetDatabase.LoadAssetAtPath<Shader>("Packages/com.unity.cloud.gltfast/Runtime/Shader/glTF-pbrSpecularGlossiness.shadergraph"),
            AssetDatabase.LoadAssetAtPath<Shader>("Packages/com.unity.cloud.gltfast/Runtime/Shader/glTF-unlit.shadergraph"),
            AssetDatabase.LoadAssetAtPath<Shader>("Packages/com.unity.cloud.gltfast/Runtime/Shader/URP/glTF-pbrMetallicRoughness-Clearcoat.shadergraph")
        };
        foreach (var shader in required)
        {
            if (shader == null) throw new BuildFailedException("Required runtime shader is missing; check URP/glTFast packages.");
            if (shader.name != "UI/Default")
            {
                // OBJ fallback uses the ordinary opaque Lit material; scene materials retain
                // their own variants. A resource reference avoids retaining every URP Lit variant.
                const string folder = "Assets/Resources/SmartLayout";
                if (!AssetDatabase.IsValidFolder(folder))
                    AssetDatabase.CreateFolder("Assets/Resources", "SmartLayout");
                string path = folder + "/Runtime_" + shader.name.Replace('/', '_').Replace(' ', '_') + ".mat";
                if (AssetDatabase.LoadAssetAtPath<Material>(path) == null)
                {
                    var root = new Material(shader) { name = "Runtime opaque" };
                    AssetDatabase.CreateAsset(root, path);
                    if (shader.name.StartsWith("Shader Graphs/glTF-", StringComparison.Ordinal))
                    {
                        // Only material keywords used by glTFast's URP generator. Material
                        // references retain these features without Always Included's full
                        // cross-product of every lighting/render-pipeline keyword.
                        var names = new List<string>();
                        foreach (string keyword in new[] { "_OCCLUSION", "_EMISSIVE", "_TEXTURE_TRANSFORM", "_UV_CHANNEL_SELECT", "_TRANSMISSION", "_CLEARCOAT", "_SURFACE_TYPE_TRANSPARENT", "_ALPHATEST_ON" })
                            if (shader.keywordSpace.FindKeyword(keyword).isValid) names.Add(keyword);
                        for (int mask = 1; mask < (1 << names.Count); mask++)
                        {
                            var material = new Material(shader) { name = "Runtime feature profile " + mask };
                            for (int bit = 0; bit < names.Count; bit++)
                                if ((mask & (1 << bit)) != 0) material.EnableKeyword(names[bit]);
                            if (material.IsKeywordEnabled("_SURFACE_TYPE_TRANSPARENT"))
                            {
                                material.EnableKeyword("_DISABLE_SSR_TRANSPARENT");
                                material.EnableKeyword("_ENABLE_FOG_ON_TRANSPARENT");
                                material.renderQueue = 3000;
                                if (material.HasProperty("_Surface")) material.SetFloat("_Surface", 1);
                            }
                            AssetDatabase.AddObjectToAsset(material, path);
                        }
                    }
                }
                for (int i = shaders.arraySize - 1; i >= 0; i--)
                    if (shaders.GetArrayElementAtIndex(i).objectReferenceValue == shader)
                    {
                        shaders.GetArrayElementAtIndex(i).objectReferenceValue = null;
                        shaders.DeleteArrayElementAtIndex(i);
                    }
                continue;
            }
            bool found = false;
            for (int i = 0; i < shaders.arraySize; i++)
                if (shaders.GetArrayElementAtIndex(i).objectReferenceValue == shader) found = true;
            if (found) continue;
            int index = shaders.arraySize++;
            shaders.GetArrayElementAtIndex(index).objectReferenceValue = shader;
        }
        graphics.ApplyModifiedPropertiesWithoutUndo();
        AssetDatabase.SaveAssets();
        Debug.Log("[RuntimeShaders] Verified runtime URP, UI and glTFast shaders for build.");
    }
}

// Downloaded furniture is created after baking and never owns baked lightmap UVs.
// Keep all material features and real-time lighting; only omit impossible baked/debug combinations.
public sealed class RuntimeFurnitureShaderStripper : IPreprocessShaders
{
    public int callbackOrder => 1000;
    public void OnProcessShader(Shader shader, ShaderSnippetData snippet, IList<ShaderCompilerData> variants)
    {
        if (!shader.name.StartsWith("Shader Graphs/glTF-", StringComparison.Ordinal)
            && !shader.name.StartsWith("Shader Graphs/URP/glTF-", StringComparison.Ordinal)) return;
        // glTF shader graphs also contain Built-in pipeline subshaders. They can
        // produce hundreds of millions of combinations despite this being URP.
        if (snippet.passType == PassType.Meta
            || snippet.passType == PassType.ForwardBase
            || snippet.passType == PassType.ForwardAdd
            || snippet.passType == PassType.Deferred
            || snippet.passType == PassType.Vertex
            || snippet.passType == PassType.VertexLM
            || snippet.passType == PassType.VertexLMRGBM
            || snippet.passName.StartsWith("BuiltIn", StringComparison.Ordinal))
        { variants.Clear(); return; }
        var unused = new[] { "LIGHTMAP_ON", "DYNAMICLIGHTMAP_ON", "DIRLIGHTMAP_COMBINED", "DEBUG_DISPLAY", "EDITOR_VISUALIZATION" };
        for (int i = variants.Count - 1; i >= 0; i--)
            foreach (var name in unused)
                if (variants[i].shaderKeywordSet.IsEnabled(new ShaderKeyword(shader, name))
                    || variants[i].shaderKeywordSet.IsEnabled(new ShaderKeyword(name)))
                { variants.RemoveAt(i); break; }
    }
}
