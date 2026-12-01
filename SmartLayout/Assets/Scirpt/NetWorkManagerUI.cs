using UnityEngine;
using UnityEngine.UI;
using UnityEngine.XR;
using System;

/// <summary>
/// 网络管理器UI
/// 提供网络连接管理和状态显示
/// </summary>
public class NetWorkManagerUI : MonoBehaviour
{
    [Header("UI Components")]
    [Tooltip("服务器地址输入框")]
    public InputField serverAddressInput;

    [Tooltip("房间ID输入框")]
    public InputField roomIdInput;

    [Tooltip("连接按钮")]
    public Button connectBtn;

    [Tooltip("断开连接按钮")]
    public Button disconnectBtn;

    [Tooltip("状态文本")]
    public Text statusText;

    [Header("自动连接")]
    [Tooltip("是否在VR环境下自动连接")]
    public bool autoConnectInVR = true;

    [Tooltip("自动连接延迟（秒）")]
    public float autoConnectDelay = 1f;

    private NetworkManager networkManager;
    private bool isConnecting = false;

    void Start()
    {
        // 获取NetworkManager实例
        networkManager = NetworkManager.Instance;

        // 设置UI事件
        SetupUI();

        // 延迟执行自动连接检测
        Invoke(nameof(CheckAutoConnect), autoConnectDelay);
    }

    /// <summary>
    /// 设置UI事件
    /// </summary>
    private void SetupUI()
    {
        // 连接按钮
        if (connectBtn != null)
        {
            connectBtn.onClick.AddListener(OnConnectClicked);
        }

        // 断开连接按钮
        if (disconnectBtn != null)
        {
            disconnectBtn.onClick.AddListener(OnDisconnectClicked);
            disconnectBtn.gameObject.SetActive(false);
        }

        // 设置默认值
        if (serverAddressInput != null && string.IsNullOrEmpty(serverAddressInput.text))
        {
            serverAddressInput.text = "ws://172.31.68.25:15005";
        }

        if (roomIdInput != null && string.IsNullOrEmpty(roomIdInput.text))
        {
            roomIdInput.text = "1";
        }

        // 更新状态文本
        UpdateStatus("未连接");
    }

    /// <summary>
    /// 检查并自动连接
    /// </summary>
    private void CheckAutoConnect()
    {
        // 检查VR环境
        if (XRSettings.isDeviceActive && autoConnectInVR)
        {
            Debug.Log("[NetWorkManagerUI] 检测到VR设备，自动连接");
            OnConnectClicked();
        }
    }

    /// <summary>
    /// 连接按钮点击
    /// </summary>
    private void OnConnectClicked()
    {
        Connect();
    }

    /// <summary>
    /// 断开连接按钮点击
    /// </summary>
    private void OnDisconnectClicked()
    {
        Disconnect();
    }

    /// <summary>
    /// 连接到服务器
    /// </summary>
    public async void Connect()
    {
        if (isConnecting) return;

        string serverUrl = serverAddressInput != null ? serverAddressInput.text : "ws://192.168.247.6:15005";
        string roomIdStr = roomIdInput != null ? roomIdInput.text : "1";

        if (string.IsNullOrEmpty(serverUrl))
        {
            UpdateStatus("请输入服务器地址");
            return;
        }

        if (!uint.TryParse(roomIdStr, out uint roomId))
        {
            UpdateStatus("房间ID必须是数字");
            return;
        }

        isConnecting = true;
        UpdateStatus("正在连接...");

        try
        {
            // 设置服务器地址
            networkManager.serverUrl = serverUrl;
            networkManager.roomId = roomId;

            // 连接到服务器
            await networkManager.Connect();

            // 连接成功
            isConnecting = false;
            UpdateStatus($"已连接: {networkManager.clientId}");
            
            // 更新按钮状态
            if (connectBtn != null) connectBtn.gameObject.SetActive(false);
            if (disconnectBtn != null) disconnectBtn.gameObject.SetActive(true);

            Debug.Log($"[NetWorkManagerUI] 连接成功，客户端ID: {networkManager.clientId}");
        }
        catch (Exception e)
        {
            UpdateStatus($"连接失败: {e.Message}");
            isConnecting = false;
        }
    }

    /// <summary>
    /// 断开连接
    /// </summary>
    public void Disconnect()
    {
        try
        {
            networkManager.Disconnect();
            
            // 更新状态
            isConnecting = false;
            UpdateStatus("已断开连接");
            
            // 更新按钮状态
            if (connectBtn != null) connectBtn.gameObject.SetActive(true);
            if (disconnectBtn != null) disconnectBtn.gameObject.SetActive(false);

            Debug.Log("[NetWorkManagerUI] 连接已断开");
        }
        catch (Exception e)
        {
            Debug.LogWarning($"[NetWorkManagerUI] 断开连接时发生错误: {e.Message}");
        }
    }

    /// <summary>
    /// 更新状态文本
    /// </summary>
    private void UpdateStatus(string status)
    {
        if (statusText != null)
        {
            statusText.text = status;
        }
        Debug.Log($"[NetWorkManagerUI] 状态: {status}");
    }

    void OnDestroy()
    {
        // 断开连接
        Disconnect();
    }
}
