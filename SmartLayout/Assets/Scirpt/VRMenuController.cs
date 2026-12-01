using System;
using System.Collections.Generic;
using System.Threading;
using Cysharp.Threading.Tasks;
using UnityEngine;
using UnityEngine.UI;
using UnityEngine.InputSystem;
using UnityEngine.Networking;
using UnityEngine.EventSystems;
using UnityEngine.XR.Interaction.Toolkit.UI;

/// <summary>World-space room workflow. All changes use the shared server state.</summary>
public class VRMenuController : MonoBehaviour
{
    public static VRMenuController Instance { get; private set; }
    public UnityEngine.XR.XRNode menuHand = UnityEngine.XR.XRNode.LeftHand;
    public Transform headTransform;
    public float menuDistance = 1.5f;
    public float menuHeight = -0.15f;
    public GameObject catalogPanel; // Retained for serialized scene compatibility.
    public Font interfaceFont;
    private GameObject root;
    private Material depthUiMaterial;
    private TMPro.TMP_FontAsset catalogFont;
    private InputField catalogSearchProxy;
    private Text status;
    private Text connection;
    private Font font;
    private bool visible, pressed, busy;
    private int revision;
    private float nextStatus;
    private string page = "home";
    private CancellationTokenSource viewLifetime;
    private readonly List<Button> actions = new List<Button>();
    private readonly Color ink = new Color(.07f, .21f, .18f);
    private readonly Color mint = new Color(.73f, .92f, .85f);
    private readonly Color muted = new Color(.69f, .80f, .75f);
    private RoomManager Rooms => RoomManager.Instance;

    private void Awake() { Instance = this; }
    private void Start()
    {
        font = interfaceFont != null ? interfaceFont : Resources.Load<Font>("SmartLayout/InterfaceFont");
        if (font == null) font = Font.CreateDynamicFontFromOSFont(new[] { "Microsoft YaHei", "Arial" }, 28);
        // World-space UI must participate in scene depth, including against tracked hands.
        depthUiMaterial = new Material(Shader.Find("UI/Default"));
        depthUiMaterial.SetInt("unity_GUIZTestMode", (int)UnityEngine.Rendering.CompareFunction.LessEqual);
        if(Rooms!=null){Rooms.OnLoadProgress+=Message;Rooms.OnRoomJoined+=RoomReady;}
        if(Rooms!=null && Rooms.IsJoining){Panel("正在进入房间","loading");busy=true;Message("正在准备工作区…");return;}
        if (!StartPageSession.TryGetPendingRoom(out _)) ShowMenu();
        if(Rooms!=null && !string.IsNullOrEmpty(Rooms.LastError))Message(Rooms.LastError);
    }
    private void RoomReady() { ShowAfterArrival().Forget(); }
    private async UniTask ShowAfterArrival()
    {
        // The environment moves the XR origin in its OnRoomJoined callback.
        // Position the menu only after every arrival callback has completed.
        await UniTask.Yield();
        if (this == null || Rooms == null || !Rooms.IsInRoom) return;
        busy = false; ShowMenu();
        Message("已进入房间 · 收起菜单开始布置\n切换房间不会自动保存布局快照");
    }
    private void Update()
    {
        if (headTransform == null) headTransform = Camera.main?.transform;
        var device = UnityEngine.XR.InputDevices.GetDeviceAtXRNode(menuHand);
        device.TryGetFeatureValue(UnityEngine.XR.CommonUsages.menuButton, out bool down);
        if (down && !pressed) ToggleMenu();
        pressed = down;
        var keyboard = Keyboard.current;
        bool editing = EventSystem.current != null && EventSystem.current.currentSelectedGameObject != null
            && (EventSystem.current.currentSelectedGameObject.GetComponent<InputField>() != null
                || EventSystem.current.currentSelectedGameObject.GetComponent<TMPro.TMP_InputField>() != null);
        if (!editing && keyboard != null && keyboard.mKey.wasPressedThisFrame) ToggleMenu();
        if (keyboard != null && keyboard.escapeKey.wasPressedThisFrame && visible && !busy)
        { if (page == "home") HideMenu(); else Home(); }
        if (visible && connection != null && Time.unscaledTime >= nextStatus)
        {
            nextStatus = Time.unscaledTime + .5f;
            var network = FindObjectOfType<NetworkManager>();
            connection.text = Rooms != null && Rooms.IsInRoom
                ? (network != null && network.IsConnected && !string.IsNullOrEmpty(network.CurrentClientId)
                    ? $"共享房间 · {network.PresenceCount} 人在线" : "联机连接中断 · 请重新进入房间")
                : "SMARTLAYOUT XR";
        }
    }
    public void ToggleMenu() { if (visible) HideMenu(); else ShowMenu(); }
    public void ShowMenu() { visible = true; Home(); }
    public void HideMenu()
    {
        if (busy) return;
        visible = false;
        Clear();
    }
    private void Clear()
    {
        revision++;
        viewLifetime?.Cancel(); viewLifetime?.Dispose(); viewLifetime = null;
        if (root != null) { root.SetActive(false); Destroy(root); }
        root = null; status = null; connection = null; actions.Clear();
        if (catalogPanel != null) catalogPanel.SetActive(false);
    }
    private void OnDestroy()
    {
        if(Rooms!=null){Rooms.OnLoadProgress-=Message;Rooms.OnRoomJoined-=RoomReady;}
        Clear();
        if (Instance == this) Instance = null;
        if (font != null && interfaceFont == null && font != Resources.Load<Font>("SmartLayout/InterfaceFont")) Destroy(font);
        if (depthUiMaterial != null) Destroy(depthUiMaterial);
        if (catalogFont != null)
        {
            foreach (var atlas in catalogFont.atlasTextures) if (atlas != null) Destroy(atlas);
            if (catalogFont.material != null) Destroy(catalogFont.material);
            Destroy(catalogFont);
        }
    }

    private void Panel(string title, string name)
    {
        Clear(); visible = true; page = name;
        viewLifetime = new CancellationTokenSource();
        root = new GameObject("SmartLayout VR Panel", typeof(RectTransform), typeof(Canvas), typeof(CanvasScaler), typeof(GraphicRaycaster), typeof(TrackedDeviceGraphicRaycaster));
        var ui=RoomSceneFlow.Container("UserInterface");if(ui!=null)root.transform.SetParent(ui,false);
        var canvas = root.GetComponent<Canvas>();
        canvas.renderMode = RenderMode.WorldSpace; canvas.worldCamera = Camera.main;
        canvas.overrideSorting = false; canvas.sortingOrder = 0;
        var xrRaycaster = root.GetComponent<TrackedDeviceGraphicRaycaster>();
        xrRaycaster.checkFor3DOcclusion = true;
        root.GetComponent<RectTransform>().sizeDelta = new Vector2(800, 800);
        root.transform.localScale = Vector3.one * .00135f;
        if (headTransform == null) headTransform = Camera.main?.transform;
        var lobby = GameObject.Find("SmartLayout Welcome Lobby");
        if (lobby != null && (Rooms == null || !Rooms.IsInRoom))
        {
            // Dedicated wall terminal below the main heading, independent of XR startup pose.
            root.transform.position = lobby.transform.TransformPoint(new Vector3(0, 1.4f, 5.68f));
            root.transform.rotation = lobby.transform.rotation;
        }
        else if (headTransform != null)
        {
            var forward = Vector3.ProjectOnPlane(headTransform.forward, Vector3.up).normalized;
            if (forward.sqrMagnitude < .1f) forward = Vector3.forward;
            root.transform.position = headTransform.position + forward * menuDistance + Vector3.up * menuHeight;
            root.transform.rotation = Quaternion.LookRotation(forward);
        }
        var background = root.AddComponent<Image>(); background.color = new Color(.065f, .14f, .16f, .98f);
        background.material = depthUiMaterial;
        connection = Label("SMARTLAYOUT XR", 24, 365, 700, 26, muted);
        Label(title, 38, 302, 700, 48, Color.white);
        status = Label("指向按钮并按扳机 · 左手菜单键 / M 开关菜单", 21, -275, 720, 55, muted);
        if (name == "loading")
        {
            Rect(status.gameObject, 0, 20, 700, 160);
            status.fontSize = 28; status.resizeTextMaxSize = 28;
        }
    }
    // Coordinates are local to the panel; labels never intercept XR rays.
    private Text Label(string text, int size, float y, float width, float height, Color color, Transform parent = null)
    {
        var go = new GameObject("Label", typeof(RectTransform), typeof(Text));
        go.transform.SetParent(parent != null ? parent : root.transform, false);
        Rect(go, 0, y, width, height);
        var label = go.GetComponent<Text>(); label.font = font; label.text = text;
        label.material = depthUiMaterial;
        label.fontSize = size; label.color = color; label.alignment = TextAnchor.MiddleCenter;
        label.resizeTextForBestFit = true; label.resizeTextMinSize = Math.Min(18, size); label.resizeTextMaxSize = size;
        label.raycastTarget = false; label.horizontalOverflow = HorizontalWrapMode.Wrap;
        return label;
    }
    private Button Button(string text, float y, Action callback, bool primary = false, float x = 0, float width = 700, float height = 84)
    {
        var go = new GameObject(text, typeof(RectTransform), typeof(Image), typeof(Button));
        go.transform.SetParent(root.transform, false); Rect(go, x, y, width, height);
        var image = go.GetComponent<Image>(); image.color = primary ? mint : new Color(.14f, .25f, .27f);
        image.material = depthUiMaterial;
        var button = go.GetComponent<Button>(); button.targetGraphic = image;
        var colors = button.colors; colors.highlightedColor = new Color(.78f, 1f, .9f); colors.selectedColor = colors.highlightedColor;
        colors.pressedColor = new Color(.5f, .8f, .65f); button.colors = colors;
        Label(text, 29, 0, width - 28, height - 8, primary ? ink : Color.white, go.transform);
        button.onClick.AddListener(() => { if (!busy) callback(); }); actions.Add(button);
        return button;
    }
    private static void Rect(GameObject go, float x, float y, float width, float height)
    {
        var rect = go.GetComponent<RectTransform>(); rect.anchorMin = rect.anchorMax = new Vector2(.5f, .5f);
        rect.anchoredPosition = new Vector2(x, y); rect.sizeDelta = new Vector2(width, height);
    }
    private void Message(string text) { if (status != null) status.text = text; }
    private void Back() { Button("返回", -205, Home, false, 0, 240, 62); }
    private void Home()
    {
        if (busy) return;
        bool inside = Rooms != null && Rooms.IsInRoom;
        Panel(inside ? "房间操作" : "进入你的空间", "home");
        if (inside)
        {
            Label(Rooms.RoomName, 25, 218, 700, 40, muted);
            Button("继续布置", 120, HideMenu, true, -180, 330, 80);
            Button(FurnitureInteractionMode.Simple ? "简易操作 ✓" : "直接抓取 ✓",120, () => {
                if (FurnitureInteractionMode.Toggle()) Home();
                else Message("请先确认或取消家具操作，等待家具停稳后再切换");
            }, false, 180, 330, 80);
            Button("添加家具", 5, () => Catalog(1), false, -240, 220, 112);
            Button("保存布局", 5, Save, false, 0, 220, 112);
            Button("加载布局", 5, () => Layouts(0), false, 240, 220, 112);
            Button("操作说明", -110, Help, false, -180, 330, 64);
            Button("离开房间", -110, () => { Rooms.LeaveRoom(); Home(); }, false, 180, 330, 64);
            Button("切换房间", -200, () => RoomList(0), false, -180, 330, 62);
            Button("重新连接", -200, () => Join(Rooms.RoomId), false, 180, 330, 62);
        }
        else
        {
            Button(string.IsNullOrEmpty(RoomManager.GetToken()) ? "登录并开始" : "选择公共房间", 120,
                () => { if (string.IsNullOrEmpty(RoomManager.GetToken())) Login(); else RoomList(0); }, true);
            Button("示例房间", 10, () => { if (string.IsNullOrEmpty(RoomManager.GetToken())) Login(); else RoomList(0, true); });
            Button("服务器设置", -100, Settings, false, -180, 330, 70);
            Button("操作说明", -100, Help, false, 180, 330, 70);
            if (!string.IsNullOrEmpty(RoomManager.GetToken())) Button("退出登录", -205, () => { StartPageSession.SignOut(); Home(); }, false, 0, 240, 62);
        }
    }
    private void Help()
    {
        Panel("使用指南", "help");
        Label("默认简易操作：选中家具，用按钮平移或旋转。\n每次移动 10 厘米，旋转 15°；确认放置后同步。\n前后左右以当前视线朝向为准，取消恢复原位置。\n更多属性：重力、竖直、自动吸附和删除。\n\n房间菜单可切换直接抓取；操作中不能切换。\n直接抓取保留碰撞与惯性，松手停稳后同步。\n删除：属性面板二次确认，或抓住后长按右手 B。\n左手菜单键呼出主菜单。", 27, 50, 710, 360, Color.white);
        Back();
    }
    private InputField Input(string placeholder, float y, bool password = false, string value = "")
    {
        var go = new GameObject(placeholder, typeof(RectTransform), typeof(Image), typeof(InputField));
        go.transform.SetParent(root.transform, false); Rect(go, 0, y, 700, 65);
        go.GetComponent<Image>().color = new Color(.18f,.29f,.3f);
        var input = go.GetComponent<InputField>();
        input.textComponent = Label("", 27, 0, 660, 60, Color.white, go.transform);
        input.placeholder = Label(placeholder, 25, 0, 660, 60, muted, go.transform);
        input.contentType = password ? InputField.ContentType.Password : InputField.ContentType.Standard;
        input.text = value;
        var trigger = go.AddComponent<EventTrigger>();
        var selected = new EventTrigger.Entry { eventID = EventTriggerType.Select };
        selected.callback.AddListener(_ => KeyboardPanel(input));
        trigger.triggers.Add(selected);
        return input;
    }
    private GameObject keys;
    private bool upper;
    private void KeyboardPanel(InputField field)
    {
        if (keys != null) Destroy(keys);
        keys = new GameObject("VR Keyboard", typeof(RectTransform), typeof(Image)); keys.transform.SetParent(root.transform, false);
        Rect(keys, 0, -30, 770, 590);
        keys.GetComponent<Image>().color = new Color(.08f, .17f, .19f, 1f);
        var preview = Label(field.contentType == InputField.ContentType.Password ? new string('*', field.text.Length) : field.text, 26, 245, 700, 58, Color.white, keys.transform);
        Action updatePreview = () => { if (preview != null && field != null) preview.text = field.contentType == InputField.ContentType.Password ? new string('*', field.text.Length) : field.text; };
        // An in-panel overlay keeps keys within comfortable reach and blocks underlying controls.
        string[] rows = { "1234567890", "qwertyuiop", "asdfghjkl", "zxcvbnm@._-", ":/!#$%&*+=?" };
        for (int row = 0; row < rows.Length; row++)
            for (int col = 0; col < rows[row].Length; col++)
            {
                string key = rows[row][col].ToString();
                var b = Button(upper ? key.ToUpperInvariant() : key, 160 - row * 62, () => { if (field != null) field.text += upper ? key.ToUpperInvariant() : key; updatePreview(); }, false, -330 + col * 66, 60, 56);
                b.transform.SetParent(keys.transform, false);
            }
        var shift = Button("大小写", -180, () => { upper = !upper; KeyboardPanel(field); }, false, -260, 180, 58);
        shift.transform.SetParent(keys.transform, false);
        var erase = Button("删除", -180, () => { if (field != null && field.text.Length > 0) field.text = field.text.Substring(0, field.text.Length - 1); updatePreview(); }, false, -50, 180, 58);
        erase.transform.SetParent(keys.transform, false);
        var done = Button("完成", -180, () => { if (keys != null) { keys.SetActive(false); Destroy(keys); } }, true, 190, 240, 58);
        done.transform.SetParent(keys.transform, false);
    }
    private void Login()
    {
        Panel("登录账户", "login");
        var user = Input("用户名 / 邮箱", 140);
        var pass = Input("密码", 50, true);
        Button("登录", -65, () => Run(async token => {
            var result = await new StartPageApiService().LoginAsync(user.text.Trim(), pass.text, token);
            if (!result.IsSuccess) throw new Exception(result.Error);
            StartPageSession.Token = result.Value.token; StartPageSession.SaveUser(result.Value.user);
        }, () => RoomList(0)), true);
        Label("账户注册可在 Web 端完成", 23, -135, 700, 35, muted); Back();
    }
    private void Settings()
    {
        Panel("服务器设置", "settings");
        var address = Input("http://电脑IP:15005", 105, false, StartPageSession.ServerUrl);
        Label("一体机请填写运行后端的电脑 IP", 25, 20, 700, 45, muted);
        Button("保存并检查连接", -75, () => {
            if (!StartPageSession.TryNormalizeServerUrl(address.text, out var serverUrl)) { Message("请输入服务器地址，例如 http://192.168.1.10:15005"); return; }
            StartPageSession.ServerUrl = serverUrl; Rooms?.SetBackendUrl(serverUrl);
            Run(async token => { var result = await new StartPageApiService().HealthAsync(token); if (!result.IsSuccess) throw new Exception(result.Error); }, () => Message("服务器可达"));
        }, true); Back();
    }
    private void RoomList(int offset, bool examples = false)
    {
        Panel(examples ? "示例房间" : "公共房间", "rooms"); Back();
        Run(async token => {
            var response = await Get<StartPageRoomListResponse>("/api/rooms", token);
            var list = new List<StartPageRoom>(response.data ?? Array.Empty<StartPageRoom>());
            if (examples) list.RemoveAll(r => !r.scene_is_system && !r.is_system);
            // Preserve legacy records, but present usable rooms first.
            list.Sort((a,b) => string.IsNullOrWhiteSpace(a.scene_id).CompareTo(string.IsNullOrWhiteSpace(b.scene_id)));
            for (int i = offset; i < Math.Min(offset + 3, list.Count); i++) {
                var room = list[i];
                bool usable=!string.IsNullOrWhiteSpace(room.scene_id);
                var button=Button(room.name + (usable ? $"   ·   {room.online_count} 人在线" : "   ·   未绑定户型"), 150 - (i-offset)*105, () => Join(room.id));
                button.interactable=usable;
            }
            Pager(offset / 3, list.Count, p => RoomList(p * 3, examples));
            Message(list.Count == 0 ? "暂无房间，请在 Web 端使用示例户型创建" : "选择房间即可加入 · 灰色房间未绑定户型\n可在 Web 端使用示例户型创建新房间");
        });
    }
    private void Join(string id)
    {
        Run(async token => {
            var manager=Rooms;
            if(manager==null)throw new Exception("房间服务尚未初始化");
            manager.OnLoadProgress += Message;
            try {
                if (!await manager.JoinRoom(id)) throw new Exception(manager.LastError ?? "房间加载或联机失败，请重试");
            } finally { if(manager!=null) manager.OnLoadProgress -= Message; }
        }, () => { Home(); Message("已进入房间 · 选择“继续布置”查看户型\n左手菜单键 / M 可随时返回操作面板"); }, "正在加载房间，请稍候…");
    }
    private void Save()
    {
        Run(async token => {
            if (!Ready()) throw new Exception("请先连接共享房间");
            var service = FindObjectOfType<LayoutSaveLoadService>();
            if (service == null || !await service.SaveLayout(Rooms.RoomId, "布局 " + DateTime.Now.ToString("MM-dd HH:mm:ss"))) throw new Exception("保存失败，请重试");
        }, () => Message("布局已保存，可在 Web 和 VR 中加载"));
    }
    private void Layouts(int offset)
    {
        Panel("加载布局", "layouts"); Back();
        Run(async token => {
            if (!Ready()) throw new Exception("请先连接共享房间");
            var response = await Get<LayoutSaveLoadService.LayoutListResponse>("/api/rooms/" + Rooms.RoomId + "/layouts", token);
            var list = response.data ?? Array.Empty<LayoutSaveLoadService.LayoutListItem>();
            for (int i = offset; i < Math.Min(offset+3, list.Length); i++) {
                var item = list[i]; Button(item.name, 150 - (i-offset)*105, () => ConfirmLayout(item));
            }
            Pager(offset/3, list.Length, p => Layouts(p*3)); Message(list.Length == 0 ? "暂无布局，返回房间后点击保存布局" : "请选择要加载的方案");
        });
    }
    private void ConfirmLayout(LayoutSaveLoadService.LayoutListItem item)
    {
        Panel("替换当前布局？", "confirm");
        Label(item.name + "\n\n将替换房间里所有人的共享家具。\n未保存的修改不会保留。", 29, 100, 700, 240, Color.white);
        Button("确认加载", -80, () => Run(async token => {
            if (!Ready()) throw new Exception("联机连接已断开");
            var service = FindObjectOfType<LayoutSaveLoadService>();
            if (service == null || !await service.LoadLayout(item.id)) throw new Exception("加载失败");
        }, () => { Home(); Message("共享布局已更新"); }), true);
        Button("返回", -205, () => Layouts(0), false, 0, 240, 62);
    }
    private void Catalog(int number)
    {
        Panel("添加家具", "catalog");
        Button("返回", -345, Home, false, -235, 210, 62);
        if (!Ready()) { Message("请先连接共享房间"); return; }
        var assets = Resources.Load<FurnitureCatalogAssets>("SmartLayout/FurnitureCatalog");
        if (assets == null || assets.browserPrefab == null) { Message("原家具浏览器资源缺失，请检查 FurnitureCatalog 配置"); return; }
        catalogPanel = Instantiate(assets.browserPrefab, root.transform, false);
        catalogPanel.name = "Original furniture browser";
        Rect(catalogPanel, 0, 30, 380, 320);
        catalogPanel.transform.localScale = Vector3.one * 1.45f;
        if (catalogFont == null) catalogFont = TMPro.TMP_FontAsset.CreateFontAsset(font);
        var browser = catalogPanel.GetComponentInChildren<InfiniteCrollView>(true);
        var input = catalogPanel.GetComponentInChildren<TMPro.TMP_InputField>(true);
        if (browser == null || input == null) { Message("家具浏览器缺少滚动列表或搜索框"); return; }
        // Reuse the original cards/scroll/search; delegate spawning to the unified room workflow.
        browser.FurnitureSelected = Spawn;
        browser.enableDragMode = false;
        var search = catalogPanel.GetComponent<FurnitureSearchController>();
        if (search == null) search = catalogPanel.AddComponent<FurnitureSearchController>();
        search.inputField = input; search.furnitureScrollView = browser;
        search.StatusChanged += Message;
        if (input.placeholder is TMPro.TMP_Text placeholder) placeholder.text = "搜索名称 / 分类";
        input.onSelect.AddListener(_ => CatalogKeyboard(input, search));
        var legacyAction = catalogPanel.transform.Find("panelButton");
        if (legacyAction != null)
        {
            var retry = legacyAction.GetComponent<Button>();
            retry.onClick = new Button.ButtonClickedEvent(); retry.onClick.AddListener(search.Reload);
            var label = legacyAction.GetComponentInChildren<Text>();
            if (label != null) { label.font = font; label.text = "刷新"; label.raycastTarget = false; }
        }
        foreach (var graphic in catalogPanel.GetComponentsInChildren<Graphic>(true))
        {
            if (!(graphic is TMPro.TMP_Text)) graphic.material = depthUiMaterial;
            else
            {
                var text = (TMPro.TMP_Text)graphic;
                text.font = catalogFont;
                text.isOverlay = false;
                if (text.text == "menu")
                {
                    text.text = "家具目录";
                    text.enableAutoSizing = true;
                    text.fontSizeMin = 18;
                    text.fontSizeMax = 32;
                    text.enableWordWrapping = false;
                }
            }
        }
        var scroll = browser.GetComponent<ScrollRect>();
        Button("向上滚动", -345, () => scroll.verticalNormalizedPosition = Mathf.Clamp01(scroll.verticalNormalizedPosition + .2f), false, 0, 210, 62);
        Button("向下滚动", -345, () => scroll.verticalNormalizedPosition = Mathf.Clamp01(scroll.verticalNormalizedPosition - .2f), false, 235, 210, 62);
        Message("拖动列表或滚动条浏览图片 · 点选添加到共享房间");
    }
    private void CatalogKeyboard(TMPro.TMP_InputField target, FurnitureSearchController search)
    {
        // The existing in-VR keyboard edits an invisible legacy field, then commits to TMP.
        if (catalogSearchProxy == null)
        {
            catalogSearchProxy = Input("搜索家具", 0, false, target.text);
            catalogSearchProxy.gameObject.SetActive(false);
            catalogSearchProxy.onValueChanged.AddListener(value => {
                if (target != null && search != null) {
                    target.SetTextWithoutNotify(value); search.OnInputfieldEnd(value);
                }
            });
        }
        catalogSearchProxy.SetTextWithoutNotify(target.text);
        // Keep the field under the page, not the keyboard: Shift rebuilds the keyboard.
        KeyboardPanel(catalogSearchProxy);
    }
    private void Spawn(FurnitureData item)
    {
        Run(async token => {
            if (!Ready()) throw new Exception("联机连接已断开");
            var loader = ObjLoaderManager.Singleton;
            if (loader == null || !loader.HasActiveRoomBounds) throw new Exception("请等待户型加载完成");
            var forward = headTransform != null ? Vector3.ProjectOnPlane(headTransform.forward, Vector3.up).normalized : Vector3.forward;
            var position = headTransform != null ? headTransform.position + forward * 1.5f : loader.ActiveRoomBounds.center;
            var rotation = forward.sqrMagnitude > .01f ? Quaternion.LookRotation(forward) : Quaternion.identity;
            position = loader.ConstrainFurniturePosition(position, Vector3.one, rotation.eulerAngles.y);
            await loader.LoadModelRemote(Rooms.BackendUrl, item.model_id, position, rotation, Vector3.one);
        }, () => Message("家具已添加，收起菜单即可布置"), "正在下载家具…");
    }
    private bool Ready()
    {
        var network = FindObjectOfType<NetworkManager>();
        return Rooms != null && Rooms.IsInRoom && network != null && network.IsConnected && !string.IsNullOrEmpty(network.CurrentClientId);
    }
    private void Pager(int index, int count, Action<int> change)
    {
        index=Math.Max(0,index);
        var prev = Button("上一页", -140, () => change(index-1), false, -245, 210, 60); prev.interactable = index > 0;
        Label($"{index+1} / {Math.Max(1,(count+2)/3)}", 24, -140, 190, 45, muted);
        var next = Button("下一页", -140, () => change(index+1), false, 245, 210, 60); next.interactable = (index+1)*3 < count;
    }
    private async UniTask<T> Get<T>(string path, CancellationToken token)
    {
        using var request = UnityWebRequest.Get(StartPageSession.ServerUrl + path);
        request.SetRequestHeader("Authorization", "Bearer " + RoomManager.GetToken()); request.timeout = 20;
        try { await request.SendWebRequest().WithCancellation(token); }
        catch (Exception) when (request.responseCode == 401) { StartPageSession.SignOut(); throw new Exception("登录已过期，请返回重新登录"); }
        catch (Exception) when (request.responseCode == 503) { throw new Exception("校园家具服务暂不可达，请检查校园网连接后重试"); }
        return JsonUtility.FromJson<T>(request.downloadHandler.text);
    }
    private void Run(Func<CancellationToken, UniTask> operation, Action success = null, string message = "正在处理…")
    { Execute(operation, success, message).Forget(); }
    private async UniTask Execute(Func<CancellationToken, UniTask> operation, Action success, string message)
    {
        if (busy || viewLifetime == null) return;
        busy = true; int version = revision; var token = viewLifetime.Token;
        // Restore only buttons disabled by this operation. Newly rendered paging
        // boundaries and unavailable rooms must retain their own disabled state.
        var temporarilyDisabled=new List<Button>();
        foreach(var button in actions) if(button!=null && button.interactable)
        { temporarilyDisabled.Add(button); button.interactable=false; }
        Message(message);
        try {
            await operation(token);
            if (this == null || token.IsCancellationRequested || revision != version) return;
            busy = false; success?.Invoke();
        }
        catch (OperationCanceledException) { }
        catch (Exception exception) {
            if (this != null && revision == version) {
                Message(exception.Message);
                // A failed list request has only its Back button. Let users retry
                // locally after reconnecting, without navigating out and back in.
                if(actions.Count==1) {
                    if(page=="catalog") Button("重试家具目录",-140,()=>Catalog(1));
                    else if(page=="layouts") Button("重试布局列表",-140,()=>Layouts(0));
                    else if(page=="rooms") Button("刷新房间列表",-140,()=>RoomList(0));
                }
            }
        }
        finally { if (this != null) { busy = false; foreach(var button in temporarilyDisabled)if(button!=null)button.interactable=true; } }
    }
}
