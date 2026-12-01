using UnityEngine;
using UnityEngine.XR;

/// <summary>
/// VR 相机稳定器 — 平滑 HMD 微抖动，录制/投屏画面更稳定
///
/// 用法: 挂在 Main Camera 上，自动禁用 TrackedPoseDriver，
/// 改为手动读取 HMD 位姿 → 平滑 → 写入 camera.localPosition/Rotation
/// </summary>
public class CameraStabilizer : MonoBehaviour
{
    [Header("平滑强度")]
    [Range(0f, 0.98f)]
    public float positionSmooth = 0.9f;
    [Range(0f, 0.98f)]
    public float rotationSmooth = 0.85f;

    [Header("限制")]
    public float maxPositionLag = 0.025f;

    private Vector3 _smoothedPos;
    private Quaternion _smoothedRot;
    private bool _initialized;

    void Start()
    {
        // 禁用 TrackedPoseDriver，由本脚本接管相机位姿
        var tpd = GetComponent<UnityEngine.InputSystem.XR.TrackedPoseDriver>();
        if (tpd != null) tpd.enabled = false;

        // 初始化平滑值为当前相机位姿
        _smoothedPos = transform.localPosition;
        _smoothedRot = transform.localRotation;
        _initialized = true;
    }

    void Update()
    {
        // 从 XR 设备读取 HMD 原始位姿
        var hmd = InputDevices.GetDeviceAtXRNode(XRNode.Head);
        if (!hmd.isValid) return;

        hmd.TryGetFeatureValue(CommonUsages.devicePosition, out Vector3 rawPos);
        hmd.TryGetFeatureValue(CommonUsages.deviceRotation, out Quaternion rawRot);

        if (!_initialized)
        {
            _smoothedPos = rawPos;
            _smoothedRot = rawRot;
            _initialized = true;
        }

        // 平滑位置 (指数移动平均)
        _smoothedPos = Vector3.Lerp(_smoothedPos, rawPos, 1f - positionSmooth);

        // 限制最大滞后距离，防止大范围移动时拖尾
        float lag = Vector3.Distance(_smoothedPos, rawPos);
        if (lag > maxPositionLag)
            _smoothedPos = rawPos + (_smoothedPos - rawPos).normalized * maxPositionLag;

        // 平滑旋转
        _smoothedRot = Quaternion.Slerp(_smoothedRot, rawRot, 1f - rotationSmooth);

        // 写入相机 local 位姿
        transform.localPosition = _smoothedPos;
        transform.localRotation = _smoothedRot;
    }
}
