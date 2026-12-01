using System;
using System.Collections;
using System.Collections.Generic;
using UnityEditor;
using UnityEngine;
using UnityEngine.Windows;

public class PrefabSaver : MonoBehaviour
{
#if UNITY_EDITOR
    [MenuItem("Tools/Save Selected as Prefab")]
    public static void SaveSelectedAsPrefab()
    {
        // 获取当前选择的物体
        GameObject selectedObject = Selection.activeGameObject;

        if (selectedObject != null)
        {
            // 指定保存路径
            string parentFolder = $"Assets/Prefabs/Models/{selectedObject.name}";
            Directory.CreateDirectory(parentFolder);

            // 保存Mesh和Material
            int i = 0;
            foreach (var meshFilter in selectedObject.GetComponentsInChildren<MeshFilter>())
            {
                // 保存Mesh，Material和Texture
                string savedMeshPathName = $"{parentFolder}/mesh_{i}.asset";
                AssetDatabase.CreateAsset(meshFilter.sharedMesh, savedMeshPathName);

                string savedTexturePathName = $"{parentFolder}/texture_{i}.asset";
                AssetDatabase.CreateAsset(meshFilter.gameObject.GetComponent<MeshRenderer>().sharedMaterial.mainTexture,
                    savedTexturePathName);

                string savedMaterialPathName = $"{parentFolder}/material_{i}.asset";
                AssetDatabase.CreateAsset(meshFilter.gameObject.GetComponent<MeshRenderer>().sharedMaterial,
                    savedMaterialPathName);
                i++;
            }

            string savePrefab = $"Assets/Prefabs/Models/{selectedObject.name}.prefab";
            // 创建并保存Prefab
            PrefabUtility.SaveAsPrefabAsset(selectedObject, savePrefab);
            Debug.Log("Prefab saved at " + parentFolder);
        }
        else
        {
            Debug.LogError("No GameObject selected!");
        }
    }
#endif
}