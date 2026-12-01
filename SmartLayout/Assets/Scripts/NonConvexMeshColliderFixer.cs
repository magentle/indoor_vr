using UnityEngine;

/// <summary>
/// 非凸MeshCollider修复器：定期检查并修复场景中的非凸MeshCollider
/// </summary>
public class NonConvexMeshColliderFixer : MonoBehaviour
{
    [Tooltip("检查间隔（秒）")]
    public float checkInterval = 1f;

    [Tooltip("是否在启动时立即检查")]
    public bool checkOnStart = true;

    private float lastCheckTime = 0f;

    void Start()
    {
        if (checkOnStart)
        {
            FixNonConvexMeshCollidersInScene();
        }
    }

    void Update()
    {
        if (Time.time - lastCheckTime >= checkInterval)
        {
            FixNonConvexMeshCollidersInScene();
            lastCheckTime = Time.time;
        }
    }

    /// <summary>
    /// 检查并修复场景中的非凸体MeshCollider
    /// </summary>
    private void FixNonConvexMeshCollidersInScene()
    {
        // 查找场景中所有的MeshCollider
        MeshCollider[] meshColliders = FindObjectsOfType<MeshCollider>();
        int fixedCount = 0;
        
        foreach (MeshCollider mc in meshColliders)
        {
            // 检查是否为非凸体
            if (!mc.convex)
            {
                // 获取或添加Rigidbody
                Rigidbody rb = mc.GetComponent<Rigidbody>();
                if (rb == null)
                {
                    rb = mc.gameObject.AddComponent<Rigidbody>();
                    Debug.Log($"[NonConvexMeshColliderFixer] 为非凸体MeshCollider添加了Rigidbody: {mc.gameObject.name} (ID: {mc.gameObject.GetInstanceID()})");
                }
                
                // 确保Rigidbody是kinematic的
                if (!rb.isKinematic)
                {
                    rb.isKinematic = true;
                    rb.useGravity = false;
                    Debug.Log($"[NonConvexMeshColliderFixer] 已将非凸体MeshCollider的Rigidbody设置为kinematic: {mc.gameObject.name} (ID: {mc.gameObject.GetInstanceID()})");
                    fixedCount++;
                }
            }
        }
        
        if (fixedCount > 0)
        {
            Debug.Log($"[NonConvexMeshColliderFixer] 修复完成，共修复了{fixedCount}个非凸体MeshCollider");
        }
    }
}