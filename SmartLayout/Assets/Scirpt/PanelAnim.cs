using System.Collections;
using UnityEngine;
using UnityEngine.UI;

public class PanelAnim : MonoBehaviour
{
    public AnimationCurve showCurve;  // 显示动画曲线
    public AnimationCurve hideCurve;  // 隐藏动画曲线
    public float animationSpeed = 1f; // 动画速度
    public GameObject mainPanel;
    //public GameObject panel;
    public GameObject panel1;          // 要显示/隐藏的面板
    public GameObject panel2;
    public GameObject panel3;

    // 按钮引用（在Inspector中拖入）
    public Button showPanelButton;  // 用于显示面板的按钮
    public Button hidePanelButton;  // 可选的：用于隐藏面板的按钮

    // 面板位置设置参数
    [Header("面板位置设置")]
    public float distanceInFront = 1.5f;  // 距离头显前方多少米
    public float fixedYHeight = -1f;   // 固定Y轴高度（世界坐标系）

    private Transform headTransform;

    void Start()
    {
        // 绑定显示按钮的点击事件
        if (showPanelButton != null)
        {
            showPanelButton.onClick.AddListener(OnShowPanelButtonClick);
        }
        else
        {
            Debug.LogWarning("ShowPanelButton 没有赋值！请在Inspector中拖入按钮。");
        }

        // 绑定隐藏按钮的点击事件（可选）
        if (hidePanelButton != null)
        {
            hidePanelButton.onClick.AddListener(OnHidePanelButtonClick);
        }
        else
        {
            Debug.LogWarning("HidePanelButton 没有赋值！（可选功能）");
        }
    }

    // 设置面板位置
    private void SetPanelPositions()
    {
        // 获取头显的 Transform
        headTransform = Camera.main.transform;

        // ===== panel1：设置在头显前方 =====
        if (panel1 != null)
        {
            // 计算头显前方位置
            Vector3 panel1Position = headTransform.position + headTransform.forward * distanceInFront;
            panel1Position.y = fixedYHeight;

            panel1.transform.position = panel1Position;
            panel1.transform.rotation = Quaternion.LookRotation(headTransform.forward);
        }

        // ===== panel2：相对于panel1的位置 =====
        if (panel2 != null && panel1 != null)
        {
            // 基于panel1的位置计算相对位置
            Vector3 panel2RelativePos = new Vector3(-0.55f, 0f, -0.1f);
            panel2.transform.position = panel1.transform.position + panel1.transform.TransformDirection(panel2RelativePos);

            // 设置旋转：先继承panel1的旋转，然后绕Y轴旋转-25度
            panel2.transform.rotation = panel1.transform.rotation * Quaternion.Euler(0f, -25f, 0f);
        }

        // ===== panel3：相对于panel1的位置 =====
        if (panel3 != null && panel1 != null)
        {
            // 基于panel1的位置计算相对位置
            Vector3 panel3RelativePos = new Vector3(0.55f, 0f, -0.1f);
            panel3.transform.position = panel1.transform.position + panel1.transform.TransformDirection(panel3RelativePos);

            // 设置旋转：先继承panel1的旋转，然后绕Y轴旋转25度
            panel3.transform.rotation = panel1.transform.rotation * Quaternion.Euler(0f, 25f, 0f);
        }
    }

    // 设置主面板位置
    private void SetmainPanelPositions()
    {
        // 获取头显的 Transform
        headTransform = Camera.main.transform;

        // ===== panel1：设置在头显前方 =====
        if (mainPanel != null)
        {
            // 计算头显前方位置
            Vector3 mainpanelPosition = headTransform.position + headTransform.forward * distanceInFront;
            mainpanelPosition.y = -1.2f;

            mainPanel.transform.position = mainpanelPosition;
            mainPanel.transform.rotation = Quaternion.LookRotation(headTransform.forward);
        }

    }

    // 按钮点击时调用：显示面板
    public void OnShowPanelButtonClick()
    {
        // 先设置所有面板的位置和朝向
        SetPanelPositions();

        // 然后显示面板
        if (mainPanel.activeSelf)
        {
            mainPanel.SetActive(false);
        }
        if (panel1.activeSelf == false)
        {
            panel1.SetActive(true);
        }
        if (panel2.activeSelf == false)
        {
            panel2.SetActive(true);
        }
        if (panel3.activeSelf == false)
        {
            panel3.SetActive(true);
        }
    }

    // 按钮点击时调用：隐藏面板
    public void OnHidePanelButtonClick()
    {
        SetmainPanelPositions();
        if (mainPanel.activeSelf == false)
        {
            mainPanel.SetActive(true);
        }
        if (panel1.activeSelf)
        {
            panel1.SetActive(false);
        }
        if (panel2.activeSelf)
        {
            panel2.SetActive(false);
        }
        if (panel3.activeSelf)
        {
            panel3.SetActive(false);
        }
    }
}