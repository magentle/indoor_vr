using UnityEngine;
using UnityEngine.SceneManagement;
using UnitySceneManager = UnityEngine.SceneManagement.SceneManager;

public class SceneSetup
{
    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
    private static void RegisterScenes()
    {
        UnitySceneManager.sceneLoaded -= OnSceneLoaded;
        UnitySceneManager.sceneLoaded += OnSceneLoaded;
    }

    private static void OnSceneLoaded(Scene scene, LoadSceneMode mode) => Initialize();

    public static void Initialize()
    {
        // The UI Toolkit start page deliberately stays desktop-only. Creating the
        // XR/network runtime here would start sockets and persistent VR objects
        // before the user has selected a room.
        if (UnitySceneManager.GetActiveScene().name == StartPageSession.StartSceneName)
        {
            Debug.Log("[SceneSetup] StartPage detected; VR runtime initialization deferred.");
            return;
        }

        // 检查是否已有 NetworkManager
        var networkManager = Object.FindObjectOfType<NetworkManager>();
        if (networkManager == null)
        {
            // 自动添加 NetworkManager
            var go = new GameObject("NetworkManager");
            networkManager = go.AddComponent<NetworkManager>();
            Debug.Log("[SceneSetup] 自动添加 NetworkManager 组件");
            // JoinRoom configures the authenticated room before opening a socket.
        }
        else
        {
            Debug.Log($"[SceneSetup] 找到 NetworkManager: {networkManager.gameObject.name}");
        }
        
        // 检查是否已有 ObjLoaderManager
        var objLoader = Object.FindObjectOfType<ObjLoaderManager>();
        if (objLoader == null)
        {
            // 自动添加 ObjLoaderManager
            var go = new GameObject("ObjLoaderManager");
            objLoader = go.AddComponent<ObjLoaderManager>();
            
            // 创建并设置 ObjStore
            var objStore = RoomSceneFlow.Container("SharedFurniture")?.gameObject ?? new GameObject("ObjStore");
            objLoader.ObjStore = objStore;
            
            Debug.Log("[SceneSetup] 自动添加 ObjLoaderManager 组件和 ObjStore");
        }
        else
        {
            // 确保 ObjStore 已设置
            if (objLoader.ObjStore == null)
            {
                var objStore = new GameObject("ObjStore");
                objLoader.ObjStore = objStore;
                Debug.Log("[SceneSetup] 自动设置 ObjStore");
            }
            Debug.Log($"[SceneSetup] 找到 ObjLoaderManager: {objLoader.gameObject.name}");
        }

        // Phase 3: Room + Layout services
        if (Object.FindObjectOfType<RoomManager>() == null)
        {
            var go = new GameObject("RoomManager");
            go.AddComponent<RoomManager>();
            Debug.Log("[SceneSetup] 自动添加 RoomManager");
        }

        if (Object.FindObjectOfType<LayoutSaveLoadService>() == null)
        {
            var go = new GameObject("LayoutSaveLoadService");
            go.AddComponent<LayoutSaveLoadService>();
            Debug.Log("[SceneSetup] 自动添加 LayoutSaveLoadService");
        }

        // Phase 4: VR Menu
        if (Object.FindObjectOfType<VRMenuController>() == null)
        {
            var go = new GameObject("VRMenuController");
            go.AddComponent<VRMenuController>();
            Debug.Log("[SceneSetup] 自动添加 VRMenuController");
        }
        if (Object.FindObjectOfType<PrototypeRoomEnvironment>() == null)
            new GameObject("Prototype Room Environment").AddComponent<PrototypeRoomEnvironment>();
        var lobby = GameObject.Find("SmartLayout Welcome Lobby");
        if (lobby != null && lobby.GetComponent<LobbyPresentation>() == null)
            lobby.AddComponent<LobbyPresentation>();
        if(UnitySceneManager.GetActiveScene().name==RoomSceneFlow.Workspace && Object.FindObjectOfType<RemotePlayerSync>()==null)
            new GameObject("Remote Player Sync").AddComponent<RemotePlayerSync>();
        if(UnitySceneManager.GetActiveScene().name==RoomSceneFlow.Workspace)
        {
            PrototypeRoomEnvironment.ConfigureWorkspaceLighting();
        }

        if (StartPageSession.TryGetPendingRoom(out _)
            && Object.FindObjectOfType<StartPageRoomBootstrapRunner>() == null)
            new GameObject("StartPageRoomBootstrap").AddComponent<StartPageRoomBootstrapRunner>();
    }
}
