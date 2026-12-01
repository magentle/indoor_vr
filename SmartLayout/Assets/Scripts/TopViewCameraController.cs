using UnityEngine;
#if UNITY_EDITOR

public class TopViewCameraController :  MonoBehaviour
{
    public static TopViewCameraController Singleton;
    public GameObject rotateTarget;
    

    public enum MouseState
    {
        None,
        MidMouseBtn,
        LeftMouseBtn
    }
    
    private MouseState mMouseState = MouseState.None;
    public Camera mCamera;
    
    private void Awake()
    {
        Singleton = this;
        mCamera = GetComponent<Camera>();
        if (mCamera == null)
        {
            Debug.LogError(GetType() + "camera Get Error ……");
        }
    }
    
    private void Update()
    {
        // FixedCamera();
        
        // CameraFOV();
    }

    #region  FixedCamera

    public float height = 9.0f;

    /// <summary>
    /// 固定相机为俯视角
    /// </summary>
    public void FixedCamera()
    {
        if (rotateTarget != null)
        {
            // 获取GameObject box
            GameObject box = rotateTarget.transform.Find("box").gameObject;
            if (box != null)
            {
                // 设置相机高度
                mCamera.transform.position = new Vector3(
                    box.transform.position.x, 
                    box.transform.position.y + height, 
                    box.transform.position.z
                );
                // 设置俯视角
                mCamera.transform.rotation = Quaternion.Euler(90f, 0f, 0f);    
            }

        }
        
    }

    #endregion
    

    #region Camera fov
    //speed 滚轮拉近距离变化速度
    public float scrollSpeed = 500.0f;
    
    /// <summary>
    /// 滚轮控制相机视角拉近拉远
    /// </summary>
    public void CameraFOV()
    {
        //获取鼠标滚轮的滑动量
        float dis = Input.GetAxis("Mouse ScrollWheel");

        // fov 限制修正
        // fov = ClampValue(fov, fovMinLimit, fovMaxLimit);
        
        if (dis != 0)
        {
            Vector3 forward = mCamera.transform.forward;
            if (dis < 0)
            {
                forward *= -1;
            }

            mCamera.transform.position += (forward + new Vector3(0, 0, dis)) * 0.1f * scrollSpeed * Time.deltaTime;
        }

    }

    #endregion
}
#endif
