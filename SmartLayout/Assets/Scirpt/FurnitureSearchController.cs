using System.Collections;
using System.Collections.Generic;
using TMPro;
using UnityEngine;
using UnityEngine.Networking;

/// <summary>Loads the unified catalog through the FastAPI campus proxy.</summary>
public class FurnitureSearchController : MonoBehaviour
{
    public TMP_InputField inputField;
    public InfiniteCrollView furnitureScrollView;
    [Header("Fallback server when RoomManager is absent")]
    public string localServerURL = "http://127.0.0.1:15005";
    public string serverBaseURL => BackendUrl;

    private readonly List<FurnitureData> allFurnitureData = new List<FurnitureData>();
    private int currentPage = 1;
    private const int PageSize = 50;
    private int totalCount;
    private bool isLoading;
    private string keyword = "";
    private bool started;
    public event System.Action<string> StatusChanged;

    private string BackendUrl => RoomManager.Instance != null
        ? RoomManager.Instance.BackendUrl
        : localServerURL.TrimEnd('/');

    private void Start()
    {
        if (inputField == null) inputField = GetComponentInChildren<TMP_InputField>(true);
        if (furnitureScrollView == null) furnitureScrollView = GetComponentInChildren<InfiniteCrollView>(true);
        inputField?.onEndEdit.AddListener(OnInputfieldEnd);
        started = true;
        Reload();
    }

    public void Reload()
    {
        if (!isActiveAndEnabled || isLoading) return;
        StartCoroutine(LoadFurniturePage(1));
    }
    private void OnDisable() { StopAllCoroutines(); isLoading = false; }
    private void OnEnable() { if (started && allFurnitureData.Count == 0) Reload(); }
    private void OnDestroy() { inputField?.onEndEdit.RemoveListener(OnInputfieldEnd); }

    private IEnumerator LoadFurniturePage(int page)
    {
        if (isLoading) yield break;
        isLoading = true;
        StatusChanged?.Invoke(page == 1 ? "正在加载家具图片目录…" : "正在加载更多家具…");
        using var request = UnityWebRequest.Get($"{BackendUrl}/api/furniture/list?page={page}&page_size={PageSize}");
        request.SetRequestHeader("Authorization", $"Bearer {RoomManager.GetToken()}");
        request.timeout = 20;
        yield return request.SendWebRequest();

        if (request.result == UnityWebRequest.Result.Success)
        {
            FurnitureListResponse response = null;
            try { response = JsonUtility.FromJson<FurnitureListResponse>(request.downloadHandler.text); }
            catch (System.Exception) { StatusChanged?.Invoke("家具目录格式错误，请点击刷新重试"); }
            if (response == null) { isLoading = false; yield break; }
            if (page == 1) allFurnitureData.Clear();
            if (response?.data != null)
            {
                foreach (var item in response.data)
                {
                    item.server_url = BackendUrl;
                    allFurnitureData.Add(item);
                }
            }
            totalCount = response?.total ?? allFurnitureData.Count;
            currentPage = page; // Advance only after a successful response.
            if (response.data == null || response.data.Count == 0) totalCount = allFurnitureData.Count;
            if (furnitureScrollView != null) furnitureScrollView.allFurnitureData = allFurnitureData;
            ApplyFilter(page > 1);
            StatusChanged?.Invoke($"已加载 {allFurnitureData.Count} / {totalCount} 件 · 点击图片添加\n拖动列表浏览；家具同步到 Web 和其他 VR 用户");
        }
        else
        {
            StatusChanged?.Invoke(request.responseCode == 401 ? "登录已过期，请重新登录" : "家具服务暂不可达，请检查校园网连接后点击刷新");
        }
        isLoading = false;
    }

    public void OnInputfieldEnd(string text)
    {
        keyword = (text ?? "").Trim().ToLowerInvariant();
        ApplyFilter(false);
    }
    private void ApplyFilter(bool preserveScroll)
    {
        if (string.IsNullOrEmpty(keyword)) { furnitureScrollView?.RefreshFurnitureList(allFurnitureData, preserveScroll); return; }
        var filtered = allFurnitureData.FindAll(item =>
            (item.model_id ?? "").ToLowerInvariant().Contains(keyword) ||
            (item.category?.category ?? "").ToLowerInvariant().Contains(keyword));
        furnitureScrollView?.RefreshFurnitureList(filtered);
    }

    public bool IsAllLoaded() => allFurnitureData.Count >= totalCount;

    public void LoadNextPage()
    {
        if (isLoading || IsAllLoaded()) return;
        StartCoroutine(LoadFurniturePage(currentPage + 1));
    }
}
