using UnityEngine;
#if UNITY_EDITOR

/// <summary>
/// 相机控制器（键盘移动+鼠标视角，鼠标可见）
/// 流畅的相机移动控制
/// </summary>
[RequireComponent(typeof(Camera))]
public class CameraController : MonoBehaviour
{
    [Header("移动配置")]
    public float moveSpeed = 10f;          // 基础移动速度
    public float sprintMultiplier = 2f;    // Shift加速倍率
    public bool lockYAxis = true;          // 锁定Y轴（仅水平移动）
    public float moveSmoothTime = 0.05f;   // 平滑系数，值越小越灵敏

    [Header("旋转配置")]
    public float mouseSensitivity = 2f;    // 鼠标灵敏度
    public float maxVerticalAngle = 89f;   // 垂直视角上限
    public float minVerticalAngle = -89f;  // 垂直视角下限
    private float _verticalRotation;       // 垂直旋转角度缓存
    private Vector3 _currentMoveVelocity;  // 平滑移动缓存
    private float _rotationSmoothTime = 0.1f; // 旋转平滑系数
    private Quaternion _targetRotation;    // 目标旋转角度

    private void Start()
    {
        // 强制保持鼠标可见且不锁定
        Cursor.lockState = CursorLockMode.None;
        Cursor.visible = true;

        // 初始化垂直旋转角度
        _verticalRotation = transform.eulerAngles.x;
        _targetRotation = transform.rotation;
    }

    private void Update()
    {
        // 先处理视角旋转，再处理移动
        HandleMouseRotation();
        HandleKeyboardMovement();
    }

    /// <summary>
    /// 处理鼠标视角旋转
    /// </summary>
    private void HandleMouseRotation()
    {
        // 仅在鼠标右键按下时旋转视角
        if (Input.GetMouseButton(1))
        {
            // 获取鼠标输入
            float mouseX = Input.GetAxis("Mouse X") * mouseSensitivity;
            float mouseY = -Input.GetAxis("Mouse Y") * mouseSensitivity;

            // 限制垂直旋转角度，防止相机翻转
            _verticalRotation += mouseY;
            _verticalRotation = Mathf.Clamp(_verticalRotation, minVerticalAngle, maxVerticalAngle);

            // 直接应用旋转，避免复杂的Slerp导致抖动
            transform.rotation = Quaternion.Euler(_verticalRotation, transform.eulerAngles.y + mouseX, 0f);
        }
    }

    /// <summary>
    /// 处理键盘移动
    /// </summary>
    private void HandleKeyboardMovement()
    {
        // 初始化输入
        float horizontal = 0f;
        float vertical = 0f;

        // 优先使用显式按键检查，确保输入可靠
        if (Input.GetKey(KeyCode.W)) vertical += 1f;
        if (Input.GetKey(KeyCode.S)) vertical -= 1f;
        if (Input.GetKey(KeyCode.A)) horizontal -= 1f;
        if (Input.GetKey(KeyCode.D)) horizontal += 1f;

        // 兼容方向键
        horizontal += Input.GetAxisRaw("Horizontal");
        vertical += Input.GetAxisRaw("Vertical");

        // 归一化水平+垂直输入，防止斜向移动速度过快
        Vector2 inputDir = new Vector2(horizontal, vertical);
        if (inputDir.magnitude > 1f)
        {
            inputDir.Normalize();
        }
        horizontal = inputDir.x;
        vertical = inputDir.y;

        // 计算移动方向（基于相机本地坐标系）
        Vector3 moveDir = Vector3.zero;
        if (vertical != 0f)
        {
            Vector3 forward = transform.forward;
            if (lockYAxis)
            {
                forward.y = 0f;
                forward.Normalize();
            }
            moveDir += forward * vertical;
        }
        if (horizontal != 0f)
        {
            Vector3 right = transform.right;
            if (lockYAxis)
            {
                right.y = 0f;
                right.Normalize();
            }
            moveDir += right * horizontal;
        }

        // 可选：空格（上升）/左Ctrl（下降）
        if (!lockYAxis)
        {
            if (Input.GetKey(KeyCode.Space))
                moveDir += Vector3.up;
            if (Input.GetKey(KeyCode.LeftControl))
                moveDir += Vector3.down;
        }

        // Shift加速
        float currentSpeed = moveSpeed;
        if (Input.GetKey(KeyCode.LeftShift) || Input.GetKey(KeyCode.RightShift))
            currentSpeed *= sprintMultiplier;

        // 直接移动，避免平滑逻辑导致的问题
        transform.position += moveDir * currentSpeed * Time.deltaTime;
    }

    // 编辑器验证：防止无效参数配置
    private void OnValidate()
    {
        moveSpeed = Mathf.Max(moveSpeed, 0.1f);
        sprintMultiplier = Mathf.Max(sprintMultiplier, 1f);
        mouseSensitivity = Mathf.Max(mouseSensitivity, 0.1f);
        maxVerticalAngle = Mathf.Clamp(maxVerticalAngle, -89f, 89f);
        minVerticalAngle = Mathf.Clamp(minVerticalAngle, -89f, maxVerticalAngle);
        moveSmoothTime = Mathf.Max(moveSmoothTime, 0.01f);
        _rotationSmoothTime = Mathf.Max(_rotationSmoothTime, 0.01f);
    }
}
#endif
