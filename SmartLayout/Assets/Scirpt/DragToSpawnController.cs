using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.XR.Interaction.Toolkit;
using UnityEngine.XR.Interaction.Toolkit.Interactors;
using Cysharp.Threading.Tasks;
using System;

/// <summary>
/// VR拖拽生成家具核心控制器
/// 从UI按钮选中家具类型 → VR控制器射线检测场景 → 预览 → 松手生成
/// </summary>
public class DragToSpawnController : MonoBehaviour
{
    [Header("VR控制器")]
    [Tooltip("用于发射射线的XR控制器（通常是右手）")]
    public Transform controllerTransform;
    [Tooltip("扳机按下的InputAction引用")]
    public InputActionReference triggerAction;

    [Header("射线配置")]
    [Tooltip("可生成家具的层级（如Ground层）")]
    public LayerMask validSpawnLayers = ~0;
    [Tooltip("最大射线检测距离")]
    public float maxSpawnDistance = 10f;
    [Tooltip("是否显示射线可视化")]
    public bool enableRayVisualization = true;

    [Header("生成配置")]
    [Tooltip("生成高度偏移")]
    public float spawnHeightOffset = 0f;
    [Tooltip("预览模型缩放")]
    public Vector3 previewScale = Vector3.one;

    [Header("组件引用")]
    [Tooltip("预览管理组件")]
    public SpawnPreview spawnPreview;
    [Tooltip("射线可视化LineRenderer（可选）")]
    public LineRenderer lineRenderer;

    // 拖拽状态
    public enum DragState { Idle, Dragging, Invalid, Spawning }
    private DragState currentState = DragState.Idle;

    // 当前拖拽数据
    private FurnitureData pendingFurniture;
    private Vector3 lastValidHitPoint;
    private Vector3 lastValidHitNormal;
    private bool hasValidHit;
    private float previewYRotation = 0f;

    // 事件
    public event Action<FurnitureData, Vector3, Quaternion> OnFurnitureSpawned;

    public DragState CurrentState => currentState;
    public bool IsDragging => currentState == DragState.Dragging || currentState == DragState.Invalid;

    private void OnEnable()
    {
        if (triggerAction != null && triggerAction.action != null)
        {
            triggerAction.action.Enable();
            triggerAction.action.canceled += OnTriggerReleased;
        }
    }

    private void OnDisable()
    {
        if (triggerAction != null && triggerAction.action != null)
        {
            triggerAction.action.canceled -= OnTriggerReleased;
        }

        CancelDrag();
    }

    private void Update()
    {
        if (currentState == DragState.Idle || currentState == DragState.Spawning)
        {
            HideRay();
            return;
        }

        // 拖拽中：持续射线检测
        PerformRaycast();
    }

    /// <summary>
    /// 开始拖拽（由InfiniteCrollView调用）
    /// </summary>
    public void StartDrag(FurnitureData data)
    {
        if (currentState != DragState.Idle)
        {
            CancelDrag();
        }

        pendingFurniture = data;
        currentState = DragState.Dragging;
        hasValidHit = false;
        previewYRotation = 0f;

        // 创建占位预览（实际模型需要异步加载）
        if (spawnPreview != null)
        {
            spawnPreview.CreatePlaceholderPreview(new Vector3(0.5f, 0.5f, 0.5f));
        }

        Debug.Log($"[DragToSpawn] 开始拖拽: {data.model_id}");
    }

    /// <summary>
    /// 用已加载的模型替换占位预览
    /// </summary>
    public void SetPreviewModel(GameObject modelInstance)
    {
        if (spawnPreview != null && IsDragging)
        {
            spawnPreview.CreatePreview(modelInstance);
        }
    }

    /// <summary>
    /// 取消拖拽
    /// </summary>
    public void CancelDrag()
    {
        currentState = DragState.Idle;
        pendingFurniture = null;
        hasValidHit = false;

        if (spawnPreview != null)
            spawnPreview.Cleanup();

        HideRay();
        Debug.Log("[DragToSpawn] 拖拽已取消");
    }

    /// <summary>
    /// 射线检测场景
    /// </summary>
    private void PerformRaycast()
    {
        if (controllerTransform == null) return;

        Ray ray = new Ray(controllerTransform.position, controllerTransform.forward);

        if (enableRayVisualization)
            RenderRay(ray);

        var loader = ObjLoaderManager.Singleton;
        if (Physics.Raycast(ray, out RaycastHit hit, maxSpawnDistance, validSpawnLayers)
            && loader != null
            && loader.IsValidRoomFloorHit(hit))
        {
            // 命中有效平面
            lastValidHitPoint = hit.point;
            lastValidHitPoint.y = 0f;
            lastValidHitNormal = Vector3.up;
            hasValidHit = true;
            currentState = DragState.Dragging;

            if (spawnPreview != null)
            {
                spawnPreview.UpdatePosition(lastValidHitPoint, lastValidHitNormal, true);
            }
        }
        else
        {
            // 未命中有效物体
            currentState = DragState.Invalid;

            if (spawnPreview != null)
            {
                // 在射线末端显示红色预览
                Vector3 endPoint = ray.origin + ray.direction * maxSpawnDistance;
                spawnPreview.UpdatePosition(endPoint, Vector3.up, false);
            }
        }
    }

    /// <summary>
    /// 扳机松开 → 尝试生成家具
    /// </summary>
    private void OnTriggerReleased(InputAction.CallbackContext context)
    {
        if (!IsDragging) return;

        if (hasValidHit && pendingFurniture != null)
        {
            SpawnFurniture();
        }
        else
        {
            Debug.Log("[DragToSpawn] 无有效放置点，取消生成");
            CancelDrag();
        }
    }

    /// <summary>
    /// 在最终位置生成家具
    /// </summary>
    private void SpawnFurniture()
    {
        currentState = DragState.Spawning;

        Pose previewPose = spawnPreview != null
            ? spawnPreview.GetCurrentPose()
            : new Pose(lastValidHitPoint, Quaternion.identity);

        float yaw = previewPose.rotation.eulerAngles.y;
        Vector3 groundedPosition = ObjLoaderManager.Singleton != null
            ? ObjLoaderManager.Singleton.ConstrainFurniturePosition(
                previewPose.position, new Vector3(0.5f, 0.5f, 0.5f), yaw)
            : new Vector3(previewPose.position.x, 0f, previewPose.position.z);
        previewPose = new Pose(groundedPosition, Quaternion.Euler(0f, yaw, 0f));

        FurnitureData dataToSpawn = pendingFurniture;

        // 清理预览
        if (spawnPreview != null)
            spawnPreview.Cleanup();

        HideRay();

        Debug.Log($"[DragToSpawn] 在位置 {previewPose.position} 生成家具: {dataToSpawn.model_id}");

        // 触发生成事件（由InfiniteCrollView处理实际加载）
        OnFurnitureSpawned?.Invoke(dataToSpawn, previewPose.position, previewPose.rotation);

        // 重置状态
        pendingFurniture = null;
        hasValidHit = false;
        currentState = DragState.Idle;
    }

    /// <summary>
    /// 射线可视化
    /// </summary>
    private void RenderRay(Ray ray)
    {
        if (lineRenderer == null) return;

        lineRenderer.enabled = true;
        lineRenderer.positionCount = 2;
        lineRenderer.SetPosition(0, ray.origin);

        float length = hasValidHit
            ? Vector3.Distance(ray.origin, lastValidHitPoint)
            : maxSpawnDistance;

        lineRenderer.SetPosition(1, ray.origin + ray.direction * length);

        // 颜色反馈
        Color rayColor = hasValidHit ? Color.green : Color.red;
        lineRenderer.startColor = rayColor;
        lineRenderer.endColor = rayColor;
    }

    private void HideRay()
    {
        if (lineRenderer != null)
            lineRenderer.enabled = false;
    }
}
