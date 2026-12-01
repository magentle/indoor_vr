using System;
using System.Collections;
using System.Collections.Generic;
using Cysharp.Threading.Tasks;
using EasyButtons;
using Newtonsoft.Json;
using RoomDTO;
using UnityEngine;
using UnityEngine.Networking;

public class AddFurniture : MonoBehaviour
{
    // Start is called before the first frame update
    public GameObject TestCube;

    public string Token;

    // 后端接口地址
    public string backendUrl = "http://172.31.227.203:15000";

    public void Awake()
    {
        // WebGLInput.captureAllKeyboardInput = false;
#if !UNITY_EDITOR && UNITY_WEBGL
        // disable WebGLInput.captureAllKeyboardInput so elements in web page can handle keyboard inputs
        WebGLInput.captureAllKeyboardInput = false;
#endif
    }
    
    [Button]
    public async UniTask addFurniture(string content)
    {
        Debug.Log("add furniture");
        {
            List<UniTask> waitList = new List<UniTask>();
            
            Matrix4x4 transformMatrix = Matrix4x4.identity;
            transformMatrix.SetTRS(ObjLoaderManager.Singleton.ObjStore.transform.position,
                ObjLoaderManager.Singleton.ObjStore.transform.rotation,
                ObjLoaderManager.Singleton.ObjStore.transform.localScale);
            
            var a = ObjLoaderManager.Singleton.LoadModelRemote(backendUrl, content,
                transformMatrix.GetPosition(),
                transformMatrix.rotation, transformMatrix.lossyScale);
            waitList.Add(a);
            
            await UniTask.WhenAll(waitList);

            // 为生成的家具设置同步组件（根据环境选择VR或桌面模式）
            SetupFurnitureSync(content);
        }
    }
    
    /// <summary>
    /// 为生成的家具设置网络同步
    /// </summary>
    private void SetupFurnitureSync(string modelId)
    {
        // 查找刚生成的模型（ObjLoaderManager会以model_id作为GameObject名称）
        GameObject furnitureObj = null;

        // 在ObjStore中查找
        if (ObjLoaderManager.Singleton != null && ObjLoaderManager.Singleton.ObjStore != null)
        {
            Transform found = ObjLoaderManager.Singleton.ObjStore.transform.Find(modelId);
            if (found != null)
            {
                furnitureObj = found.gameObject;
            }
        }

        // 如果没找到，尝试在整个场景中查找
        if (furnitureObj == null)
        {
            var foundObj = GameObject.Find(modelId);
            if (foundObj != null)
            {
                furnitureObj = foundObj;
            }
        }

        if (furnitureObj != null)
        {
            // 注册到网络管理器
            if (NetworkManager.Instance != null)
            {
                NetworkManager.Instance.RegisterModel(furnitureObj, modelId, modelId);
            }
            
            Debug.Log($"[AddFurniture] 已为模型 {modelId} 设置网络同步");
        }
        else
        {
            Debug.LogError($"[AddFurniture] 无法找到生成的模型: {modelId}");
        }
    }
}