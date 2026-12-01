using UnityEngine;

public class SetInitialForwardPosition : MonoBehaviour
{
    [SerializeField] private float distanceInFront = 1.5f;
    [SerializeField] private float heightOffset = 0;

    private Transform headTransform;
    private bool hasSetPosition = false; // 标记是否已经设置过位置

    void Start()
    {
        headTransform = Camera.main.transform;
    }

    void Update()
    {
        // 如果还没设置位置，并且头显位置已经稳定（y坐标不再剧烈变化）
        if (!hasSetPosition && headTransform != null)
        {
            // 延迟一帧再设置，避免初始高空问题
            Invoke(nameof(SetPanelPosition), 1.0f); // 延迟
            hasSetPosition = true;
        }
    }

    void SetPanelPosition()
    {
        Vector3 targetPosition = headTransform.position + headTransform.forward * distanceInFront;
        targetPosition.y += heightOffset;
        transform.position = targetPosition;
        transform.rotation = Quaternion.LookRotation(headTransform.forward);
    }
}