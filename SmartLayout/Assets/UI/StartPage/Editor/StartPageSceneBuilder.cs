#if UNITY_EDITOR
using System;
using System.Collections.Generic;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;
using UnityEngine.UIElements;
using UnitySceneManager = UnityEngine.SceneManagement.SceneManager;

public static class StartPageSceneBuilder
{
    private const string UxmlPath = "Assets/UI/StartPage/Documents/StartPage.uxml";
    private const string PanelSettingsPath = "Assets/UI/StartPage/StartPagePanelSettings.asset";
    private const string ScenePath = "Assets/Scenes/StartPage.unity";
    private const string WorkScenePath = "Assets/AtmosphericHouse/Empty Platform.unity";

    [MenuItem("Tools/SmartLayout/Rebuild Start Page")]
    public static void RebuildStartPage()
    {
        AssetDatabase.Refresh(ImportAssetOptions.ForceSynchronousImport);
        var visualTree = AssetDatabase.LoadAssetAtPath<VisualTreeAsset>(UxmlPath);
        if (visualTree == null)
            throw new InvalidOperationException("StartPage UXML could not be imported: " + UxmlPath);

        var panelSettings = LoadOrCreatePanelSettings();
        var previousScenePath = UnitySceneManager.GetActiveScene().path;
        var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
        scene.name = StartPageSession.StartSceneName;

        var root = new GameObject("StartPageDocument");
        var document = root.AddComponent<UIDocument>();
        document.panelSettings = panelSettings;
        document.visualTreeAsset = visualTree;
        var bootstrap = root.AddComponent<StartPageDocumentBootstrap>();
        bootstrap.SetVisualTreeAsset(visualTree);

        if (!EditorSceneManager.SaveScene(scene, ScenePath))
            throw new InvalidOperationException("Failed to save StartPage scene: " + ScenePath);

        UpdateBuildSettings();
        AssetDatabase.SaveAssets();
        AssetDatabase.Refresh(ImportAssetOptions.ForceSynchronousImport);
        Debug.Log("[StartPage] Rebuilt scene, panel settings, and build scene order.");

        if (!Application.isBatchMode && !string.IsNullOrWhiteSpace(previousScenePath) && previousScenePath != ScenePath)
            EditorSceneManager.OpenScene(previousScenePath, OpenSceneMode.Single);
    }

    [MenuItem("Tools/SmartLayout/Validate Start Page")]
    public static void ValidateStartPage()
    {
        AssetDatabase.Refresh(ImportAssetOptions.ForceSynchronousImport);
        var visualTree = AssetDatabase.LoadAssetAtPath<VisualTreeAsset>(UxmlPath);
        if (visualTree == null) throw new InvalidOperationException("Missing StartPage.uxml");

        var instance = visualTree.CloneTree();
        var requiredNames = new[]
        {
            "PageRoot", "ConnectionButton", "AccountButton", "SettingsButton",
            "PrimaryEnterButton", "RoomSection", "RoomList", "EnterSelectedRoomButton",
            "AuthOverlay", "LoginForm", "RegisterForm", "LoginIdentifierField",
            "LoginPasswordField", "LoginSubmitButton", "RegisterSubmitButton",
            "SettingsOverlay", "ServerUrlField", "MessageOverlay", "LoadingOverlay"
        };
        var missing = requiredNames.Where(name => instance.Q(name) == null).ToArray();
        if (missing.Length > 0)
            throw new InvalidOperationException("StartPage.uxml is missing named elements: " + string.Join(", ", missing));

        if (StartPageSession.NormalizeServerUrl("127.0.0.1:15005") != "http://127.0.0.1:15005")
            throw new InvalidOperationException("Server URL normalization failed.");
        if (StartPageSession.NormalizeServerUrl("https://example.test/") != "https://example.test")
            throw new InvalidOperationException("HTTPS server URL normalization failed.");
        if (StartPageSession.NormalizeServerUrl("http://172.31.68.25：15005/planner/") != "http://172.31.68.25:15005")
            throw new InvalidOperationException("Pasted planner URL normalization failed.");
        if (StartPageSession.NormalizeServerUrl("http://172.31.68.25:15005/planner/#/vr-preview") != "http://172.31.68.25:15005")
            throw new InvalidOperationException("Planner hash-route normalization failed.");
        if (!StartPageSession.TryNormalizeServerUrl("http://172.31.68.25：15005", out var localUrl)
            || localUrl != "http://172.31.68.25:15005")
            throw new InvalidOperationException("Full-width port separator normalization failed.");
        if (StartPageSession.TryNormalizeServerUrl("http://172.31.68.25:bad-port", out _))
            throw new InvalidOperationException("Malformed server port accepted.");

        var viewModel = new StartPageViewModel();
        viewModel.SetRooms(new[]
        {
            new StartPageRoom { id = "visible", name = "Visible", is_active = true },
            new StartPageRoom { id = "hidden", name = "Hidden", is_active = false }
        });
        if (viewModel.Rooms.Count != 1 || viewModel.Rooms[0].id != "visible")
            throw new InvalidOperationException("Room filtering validation failed.");

        var sceneAsset = AssetDatabase.LoadAssetAtPath<SceneAsset>(ScenePath);
        var panelAsset = AssetDatabase.LoadAssetAtPath<PanelSettings>(PanelSettingsPath);
        if (sceneAsset == null || panelAsset == null)
            throw new InvalidOperationException("StartPage scene or panel settings asset is missing. Run Rebuild Start Page.");

        var enabledScenes = EditorBuildSettings.scenes.Where(item => item.enabled).Select(item => item.path).ToArray();
        if (enabledScenes.Length < 2 || enabledScenes[0] != ScenePath || !enabledScenes.Contains(WorkScenePath))
            throw new InvalidOperationException("Build Settings must start with StartPage and include Empty Platform.");

        Debug.Log("[StartPage] Validation passed: UXML contract, state helpers, assets, and build order.");
    }

    private static PanelSettings LoadOrCreatePanelSettings()
    {
        var settings = AssetDatabase.LoadAssetAtPath<PanelSettings>(PanelSettingsPath);
        if (settings == null)
        {
            settings = ScriptableObject.CreateInstance<PanelSettings>();
            AssetDatabase.CreateAsset(settings, PanelSettingsPath);
        }

        settings.scaleMode = PanelScaleMode.ScaleWithScreenSize;
        settings.referenceResolution = new Vector2Int(1920, 1080);
        settings.screenMatchMode = PanelScreenMatchMode.MatchWidthOrHeight;
        settings.match = 0.5f;
        settings.sortingOrder = 0;

        var runtimeTheme = AssetDatabase.LoadAssetAtPath<ThemeStyleSheet>(
            "Packages/com.unity.ui/PackageResources/StyleSheets/DefaultRuntimeTheme.tss");
        if (runtimeTheme != null) settings.themeStyleSheet = runtimeTheme;
        EditorUtility.SetDirty(settings);
        return settings;
    }

    private static void UpdateBuildSettings()
    {
        var result = new List<EditorBuildSettingsScene>
        {
            new EditorBuildSettingsScene(ScenePath, true),
            new EditorBuildSettingsScene(WorkScenePath, true)
        };

        foreach (var existing in EditorBuildSettings.scenes)
        {
            if (existing.path == ScenePath || existing.path == WorkScenePath) continue;
            result.Add(existing);
        }
        EditorBuildSettings.scenes = result.ToArray();
    }
}
#endif
