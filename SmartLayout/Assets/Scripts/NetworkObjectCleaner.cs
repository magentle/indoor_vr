using UnityEngine;
using Unity.Netcode;

public class NetworkObjectCleaner : MonoBehaviour
{
    [RuntimeInitializeOnLoadMethod]
    private static void Initialize()
    {
        // 延迟一帧执行，确保所有物体都已初始化
        UnityEngine.SceneManagement.SceneManager.sceneLoaded += (scene, mode) => {
            CleanupNetworkObjects();
        };
    }

    private static void CleanupNetworkObjects()
    {
        // 查找所有带有NetworkObject组件的物体
        NetworkObject[] networkObjects = GameObject.FindObjectsOfType<NetworkObject>();
        
        if (networkObjects.Length > 0)
        {
            Debug.LogWarning($"[NetworkObjectCleaner] 找到 {networkObjects.Length} 个带有NetworkObject组件的物体，正在移除它们...");
            
            foreach (NetworkObject networkObject in networkObjects)
            {
                Debug.LogWarning($"[NetworkObjectCleaner] 移除物体 {networkObject.gameObject.name} 上的NetworkObject组件");
                Object.Destroy(networkObject);
            }
        }
    }
}