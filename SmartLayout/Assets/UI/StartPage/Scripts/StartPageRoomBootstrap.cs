using Cysharp.Threading.Tasks;
using UnityEngine;
using UnityEngine.SceneManagement;
using UnitySceneManager = UnityEngine.SceneManagement.SceneManager;

public static class StartPageRoomBootstrap
{
    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
    private static void BootstrapAfterSceneLoad()
    {
        if (UnitySceneManager.GetActiveScene().name == StartPageSession.StartSceneName) return;
        if (!StartPageSession.TryGetPendingRoom(out _)) return;
        if (Object.FindObjectOfType<StartPageRoomBootstrapRunner>() != null) return;

        var runner = new GameObject("StartPageRoomBootstrap");
        runner.AddComponent<StartPageRoomBootstrapRunner>();
    }
}

public sealed class StartPageRoomBootstrapRunner : MonoBehaviour
{
    private async void Start()
    {
        if (!StartPageSession.TryGetPendingRoom(out var room))
        {
            Destroy(gameObject);
            return;
        }

        for (var frame = 0; frame < 300; frame++)
        {
            if (RoomManager.Instance != null && ObjLoaderManager.Singleton != null) break;
            await UniTask.Yield();
        }

        if (RoomManager.Instance == null || ObjLoaderManager.Singleton == null)
        {
            ReturnToStartPage("VR 工作场景初始化超时，请检查 SceneSetup 和 ObjLoaderManager。");
            return;
        }

        RoomManager.Instance.SetBackendUrl(StartPageSession.ServerUrl);
        bool joined;
        try
        {
            joined = await RoomManager.Instance.JoinRoom(room.id);
        }
        catch (System.Exception exception)
        {
            if(this==null)return;
            ReturnToStartPage("加入房间时发生错误：" + exception.Message);
            return;
        }
        if(this==null)return; // RoomManager owns recovery after a scene transition.
        if (!joined)
        {
            ReturnToStartPage("无法加入所选房间。请确认房间仍存在、服务器可访问且登录未过期。");
            return;
        }

        if(this==null)return; // The lobby runner is destroyed when the workspace replaces it.
        StartPageSession.ClearPendingRoom();
        VRMenuController.Instance?.ShowMenu();
        Destroy(gameObject);
    }

    private static void ReturnToStartPage(string error)
    {
        StartPageSession.ClearPendingRoom();
        StartPageSession.SetReturnError(error);
        if (Application.CanStreamedLevelBeLoaded(StartPageSession.StartSceneName))
            UnitySceneManager.LoadScene(StartPageSession.StartSceneName, LoadSceneMode.Single);
        else
            Debug.LogError("[StartPage] " + error);
    }
}
