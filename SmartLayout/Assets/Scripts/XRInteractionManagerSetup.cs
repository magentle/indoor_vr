using UnityEngine;
using UnityEngine.XR.Interaction.Toolkit;

/// <summary>
/// XR交互管理器设置：确保场景中存在XRInteractionManager
/// </summary>
public class XRInteractionManagerSetup : MonoBehaviour
{
    [Tooltip("是否在启动时自动创建XRInteractionManager")]
    public bool autoCreateManager = true;

    void Start()
    {
        if (autoCreateManager)
        {
            // 检查场景中是否已经存在XRInteractionManager
            XRInteractionManager existingManager = FindObjectOfType<XRInteractionManager>();
            if (existingManager == null)
            {
                // 创建一个新的GameObject并添加XRInteractionManager组件
                GameObject managerObject = new GameObject("XRInteractionManager");
                managerObject.AddComponent<XRInteractionManager>();
                Debug.Log("[XRInteractionManagerSetup] 创建了XRInteractionManager");
            }
            else
            {
                Debug.Log("[XRInteractionManagerSetup] XRInteractionManager已存在");
            }
        }
    }
}