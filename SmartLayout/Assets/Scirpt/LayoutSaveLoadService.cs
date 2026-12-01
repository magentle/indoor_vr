using System;
using UnityEngine;
using UnityEngine.Networking;
using Cysharp.Threading.Tasks;

/// <summary>
/// Layouts are server-side snapshots. Saving captures the current room state;
/// applying a layout atomically replaces it and sync_full updates every client.
/// </summary>
public class LayoutSaveLoadService : MonoBehaviour
{
    public static LayoutSaveLoadService Instance { get; private set; }

    [Header("Fallback server when RoomManager is absent")]
    public string backendUrl = "http://127.0.0.1:15005";

    public event Action OnSaveSuccess;
    public event Action OnLoadSuccess;
    public event Action<string> OnError;

    private string BackendUrl => RoomManager.Instance != null
        ? RoomManager.Instance.BackendUrl
        : backendUrl.TrimEnd('/');

    private void Awake() => Instance = this;

    public async UniTask<bool> SaveLayout(string roomId, string layoutName, string description = null)
    {
        var payload = JsonUtility.ToJson(new SaveLayoutRequest
        {
            name = layoutName,
            description = description
        });
        using var request = AuthorizedPost($"{BackendUrl}/api/rooms/{roomId}/layouts", payload);
        await request.SendWebRequest();
        if (!Succeeded(request, "保存布局")) return false;
        OnSaveSuccess?.Invoke();
        return true;
    }

    public async UniTask<LayoutListResponse> ListLayouts(string roomId)
    {
        using var request = AuthorizedGet($"{BackendUrl}/api/rooms/{roomId}/layouts");
        await request.SendWebRequest();
        if (!Succeeded(request, "获取布局列表")) return null;
        return JsonUtility.FromJson<LayoutListResponse>(request.downloadHandler.text);
    }

    public async UniTask<bool> LoadLayout(string layoutId)
    {
        using var request = AuthorizedPost($"{BackendUrl}/api/layouts/{layoutId}/apply", "{}");
        await request.SendWebRequest();
        if (!Succeeded(request, "加载布局")) return false;
        OnLoadSuccess?.Invoke();
        return true;
    }

    public async UniTask<bool> OverwriteLayout(string layoutId)
    {
        using var request = AuthorizedPost($"{BackendUrl}/api/layouts/{layoutId}/overwrite", "{}");
        await request.SendWebRequest();
        return Succeeded(request, "覆盖布局");
    }

    public async UniTask<bool> DeleteLayout(string layoutId)
    {
        using var request = UnityWebRequest.Delete($"{BackendUrl}/api/layouts/{layoutId}");
        Authorize(request);
        await request.SendWebRequest();
        return Succeeded(request, "删除布局");
    }

    private UnityWebRequest AuthorizedGet(string url)
    {
        var request = UnityWebRequest.Get(url);
        Authorize(request);
        return request;
    }

    private UnityWebRequest AuthorizedPost(string url, string json)
    {
        var request = UnityWebRequest.Post(url, json, "application/json");
        Authorize(request);
        return request;
    }

    private void Authorize(UnityWebRequest request)
    {
        request.SetRequestHeader("Authorization", $"Bearer {RoomManager.GetToken()}");
        request.timeout = 15;
    }

    private bool Succeeded(UnityWebRequest request, string operation)
    {
        if (request.result == UnityWebRequest.Result.Success) return true;
        var error = $"{operation}失败: {request.error} - {request.downloadHandler.text}";
        Debug.LogError($"[LayoutSaveLoad] {error}");
        OnError?.Invoke(error);
        return false;
    }

    [Serializable] private class SaveLayoutRequest { public string name; public string description; }

    [Serializable]
    public class LayoutListResponse { public LayoutListItem[] data; }

    [Serializable]
    public class LayoutListItem
    {
        public string id;
        public string room_id;
        public string name;
        public string description;
        public string created_by;
        public string created_at;
        public string updated_at;
    }
}
