using UnityEngine;
using System.Collections.Generic;

/// <summary>
/// 预览模型管理：半透明材质切换、位置更新、清理
/// 拖拽过程中显示家具的幽灵预览
/// </summary>
public class SpawnPreview : MonoBehaviour
{
    [Header("预览材质")]
    [Tooltip("有效放置位置的半透明材质（绿色）")]
    public Material validMaterial;
    [Tooltip("无效放置位置的半透明材质（红色）")]
    public Material invalidMaterial;

    private GameObject previewInstance;
    private Renderer[] childRenderers;
    private List<Material[]> originalMaterials = new List<Material[]>();
    private bool isActive;

    public bool IsActive => isActive;
    public GameObject PreviewInstance => previewInstance;

    /// <summary>
    /// 从已加载的GameObject创建预览实例
    /// </summary>
    public void CreatePreview(GameObject sourceModel)
    {
        Cleanup();

        previewInstance = Instantiate(sourceModel);
        previewInstance.name = "FurniturePreview";

        // 移除物理和交互组件，预览不需要这些
        RemovePhysicsComponents(previewInstance);

        // 缓存渲染器
        childRenderers = previewInstance.GetComponentsInChildren<Renderer>();

        // 保存原始材质
        originalMaterials.Clear();
        foreach (var r in childRenderers)
        {
            originalMaterials.Add(r.materials);
        }

        previewInstance.SetActive(false);
        isActive = false;
    }

    /// <summary>
    /// 创建简单的占位预览（当模型尚未加载时使用）
    /// </summary>
    public void CreatePlaceholderPreview(Vector3 size)
    {
        Cleanup();

        previewInstance = GameObject.CreatePrimitive(PrimitiveType.Cube);
        previewInstance.name = "FurniturePlaceholder";
        previewInstance.transform.localScale = size;

        // 移除碰撞体
        var col = previewInstance.GetComponent<Collider>();
        if (col != null) Destroy(col);

        childRenderers = previewInstance.GetComponentsInChildren<Renderer>();
        originalMaterials.Clear();
        foreach (var r in childRenderers)
        {
            originalMaterials.Add(r.materials);
        }

        previewInstance.SetActive(false);
        isActive = false;
    }

    /// <summary>
    /// 更新预览位置和有效性反馈
    /// </summary>
    public void UpdatePosition(Vector3 position, Vector3 normal, bool isValidPlacement)
    {
        if (previewInstance == null) return;

        if (!previewInstance.activeSelf)
            previewInstance.SetActive(true);

        isActive = true;
        previewInstance.transform.position = position;

        // 根据法线对齐预览模型（让家具底部贴合表面）
        if (normal != Vector3.zero)
        {
            Quaternion surfaceRotation = Quaternion.FromToRotation(Vector3.up, normal);
            previewInstance.transform.rotation = surfaceRotation;
        }

        // 切换材质反馈
        Material feedbackMat = isValidPlacement ? validMaterial : invalidMaterial;
        if (feedbackMat != null)
        {
            foreach (var r in childRenderers)
            {
                if (r == null) continue;
                Material[] mats = new Material[r.materials.Length];
                for (int i = 0; i < mats.Length; i++)
                {
                    mats[i] = feedbackMat;
                }
                r.materials = mats;
            }
        }
    }

    /// <summary>
    /// 设置预览旋转（用户可通过摇杆旋转）
    /// </summary>
    public void SetRotation(float yAngle)
    {
        if (previewInstance == null) return;
        Vector3 euler = previewInstance.transform.eulerAngles;
        euler.y = yAngle;
        previewInstance.transform.eulerAngles = euler;
    }

    /// <summary>
    /// 获取当前预览的Pose（位置+旋转）
    /// </summary>
    public Pose GetCurrentPose()
    {
        if (previewInstance == null)
            return new Pose(Vector3.zero, Quaternion.identity);

        return new Pose(previewInstance.transform.position, previewInstance.transform.rotation);
    }

    /// <summary>
    /// 隐藏预览
    /// </summary>
    public void Hide()
    {
        if (previewInstance != null)
            previewInstance.SetActive(false);
        isActive = false;
    }

    /// <summary>
    /// 清理预览实例
    /// </summary>
    public void Cleanup()
    {
        if (previewInstance != null)
        {
            Destroy(previewInstance);
            previewInstance = null;
        }
        childRenderers = null;
        originalMaterials.Clear();
        isActive = false;
    }

    /// <summary>
    /// 移除物理和交互组件
    /// </summary>
    private void RemovePhysicsComponents(GameObject obj)
    {
        // 移除VRInteractable
        var vrInteractable = obj.GetComponent<VRInteractable>();
        if (vrInteractable != null) Destroy(vrInteractable);

        // 移除XR交互组件
        var xrInteractables = obj.GetComponents<UnityEngine.XR.Interaction.Toolkit.Interactables.XRBaseInteractable>();
        foreach (var xi in xrInteractables) Destroy(xi);

        // 移除碰撞体
        var colliders = obj.GetComponentsInChildren<Collider>();
        foreach (var c in colliders) Destroy(c);

        // 移除刚体
        var rigidbodies = obj.GetComponentsInChildren<Rigidbody>();
        foreach (var rb in rigidbodies) Destroy(rb);
    }

    private void OnDestroy()
    {
        Cleanup();
    }
}
