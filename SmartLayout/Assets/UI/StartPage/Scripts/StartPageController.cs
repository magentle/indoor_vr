using System;
using System.Collections.Generic;
using System.Threading;
using Cysharp.Threading.Tasks;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.SceneManagement;
using UnityEngine.UIElements;
using UnitySceneManager = UnityEngine.SceneManagement.SceneManager;

[RequireComponent(typeof(UIDocument))]
public sealed class StartPageController : MonoBehaviour
{
    private readonly StartPageViewModel viewModel = new StartPageViewModel();
    private readonly StartPageApiService api = new StartPageApiService();
    private readonly List<StartPageRoom> roomItems = new List<StartPageRoom>();

    private CancellationTokenSource lifetime;
    private VisualElement root;
    private Button connectionButton;
    private Label currentUserLabel;
    private Button accountButton;
    private Button settingsButton;
    private Button primaryEnterButton;
    private Button heroRefreshButton;
    private VisualElement xrStatusDot;
    private Label xrStatusLabel;
    private Button collaborationCard;
    private Button vrCard;
    private Button uploadCard;
    private Button furnitureCard;
    private VisualElement roomSection;
    private Label roomSummaryLabel;
    private Button refreshRoomsButton;
    private VisualElement roomLockedState;
    private VisualElement roomEmptyState;
    private ListView roomList;
    private Label selectedRoomLabel;
    private Label selectedSceneLabel;
    private Button enterSelectedRoomButton;
    private Button panelLoginButton;
    private Label serverAddressLabel;

    private VisualElement authOverlay;
    private VisualElement loginForm;
    private VisualElement registerForm;
    private TextField loginIdentifierField;
    private TextField loginPasswordField;
    private TextField registerUsernameField;
    private TextField registerEmailField;
    private TextField registerPasswordField;
    private Label loginErrorLabel;
    private Label registerErrorLabel;
    private Button authCloseButton;
    private Button loginSubmitButton;
    private Button registerSubmitButton;
    private Button showRegisterButton;
    private Button showLoginButton;

    private VisualElement settingsOverlay;
    private TextField serverUrlField;
    private Button settingsCloseButton;
    private Button saveSettingsButton;

    private VisualElement messageOverlay;
    private Label messageTitleLabel;
    private Label messageBodyLabel;
    private Button messageCloseButton;
    private VisualElement loadingOverlay;
    private Label loadingLabel;
    private Label toastLabel;
    private IVisualElementScheduledItem toastHideTask;

    private void OnEnable()
    {
        lifetime = new CancellationTokenSource();
        root = GetComponent<UIDocument>().rootVisualElement;
        QueryElements();
        ConfigureRoomList();
        RegisterCallbacks();
        viewModel.Changed += Render;
        viewModel.SetUser(StartPageSession.LoadUser());
        Render();
        InitializeAsync().Forget();
    }

    private void OnDisable()
    {
        if (lifetime != null)
        {
            lifetime.Cancel();
            lifetime.Dispose();
            lifetime = null;
        }

        if (viewModel != null) viewModel.Changed -= Render;
        toastHideTask?.Pause();
        UnregisterCallbacks();
    }

    private void QueryElements()
    {
        connectionButton = Require<Button>("ConnectionButton");
        currentUserLabel = Require<Label>("CurrentUserLabel");
        accountButton = Require<Button>("AccountButton");
        settingsButton = Require<Button>("SettingsButton");
        primaryEnterButton = Require<Button>("PrimaryEnterButton");
        heroRefreshButton = Require<Button>("HeroRefreshButton");
        xrStatusDot = Require<VisualElement>("XrStatusDot");
        xrStatusLabel = Require<Label>("XrStatusLabel");
        collaborationCard = Require<Button>("CollaborationCard");
        vrCard = Require<Button>("VrCard");
        uploadCard = Require<Button>("UploadCard");
        furnitureCard = Require<Button>("FurnitureCard");
        roomSection = Require<VisualElement>("RoomSection");
        roomSummaryLabel = Require<Label>("RoomSummaryLabel");
        refreshRoomsButton = Require<Button>("RefreshRoomsButton");
        roomLockedState = Require<VisualElement>("RoomLockedState");
        roomEmptyState = Require<VisualElement>("RoomEmptyState");
        roomList = Require<ListView>("RoomList");
        selectedRoomLabel = Require<Label>("SelectedRoomLabel");
        selectedSceneLabel = Require<Label>("SelectedSceneLabel");
        enterSelectedRoomButton = Require<Button>("EnterSelectedRoomButton");
        panelLoginButton = Require<Button>("PanelLoginButton");
        serverAddressLabel = Require<Label>("ServerAddressLabel");

        authOverlay = Require<VisualElement>("AuthOverlay");
        loginForm = Require<VisualElement>("LoginForm");
        registerForm = Require<VisualElement>("RegisterForm");
        loginIdentifierField = Require<TextField>("LoginIdentifierField");
        loginPasswordField = Require<TextField>("LoginPasswordField");
        registerUsernameField = Require<TextField>("RegisterUsernameField");
        registerEmailField = Require<TextField>("RegisterEmailField");
        registerPasswordField = Require<TextField>("RegisterPasswordField");
        loginErrorLabel = Require<Label>("LoginErrorLabel");
        registerErrorLabel = Require<Label>("RegisterErrorLabel");
        authCloseButton = Require<Button>("AuthCloseButton");
        loginSubmitButton = Require<Button>("LoginSubmitButton");
        registerSubmitButton = Require<Button>("RegisterSubmitButton");
        showRegisterButton = Require<Button>("ShowRegisterButton");
        showLoginButton = Require<Button>("ShowLoginButton");

        settingsOverlay = Require<VisualElement>("SettingsOverlay");
        serverUrlField = Require<TextField>("ServerUrlField");
        settingsCloseButton = Require<Button>("SettingsCloseButton");
        saveSettingsButton = Require<Button>("SaveSettingsButton");

        messageOverlay = Require<VisualElement>("MessageOverlay");
        messageTitleLabel = Require<Label>("MessageTitleLabel");
        messageBodyLabel = Require<Label>("MessageBodyLabel");
        messageCloseButton = Require<Button>("MessageCloseButton");
        loadingOverlay = Require<VisualElement>("LoadingOverlay");
        loadingLabel = Require<Label>("LoadingLabel");
        toastLabel = Require<Label>("ToastLabel");
    }

    private T Require<T>(string name) where T : VisualElement
    {
        var element = root.Q<T>(name);
        if (element == null) throw new InvalidOperationException($"StartPage.uxml 缺少 {name}");
        return element;
    }

    private void ConfigureRoomList()
    {
        roomList.itemsSource = roomItems;
        roomList.makeItem = MakeRoomRow;
        roomList.bindItem = BindRoomRow;
    }

    private VisualElement MakeRoomRow()
    {
        var button = new Button { name = "RoomRowButton" };
        button.AddToClassList("room-row");
        var title = new Label { name = "RoomName" };
        title.AddToClassList("room-name");
        var meta = new Label { name = "RoomMeta" };
        meta.AddToClassList("room-meta");
        button.Add(title);
        button.Add(meta);
        button.clicked += () => OnRoomItemClicked(button);
        return button;
    }

    private void BindRoomRow(VisualElement element, int index)
    {
        if (index < 0 || index >= roomItems.Count) return;
        var room = roomItems[index];
        element.userData = room;
        element.Q<Label>("RoomName").text = string.IsNullOrWhiteSpace(room.name) ? "未命名房间" : room.name;
        var sceneName = string.IsNullOrWhiteSpace(room.scene_name) ? "未命名场景" : room.scene_name;
        element.Q<Label>("RoomMeta").text = $"{sceneName}    ·    {room.online_count} 人在线";
        element.EnableInClassList("room-row-selected", viewModel.SelectedRoom?.id == room.id);
    }

    private void RegisterCallbacks()
    {
        connectionButton.clicked += OnConnectionClicked;
        accountButton.clicked += OnAccountClicked;
        settingsButton.clicked += OpenSettings;
        primaryEnterButton.clicked += FocusRooms;
        heroRefreshButton.clicked += OnRefreshClicked;
        collaborationCard.clicked += FocusRooms;
        vrCard.clicked += OnVrCardClicked;
        uploadCard.clicked += OnUploadCardClicked;
        furnitureCard.clicked += OnFurnitureCardClicked;
        refreshRoomsButton.clicked += OnRefreshClicked;
        enterSelectedRoomButton.clicked += OnEnterSelectedRoomClicked;
        panelLoginButton.clicked += OpenLogin;
        authCloseButton.clicked += CloseAuth;
        loginSubmitButton.clicked += OnLoginClicked;
        registerSubmitButton.clicked += OnRegisterClicked;
        showRegisterButton.clicked += ShowRegister;
        showLoginButton.clicked += ShowLogin;
        settingsCloseButton.clicked += CloseSettings;
        saveSettingsButton.clicked += OnSaveSettingsClicked;
        messageCloseButton.clicked += CloseMessage;
    }

    private void UnregisterCallbacks()
    {
        if (connectionButton == null) return;
        connectionButton.clicked -= OnConnectionClicked;
        accountButton.clicked -= OnAccountClicked;
        settingsButton.clicked -= OpenSettings;
        primaryEnterButton.clicked -= FocusRooms;
        heroRefreshButton.clicked -= OnRefreshClicked;
        collaborationCard.clicked -= FocusRooms;
        vrCard.clicked -= OnVrCardClicked;
        uploadCard.clicked -= OnUploadCardClicked;
        furnitureCard.clicked -= OnFurnitureCardClicked;
        refreshRoomsButton.clicked -= OnRefreshClicked;
        enterSelectedRoomButton.clicked -= OnEnterSelectedRoomClicked;
        panelLoginButton.clicked -= OpenLogin;
        authCloseButton.clicked -= CloseAuth;
        loginSubmitButton.clicked -= OnLoginClicked;
        registerSubmitButton.clicked -= OnRegisterClicked;
        showRegisterButton.clicked -= ShowRegister;
        showLoginButton.clicked -= ShowLogin;
        settingsCloseButton.clicked -= CloseSettings;
        saveSettingsButton.clicked -= OnSaveSettingsClicked;
        messageCloseButton.clicked -= CloseMessage;
    }

    private async UniTaskVoid InitializeAsync()
    {
        if (!viewModel.TryBeginOperation("正在检查服务器…")) return;
        var health = await api.HealthAsync(lifetime.Token);
        if (lifetime == null || lifetime.IsCancellationRequested) return;

        if (!health.IsSuccess)
        {
            viewModel.SetConnection(false, health.Error);
            viewModel.EndOperation();
            if (!viewModel.IsAuthenticated) OpenLogin();
            ShowToast(health.Error);
            ShowReturnErrorIfAny();
            return;
        }

        viewModel.SetConnection(true, "服务器在线");
        if (string.IsNullOrWhiteSpace(StartPageSession.Token))
        {
            viewModel.SetUser(null);
            viewModel.EndOperation();
            OpenLogin();
            ShowReturnErrorIfAny();
            return;
        }

        var me = await api.MeAsync(lifetime.Token);
        if (lifetime == null || lifetime.IsCancellationRequested) return;
        if (!me.IsSuccess)
        {
            if (me.IsUnauthorized)
            {
                StartPageSession.SignOut();
                viewModel.SetUser(null);
                OpenLogin();
            }
            else ShowToast(me.Error);
            viewModel.EndOperation();
            return;
        }

        StartPageSession.SaveUser(me.Value.user);
        viewModel.SetUser(me.Value.user);
        viewModel.EndOperation();
        await RefreshRoomsAsync();
        ShowReturnErrorIfAny();
    }

    private async UniTask RefreshRoomsAsync()
    {
        if (!viewModel.IsAuthenticated)
        {
            OpenLogin();
            return;
        }
        if (!viewModel.TryBeginOperation("正在载入公共房间…")) return;

        var result = await api.RoomsAsync(lifetime.Token);
        if (lifetime == null || lifetime.IsCancellationRequested) return;
        if (result.IsSuccess)
        {
            viewModel.SetConnection(true, "服务器在线");
            viewModel.SetRooms(result.Value.data ?? Array.Empty<StartPageRoom>());
            SyncRoomItems();
        }
        else if (result.IsUnauthorized)
        {
            StartPageSession.SignOut();
            viewModel.SetUser(null);
            viewModel.SetRooms(Array.Empty<StartPageRoom>());
            SyncRoomItems();
            OpenLogin();
            ShowToast("登录已过期，请重新登录");
        }
        else
        {
            viewModel.SetConnection(false, result.Error);
            ShowToast(result.Error);
        }
        viewModel.EndOperation();
    }

    private async UniTaskVoid LoginAsync()
    {
        HideFormErrors();
        var identifier = loginIdentifierField.value?.Trim();
        var password = loginPasswordField.value;
        if (string.IsNullOrWhiteSpace(identifier) || string.IsNullOrEmpty(password))
        {
            ShowFormError(loginErrorLabel, "请输入用户名/邮箱和密码");
            return;
        }
        if (!viewModel.TryBeginOperation("正在登录…")) return;

        var result = await api.LoginAsync(identifier, password, lifetime.Token);
        if (lifetime == null || lifetime.IsCancellationRequested) return;
        if (!result.IsSuccess)
        {
            viewModel.EndOperation();
            ShowFormError(loginErrorLabel, TranslateAuthError(result.Error));
            return;
        }

        ApplyAuthentication(result.Value);
        CloseAuth();
        viewModel.EndOperation();
        await RefreshRoomsAsync();
        ShowToast("登录成功，公共房间已载入");
    }

    private async UniTaskVoid RegisterAsync()
    {
        HideFormErrors();
        var username = registerUsernameField.value?.Trim();
        var email = registerEmailField.value?.Trim();
        var password = registerPasswordField.value;
        if (string.IsNullOrWhiteSpace(username) || string.IsNullOrWhiteSpace(email) || string.IsNullOrEmpty(password))
        {
            ShowFormError(registerErrorLabel, "请完整填写用户名、邮箱和密码");
            return;
        }
        if (!email.Contains("@"))
        {
            ShowFormError(registerErrorLabel, "请输入有效邮箱地址");
            return;
        }
        if (password.Length < 6)
        {
            ShowFormError(registerErrorLabel, "密码至少需要 6 位");
            return;
        }
        if (!viewModel.TryBeginOperation("正在创建账户…")) return;

        var result = await api.RegisterAsync(username, email, password, lifetime.Token);
        if (lifetime == null || lifetime.IsCancellationRequested) return;
        if (!result.IsSuccess)
        {
            viewModel.EndOperation();
            ShowFormError(registerErrorLabel, TranslateAuthError(result.Error));
            return;
        }

        ApplyAuthentication(result.Value);
        CloseAuth();
        viewModel.EndOperation();
        await RefreshRoomsAsync();
        ShowToast("注册成功，已自动登录");
    }

    private void ApplyAuthentication(StartPageAuthResponse response)
    {
        StartPageSession.Token = response.token;
        StartPageSession.SaveUser(response.user);
        viewModel.SetConnection(true, "服务器在线");
        viewModel.SetUser(response.user);
        loginPasswordField.value = string.Empty;
        registerPasswordField.value = string.Empty;
    }

    private void Render()
    {
        if (root == null) return;
        var authenticated = viewModel.IsAuthenticated;
        connectionButton.text = viewModel.IsOnline ? "● 服务器在线" : "● 连接异常";
        connectionButton.EnableInClassList("status-online", viewModel.IsOnline);
        connectionButton.EnableInClassList("status-offline", !viewModel.IsOnline);
        currentUserLabel.text = authenticated ? viewModel.User.username : "访客";
        accountButton.text = authenticated ? "退出" : "登录";
        serverAddressLabel.text = "SERVER  " + StartPageSession.ServerUrl;

        roomLockedState.EnableInClassList("hidden", authenticated);
        var hasRooms = authenticated && roomItems.Count > 0;
        roomEmptyState.EnableInClassList("hidden", !authenticated || hasRooms);
        roomList.EnableInClassList("hidden", !hasRooms);
        roomSummaryLabel.text = !authenticated
            ? "登录后载入房间"
            : $"{roomItems.Count} 个房间  ·  {TotalOnlineUsers()} 人在线";

        var selected = viewModel.SelectedRoom;
        selectedRoomLabel.text = selected == null ? "尚未选择房间" : selected.name;
        selectedSceneLabel.text = selected == null
            ? "选择上方房间后进入 VR 场景"
            : $"场景：{(string.IsNullOrWhiteSpace(selected.scene_name) ? selected.scene_id : selected.scene_name)}  ·  {selected.online_count} 人在线";
        enterSelectedRoomButton.SetEnabled(authenticated && selected != null && !viewModel.IsBusy);
        refreshRoomsButton.SetEnabled(authenticated && !viewModel.IsBusy);
        heroRefreshButton.SetEnabled(authenticated && !viewModel.IsBusy);

        loadingOverlay.EnableInClassList("hidden", !viewModel.IsBusy);
        loadingLabel.text = string.IsNullOrWhiteSpace(viewModel.StatusMessage) ? "正在处理…" : viewModel.StatusMessage;
    }

    private int TotalOnlineUsers()
    {
        var total = 0;
        foreach (var room in roomItems) total += Math.Max(0, room.online_count);
        return total;
    }

    private void SyncRoomItems()
    {
        roomItems.Clear();
        roomItems.AddRange(viewModel.Rooms);
        roomList.Rebuild();
        Render();
    }

    private void OnRoomItemClicked(VisualElement element)
    {
        if (!(element.userData is StartPageRoom room)) return;
        viewModel.SelectRoom(room.id);
        roomList.RefreshItems();
    }

    private void FocusRooms()
    {
        if (!viewModel.IsAuthenticated)
        {
            OpenLogin();
            return;
        }
        roomSection.Focus();
        ShowToast("请选择右侧公共房间");
    }

    private void OnVrCardClicked()
    {
        if (viewModel.IsBusy) return;
        if (!Application.CanStreamedLevelBeLoaded(StartPageSession.WorkSceneName))
        {
            ShowMessage("工作场景不可用", "请将 Empty Platform 加入构建场景。");
            return;
        }
        UnitySceneManager.LoadSceneAsync(StartPageSession.WorkSceneName, LoadSceneMode.Single);
    }

    private void OnUploadCardClicked()
    {
        ShowMessage("扫描户型上传", "第一版开始页保留此功能入口。扫描模型上传、转换状态与固定示例户型选择继续在 Web Planner 中完成，进入房间后 Unity 会加载相同场景。");
    }

    private void OnFurnitureCardClicked()
    {
        ShowMessage("家具布局生成", "家具统一从服务器家具库获取。第一版开始页提供说明入口；家具生成、Web 同步以及 VR 内移动/旋转继续复用现有房间流程。");
    }

    private void OnEnterSelectedRoomClicked()
    {
        var room = viewModel.SelectedRoom;
        if (room == null)
        {
            ShowToast("请先选择一个公共房间");
            return;
        }
        if (!Application.CanStreamedLevelBeLoaded(StartPageSession.WorkSceneName))
        {
            ShowMessage("场景未加入构建", $"找不到 {StartPageSession.WorkSceneName}。请运行 Tools/SmartLayout/Rebuild Start Page 后重试。");
            return;
        }
        if (!viewModel.TryBeginOperation("正在进入 " + room.name + "…")) return;
        StartPageSession.PrepareRoom(room);
        UnitySceneManager.LoadSceneAsync(StartPageSession.WorkSceneName, LoadSceneMode.Single);
    }

    private void OnConnectionClicked()
    {
        InitializeAsync().Forget();
    }

    private void OnRefreshClicked()
    {
        RefreshRoomsAsync().Forget();
    }

    private void OnAccountClicked()
    {
        if (!viewModel.IsAuthenticated)
        {
            OpenLogin();
            return;
        }
        StartPageSession.SignOut();
        viewModel.SetUser(null);
        viewModel.SetRooms(Array.Empty<StartPageRoom>());
        SyncRoomItems();
        OpenLogin();
        ShowToast("已退出当前账户");
    }

    private void OpenLogin()
    {
        ShowLogin();
        authOverlay.RemoveFromClassList("hidden");
        loginIdentifierField.Focus();
    }

    private void CloseAuth()
    {
        authOverlay.AddToClassList("hidden");
        HideFormErrors();
    }

    private void ShowLogin()
    {
        loginForm.RemoveFromClassList("hidden");
        registerForm.AddToClassList("hidden");
        HideFormErrors();
    }

    private void ShowRegister()
    {
        loginForm.AddToClassList("hidden");
        registerForm.RemoveFromClassList("hidden");
        HideFormErrors();
        registerUsernameField.Focus();
    }

    private void OnLoginClicked()
    {
        LoginAsync().Forget();
    }

    private void OnRegisterClicked()
    {
        RegisterAsync().Forget();
    }

    private void OpenSettings()
    {
        serverUrlField.value = StartPageSession.ServerUrl;
        settingsOverlay.RemoveFromClassList("hidden");
        serverUrlField.Focus();
    }

    private void CloseSettings()
    {
        settingsOverlay.AddToClassList("hidden");
    }

    private void OnSaveSettingsClicked()
    {
        if (!StartPageSession.TryNormalizeServerUrl(serverUrlField.value, out var serverUrl))
        {
            ShowToast("请输入服务器地址，例如 http://192.168.1.10:15005");
            return;
        }
        StartPageSession.ServerUrl = serverUrl;
        CloseSettings();
        InitializeAsync().Forget();
    }

    private void ShowMessage(string title, string body)
    {
        messageTitleLabel.text = title;
        messageBodyLabel.text = body;
        messageOverlay.RemoveFromClassList("hidden");
    }

    private void CloseMessage()
    {
        messageOverlay.AddToClassList("hidden");
    }

    private void ShowToast(string message)
    {
        if (string.IsNullOrWhiteSpace(message)) return;
        toastHideTask?.Pause();
        toastLabel.text = message;
        toastLabel.RemoveFromClassList("hidden");
        toastHideTask = toastLabel.schedule.Execute(() => toastLabel.AddToClassList("hidden")).StartingIn(3500);
    }

    private void ShowReturnErrorIfAny()
    {
        var error = StartPageSession.ConsumeReturnError();
        if (!string.IsNullOrWhiteSpace(error)) ShowMessage("进入房间失败", error);
    }

    private void HideFormErrors()
    {
        loginErrorLabel?.AddToClassList("hidden");
        registerErrorLabel?.AddToClassList("hidden");
    }

    private static void ShowFormError(Label label, string message)
    {
        label.text = message;
        label.RemoveFromClassList("hidden");
    }

    private static string TranslateAuthError(string error)
    {
        if (string.IsNullOrWhiteSpace(error)) return "认证失败";
        if (error.IndexOf("Invalid identifier", StringComparison.OrdinalIgnoreCase) >= 0)
            return "用户名、邮箱或密码不正确";
        if (error.IndexOf("Username already", StringComparison.OrdinalIgnoreCase) >= 0)
            return "用户名已被使用";
        if (error.IndexOf("Email already", StringComparison.OrdinalIgnoreCase) >= 0)
            return "邮箱已被注册";
        return error;
    }

    private void Update()
    {
        if (Keyboard.current != null && Keyboard.current.escapeKey.wasPressedThisFrame)
        {
            if (!messageOverlay.ClassListContains("hidden")) CloseMessage();
            else if (!settingsOverlay.ClassListContains("hidden")) CloseSettings();
            else if (!authOverlay.ClassListContains("hidden")) CloseAuth();
        }
    }
}
