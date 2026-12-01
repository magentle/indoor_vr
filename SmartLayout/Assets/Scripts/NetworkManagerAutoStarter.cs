using UnityEngine;

/// <summary>
/// 自动启动NetworkManager的脚本
/// </summary>
[DefaultExecutionOrder(-1000)]
public class NetworkManagerAutoStarter : MonoBehaviour
{
    [Header("启动设置")]
    [Tooltip("是否自动启动NetworkManager")]
    public bool autoStart = true;

    private static bool hasStarted = false;

    void Awake()
    {
        // 确保只启动一次
        if (!hasStarted)
        {
            // 使用NetworkManager.Instance来确保获取到实例
            // Instance会在第一次访问时自动创建GameObject和组件
            NetworkManager networkManager = NetworkManager.Instance;

            if (networkManager == null)
            {
                Debug.LogWarning("[NetworkManagerAutoStarter] 未找到NetworkManager组件");
                return;
            }

            if (autoStart)
            {
                Debug.Log("[NetworkManagerAutoStarter] 连接到服务器");
                // 连接到服务器
                _ = networkManager.Connect();
                hasStarted = true;
            }
        }
    }

    /// <summary>
    /// 手动启动NetworkManager
    /// </summary>
    public static void StartNetworkManager()
    {
        if (!hasStarted)
        {
            // 使用NetworkManager.Instance来确保获取到实例
            // Instance会在第一次访问时自动创建GameObject和组件
            NetworkManager networkManager = NetworkManager.Instance;
            if (networkManager != null)
            {
                Debug.Log("[NetworkManagerAutoStarter] 手动连接到服务器");
                _ = networkManager.Connect();
                hasStarted = true;
            }
        }
    }

    /// <summary>
    /// 停止NetworkManager
    /// </summary>
    public static void StopNetworkManager()
    {
        NetworkManager networkManager = FindObjectOfType<NetworkManager>();
        if (networkManager != null)
        {
            Debug.Log("[NetworkManagerAutoStarter] 断开网络连接");
            networkManager.Disconnect();
            hasStarted = false;
        }
    }
}
