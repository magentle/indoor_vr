using System;
using UnityEngine;
using UnityEngine.Networking;
using Cysharp.Threading.Tasks;

/// <summary>Lists and joins public rooms created from the Web planner.</summary>
public class RoomManager : MonoBehaviour
{
    public static RoomManager Instance { get; private set; }

    [Header("Unified FastAPI server")]
    public string backendUrl = "http://127.0.0.1:15005";

    [SerializeField] private string currentRoomId;
    [SerializeField] private string currentRoomName;
    [SerializeField] private string currentSceneId;
    [SerializeField] private bool isInRoom;

    public string RoomId => currentRoomId;
    public string RoomName => currentRoomName;
    public string SceneId => currentSceneId;
    public bool IsInRoom => isInRoom;
    public string BackendUrl => backendUrl.TrimEnd('/');

    public event Action OnRoomJoined;
    public event Action OnRoomLeft;
    public event Action<string> OnError;
    public event Action OnRoomLoading;
    public event Action<string> OnLoadProgress;
    public bool IsJoining => joining;
    public string LastError { get; private set; }
    private NetworkManager network;
    private bool joining;

    private void Awake()
    {
        if (Instance != null && Instance != this) { Destroy(gameObject); return; }
        Instance = this;
        DontDestroyOnLoad(gameObject);
        var savedUrl = PlayerPrefs.GetString("backend_url", "");
        if (!string.IsNullOrWhiteSpace(savedUrl)) backendUrl = savedUrl;
        network = NetworkManager.Instance;
        network.OnRoomDeleted += HandleRoomDeleted;
    }

    public void SetBackendUrl(string url)
    {
        if (string.IsNullOrWhiteSpace(url)) return;
        backendUrl = url.TrimEnd('/');
        PlayerPrefs.SetString("backend_url", backendUrl);
        PlayerPrefs.Save();
    }

    public async UniTask<RoomListResponse> ListRooms()
    {
        using var request = AuthorizedGet($"{BackendUrl}/api/rooms");
        await request.SendWebRequest();
        if (request.result != UnityWebRequest.Result.Success)
        {
            Report($"获取房间列表失败: {request.error}");
            return null;
        }
        return JsonUtility.FromJson<RoomListResponse>(request.downloadHandler.text);
    }

    public async UniTask<bool> JoinRoom(string roomId)
    {
        if (joining || RoomSceneFlow.Returning) return false;
        joining = true;
        LastError = null;
        OnLoadProgress?.Invoke("1 / 3  正在验证房间…");
        try { return await JoinRoomCore(roomId); }
        catch (Exception exception)
        {
            LeaveRoom();
            Report("加入房间失败: " + exception.Message);
            joining = false;
            await RoomSceneFlow.ReturnToLobby();
            return false;
        }
        finally { joining = false; }
    }

    private async UniTask<bool> JoinRoomCore(string roomId)
    {
        using var request = AuthorizedGet($"{BackendUrl}/api/rooms/{roomId}");
        await request.SendWebRequest();
        if (request.result != UnityWebRequest.Result.Success)
        {
            Report($"加入房间失败: {request.error} - {request.downloadHandler.text}");
            return false;
        }

        var room = JsonUtility.FromJson<RoomResponse>(request.downloadHandler.text);
        if(room == null || string.IsNullOrEmpty(room.scene_id)) throw new Exception("房间没有可用的户型");
        NetworkManager.Instance.Disconnect();
        ClearPreviousRoomShell();
        currentRoomId = room.id;
        currentRoomName = room.name;
        currentSceneId = room.scene_id;
        isInRoom = false;
        StartPageSession.ClearPendingRoom();
        await RoomSceneFlow.OpenWorkspace();
        OnRoomLoading?.Invoke();
        OnLoadProgress?.Invoke("2 / 3  正在下载并解析户型…\n大型扫描模型可能需要较长时间");

        var loader = ObjLoaderManager.Singleton;
        if (loader != null && !string.IsNullOrEmpty(currentSceneId))
        {
            try
            {
                await loader.LoadModelRemote(
                    BackendUrl,
                    currentSceneId,
                    Vector3.zero,
                    Quaternion.identity,
                    Vector3.one,
                    null,
                    "room-shell-" + currentSceneId,
                    false,
                    true);
            }
            catch (Exception exception)
            {
                throw new Exception("户型加载失败: " + exception.Message, exception);
            }
        }
        if (loader == null || !loader.HasActiveRoomBounds)
            throw new Exception("户型没有加载完成，请检查模型资源");
        var shell=loader.ObjStore.transform.Find("room-shell-"+currentSceneId);
        var shellContainer=RoomSceneFlow.Container("RoomShells");
        if(shell!=null && shellContainer!=null)shell.SetParent(shellContainer,true);

        NetworkManager.Instance.Configure(BackendUrl, currentRoomId);
        OnLoadProgress?.Invoke("3 / 3  正在连接共享房间…");
        try { await NetworkManager.Instance.Connect(); }
        catch (Exception exception)
        {
            throw new Exception("联机服务器连接失败: "+exception.Message,exception);
        }

        // A connected socket is not an authenticated room. Wait for server welcome.
        for (int frame = 0; frame < 600 && string.IsNullOrEmpty(network.CurrentClientId); frame++)
        {
            if (!network.IsConnected) throw new Exception("服务器拒绝加入，请重新登录");
            await UniTask.Delay(20);
        }
        if (string.IsNullOrEmpty(network.CurrentClientId)) throw new Exception("等待房间确认超时");
        for(int tick=0;tick<1200 && (!network.HasInitialSnapshot || network.PendingModelCount>0);tick++)
        {
            if(!network.IsConnected)throw new Exception("同步家具时连接中断");
            if(tick%20==0)OnLoadProgress?.Invoke("正在同步房间家具…剩余 "+network.PendingModelCount+" 件");
            await UniTask.Delay(50);
        }
        if(!network.HasInitialSnapshot || network.PendingModelCount>0)throw new Exception("家具同步超时，请检查家具服务后重试");
        if(network.FailedModelCount>0)throw new Exception("部分共享家具加载失败，为避免显示不完整的房间，请检查家具服务后重试");

        isInRoom = true;
        OnRoomJoined?.Invoke();
        return true;
    }

    public void LeaveRoom()
    {
        if (!isInRoom && string.IsNullOrEmpty(currentRoomId)) return;
        NetworkManager.Instance.Disconnect();
        ClearPreviousRoomShell();
        currentRoomId = null;
        currentRoomName = null;
        currentSceneId = null;
        isInRoom = false;
        OnRoomLeft?.Invoke();
        if(!joining)RoomSceneFlow.ReturnToLobby().Forget();
    }

    private UnityWebRequest AuthorizedGet(string url)
    {
        var request = UnityWebRequest.Get(url);
        request.SetRequestHeader("Authorization", $"Bearer {GetToken()}");
        request.timeout = 15;
        return request;
    }

    private void ClearPreviousRoomShell()
    {
        var loader = ObjLoaderManager.Singleton;
        var shells=RoomSceneFlow.Container("RoomShells");
        if(shells!=null)foreach(Transform child in shells){loader?.ClearActiveRoom(child.gameObject);Destroy(child.gameObject);}
        if (loader?.ObjStore == null) return;
        foreach (Transform child in loader.ObjStore.transform)
            if (child.name.StartsWith("room-shell-"))
            {
                loader.ClearActiveRoom(child.gameObject);
                Destroy(child.gameObject);
            }
    }

    private void HandleRoomDeleted() => LeaveRoom();
    private void Report(string error) { LastError = error; Debug.LogError($"[RoomManager] {error}"); OnError?.Invoke(error); }

    public static string GetToken() => PlayerPrefs.GetString("auth_token", "");
    public static void SaveToken(string token) { PlayerPrefs.SetString("auth_token", token); PlayerPrefs.Save(); }

    [Serializable]
    public class RoomResponse
    {
        public string id;
        public string name;
        public string scene_id;
        public string scene_name;
        public string created_by;
        public bool is_active;
        public int online_count;
        public string created_at;
        public string updated_at;
    }

    [Serializable]
    public class RoomListResponse { public RoomResponse[] data; }

    private void OnDestroy()
    {
        if (network != null) network.OnRoomDeleted -= HandleRoomDeleted;
        if (Instance == this) Instance = null;
    }
}
