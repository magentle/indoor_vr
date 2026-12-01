using UnityEngine;
using UnityEngine.UIElements;

[DefaultExecutionOrder(-1000)]
public sealed class StartPageDocumentBootstrap : MonoBehaviour
{
    [SerializeField] private VisualTreeAsset visualTreeAsset;

    private UIDocument document;
    private PanelSettings runtimePanelSettings;

    private System.Collections.IEnumerator Start()
    {
        // Headset users enter the world-space workflow; desktop users keep UI Toolkit.
        for (int frame = 0; frame < 180; frame++)
        {
            if (UnityEngine.XR.XRSettings.isDeviceActive
                && Application.CanStreamedLevelBeLoaded(StartPageSession.WorkSceneName))
            {
                UnityEngine.SceneManagement.SceneManager.LoadSceneAsync(StartPageSession.WorkSceneName);
                yield break;
            }
            yield return null;
        }
    }

    private void Awake()
    {
        document = GetComponent<UIDocument>();
        if (document == null) document = gameObject.AddComponent<UIDocument>();

        if (document.panelSettings == null)
        {
            runtimePanelSettings = ScriptableObject.CreateInstance<PanelSettings>();
            runtimePanelSettings.scaleMode = PanelScaleMode.ScaleWithScreenSize;
            runtimePanelSettings.referenceResolution = new Vector2Int(1920, 1080);
            runtimePanelSettings.screenMatchMode = PanelScreenMatchMode.MatchWidthOrHeight;
            runtimePanelSettings.match = 0.5f;
            document.panelSettings = runtimePanelSettings;
        }

        if (document.visualTreeAsset == null) document.visualTreeAsset = visualTreeAsset;
        if (document.visualTreeAsset == null)
        {
            Debug.LogError("[StartPage] VisualTreeAsset is missing. Rebuild the StartPage scene from the Tools menu.");
            enabled = false;
            return;
        }

        if (GetComponent<StartPageController>() == null)
            gameObject.AddComponent<StartPageController>();
    }

#if UNITY_EDITOR
    public void SetVisualTreeAsset(VisualTreeAsset asset)
    {
        visualTreeAsset = asset;
    }
#endif

    private void OnDestroy()
    {
        if (runtimePanelSettings != null) Destroy(runtimePanelSettings);
    }
}
