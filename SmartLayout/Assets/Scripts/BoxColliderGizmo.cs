using System;
using System.Collections.Generic;
using TMPro;
using Unity.Mathematics;
using UnityEngine;

public class BoxColliderGizmo : MonoBehaviour
{
    public List<TextMeshPro> tmpList = new List<TextMeshPro>();

    public void OnEnable()
    {
        // 检查TextManager是否存在
        if (TextManager.Singleton == null)
        {
            Debug.LogWarning("[BoxColliderGizmo] TextManager.Singleton 未初始化，跳过Gizmo文本创建");
            return;
        }
        
        for (int i = 0; i < 4; i++)
        {
            tmpList.Add(TextManager.Singleton.GetTMP());
        }
    }

    public void OnDisable()
    {
        // 检查TextManager是否存在
        if (TextManager.Singleton == null)
        {
            tmpList.Clear();
            return;
        }
        
        for (int i = 0; i < tmpList.Count; i++)
        {
            if (tmpList[i] != null)
            {
                TextManager.Singleton.ReturnTMP(tmpList[i]);
            }
        }

        tmpList.Clear();
    }

    // Update is called once per frame
    public void OnRenderObject()
    {
        // 设置材质
        CreateLineMaterial();
        lineMaterial.SetPass(0);
        GL.PushMatrix();
        GL.MultMatrix(transform.localToWorldMatrix);

        var boxCollider = transform.GetComponent<BoxCollider>();
        // 获取包围盒的8个顶点
        Vector3[] corners = GetBoundsCorners(boxCollider);

        // 绘制包围盒的12条边
        DrawLine(corners[0], corners[1]); // 底部
        DrawLine(corners[1], corners[2]);
        DrawLine(corners[2], corners[3]);
        DrawLine(corners[3], corners[0]);

        DrawLine(corners[4], corners[5]); // 顶部
        DrawLine(corners[5], corners[6]);
        DrawLine(corners[6], corners[7]);
        DrawLine(corners[7], corners[4]);

        DrawLine(corners[0], corners[4]); // 侧面
        DrawLine(corners[1], corners[5]);
        DrawLine(corners[2], corners[6]);

        DrawLine(corners[3], corners[7]);

        // 绘制物体到墙的距离
        // 后
        ToWall(corners[2], corners[3], boxCollider.size, 1, tmpList[0]);
        // 前
        ToWall(corners[0], corners[1], boxCollider.size, -1, tmpList[1]);
        // 左
        ToWall(corners[0], corners[3], boxCollider.size, -1, tmpList[2]);
        // 右
        ToWall(corners[1], corners[2], boxCollider.size, 1, tmpList[3]);

        GL.PopMatrix();
    }

    void ToWall(Vector3 corner1, Vector3 corner2, Vector3 size, int dir, TextMeshPro tmp)
    {
        Vector3 worldCorner1 = transform.TransformPoint(corner1);
        Vector3 worldCorner2 = transform.TransformPoint(corner2);

        // 计算检测方向
        Vector3 detectDirection = worldCorner1 - worldCorner2;
        string wall = "x+";

        // 判断墙壁方向
        if (Mathf.Abs(detectDirection.x) <= 0.01f)
        {
            // 墙在X方向
            wall = (dir > 0) ? "x+" : "x-";
        }
        else if (Mathf.Abs(detectDirection.z) <= 0.01f)
        {
            // 墙在Z方向
            wall = (dir > 0) ? "z+" : "z-";
        }

        // 计算中点（世界坐标）
        Vector3 midWorld = (worldCorner1 + worldCorner2) / 2f;
        midWorld.y += 0.3f;

        // 根据墙壁方向设置终点
        Vector3 endWorldPos = midWorld;
        float wallDistance = 2.5f; // 墙壁距离原点4单位
        switch (wall)
        {
            case "z+":
                endWorldPos.z = wallDistance;
                break;
            case "z-":
                endWorldPos.z = -wallDistance;
                break;
            case "x+":
                endWorldPos.x = wallDistance;
                break;
            case "x-":
                endWorldPos.x = -wallDistance;
                break;
        }

        var tmpPos = (midWorld + endWorldPos) / 2f;
        tmp.transform.position = tmpPos + new Vector3(0, 1f, 0);

        tmp.text = $"{Vector3.Distance(midWorld, endWorldPos):N2} m";

        DrawLine(transform.InverseTransformPoint(midWorld), transform.InverseTransformPoint(endWorldPos), 0.05f);
    }

    void DrawLine(Vector3 start, Vector3 end)
    {
        GL.Begin(GL.LINES);
        GL.Color(new Color(1, 0, 0, 1));
        GL.Vertex(start);
        GL.Vertex(end);

        GL.End();
    }

    void DrawLine(Vector3 start, Vector3 end, float width)
    {
        // 从左下角开始，顺时针1，2，3，4点
        width = width / 2;
        var dir = (end - start).normalized;
        var vertical = new Vector3(-dir.z, dir.y, dir.x);

        var point1 = start + width * vertical;
        var point2 = end + width * vertical;
        var point3 = end - width * vertical;
        var point4 = start - width * vertical;


        GL.Begin(GL.TRIANGLES);
        GL.Color(new Color(119 / 255f, 136 / 255f, 153 / 255f, 1));

        GL.Vertex(point1);
        GL.Vertex(point2);
        GL.Vertex(point4);

        GL.Vertex(point4);
        GL.Vertex(point2);
        GL.Vertex(point3);

        GL.End();
    }

    Vector3[] GetBoundsCorners(BoxCollider bounds)
    {
        Vector3[] corners = new Vector3[8];
        var c = bounds.center;
        var size = bounds.size;
        float rx = size.x / 2f;
        float ry = size.y / 2f;
        float rz = size.z / 2f;
        
        corners[0] = c + new Vector3(-rx, -ry, -rz);
        corners[1] = c + new Vector3(rx, -ry, -rz);
        corners[2] = c + new Vector3(rx, -ry, rz);
        corners[3] = c + new Vector3(-rx, -ry, rz);
        corners[4] = c + new Vector3(-rx, ry, -rz);
        corners[5] = c + new Vector3(rx, ry, -rz);
        corners[6] = c + new Vector3(rx, ry, rz);
        corners[7] = c + new Vector3(-rx, ry, rz);

        // 应用缩放变换
        for (int i = 0; i < 8; i++)
        {
            corners[i] = transform.TransformPoint(corners[i]); // 模型空间 → 世界空间
        }

        Vector3 min = new Vector3(float.MaxValue, float.MaxValue, float.MaxValue);
        Vector3 max = new Vector3(float.MinValue, float.MinValue, float.MinValue);
        
        foreach (Vector3 point in corners)
        {
            min = Vector3.Min(min, point);
            max = Vector3.Max(max, point);
        }
        
        corners[0] = new Vector3(min.x, min.y, min.z);
        corners[1] = new Vector3(max.x, min.y, min.z);
        corners[2] = new Vector3(max.x, min.y, max.z);
        corners[3] = new Vector3(min.x, min.y, max.z);
        corners[4] = new Vector3(min.x, max.y, min.z);
        corners[5] = new Vector3(max.x, max.y, min.z);
        corners[6] = new Vector3(max.x, max.y, max.z);
        corners[7] = new Vector3(min.x, max.y, max.z);
        for (int i = 0; i < 8; i++)
        {
            corners[i] = transform.InverseTransformPoint(corners[i]); // 世界空间 -> 模型空间
        }
        return corners;
    }

    static Material lineMaterial;

    static void CreateLineMaterial()
    {
        if (!lineMaterial)
        {
            // Unity has a built-in shader that is useful for drawing
            // simple colored things.
            Shader shader = Shader.Find("Hidden/Internal-Colored");
            lineMaterial = new Material(shader);
            lineMaterial.hideFlags = HideFlags.HideAndDontSave;
            // Turn on alpha blending
            lineMaterial.SetInt("_SrcBlend", (int)UnityEngine.Rendering.BlendMode.SrcAlpha);
            lineMaterial.SetInt("_DstBlend", (int)UnityEngine.Rendering.BlendMode.OneMinusSrcAlpha);
            // Turn backface culling off
            lineMaterial.SetInt("_Cull", (int)UnityEngine.Rendering.CullMode.Off);
            // Turn on depth writes
            lineMaterial.SetInt("_ZWrite", 1);
        }
    }
}