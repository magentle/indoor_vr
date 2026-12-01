// BatchAddCollider.cs - 批量添加碰撞器工具
using UnityEngine;
using UnityEditor;
using System.Collections.Generic;

public class BatchAddCollider : EditorWindow
{
    [MenuItem("Tools/批量添加碰撞器")]
    static void ShowWindow()
    {
        GetWindow<BatchAddCollider>("批量碰撞器");
    }

    private enum ColliderMode
    {
        Auto,           // 自动精细碰撞（推荐）
        ConvexMesh,     // 凸包MeshCollider
        NonConvexMesh,  // 非凸包MeshCollider
        Box             // BoxCollider
    }

    private ColliderMode mode = ColliderMode.Auto;
    private bool skipExisting = false;        // 先清除再添加，忽略此选项
    private bool clearBeforeAdd = true;        // 处理前先清除所有碰撞器
    private bool showDetails = true;          // 详细日志

    void OnGUI()
    {
        titleContent = new GUIContent("批量碰撞器");

        mode = (ColliderMode)EditorGUILayout.EnumPopup("碰撞器模式", mode);

        if (mode == ColliderMode.Auto)
        {
            EditorGUI.indentLevel++;
            EditorGUILayout.HelpBox("Auto模式会对所有Mesh使用Non-convex MeshCollider，精确贴合mesh形状（推荐）。", MessageType.Info);
            EditorGUI.indentLevel--;
        }

        clearBeforeAdd = EditorGUILayout.Toggle("处理前清除所有碰撞器", clearBeforeAdd);
        showDetails = EditorGUILayout.Toggle("显示详细信息", showDetails);

        GUILayout.Space(10);

        if (GUILayout.Button("为选中物体添加碰撞器"))
        {
            AddColliders();
        }

        GUILayout.Space(5);
        EditorGUILayout.HelpBox(
            "Auto模式会对所有Mesh精确贴合:\n" +
            "• Non-convex MeshCollider\n" +
            "• 完全贴合mesh，无凸包扩展",
            MessageType.Info);
    }

    void AddColliders()
    {
        GameObject[] selected = Selection.gameObjects;
        if (selected == null || selected.Length == 0)
        {
            EditorUtility.DisplayDialog("提示", "请先在层级面板选中物体", "确定");
            return;
        }

        // 先清除所有现有碰撞器
        if (clearBeforeAdd)
        {
            ClearAllColliders(selected);
        }

        // 收集所有需要处理的目标
        List<TargetInfo> targets = CollectTargets(selected);

        if (targets.Count == 0)
        {
            Debug.Log("没有找到可添加碰撞器的MeshRenderer");
            return;
        }

        // 处理
        int successCount = 0;
        int skipCount = 0;
        int errorCount = 0;

        for (int i = 0; i < targets.Count; i++)
        {
            TargetInfo target = targets[i];

            // 更新进度条
            if (i % 10 == 0)
            {
                bool cancel = EditorUtility.DisplayCancelableProgressBar(
                    "添加碰撞器",
                    $"{target.go.name} ({i + 1}/{targets.Count})",
                    (float)i / targets.Count);

                if (cancel)
                {
                    Debug.Log($"已取消，进度: {i}/{targets.Count}");
                    break;
                }
            }

            // 跳过已有碰撞器
            if (skipExisting && target.go.GetComponent<Collider>() != null)
            {
                skipCount++;
                continue;
            }

            // 执行添加
            Collider col = AddCollider(target);
            if (col != null)
            {
                successCount++;
                if (showDetails)
                    Debug.Log($"添加碰撞器: {target.go.name}, 三角形: {target.triangleCount}, 类型: {GetColliderTypeName(col)}");
            }
            else
            {
                errorCount++;
            }
        }

        EditorUtility.ClearProgressBar();

        // 结果汇总
        string summary = $"完成! 成功: {successCount}, 跳过: {skipCount}, 失败: {errorCount}";
        Debug.Log(summary);
        EditorUtility.DisplayDialog("批量添加碰撞器", summary, "确定");
    }

    /// <summary>
    /// 收集所有需要处理的目标
    /// </summary>
    List<TargetInfo> CollectTargets(GameObject[] selected)
    {
        List<TargetInfo> targets = new List<TargetInfo>();

        foreach (GameObject go in selected)
        {
            // 收集所有子物体的MeshFilter
            MeshFilter[] meshFilters = go.GetComponentsInChildren<MeshFilter>();

            foreach (MeshFilter mf in meshFilters)
            {
                if (mf.sharedMesh == null) continue;

                // 三角形数量 = 索引数组长度 / 3
                int triCount = mf.sharedMesh.triangles.Length / 3;
                GameObject target = mf.gameObject;

                // 过滤SkinnedMeshRenderer（它们自带碰撞）
                if (target.GetComponent<SkinnedMeshRenderer>() != null)
                    continue;

                targets.Add(new TargetInfo(target, mf.sharedMesh, triCount));
            }
        }

        return targets;
    }

    /// <summary>
    /// 清除选中物体下所有子物体的碰撞器
    /// </summary>
    void ClearAllColliders(GameObject[] selected)
    {
        int count = 0;
        foreach (GameObject go in selected)
        {
            Collider[] colliders = go.GetComponentsInChildren<Collider>();
            foreach (Collider col in colliders)
            {
                DestroyImmediate(col);
                count++;
            }
        }
        Debug.Log($"已清除 {count} 个现有碰撞器");
    }

    /// <summary>
    /// 为单个目标添加碰撞器
    /// </summary>
    Collider AddCollider(TargetInfo target)
    {
        switch (mode)
        {
            case ColliderMode.ConvexMesh:
                return AddMeshCollider(target, convex: true);

            case ColliderMode.NonConvexMesh:
                return AddMeshCollider(target, convex: false);

            case ColliderMode.Box:
                return target.go.AddComponent<BoxCollider>();

            case ColliderMode.Auto:
            default:
                return AddAutoCollider(target);
        }
    }

    /// <summary>
    /// 自动模式：全部使用Non-convex MeshCollider精确贴合
    /// </summary>
    Collider AddAutoCollider(TargetInfo target)
    {
        // 全部使用non-convex精确贴合mesh，无凸包扩展
        return AddMeshCollider(target, convex: false);
    }

    /// <summary>
    /// 添加MeshCollider
    /// </summary>
    MeshCollider AddMeshCollider(TargetInfo target, bool convex)
    {
        MeshCollider mc = target.go.AddComponent<MeshCollider>();
        mc.sharedMesh = target.mesh;
        mc.convex = convex;

        // 如果设置为convex但模型不满足convex条件（凹面），Unity会自动设为non-convex
        // 这里不处理，让Unity自己决定

        return mc;
    }

    string GetColliderTypeName(Collider col)
    {
        if (col is BoxCollider) return "BoxCollider";
        if (col is MeshCollider mc)
        {
            return mc.convex ? "MeshCollider(convex)" : "MeshCollider(non-convex)";
        }
        if (col is SphereCollider) return "SphereCollider";
        if (col is CapsuleCollider) return "CapsuleCollider";
        return col.GetType().Name;
    }

    /// <summary>
    /// 目标信息结构
    /// </summary>
    private struct TargetInfo
    {
        public GameObject go;
        public Mesh mesh;
        public int triangleCount;

        public TargetInfo(GameObject go, Mesh mesh, int triangleCount)
        {
            this.go = go;
            this.mesh = mesh;
            this.triangleCount = triangleCount;
        }
    }
}
