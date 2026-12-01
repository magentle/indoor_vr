using UnityEngine;
using UnityEngine.UI;
using UnityEngine.XR.Interaction.Toolkit.UI;

/// <summary>Local world-space UI, separate from furniture geometry and physics.</summary>
public class FurniturePropertyPanel : MonoBehaviour
{
    private static FurniturePropertyPanel current;
    private bool simplePanel;
    public static void CloseCurrent() { if (current != null) Destroy(current.gameObject); }
    private VRInteractable target;
    private Transform trackingSpace;
    private UnityEngine.XR.XRNode panelHand;
    private Font font;
    private Material depthMaterial;
    private Text status, gravityState, uprightState, deleteText;
    private Button gravity, upright, delete;
    private Button lamp;
    private Text lampText;
    private readonly Button[] attachments = new Button[4];
    private readonly string[] modes = { "free", "floor", "wall", "ceiling" };
    private bool confirmDelete;
    private float confirmUntil, errorUntil;
    private Vector3 offset;
    private float baseWidth;
    private static readonly Color Ink = new Color(.90f,.94f,.98f);
    private static readonly Color Muted = new Color(.53f,.62f,.71f);
    private static readonly Color Accent = new Color(.35f,.89f,.77f);
    private static readonly Color Card = new Color(.10f,.15f,.20f);
    private static readonly Color Selected = new Color(.09f,.31f,.29f);

    public static void Show(VRInteractable furniture, bool advanced = false)
    {
        if (current != null && current.target == furniture && !advanced) return;
        if (current != null) Destroy(current.gameObject);
        var go = new GameObject("Furniture properties (local UI)", typeof(RectTransform), typeof(Canvas), typeof(CanvasScaler), typeof(GraphicRaycaster), typeof(TrackedDeviceGraphicRaycaster));
        UnityEngine.SceneManagement.SceneManager.MoveGameObjectToScene(go, furniture.gameObject.scene);
        current = go.AddComponent<FurniturePropertyPanel>(); current.Build(furniture, advanced);
    }

    private void Build(VRInteractable furniture, bool advanced)
    {
        target = furniture;
        var origin = FindObjectOfType<Unity.XR.CoreUtils.XROrigin>();
        if (origin != null && origin.CameraFloorOffsetObject != null)
        {
            trackingSpace = origin.CameraFloorOffsetObject.transform;
            var left = trackingSpace.TransformPoint(UnityEngine.XR.InputTracking.GetLocalPosition(UnityEngine.XR.XRNode.LeftHand));
            var right = trackingSpace.TransformPoint(UnityEngine.XR.InputTracking.GetLocalPosition(UnityEngine.XR.XRNode.RightHand));
            var selected = target.SelectionHand != null ? target.SelectionHand.position : right;
            panelHand = Vector3.Distance(selected,left) < Vector3.Distance(selected,right)
                ? UnityEngine.XR.XRNode.RightHand : UnityEngine.XR.XRNode.LeftHand;
        }
        var canvas = GetComponent<Canvas>(); canvas.renderMode = RenderMode.WorldSpace; canvas.worldCamera = Camera.main;
        GetComponent<TrackedDeviceGraphicRaycaster>().checkFor3DOcclusion = true;
        GetComponent<RectTransform>().sizeDelta = new Vector2(680, 500);
        depthMaterial = new Material(Shader.Find("UI/Default"));
        depthMaterial.SetInt("unity_GUIZTestMode", (int)UnityEngine.Rendering.CompareFunction.LessEqual);
        Surface("Panel background", 0, 0, 680, 500, new Color(.045f,.075f,.11f,.98f), 24);
        font = Resources.Load<Font>("SmartLayout/InterfaceFont");
        if (font == null) font = Font.CreateDynamicFontFromOSFont(new[]{"Microsoft YaHei", "Arial"}, 28);
        var size = ObjLoaderManager.GetLocalRendererSize(target.gameObject);
        offset = new Vector3(size.x*.5f+.25f, size.y+.2f, 0);
        baseWidth = Mathf.Clamp(size.magnitude*.22f, .48f, .75f);
        MakeButton(FurnitureInteractionMode.Simple ? "操作：新手 ▸ 切换" : "操作：抓取 ▸ 切换", -95, 219, 420, 38, () => {
            var selected = target;
            if (FurnitureInteractionMode.Toggle()) {
                current = null;
                Show(selected);
            } else { status.text = "请先确认/取消操作，并等待家具停稳"; errorUntil = Time.unscaledTime+3f; }
        }, out _, 18);
        Label(target.name.Replace("(Clone)", "").Replace("_", " "), -28, 182, 560, 42, 32, Ink, TextAnchor.MiddleLeft);
        Label($"{size.x:F2} × {size.y:F2} × {size.z:F2} m", -120, 147, 370, 26, 17, Muted, TextAnchor.MiddleLeft);
        MakeButton("×", 287, 211, 42, 42, () => Destroy(gameObject), out _, 28);
        Surface("Divider", 0, 121, 616, 1, new Color(.19f,.25f,.30f), 0);
        if (FurnitureInteractionMode.Simple && !advanced)
        {
            simplePanel = true;
            MakeButton("更多属性", 220, 147, 176, 46, () => {
                if (target.FinishSimple(false)) Show(target, true);
                else status.text = "请先调整到合法位置或取消操作";
            }, out _, 21);
            MakeButton("前移", 0, 75, 180, 60, () => Step(Vector3.forward*.1f,0), out _, 24);
            MakeButton("左移", -210, 5, 180, 60, () => Step(Vector3.left*.1f,0), out _, 24);
            MakeButton("后移", 0, 5, 180, 60, () => Step(Vector3.back*.1f,0), out _, 24);
            MakeButton("右移", 210, 5, 180, 60, () => Step(Vector3.right*.1f,0), out _, 24);
            MakeButton("左转 15°", -157, -70, 298, 60, () => Step(Vector3.zero,-15), out _, 24);
            MakeButton("右转 15°", 157, -70, 298, 60, () => Step(Vector3.zero,15), out _, 24);
            MakeButton("确认放置", -157, -145, 298, 60, () => Finish(false), out _, 24);
            MakeButton("取消操作", 157, -145, 298, 60, () => Finish(true), out _, 24);
            status = Label("选中家具后，用按钮移动或旋转",0,-215,616,48,20,Muted,TextAnchor.MiddleCenter);
            return;
        }
        Label("运动方式", 0, 103, 616, 24, 17, Muted, TextAnchor.MiddleLeft);
        gravity = MakeButton("重力\n自然下落", -157, 45, 298, 88, () => Edit(p => p.gravity = !p.gravity), out var gravityLabel, 24);
        gravityLabel.alignment = TextAnchor.MiddleLeft; gravityLabel.rectTransform.sizeDelta = new Vector2(250,72);
        upright = MakeButton("保持竖直\n仅水平旋转", 157, 45, 298, 88, () => Edit(p => p.upright = !p.upright), out var uprightLabel, 24);
        uprightLabel.alignment = TextAnchor.MiddleLeft; uprightLabel.rectTransform.sizeDelta = new Vector2(250,72);
        gravityState = Label("", 80, 20, 80, 30, 17, Accent, TextAnchor.MiddleRight, gravity.transform);
        uprightState = Label("", 80, 20, 80, 30, 17, Accent, TextAnchor.MiddleRight, upright.transform);
        Label("放置方式", 0, -26, 616, 28, 17, Muted, TextAnchor.MiddleLeft);
        string[] names = { "自由放置", "贴地", "自动贴墙", "贴天花板" };
        for(int i=0;i<4;i++) {
            string mode = modes[i];
            attachments[i] = MakeButton(names[i], -234+i*156, -78, 148, 66, () => Edit(p => p.attachment=mode), out _, 23);
        }
        lamp = MakeButton("灯具发光：关闭", 0, -135, 616, 40,
            () => Edit(p => p.lightEnabled = !p.lightEnabled), out lampText, 20);
        Surface("Divider", 0, -163, 616, 1, new Color(.19f,.25f,.30f), 0);
        delete = MakeButton("删除家具", -222, -207, 172, 48, () => {
            if (!confirmDelete) { confirmDelete=true; confirmUntil=Time.unscaledTime+4f; return; }
            target.DeleteFromPanel(); confirmDelete=false;
        }, out deleteText, 21);
        delete.targetGraphic.color = new Color(.27f,.12f,.16f); deleteText.color = new Color(1f,.62f,.66f);
        status = Label("停止运动后保存位置", 100, -207, 398, 54, 18, Muted, TextAnchor.MiddleRight);
        RefreshState();
    }

    private FurniturePanelSurface Surface(string name,float x,float y,float w,float h,Color color,float radius)
    {
        var go=new GameObject(name,typeof(RectTransform),typeof(CanvasRenderer),typeof(FurniturePanelSurface));
        go.transform.SetParent(transform,false);
        var rect=go.GetComponent<RectTransform>(); rect.sizeDelta=new Vector2(w,h); rect.anchoredPosition=new Vector2(x,y);
        var graphic=go.GetComponent<FurniturePanelSurface>(); graphic.color=color; graphic.radius=radius; graphic.material=depthMaterial;
        return graphic;
    }

    private Text Label(string text,float x,float y,float w,float h,int size,Color color,TextAnchor align,Transform parent=null)
    {
        var go=new GameObject("Label",typeof(RectTransform),typeof(CanvasRenderer),typeof(Text));
        go.transform.SetParent(parent!=null?parent:transform,false);
        var rect=go.GetComponent<RectTransform>(); rect.sizeDelta=new Vector2(w,h); rect.anchoredPosition=new Vector2(x,y);
        var label=go.GetComponent<Text>(); label.font=font; label.fontSize=size; label.text=text;
        label.color=color; label.alignment=align; label.raycastTarget=false; label.material=depthMaterial;
        label.horizontalOverflow=HorizontalWrapMode.Wrap; label.verticalOverflow=VerticalWrapMode.Overflow;
        return label;
    }

    private Button MakeButton(string name,float x,float y,float w,float h,UnityEngine.Events.UnityAction action,out Text label,int size)
    {
        var graphic=Surface(name,x,y,w,h,Card,12);
        var button=graphic.gameObject.AddComponent<Button>(); button.targetGraphic=graphic; button.onClick.AddListener(action);
        var colors=button.colors; colors.highlightedColor=new Color(1.18f,1.18f,1.18f); colors.pressedColor=new Color(.75f,.9f,.87f); colors.disabledColor=new Color(.6f,.6f,.6f,.7f); colors.fadeDuration=.08f; button.colors=colors;
        label=Label(name,0,0,w-16,h-8,size,Ink,TextAnchor.MiddleCenter,graphic.transform);
        return button;
    }

    private void Edit(System.Action<FurnitureProperties> change)
    {
        if(target==null || !target.CanEditProperties) return;
        var properties=target.Properties.Copy(); change(properties); confirmDelete=false;
        if(!target.ChangeProperties(properties)) { status.text="附近没有合适的表面，或空间不足"; errorUntil=Time.unscaledTime+3f; }
        else errorUntil=0;
        RefreshState();
    }

    private void RefreshState()
    {
        if (simplePanel) return;
        bool editable=target.CanEditProperties;
        gravity.interactable=upright.interactable=delete.interactable=editable;
        var p=target.Properties;
        lamp.interactable = editable;
        lampText.text = p.lightEnabled ? "灯具发光：开启（共享）" : "灯具发光：关闭";
        lamp.targetGraphic.color = p.lightEnabled ? Selected : Card;
        gravity.targetGraphic.color=p.gravity?Selected:Card; upright.targetGraphic.color=p.upright?Selected:Card;
        gravityState.text=p.gravity?"已开启":"已关闭"; uprightState.text=p.upright?"已开启":"已关闭";
        for(int i=0;i<attachments.Length;i++) { attachments[i].interactable=editable; attachments[i].targetGraphic.color=p.attachment==modes[i]?Selected:Card; }
        if(confirmDelete && Time.unscaledTime>confirmUntil) confirmDelete=false;
        deleteText.text=confirmDelete?"再次点击确认":"删除家具";
        if(Time.unscaledTime>=errorUntil) status.text=target.IsSettling?"正在下落 · 停稳后同步":!editable?"其他用户正在操作":"停止运动后保存位置";
    }

    private void LateUpdate()
    {
        if(target==null || !target.gameObject.activeInHierarchy) { Destroy(gameObject); return; }
        var camera=Camera.main; if(camera==null) return;
        var device = UnityEngine.XR.InputDevices.GetDeviceAtXRNode(panelHand);
        bool tracked = device.TryGetFeatureValue(UnityEngine.XR.CommonUsages.isTracked, out bool active) && active;
        // Follow the selecting controller, never the ceiling-mounted furniture.
        transform.position = trackingSpace != null && tracked
            ? trackingSpace.TransformPoint(UnityEngine.XR.InputTracking.GetLocalPosition(panelHand)) + camera.transform.up * .22f + camera.transform.forward * .12f
            : camera.transform.position + camera.transform.forward * .65f - camera.transform.up * .12f;
        transform.rotation=Quaternion.LookRotation(transform.position-camera.transform.position,camera.transform.up);
        float distance=Vector3.Distance(camera.transform.position,transform.position);
        float width=Mathf.Clamp(distance*.65f,.28f,.48f);
        transform.localScale=Vector3.one*(width/680f);
        RefreshState();
    }

    private void OnDestroy()
    {
        if (simplePanel && target != null) target.FinishSimple(true);
        if(current==this) current=null;
        if(depthMaterial!=null) { if(Application.isPlaying) Destroy(depthMaterial); else DestroyImmediate(depthMaterial); }
        if(font!=null && font!=Resources.Load<Font>("SmartLayout/InterfaceFont")) { if(Application.isPlaying) Destroy(font); else DestroyImmediate(font); }
    }

    private void Step(Vector3 delta, float yaw)
    {
        var camera = Camera.main;
        if (camera != null) delta = Quaternion.Euler(0,camera.transform.eulerAngles.y,0)*delta;
        status.text = target.SimpleStep(delta,yaw) ? "调整仅本地预览 · 确认后同步" : "当前不可操作";
    }
    private void Finish(bool cancel)
    {
        status.text = target.FinishSimple(cancel) ? (cancel ? "已取消" : "已放置") : "位置不合法，请调整或取消";
    }
}

public class FurniturePanelSurface : MaskableGraphic
{
    public float radius=12;
    protected override void OnPopulateMesh(VertexHelper vh)
    {
        vh.Clear(); var rect=GetPixelAdjustedRect(); float r=Mathf.Min(radius,Mathf.Min(rect.width,rect.height)*.5f);
        vh.AddVert(rect.center,color,Vector2.zero);
        const int steps=8;
        for(int corner=0;corner<4;corner++) {
            var center=new Vector2(corner==0||corner==3?rect.xMax-r:rect.xMin+r,corner<2?rect.yMax-r:rect.yMin+r);
            for(int i=0;i<=steps;i++) {
                float angle=(corner*90f+i*90f/steps)*Mathf.Deg2Rad;
                vh.AddVert(center+new Vector2(Mathf.Cos(angle),Mathf.Sin(angle))*r,color,Vector2.zero);
            }
        }
        int count=4*(steps+1);
        for(int i=1;i<=count;i++) vh.AddTriangle(0,i,i==count?1:i+1);
    }
}
