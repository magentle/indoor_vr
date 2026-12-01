using System.Collections;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.UI;
using System.Linq;
using System;
using UnityEngine.Networking;
using UnityEngine.EventSystems;
using Cysharp.Threading.Tasks;

/// <summary>
/// 家具无限滑动列表 - 专门用于显示图片按钮
/// </summary>
public class InfiniteCrollView : MonoBehaviour
{
    private ScrollRect scrollRect;
    private RectTransform content;
    private Transform canvas_trans;
    private GridLayoutGroup layout;

    [Header("滑动类型")]
    public ScrollType scrollType = ScrollType.Vertical;
    [Header("可见Item数量")]
    public int fixedCount; // 根据你的UI高度调整
    [Header("家具按钮预制体")]
    public GameObject furnitureButtonPrefab;
    [Header("布局设置")]
    public int columnCount; // 列布局
    [Header("面板控件")]
    public GameObject recommend;
    public GameObject panel;
    public PanelAnim panelAnim;
    [Header("VR拖拽生成")]
    [Tooltip("拖拽生成控制器引用")]
    public DragToSpawnController dragController;
    [Tooltip("是否启用拖拽模式（关闭则使用原有点击生成）")]
    public bool enableDragMode = true;
    [Header("模型拉取配置")]
    [Tooltip("拉取模型使用的服务端基础地址，留空则自动从搜索控制器读取或使用默认值")]
    public string modelServerBaseUrl = "";
    [Tooltip("生成模型距离主摄像机的前向距离")]
    public float spawnDistance = 1.5f;
    [Tooltip("生成模型位置的额外偏移量")]
    public Vector3 spawnOffset = Vector3.zero;

    // 家具数据相关
    public List<FurnitureData> allFurnitureData = new List<FurnitureData>();
    private List<FurnitureData> newFurnitureData = new List<FurnitureData>();
    private int currentCount;
    private List<RectTransform> buttonList = new List<RectTransform>();
    private int headIndex;
    private int tailIndex;
    private Vector2 firstItemAnchoredPos;//第一个Item的锚点坐标

    private Dictionary<string, Sprite> imageCache = new Dictionary<string, Sprite>();

    private readonly Queue<string> imageLoadQueue = new Queue<string>();
    private readonly HashSet<string> loadingImages = new HashSet<string>();
    private readonly Dictionary<Image, string> imageBindings = new Dictionary<Image, string>();
    private int currentLoads;
    private const int maxConcurrentLoads = 4;
    public Action<FurnitureData> FurnitureSelected;

    private FurnitureSearchController controller;

    private FurnitureData currentDragFurniture;

    #region 初始化

    public void InitFurnitureList(List<FurnitureData> furnitureList)
    {
        // 保存数据引用
        if (allFurnitureData.Count == 0)
        {
            Debug.Log($"all");
            allFurnitureData = furnitureList;
        }
        newFurnitureData = furnitureList;
        currentCount = furnitureList.Count;

        // 获取组件
        scrollRect = GetComponent<ScrollRect>();
        if (scrollRect.verticalScrollbar != null) scrollRect.verticalScrollbar.value = 1;
        content = scrollRect.content;
        
        
        layout = content.GetComponent<GridLayoutGroup>();

        // 设置滚动监听
        scrollRect.onValueChanged.RemoveListener(OnScroll);
        scrollRect.onValueChanged.AddListener(OnScroll);

        // 设置布局
        //scrollType = ScrollType.Vertical;
        columnCount = Mathf.Max(1, columnCount);
        fixedCount = Mathf.Max(columnCount * 4, fixedCount);
        SetLayout();
        layout.enabled = false; // The pool owns card positions.
        content.anchoredPosition = Vector2.zero;

        // 设置索引范围
        headIndex = 0;
        tailIndex = Mathf.Min(fixedCount - 1, currentCount - 1);

        // 设置Content大小
        SetContentSize();

        // 创建按钮对象池
        InitButtons();

        // 计算基准位置
        GetFirstItemAnchoredPos();

        controller = GetComponentInParent<FurnitureSearchController>();

        Debug.Log($"家具列表初始化完成，共{currentCount}个家具");
    }

    private void InitButtons()
    {
        // 清空现有按钮
        foreach (Transform child in content)
        {
            child.gameObject.SetActive(false);
            Destroy(child.gameObject);
        }
        buttonList.Clear();
        imageBindings.Clear();

        // 创建固定数量的按钮
        for (int i = 0; i < fixedCount && i < currentCount; i++)
        {
            GameObject buttonObj = Instantiate(furnitureButtonPrefab, content);
            RectTransform buttonRect = buttonObj.GetComponent<RectTransform>();
            buttonList.Add(buttonRect);
            buttonRect.anchorMin = buttonRect.anchorMax = new Vector2(0f, 1f);
            buttonRect.pivot = Vector2.one * .5f;
            buttonRect.sizeDelta = layout.cellSize;

            // 设置按钮数据和位置
            SetButtonData(buttonRect, i);
            SetButtonPosition(buttonRect, i);
        }
    }

    #endregion

    #region 核心滚动逻辑

    private void OnScroll(Vector2 scrollValue)
    {
        if (buttonList.Count == 0 || currentCount == 0) return;

        if (scrollType == ScrollType.Vertical)
        {
            HandleVerticalScroll();
        }
        else
        {
            HandleHorizontalScroll();
        }
        // 接近底部时加载更多
        if (scrollRect.verticalNormalizedPosition <= 0.2f)
        {
            TryLoadMore();
        }
    }

    private void TryLoadMore()
    {
        if (controller == null) return;

        if (controller.IsAllLoaded()) return;

        controller.LoadNextPage();
    }

    private void HandleVerticalScroll()
    {
        // 计算行高（包括间距）
        float rowHeight = layout.cellSize.y + layout.spacing.y;

        // 向上滑动（显示下面的行）
        while (content.anchoredPosition.y >= layout.padding.top + (headIndex / columnCount + 1) * rowHeight
            && tailIndex < currentCount - 1)
        {
            // 复用最前面的一整行（5个按钮）
            for (int i = 0; i < columnCount && tailIndex < currentCount - 1; i++)
            {
                if (buttonList.Count == 0) break;

                RectTransform button = buttonList[0];
                buttonList.RemoveAt(0);
                buttonList.Add(button);

                tailIndex++;
                SetButtonData(button, tailIndex);
                SetButtonPosition(button, tailIndex);

                headIndex++;
            }
        }

        // 向下滑动（显示上面的行）
        while (content.anchoredPosition.y <= layout.padding.top + (headIndex / columnCount) * rowHeight
            && headIndex > 0)
        {
            // 复用最后面的一整行（5个按钮）
            for (int i = 0; i < columnCount && headIndex > 0; i++)
            {
                if (buttonList.Count == 0) break;

                RectTransform button = buttonList[buttonList.Count - 1];
                buttonList.RemoveAt(buttonList.Count - 1);
                buttonList.Insert(0, button);

                headIndex--;
                SetButtonData(button, headIndex);
                SetButtonPosition(button, headIndex);

                tailIndex--;
            }
        }
    }

    private void HandleHorizontalScroll()
    {
        // 水平滚动逻辑（类似垂直逻辑）
        // 根据你的需求选择是否实现
    }

    #endregion

    #region 按钮设置方法

    /// <summary>
    /// 设置按钮数据（图片、点击事件）
    /// </summary>
    private void SetButtonData(RectTransform buttonRect, int dataIndex)
    {
        if (dataIndex < 0 || dataIndex >= newFurnitureData.Count) return;
        var data = newFurnitureData[dataIndex];
        var button = buttonRect.GetComponent<Button>();
        var graphic = buttonRect.GetComponent<Image>();
        button.onClick.RemoveAllListeners();
        button.onClick.AddListener(() => OnFurnitureButtonClick(data));
        buttonRect.name = "FurnitureBtn_" + data.model_id;
        graphic.sprite = null; graphic.preserveAspect = true;
        string key = data.image ?? "";
        imageBindings[graphic] = key;
        if (string.IsNullOrWhiteSpace(key)) return;
        if (imageCache.TryGetValue(key, out var cached)) { graphic.sprite = cached; return; }
        if (loadingImages.Add(key)) { imageLoadQueue.Enqueue(key); TryStartNextImageLoad(); }
    }

    private void TryStartNextImageLoad()
    {
        while (isActiveAndEnabled && currentLoads < maxConcurrentLoads && imageLoadQueue.Count > 0)
        {
            currentLoads++;
            StartCoroutine(LoadButtonImage(imageLoadQueue.Dequeue()));
        }
    }

    private IEnumerator LoadButtonImage(string key)
    {
        if (!imageBindings.Values.Contains(key))
        { loadingImages.Remove(key); currentLoads--; TryStartNextImageLoad(); yield break; }
        string address = key;
        if (key.StartsWith("/") || !Uri.TryCreate(key, UriKind.Absolute, out var uri))
            address = ResolveBackendUrl().TrimEnd('/') + "/" + key.TrimStart('/');
        else if (!key.StartsWith("http://", StringComparison.OrdinalIgnoreCase) && !key.StartsWith("https://", StringComparison.OrdinalIgnoreCase))
        {
            loadingImages.Remove(key); currentLoads--; TryStartNextImageLoad(); yield break;
        }
        using (var request = UnityWebRequestTexture.GetTexture(address))
        {
            request.timeout = 15;
            // Never send a login token to an external thumbnail host.
            if (Uri.TryCreate(ResolveBackendUrl(), UriKind.Absolute, out var backend)
                && Uri.TryCreate(address, UriKind.Absolute, out var imageUri) && backend.Authority == imageUri.Authority
                && backend.Scheme == imageUri.Scheme)
                request.SetRequestHeader("Authorization", "Bearer " + RoomManager.GetToken());
            yield return request.SendWebRequest();
            if (request.result == UnityWebRequest.Result.Success)
            {
                var texture = DownloadHandlerTexture.GetContent(request);
                var sprite = Sprite.Create(texture, new Rect(0, 0, texture.width, texture.height), Vector2.one * .5f);
                imageCache[key] = sprite;
                // Recycled cards can now point at a different item.
                foreach (var binding in imageBindings)
                    if (binding.Key != null && binding.Value == key) binding.Key.sprite = sprite;
                // Keep memory bounded when browsing hundreds of furniture thumbnails in VR.
                while (imageCache.Count > 128)
                {
                    var obsolete = imageCache.Keys.FirstOrDefault(k => !imageBindings.Values.Contains(k));
                    if (obsolete == null) break;
                    var old = imageCache[obsolete]; imageCache.Remove(obsolete);
                    Destroy(old.texture); Destroy(old);
                }
            }
        }
        loadingImages.Remove(key); currentLoads--; TryStartNextImageLoad();
    }

    private void OnDisable()
    {
        StopAllCoroutines(); imageLoadQueue.Clear(); loadingImages.Clear(); currentLoads = 0;
    }

    private void OnEnable()
    {
        for (int i = 0; i < buttonList.Count; i++) SetButtonData(buttonList[i], headIndex + i);
    }

    private void SetButtonPosition(RectTransform buttonRect, int index)
    {
        if (scrollType == ScrollType.Vertical)
        {
            // 计算行和列
            int row = index / columnCount;
            int col = index % columnCount;

            // 计算位置
            float xPos = layout.padding.left + col * (layout.cellSize.x + layout.spacing.x) + layout.cellSize.x / 2;
            float yPos = -layout.padding.top - row * (layout.cellSize.y + layout.spacing.y) - layout.cellSize.y / 2;

            buttonRect.anchoredPosition = new Vector2(xPos, yPos);
        }
    }

    /// <summary>
    /// 家具按钮点击事件
    /// </summary>
    public void OnFurnitureButtonClick(FurnitureData data)
    {
        if (FurnitureSelected != null) { FurnitureSelected(data); return; }
        var rooms = RoomManager.Instance;
        if (rooms == null || !rooms.IsInRoom || !NetworkManager.Instance.IsConnected) return;

        // 可以添加选中效果
        HighlightSelectedButton(data.model_id);

        if (enableDragMode && dragController != null)
        {
            // VR拖拽模式：开始拖拽
            OnDragStart(data);
        }
        else
        {
            // 原有模式：直接生成
            LoadFurnitureModelAsync(data).Forget();
        }

        if (panel != null)
        {
            if (panel.activeSelf==false)
            {
                if (panelAnim != null) panelAnim.OnShowPanelButtonClick();
            }
        }

        // 触发智能推荐 ← 添加这行
        ShowSmartRecommendations(data);
    }

    /// <summary>
    /// 高亮选中的按钮
    /// </summary>
    private void HighlightSelectedButton(string selectedModelId)
    {
        foreach (RectTransform buttonRect in buttonList)
        {
            Button button = buttonRect.GetComponent<Button>();
            if (button != null)
            {
                // 简单的选中效果：改变颜色
                ColorBlock colors = button.colors;
                if (buttonRect.name.Contains(selectedModelId))
                {
                    colors.normalColor = new Color(0.8f, 0.9f, 1.0f); // 选中色
                }
                else
                {
                    colors.normalColor = Color.white; // 正常色
                }
                button.colors = colors;
            }
        }
    }

    #endregion

    #region 布局和工具方法

    private void SetLayout()
    {
        if (layout == null) return;

        layout.startCorner = GridLayoutGroup.Corner.UpperLeft;
        layout.startAxis = GridLayoutGroup.Axis.Horizontal;
        layout.childAlignment = TextAnchor.UpperLeft;
        layout.constraintCount = columnCount;

        if (scrollType == ScrollType.Vertical)
        {
            scrollRect.horizontal = false;
            scrollRect.vertical = true;
            layout.constraint = GridLayoutGroup.Constraint.FixedColumnCount;
        }
    }

    private void SetContentSize()
    {
        if (layout == null) return;

        if (scrollType == ScrollType.Vertical)
        {
            // 计算总行数
            int totalRows = Mathf.CeilToInt((float)currentCount / columnCount);
            float totalHeight = layout.padding.top + layout.padding.bottom +
                              totalRows * (layout.cellSize.y + layout.spacing.y) - layout.spacing.y;
            content.sizeDelta = new Vector2(content.sizeDelta.x, Mathf.Max(0, totalHeight));

            Debug.Log($"Content高度: {totalHeight}, 总行数: {totalRows}");
        }
    }

    private void GetFirstItemAnchoredPos()
    {
        firstItemAnchoredPos = new Vector2(
            layout.padding.left + layout.cellSize.x / 2,
            -layout.padding.top - layout.cellSize.y / 2
        );
    }

    #endregion
    #region VR拖拽生成

    private void Start()
    {
        // 订阅拖拽生成事件
        if (dragController != null)
        {
            dragController.OnFurnitureSpawned += OnDragSpawnFurniture;
        }
    }

    /// <summary>
    /// 拖拽开始 - 由按钮点击触发
    /// </summary>
    private void OnDragStart(FurnitureData data)
    {
        currentDragFurniture = data;

        if (dragController != null)
        {
            dragController.StartDrag(data);
        }

        Debug.Log($"[InfiniteCrollView] 拖拽开始: {data.model_id}");
    }

    /// <summary>
    /// 拖拽生成回调 - 在射线命中位置生成家具
    /// </summary>
    private void OnDragSpawnFurniture(FurnitureData data, Vector3 position, Quaternion rotation)
    {
        Debug.Log($"[InfiniteCrollView] 拖拽生成家具: {data.model_id} 在 {position}");
        LoadFurnitureModelAtPosition(data, position, rotation).Forget();
        currentDragFurniture = null;
    }

    /// <summary>
    /// 在指定世界坐标位置加载家具模型
    /// 注意：position/rotation 是世界坐标，内部会转换为 ObjStore 的局部坐标
    /// </summary>
    private async UniTask LoadFurnitureModelAtPosition(FurnitureData data, Vector3 worldPosition, Quaternion worldRotation)
    {
        var loader = EnsureObjLoader();
        if (loader == null)
        {
            Debug.LogError("未能创建或找到 ObjLoaderManager，无法拉取模型。");
            return;
        }

        var baseUrl = ResolveBackendUrl();
        float yaw = worldRotation.eulerAngles.y;
        worldPosition = loader.ConstrainFurniturePosition(
            worldPosition, new Vector3(0.5f, 0.5f, 0.5f), yaw);
        worldRotation = Quaternion.Euler(0f, yaw, 0f);

        try
        {
            Debug.Log($"[InfiniteCrollView] 开始加载模型 {data.model_id}, 世界坐标={worldPosition}");
            await loader.LoadModelRemote(baseUrl, data.model_id, worldPosition, worldRotation, Vector3.one);
            Debug.Log($"[InfiniteCrollView] 模型 {data.model_id} 已生成");
        }
        catch (Exception ex)
        {
            Debug.LogError($"生成模型 {data.model_id} 失败: {ex.Message}");
        }
    }

    private void OnDestroy()
    {
        foreach (var sprite in imageCache.Values)
            if (sprite != null) { Destroy(sprite.texture); Destroy(sprite); }
        imageCache.Clear();
        if (dragController != null)
        {
            dragController.OnFurnitureSpawned -= OnDragSpawnFurniture;
        }
    }

    #endregion

    #region 模型拉取
    private ObjLoaderManager EnsureObjLoader()
    {
        if (ObjLoaderManager.Singleton != null)
        {
            if (ObjLoaderManager.Singleton.ObjStore == null)
            {
                ObjLoaderManager.Singleton.ObjStore = new GameObject("ObjStore");
            }
            return ObjLoaderManager.Singleton;
        }

        var managerGo = new GameObject("ObjLoaderManager");
        var loader = managerGo.AddComponent<ObjLoaderManager>();
        loader.ObjStore = new GameObject("ObjStore");
        loader.ObjStore.transform.SetParent(managerGo.transform);
        return loader;
    }

    private string ResolveBackendUrl()
    {
        if (!string.IsNullOrEmpty(modelServerBaseUrl))
        {
            return modelServerBaseUrl;
        }

        var searchCtrl = FindObjectOfType<FurnitureSearchController>();
        if (searchCtrl != null && !string.IsNullOrEmpty(searchCtrl.serverBaseURL))
        {
            modelServerBaseUrl = searchCtrl.serverBaseURL;
            return modelServerBaseUrl;
        }

        modelServerBaseUrl = RoomManager.Instance != null
            ? RoomManager.Instance.BackendUrl
            : "http://127.0.0.1:15005";
        return modelServerBaseUrl;
    }

    /// <summary>
    /// 计算家具生成位置和朝向：优先从相机前方用射线检测地面，
    /// 若无相机则使用 loader.ObjStore 的位置，最后 fallback 到 spawnOffset
    /// </summary>
    private Pose ResolveSpawnPose(ObjLoaderManager loader)
    {
        var mainCam = Camera.main;
        if (mainCam != null)
        {
            var forward = mainCam.transform.forward;
            forward.y = 0f;
            if (forward.sqrMagnitude < 0.001f) forward = Vector3.forward;
            forward.Normalize();

            // 从相机前方位置向正下方射线检测地面
            Vector3 rayOrigin = mainCam.transform.position + forward * spawnDistance;
            rayOrigin.y = mainCam.transform.position.y; // 从相机高度开始
            Ray downRay = new Ray(rayOrigin, Vector3.down);

            Vector3 pos;
            if (Physics.Raycast(downRay, out RaycastHit hit, 50f)
                && loader.IsValidRoomFloorHit(hit))
            {
                pos = hit.point;
                Debug.Log($"[InfiniteCrollView] 射线命中地面: {pos}, 命中物体: {hit.collider.gameObject.name}");
            }
            else
            {
                // fallback: 相机前方，y=0
                pos = mainCam.transform.position + forward * spawnDistance + spawnOffset;
                pos.y = 0f;
                Debug.Log($"[InfiniteCrollView] 未命中地面，使用默认位置: {pos}");
            }

            var rot = Quaternion.Euler(0f,
                Quaternion.LookRotation(forward, Vector3.up).eulerAngles.y, 0f);
            pos = loader.ConstrainFurniturePosition(
                pos, new Vector3(0.5f, 0.5f, 0.5f), rot.eulerAngles.y);
            return new Pose(pos, rot);
        }

        if (loader != null && loader.ObjStore != null)
        {
            Vector3 pos = loader.ConstrainFurniturePosition(
                loader.ObjStore.transform.position + spawnOffset,
                new Vector3(0.5f, 0.5f, 0.5f), 0f);
            return new Pose(pos, Quaternion.identity);
        }

        return new Pose(spawnOffset, Quaternion.identity);
    }

    private async UniTask LoadFurnitureModelAsync(FurnitureData data)
    {
        var loader = EnsureObjLoader();
        if (loader == null)
        {
            Debug.LogError("未能创建或找到 ObjLoaderManager，无法拉取模型。");
            return;
        }

        var baseUrl = !string.IsNullOrEmpty(data.server_url) ? data.server_url : ResolveBackendUrl();
        var spawnPose = ResolveSpawnPose(loader);

        try
        {
            await loader.LoadModelRemote(baseUrl, data.model_id, spawnPose.position, spawnPose.rotation, Vector3.one);
            Debug.Log($"模型 {data.model_id} 已拉取到场景。");
        }
        catch (Exception ex)
        {
            Debug.LogError($"拉取模型 {data.model_id} 失败: {ex.Message}");
        }
    }
    #endregion
    #region 公共方法

    /// <summary>
    /// 刷新家具列表数据
    /// </summary>
    public void RefreshFurnitureList(List<FurnitureData> newFurnitureList, bool preserveScroll = false)
    {
        var previous = content != null ? content.anchoredPosition : Vector2.zero;
        InitFurnitureList(newFurnitureList);
        if (preserveScroll) { content.anchoredPosition = previous; OnScroll(Vector2.zero); }
    }

    /// <summary>
    /// 清空所有按钮
    /// </summary>
    public void ClearAllButtons()
    {
        foreach (Transform child in content)
        {
            Destroy(child.gameObject);
        }
        buttonList.Clear();
        newFurnitureData.Clear();
        currentCount = 0;
    }

    #endregion

    #region 智能推荐功能
    /// <summary>
    /// 显示智能推荐 
    /// </summary>
    public void ShowSmartRecommendations(FurnitureData selectedFurniture)
    {
        if (recommend == null) return;

        // 获取三栏推荐数据
        var sameCategoryFurniture = GetFurnitureByCategory(selectedFurniture.category?.category, selectedFurniture.model_id);
        var sameStyleFurniture = GetFurnitureByStyle(selectedFurniture.category?.style, selectedFurniture.model_id);
        var sameMaterialFurniture = GetFurnitureByMaterial(selectedFurniture.category?.material, selectedFurniture.model_id);

        // 显示推荐面板
        DisplayRecommendationPanel(selectedFurniture, sameCategoryFurniture, sameStyleFurniture, sameMaterialFurniture);

        Debug.Log($"推荐结果：同分类{sameCategoryFurniture.Count}个，同风格{sameStyleFurniture.Count}个，同材质{sameMaterialFurniture.Count}个");
    }

    /// <summary>
    /// 获取同分类家具
    /// </summary>
    public List<FurnitureData> GetFurnitureByCategory(string category, string excludeModelId = "")
    {
        if (string.IsNullOrEmpty(category)) return new List<FurnitureData>();

        return allFurnitureData
            .Where(f => f.category?.category == category && f.model_id != excludeModelId)
            .ToList();
    }

    /// <summary>
    /// 获取同风格家具
    /// </summary>
    public List<FurnitureData> GetFurnitureByStyle(string style, string excludeModelId = "")
    {
        if (string.IsNullOrEmpty(style)) return new List<FurnitureData>();

        return allFurnitureData
            .Where(f => f.category?.style == style && f.model_id != excludeModelId)
            .ToList();
    }

    /// <summary>
    /// 获取同材质家具
    /// </summary>
    public List<FurnitureData> GetFurnitureByMaterial(string material, string excludeModelId = "")
    {
        if (string.IsNullOrEmpty(material)) return new List<FurnitureData>();

        return allFurnitureData
            .Where(f => f.category?.material == material && f.model_id != excludeModelId)
            .ToList();
    }

    /// <summary>
    /// 显示推荐面板
    /// </summary>
    private void DisplayRecommendationPanel(FurnitureData selectedFurniture,
        List<FurnitureData> categoryItems,
        List<FurnitureData> styleItems,
        List<FurnitureData> materialItems)
    {
        if (recommend == null)
        {
            Debug.LogWarning("[InfiniteCrollView] recommend 未赋值，跳过推荐面板");
            return;
        }

        TripleInfiniteScrollPanel panel = recommend.GetComponent<TripleInfiniteScrollPanel>();
        if (panel == null)
        {
            Debug.LogWarning("[InfiniteCrollView] recommend 上未找到 TripleInfiniteScrollPanel 组件");
            return;
        }

        if (panel.allFurnitureData.Count == 0)
        {
            panel.allFurnitureData = allFurnitureData;
            Debug.Log($"{panel.allFurnitureData.Count}个");
        }

        panel.ShowRecommendations(selectedFurniture, categoryItems, styleItems, materialItems);
    }

    #endregion

}





[System.Serializable]
public enum ScrollType
{
    Horizontal,
    Vertical
}
