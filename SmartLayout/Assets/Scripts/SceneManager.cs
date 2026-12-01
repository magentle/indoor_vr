using UnityEngine;

public class SceneManager : MonoBehaviour
{
    private void Start()
    {
        // 注册网络消息回调
        NetworkManager.Instance.OnFurnitureCreated += OnFurnitureCreated;
        NetworkManager.Instance.OnFurnitureMoved += OnFurnitureMoved;
        NetworkManager.Instance.OnFurnitureDeleted += OnFurnitureDeleted;
        NetworkManager.Instance.OnUserJoined += OnUserJoined;
        NetworkManager.Instance.OnUserLeft += OnUserLeft;
    }

    private void OnFurnitureCreated(FurniturePayload payload)
    {
        Debug.Log($"[SceneManager] 收到创建家具消息: {payload.objectId}, 预制体: {payload.prefab}");
        // 家具创建由NetworkManager处理
    }

    private void OnFurnitureMoved(string objectId, Vector3 position, Quaternion rotation, Vector3 scale)
    {
        Debug.Log($"[SceneManager] 收到移动家具消息: {objectId}, 位置: {position}");
        // 家具移动由NetworkManager处理
    }

    private void OnFurnitureDeleted(string objectId)
    {
        Debug.Log($"[SceneManager] 收到删除家具消息: {objectId}");
        // 家具删除由NetworkManager处理
    }

    private void OnUserJoined(uint clientId)
    {
        Debug.Log($"[SceneManager] 用户 {clientId} 加入房间");
    }

    private void OnUserLeft(uint clientId)
    {
        Debug.Log($"[SceneManager] 用户 {clientId} 离开房间");
    }

    private void OnDestroy()
    {
        // 取消注册网络消息回调
        NetworkManager.Instance.OnFurnitureCreated -= OnFurnitureCreated;
        NetworkManager.Instance.OnFurnitureMoved -= OnFurnitureMoved;
        NetworkManager.Instance.OnFurnitureDeleted -= OnFurnitureDeleted;
        NetworkManager.Instance.OnUserJoined -= OnUserJoined;
        NetworkManager.Instance.OnUserLeft -= OnUserLeft;
    }
}