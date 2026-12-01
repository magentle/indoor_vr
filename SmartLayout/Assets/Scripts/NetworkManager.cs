using UnityEngine;
using System;
using System.Collections;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Net.WebSockets;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using Cysharp.Threading.Tasks;
using Newtonsoft.Json;

[Serializable]
public struct Vector3Data
{
    public float x, y, z;
    public Vector3Data(float x, float y, float z) { this.x = x; this.y = y; this.z = z; }
    public Vector3 ToVector3() => new Vector3(x, y, z);
    public static Vector3Data FromVector3(Vector3 value) => new Vector3Data(value.x, value.y, value.z);
}

[Serializable]
public struct QuaternionData
{
    public float x, y, z, w;
    public QuaternionData(float x, float y, float z, float w) { this.x = x; this.y = y; this.z = z; this.w = w; }
    public Quaternion ToQuaternion() => new Quaternion(x, y, z, w);
    public static QuaternionData FromQuaternion(Quaternion value) => new QuaternionData(value.x, value.y, value.z, value.w);
}

[Serializable]
public class FurniturePayload
{
    public FurnitureProperties properties;
    public string objectId;
    public string prefab;
    public Vector3Data pos;
    public QuaternionData rot;
    public Vector3Data scale;
    public int version;
}

[Serializable]
public class PresencePayload
{
    public PlayerPose pose;
    public string userId;
    public string username;
    public string clientId;
    public string clientType;
}

/// <summary>
/// A preset room's baked props, as published with the join snapshot.
///
/// `locators` is the whole set, not just the props that still have a row: the
/// shell GLB never changes, so a prop another user deleted has to be hidden here
/// too or it comes back for the next person who joins. `parts` maps a prop to
/// the nodes the exporter placed beside it, which cannot be inferred from names.
/// </summary>
[Serializable]
public class DemoShellPayload
{
    public string sceneId;
    public List<string> locators;
    public Dictionary<string, List<string>> parts;
}

[Serializable]
public class NetworkMessage
{
    public string from;
    public float checkpointSeconds;
    public PlayerPose pose;
    public string type;
    public string code;
    public string clientId;
    public string userId;
    public string username;
    public string clientType;
    public string roomId;
    public string objectId;
    public string by;
    public string message;
    public FurniturePayload payload;
    public List<FurniturePayload> state;
    public List<PresencePayload> users;
    public DemoShellPayload demo;
}

/// <summary>
/// Authenticated room-scoped WebSocket client. The server stores Unity world
/// coordinates as the canonical transform shared with the Web planner.
/// </summary>
public class NetworkManager : MonoBehaviour
{
    public float FurnitureCheckpointSeconds { get; private set; } = 5f;
    private static NetworkManager _instance;
    public static NetworkManager Instance
    {
        get
        {
            if (_instance == null)
            {
                var owner = new GameObject("NetworkManager");
                _instance = owner.AddComponent<NetworkManager>();
                DontDestroyOnLoad(owner);
            }
            return _instance;
        }
    }

    [Header("Server configuration")]
    public string serverHttpUrl = "http://127.0.0.1:15005";
    public string serverUrl = "ws://127.0.0.1:15005/ws";
    // Kept for older debug components in the scene.
    public uint roomId = 1;
    public uint clientId;
    [SerializeField] private string currentRoomId;
    [SerializeField] private string currentClientId;
    [SerializeField] private bool isConnected;
    [SerializeField] private int presenceCount;

    [Header("Heartbeat")]
    public float heartbeatInterval = 30f;

    private ClientWebSocket socket;
    private CancellationTokenSource cancellation;
    private readonly SemaphoreSlim sendLock = new SemaphoreSlim(1, 1);
    private readonly ConcurrentQueue<(int generation, string json)> incoming = new ConcurrentQueue<(int, string)>();
    private readonly Queue<object> outgoing = new Queue<object>();
    private readonly Dictionary<string, GameObject> models = new Dictionary<string, GameObject>();
    private readonly HashSet<string> pendingModels = new HashSet<string>();
    private readonly Dictionary<string, FurniturePayload> latestPayloads = new Dictionary<string, FurniturePayload>();
    private float heartbeatElapsed;
    private int connectionGeneration;

    public bool IsConnected => isConnected;
    public int ConnectionGeneration => connectionGeneration;
    public bool HasInitialSnapshot { get; private set; }
    public int PendingModelCount => pendingModels.Count;
    public int FailedModelCount { get; private set; }
    public string CurrentRoomId => currentRoomId;
    public string CurrentClientId => currentClientId;
    public int PresenceCount => presenceCount;
    public event Action<PresencePayload> OnPlayerPose;
    public event Action<string> OnPlayerLeft;
    public event Action OnPlayersCleared;
    public void SendPlayerPose(PlayerPose pose) => SendMessage(new {type="player_pose",pose});

    public event Action<FurniturePayload> OnFurnitureCreated;
    public event Action<string, Vector3, Quaternion, Vector3> OnFurnitureMoved;
    public event Action<string> OnFurnitureDeleted;
    public event Action<string> OnUserOnline;
    public event Action<string> OnUserOffline;
    public event Action<uint> OnUserJoined;
    public event Action<uint> OnUserLeft;
    public event Action<int> OnPresenceChanged;
    public event Action OnConnected;
    public event Action<string> OnError;
    public event Action OnRoomDeleted;

    private void Awake()
    {
        if (_instance != null && _instance != this) { Destroy(gameObject); return; }
        _instance = this;
        DontDestroyOnLoad(gameObject);
    }

    public void Configure(string httpUrl, string roomId)
    {
        serverHttpUrl = httpUrl.TrimEnd('/');
        serverUrl = serverHttpUrl
            .Replace("https://", "wss://")
            .Replace("http://", "ws://") + "/ws";
        currentRoomId = roomId;
    }

    public async Task Connect()
    {
        if (isConnected || string.IsNullOrEmpty(currentRoomId)) return;
        Disconnect();
        cancellation = new CancellationTokenSource();
        socket = new ClientWebSocket();
        int generation = ++connectionGeneration;
        // Baked demo props can arrive (sync_full) before the room shell has
        // finished loading; the shell signals readiness so that props whose
        // materialisation was skipped get a second chance.
        var shellLoader = ObjLoaderManager.Singleton;
        if (shellLoader != null)
        {
            shellLoader.DemoShellReady -= ReplayDemoFurniture;
            shellLoader.DemoShellReady += ReplayDemoFurniture;
        }
        await socket.ConnectAsync(new Uri(serverUrl), cancellation.Token);
        isConnected = true;
        await SendMessageAsync(new
        {
            type = "join",
            token = PlayerPrefs.GetString("auth_token", ""),
            roomId = currentRoomId,
            clientType = "unity"
        });
        while (outgoing.Count > 0) await SendMessageAsync(outgoing.Dequeue());
        _ = ReceiveLoop(socket, cancellation.Token, generation);
        OnConnected?.Invoke();
    }

    public void Disconnect()
    {
        var shellLoader = ObjLoaderManager.Singleton;
        if (shellLoader != null) shellLoader.DemoShellReady -= ReplayDemoFurniture;
        OnPlayersCleared?.Invoke();
        HasInitialSnapshot=false;
        FailedModelCount=0;
        isConnected = false;
        connectionGeneration++;
        currentClientId = null;
        presenceCount = 0;
        cancellation?.Cancel();
        socket?.Dispose();
        socket = null;
        cancellation?.Dispose();
        cancellation = null;
        outgoing.Clear();
        while (incoming.TryDequeue(out _)) { }
        foreach (var model in models.Values.Where(model => model != null).ToList()) Destroy(model);
        models.Clear();
        pendingModels.Clear();
        latestPayloads.Clear();
    }

    private void Update()
    {
        while (incoming.TryDequeue(out var message))
            if(message.generation==connectionGeneration)ProcessMessage(message.json);
        if (!isConnected) return;
        heartbeatElapsed += Time.deltaTime;
        if (heartbeatElapsed >= heartbeatInterval)
        {
            heartbeatElapsed = 0;
            SendMessage(new { type = "ping" });
        }
    }

    private async Task ReceiveLoop(
        ClientWebSocket activeSocket,
        CancellationToken token,
        int generation)
    {
        // Old and new receive loops can briefly overlap while cancellation unwinds.
        var receiveBuffer = new byte[16 * 1024];
        try
        {
            while (generation == connectionGeneration && activeSocket.State == WebSocketState.Open)
            {
                using var stream = new MemoryStream();
                WebSocketReceiveResult result;
                do
                {
                    result = await activeSocket.ReceiveAsync(new ArraySegment<byte>(receiveBuffer), token);
                    if (result.MessageType == WebSocketMessageType.Close) { if(generation==connectionGeneration)isConnected = false; return; }
                    stream.Write(receiveBuffer, 0, result.Count);
                } while (!result.EndOfMessage);
                incoming.Enqueue((generation,Encoding.UTF8.GetString(stream.ToArray())));
            }
        }
        catch (OperationCanceledException) { }
        catch (Exception exception)
        {
            incoming.Enqueue((generation,JsonConvert.SerializeObject(new { type = "error", message = exception.Message })));
        }
        finally
        {
            if (generation == connectionGeneration) isConnected = false;
        }
    }

    private void SendMessage(object message)
    {
        if (!isConnected || socket == null || socket.State != WebSocketState.Open)
        {
            outgoing.Enqueue(message);
            return;
        }
        _ = SendMessageAsync(message);
    }

    private async Task SendMessageAsync(object message)
    {
        if (socket == null || socket.State != WebSocketState.Open) return;
        var bytes = Encoding.UTF8.GetBytes(JsonConvert.SerializeObject(message));
        await sendLock.WaitAsync();
        try
        {
            await socket.SendAsync(new ArraySegment<byte>(bytes), WebSocketMessageType.Text, true, cancellation.Token);
        }
        catch (Exception exception) { Debug.LogWarning($"[NetworkManager] Send failed: {exception.Message}"); }
        finally { sendLock.Release(); }
    }

    public string RegisterModel(GameObject model, string prefabName, string objectId = null)
    {
        objectId = string.IsNullOrEmpty(objectId) ? Guid.NewGuid().ToString() : objectId;
        var loader = ObjLoaderManager.Singleton;
        Vector3 size = ObjLoaderManager.GetLocalRendererSize(model);
        model.transform.position = loader != null
            ? loader.ConstrainFurniturePosition(model.transform.position, size, model.transform.eulerAngles.y)
            : new Vector3(model.transform.position.x, 0f, model.transform.position.z);
        model.transform.rotation = Quaternion.Euler(0f, model.transform.eulerAngles.y, 0f);
        model.transform.localScale = Vector3.one;
        TrackModel(model, objectId, prefabName, false);
        SendMessage(new
        {
            type = "create_furniture",
            objectId,
            prefab = prefabName,
            pos = Vector3Data.FromVector3(model.transform.position),
            rot = QuaternionData.FromQuaternion(model.transform.rotation),
            scale = Vector3Data.FromVector3(model.transform.localScale)
        });
        return objectId;
    }

    public void TrackNetworkModel(GameObject model, string objectId, string prefabName)
    {
        if (!ShouldAcceptNetworkModel(objectId))
        {
            Destroy(model);
            return;
        }
        TrackModel(model, objectId, prefabName, true);
        pendingModels.Remove(objectId);
        if (latestPayloads.TryGetValue(objectId, out var latest)) ApplyTransform(latest);
    }

    public bool ShouldAcceptNetworkModel(string objectId) => isConnected
        && !string.IsNullOrEmpty(currentRoomId)
        && pendingModels.Contains(objectId);

    private void TrackModel(GameObject model, string objectId, string prefabName, bool networkSpawned)
    {
        models[objectId] = model;
        var interactable = model.GetComponent<VRInteractable>() ?? model.AddComponent<VRInteractable>();
        interactable.Initialize(objectId, prefabName, model.transform.position, model.transform.rotation, model.transform.localScale, networkSpawned);
    }

    public void SendDragStart(string objectId) => SendMessage(new { type = "drag_start", objectId });
    public void SendDragKeepalive(string objectId) => SendMessage(new { type = "drag_keepalive", objectId });

    public void SendModelMove(string objectId, Vector3 position, Quaternion rotation, Vector3 scale, int version = 1)
    {
        // Preset-room props are wired in the same room-local frame this client
        // places them in, so no origin correction is applied either way.
        SendMessage(new
        {
            type = "drag_update",
            objectId,
            pos = Vector3Data.FromVector3(position),
            rot = QuaternionData.FromQuaternion(rotation),
            scale = Vector3Data.FromVector3(scale),
            properties = models.TryGetValue(objectId, out var model) ? model.GetComponent<VRInteractable>()?.Properties : null,
            version
        });
    }

    public void SendDragEnd(string objectId) => SendMessage(new { type = "drag_end", objectId });
    public void SendModelDelete(string objectId) => SendMessage(new { type = "delete_furniture", objectId });

    private void ProcessMessage(string json)
    {
        try
        {
            var message = JsonConvert.DeserializeObject<NetworkMessage>(json);
            switch (message.type)
            {
                case "player_pose":
                    if(message.clientId!=currentClientId)OnPlayerPose?.Invoke(new PresencePayload{clientId=message.clientId,userId=message.userId,username=message.username,clientType=message.clientType,pose=message.pose});
                    break;
                case "welcome":
                    FurnitureCheckpointSeconds = message.checkpointSeconds > 0 ? Mathf.Clamp(message.checkpointSeconds, 1f, 30f) : 5f;
                    currentClientId = message.clientId;
                    clientId = LegacyId(currentClientId);
                    break;
                case "sync_full":
                    // Hide every baked prop first, then materialise the rows that
                    // still exist. A prop deleted by somebody else has no row, so
                    // this is what keeps it gone for a client joining later.
                    if (message.demo != null)
                        ObjLoaderManager.Singleton?.PrepareDemoShell(
                            message.demo.sceneId,
                            message.demo.locators,
                            message.demo.parts);
                    ApplySnapshot(message.state ?? new List<FurniturePayload>());
                    HasInitialSnapshot = true;
                    break;
                case "create_furniture": UpsertFurniture(message.payload); break;
                case "drag_update":
                    // A checkpoint echo may arrive after the hand has moved on.
                    // Keep the acknowledgement without pulling the local grab backwards.
                    if (message.from == currentClientId && message.payload != null)
                        latestPayloads[message.payload.objectId] = message.payload;
                    else ApplyTransform(message.payload);
                    break;
                case "furniture_rollback":
                    if (message.payload != null && models.TryGetValue(message.payload.objectId, out var rejected))
                        rejected.GetComponent<VRInteractable>()?.CancelRejectedDrag();
                    ApplyTransform(message.payload);
                    OnError?.Invoke(message.message);
                    break;
                case "delete_furniture": RemoveFurniture(message.payload?.objectId); break;
                case "presence_full":
                    OnPlayersCleared?.Invoke();
                    if(message.users!=null)foreach(var user in message.users)if(user.clientId!=currentClientId && user.pose!=null)OnPlayerPose?.Invoke(user);
                    presenceCount = message.users?.Count ?? 0;
                    OnPresenceChanged?.Invoke(presenceCount);
                    break;
                case "user_online":
                    presenceCount++;
                    OnUserOnline?.Invoke(message.username ?? message.userId);
                    OnUserJoined?.Invoke(LegacyId(message.clientId));
                    OnPresenceChanged?.Invoke(presenceCount);
                    break;
                case "user_offline":
                    OnPlayerLeft?.Invoke(message.clientId);
                    presenceCount = Mathf.Max(0, presenceCount - 1);
                    OnUserOffline?.Invoke(message.username ?? message.userId);
                    OnUserLeft?.Invoke(LegacyId(message.clientId));
                    OnPresenceChanged?.Invoke(presenceCount);
                    break;
                case "furniture_locked": SetFurnitureLocked(message.objectId, message.by != currentClientId); break;
                case "furniture_unlocked": SetFurnitureLocked(message.objectId, false); break;
                case "room_deleted": OnRoomDeleted?.Invoke(); Disconnect(); break;
                case "error":
                    if (message.payload != null)
                    {
                        if (models.TryGetValue(message.payload.objectId, out var denied))
                            denied.GetComponent<VRInteractable>()?.CancelRejectedDrag();
                        ApplyTransform(message.payload);
                        if (!string.IsNullOrEmpty(message.by)) SetFurnitureLocked(message.payload.objectId, message.by != currentClientId);
                    }
                    Debug.LogError($"[NetworkManager] {message.code}: {message.message}");
                    OnError?.Invoke(message.message);
                    break;
            }
        }
        catch (Exception exception) { Debug.LogError($"[NetworkManager] Invalid message: {exception.Message}\n{json}"); }
    }

    private void ApplySnapshot(List<FurniturePayload> snapshot)
    {
        var serverIds = new HashSet<string>(snapshot.Select(item => item.objectId));
        foreach (var staleId in models.Keys.Where(id => !serverIds.Contains(id)).ToList()) RemoveFurniture(staleId);
        foreach (var staleId in pendingModels.Where(id => !serverIds.Contains(id)).ToList()) RemoveFurniture(staleId);
        foreach (var item in snapshot) UpsertFurniture(item);
    }

    private void UpsertFurniture(FurniturePayload payload)
    {
        if (payload == null) return;
        latestPayloads[payload.objectId] = payload;
        if (models.ContainsKey(payload.objectId)) { ApplyTransform(payload); return; }
        if (pendingModels.Add(payload.objectId)) StartCoroutine(CreateFurnitureCoroutine(payload));
    }

    private IEnumerator CreateFurnitureCoroutine(FurniturePayload payload)
    {
        int generation=connectionGeneration;

        // Demo-room props are baked into the room shell: there is no Resources
        // prefab and no /load_model asset behind them. Detach the shell node
        // instead, which keeps the two clients' poses identical because the
        // server stores exactly the pose the manifest derived from that node.
        if (ObjLoaderManager.IsDemoPrefab(payload.prefab))
        {
            MaterializeDemoFurniture(payload);
            yield break;
        }

        var localRequest = Resources.LoadAsync<GameObject>(payload.prefab);
        yield return localRequest;
        if (generation!=connectionGeneration || !ShouldAcceptNetworkModel(payload.objectId)) yield break;
        if (localRequest.asset != null)
        {
            var model = Instantiate(localRequest.asset as GameObject);
            if(ObjLoaderManager.Singleton?.ObjStore!=null)model.transform.SetParent(ObjLoaderManager.Singleton.ObjStore.transform,false);
            model.name = $"{payload.prefab}_{payload.objectId}";
            var latest = latestPayloads.TryGetValue(payload.objectId, out var current) ? current : payload;
            model.transform.position = latest.pos.ToVector3();
            model.transform.rotation = latest.rot.ToQuaternion();
            model.transform.localScale = Vector3.one;
            ObjLoaderManager.Singleton?.NormalizeFurnitureModel(model);
            TrackNetworkModel(model, payload.objectId, payload.prefab);
            OnFurnitureCreated?.Invoke(latest);
            yield break;
        }

        var loader = ObjLoaderManager.Singleton;
        if (loader == null) { pendingModels.Remove(payload.objectId); yield break; }
        LoadRemoteFurniture(payload).Forget();
    }

    /// <summary>
    /// Materialises one baked demo prop. Synchronous on purpose: the shell node
    /// is already in memory, so there is nothing to await.
    /// </summary>
    private void MaterializeDemoFurniture(FurniturePayload payload)
    {
        FurniturePayload latest = latestPayloads.TryGetValue(payload.objectId, out var current)
            ? current
            : payload;
        GameObject model = null;
        ObjLoaderManager.Singleton?.TryMaterializeDemoFurniture(
            payload.prefab,
            payload.objectId,
            latest.pos.ToVector3(),
            latest.rot.ToQuaternion(),
            out model);

        if (!ShouldAcceptNetworkModel(payload.objectId))
        {
            if (model != null) Destroy(model);
            return;
        }
        if (model == null)
        {
            // The read-only shell still draws the prop, so the room is complete.
            // Drop the pending entry without reporting a failure: RoomManager
            // aborts the join when a model is pending or a load failed.
            pendingModels.Remove(payload.objectId);
            return;
        }
        TrackNetworkModel(model, payload.objectId, payload.prefab);
        OnFurnitureCreated?.Invoke(latest);
    }

    /// <summary>
    /// Re-materialises baked demo props whose snapshot arrived before the room
    /// shell finished loading: that first attempt failed with no scene root to
    /// resolve against and was dropped. The shell is ready now, so a plain
    /// upsert succeeds. Mirrors the web client's pendingBaked replay.
    /// </summary>
    private void ReplayDemoFurniture()
    {
        foreach (var payload in latestPayloads.Values.ToList())
        {
            if (!ObjLoaderManager.IsDemoPrefab(payload.prefab)) continue;
            if (models.ContainsKey(payload.objectId)) continue;
            UpsertFurniture(payload);
        }
    }

    private async UniTask LoadRemoteFurniture(FurniturePayload initial)
    {
        int generation=connectionGeneration;
        try
        {
            if (!ShouldAcceptNetworkModel(initial.objectId)) return;
            // Guards against ever issuing a /load_model request for a prop that
            // only exists inside the room shell.
            if (ObjLoaderManager.IsDemoPrefab(initial.prefab))
            {
                pendingModels.Remove(initial.objectId);
                return;
            }
            FurniturePayload payload = latestPayloads.TryGetValue(initial.objectId, out var latest)
                ? latest
                : initial;
            await ObjLoaderManager.Singleton.LoadModelRemote(
                serverHttpUrl,
                payload.prefab,
                payload.pos.ToVector3(),
                payload.rot.ToQuaternion(),
                Vector3.one,
                null,
                payload.objectId,
                true);
            if (models.ContainsKey(payload.objectId)) OnFurnitureCreated?.Invoke(payload);
        }
        catch (Exception exception)
        {
            if(generation!=connectionGeneration)return;
            FailedModelCount++;
            pendingModels.Remove(initial.objectId);
            latestPayloads.Remove(initial.objectId);
            Debug.LogError($"[NetworkManager] Furniture load failed: room={currentRoomId}, " +
                           $"objectId={initial.objectId}, prefab={initial.prefab}, error={exception}");
        }
    }

    private void ApplyTransform(FurniturePayload payload)
    {
        if (payload == null) return;
        latestPayloads[payload.objectId] = payload;
        if (!models.TryGetValue(payload.objectId, out var model)) return;
        // Height is part of the shared transform: preset-room props stand on
        // desks, shelves and rails instead of on the floor.
        Vector3 position = payload.pos.ToVector3();
        model.transform.position = position;
        model.GetComponent<VRInteractable>()?.ApplyProperties(payload.properties ?? new FurnitureProperties());
        model.transform.rotation = (payload.properties?.upright ?? true)
            ? Quaternion.Euler(0f, payload.rot.ToQuaternion().eulerAngles.y, 0f) : payload.rot.ToQuaternion();
        model.transform.localScale = Vector3.one;
        OnFurnitureMoved?.Invoke(payload.objectId, model.transform.position, model.transform.rotation, model.transform.localScale);
    }

    private void RemoveFurniture(string objectId)
    {
        if (string.IsNullOrEmpty(objectId)) return;
        pendingModels.Remove(objectId);
        latestPayloads.Remove(objectId);
        if (models.TryGetValue(objectId, out var model)) Destroy(model);
        models.Remove(objectId);
        OnFurnitureDeleted?.Invoke(objectId);
    }

    private void SetFurnitureLocked(string objectId, bool locked)
    {
        if (models.TryGetValue(objectId, out var model))
            model.GetComponent<VRInteractable>()?.SetNetworkLocked(locked);
    }

    private static uint LegacyId(string value) => string.IsNullOrEmpty(value)
        ? 0u
        : unchecked((uint)value.GetHashCode());

    public GameObject GetModelByObjectId(string objectId) => models.TryGetValue(objectId, out var model) ? model : null;
    private void OnDestroy() => Disconnect();
}
