using System;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.XR.OpenXR;

// Reproducible local headset build. Does not alter the desktop scene list.
public static class QuestBuild
{
    public static string OutputDirectory => Path.GetFullPath("Builds/Quest3");

    [MenuItem("Tools/SmartLayout/Configure Quest 3")]
    public static void Configure()
    {
        PlayerSettings.SetScriptingBackend(BuildTargetGroup.Android, ScriptingImplementation.IL2CPP);
        PlayerSettings.Android.targetArchitectures = AndroidArchitecture.ARM64;
        PlayerSettings.Android.bundleVersionCode = Math.Max(PlayerSettings.Android.bundleVersionCode, 5);
        PlayerSettings.Android.minSdkVersion = AndroidSdkVersions.AndroidApiLevel29;
        PlayerSettings.Android.targetSdkVersion = AndroidSdkVersions.AndroidApiLevelAuto;
        PlayerSettings.SetApplicationIdentifier(BuildTargetGroup.Android, "com.smartlayout.vr");
        PlayerSettings.Android.forceInternetPermission = true;
        PlayerSettings.insecureHttpOption = InsecureHttpOption.AlwaysAllowed;
        PlayerSettings.SetUseDefaultGraphicsAPIs(BuildTarget.Android, false);
        PlayerSettings.SetGraphicsAPIs(BuildTarget.Android, new[] { GraphicsDeviceType.Vulkan });
        EditorUserBuildSettings.buildAppBundle = false;
        EditorUserBuildSettings.androidBuildSystem = AndroidBuildSystem.Gradle;
        var settings = OpenXRSettings.GetSettingsForBuildTargetGroup(BuildTargetGroup.Android);
        if (settings == null) throw new InvalidOperationException("Android OpenXR settings missing");
        foreach (var feature in settings.GetFeatures<UnityEngine.XR.OpenXR.Features.OpenXRFeature>())
        {
            if (feature.GetType().Name == "MetaQuestFeature" ||
                feature.GetType().Name == "OculusTouchControllerProfile" ||
                feature.GetType().Name == "MetaQuestTouchPlusControllerProfile")
            {
                feature.enabled = true;
                EditorUtility.SetDirty(feature);
            }
        }
        EditorUtility.SetDirty(settings);
        AssetDatabase.SaveAssets();
        Debug.Log("[QuestBuild] Android ARM64/OpenXR configured");
    }

    [MenuItem("Tools/SmartLayout/Build Quest 3 APK")]
    public static void Build()
    {
        BuildInternal(false);
    }

    [MenuItem("Tools/SmartLayout/Build Side-by-Side Quest Preview")]
    public static void BuildPreview() { BuildInternal(true); }

    private static void BuildInternal(bool preview)
    {
        Directory.CreateDirectory(OutputDirectory);
        var status = Path.Combine(OutputDirectory, preview ? "preview-build-result.txt" : "build-result.txt");
        File.WriteAllText(status, "BUILDING " + DateTime.Now.ToString("O"));
        var playerSettings = new SerializedObject(AssetDatabase.LoadAllAssetsAtPath("ProjectSettings/ProjectSettings.asset")[0]);
        var inputMode = playerSettings.FindProperty("activeInputHandler");
        int previousInputMode = inputMode.intValue;
        string previousId = PlayerSettings.GetApplicationIdentifier(BuildTargetGroup.Android);
        string previousName = PlayerSettings.productName;
        string previousVersion = PlayerSettings.bundleVersion;
        int previousCode = PlayerSettings.Android.bundleVersionCode;
        try
        {
            if (EditorUserBuildSettings.activeBuildTarget != BuildTarget.Android)
                throw new InvalidOperationException("Switch the active build target to Android first.");
            Configure();
            if (preview)
            {
                PlayerSettings.SetApplicationIdentifier(BuildTargetGroup.Android, "com.smartlayout.vr.preview20261031");
                PlayerSettings.productName = "SmartLayout Preview 1107";
                PlayerSettings.bundleVersion = "0.2.1";
                PlayerSettings.Android.bundleVersionCode = Math.Max(previousCode + 1, 7);
            }
            playerSettings.Update();
            inputMode = playerSettings.FindProperty("activeInputHandler");
            // Android supports one input backend. Keep desktop/editor compatibility after building.
            inputMode.intValue = 1;
            playerSettings.ApplyModifiedPropertiesWithoutUndo();
            AssetDatabase.SaveAssets();
            var scenes = EditorBuildSettings.scenes.Where(s => s.enabled).Select(s => s.path).ToArray();
            var report = BuildPipeline.BuildPlayer(new BuildPlayerOptions {
                scenes = scenes,
                locationPathName = Path.Combine(OutputDirectory, preview ? "SmartLayout-Quest3-Preview-0.2.1.apk" : "SmartLayout-Quest3.apk"),
                target = BuildTarget.Android,
                options = BuildOptions.Development
            });
            var messages = report.steps.SelectMany(s => s.messages)
                .Where(m => m.type == LogType.Error || m.type == LogType.Exception)
                .Select(m => m.content);
            File.WriteAllText(status, report.summary.result + "\n" + report.summary.totalSize +
                " bytes\n" + report.summary.totalTime + "\n" + string.Join("\n", messages));
            Debug.Log("[QuestBuild] " + report.summary.result);
        }
        catch (Exception exception)
        {
            File.WriteAllText(status, "FAILED\n" + exception);
            Debug.LogException(exception);
        }
        finally
        {
            if (preview)
            {
                PlayerSettings.SetApplicationIdentifier(BuildTargetGroup.Android, previousId);
                PlayerSettings.productName = previousName;
                PlayerSettings.bundleVersion = previousVersion;
                PlayerSettings.Android.bundleVersionCode = previousCode;
            }
            playerSettings.Update();
            playerSettings.FindProperty("activeInputHandler").intValue = previousInputMode;
            playerSettings.ApplyModifiedPropertiesWithoutUndo();
            AssetDatabase.SaveAssets();
        }
    }
}
