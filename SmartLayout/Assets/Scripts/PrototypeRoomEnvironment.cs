using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.XR.Interaction.Toolkit.UI;
using Unity.XR.CoreUtils;
using UnityEngine.Rendering;

/// <summary>Prepares the existing work scene without touching HMD tracking.</summary>
public sealed class PrototypeRoomEnvironment : MonoBehaviour
{
    private RoomManager rooms;
    private Renderer floor;
    private bool floorWasEnabled;
    private Vector3 originalPosition;
    private Quaternion originalRotation;
    private XROrigin rig;
    private GameObject welcomeLobby;
    private Camera roomCamera;
    private CameraClearFlags lobbyClearFlags;
    private Color lobbyBackground;
    private GameObject loadingRoom;
    private Material loadingMaterial;
    private GameObject hotelRoomFillLight;
    private float previousShadowDistance;
    private bool shadowBudgetApplied;
    private static readonly Color NeutralBackground = new Color(.19f, .20f, .22f);

    public static void ConfigureWorkspaceLighting()
    {
        // Runtime rooms have no whole-house lightmaps. Keep indoor light neutral
        // while using the supplied daytime cubemap for windows and reflections.
        RenderSettings.fog = false;
        var sky = Resources.Load<Material>("SkySeries Freebie/CasualDay");
        RenderSettings.skybox = sky;
        RenderSettings.ambientMode = AmbientMode.Trilight;
        RenderSettings.ambientSkyColor = new Color(.16f, .18f, .22f);
        RenderSettings.ambientEquatorColor = new Color(.09f, .10f, .12f);
        RenderSettings.ambientGroundColor = new Color(.05f, .045f, .04f);
        var ambient = new SphericalHarmonicsL2();
        ambient.AddAmbientLight(new Color(.08f, .09f, .11f));
        ambient.AddDirectionalLight(Vector3.up, new Color(.72f, .79f, .90f), .1f);
        RenderSettings.ambientProbe = ambient;
        var reflection = sky != null && sky.HasProperty("_Tex") ? sky.GetTexture("_Tex") as Cubemap : null;
        RenderSettings.defaultReflectionMode = reflection != null ? DefaultReflectionMode.Custom : DefaultReflectionMode.Skybox;
        RenderSettings.customReflection = reflection;
        RenderSettings.reflectionIntensity = .6f;
        var key = GameObject.Find("Workspace soft light");
        if (key == null) key = new GameObject("Workspace soft light", typeof(Light));
        var light = key.GetComponent<Light>();
        light.type = LightType.Directional; light.color = new Color(1f, .98f, .95f);
        light.intensity = 1.05f; light.shadows = LightShadows.Soft; light.shadowStrength = .6f;
        light.shadowBias = .03f; light.shadowNormalBias = .2f;
        key.transform.rotation = Quaternion.Euler(50f, -25f, 0f);
        RenderSettings.sun = light;
    }
    private void Start()
    {
        rooms = RoomManager.Instance;
        welcomeLobby = GameObject.Find("SmartLayout Welcome Lobby");
        rig = FindObjectOfType<XROrigin>();
        if (rig != null) { originalPosition = rig.transform.position; originalRotation = rig.transform.rotation; }
        if(rig!=null && UnityEngine.SceneManagement.SceneManager.GetActiveScene().name==RoomSceneFlow.Lobby)
        {
            // Compensate physical tracking offset once, not on every frame.
            rig.MatchOriginUpCameraForward(Vector3.up,originalRotation*Vector3.forward);
            rig.MoveCameraToWorldLocation(originalPosition+Vector3.up*Mathf.Max(.2f,rig.CameraInOriginSpaceHeight));
        }
        var floorObject = GameObject.Find("floor");
        floor = floorObject != null ? floorObject.GetComponent<Renderer>() : null;
        if (floor != null) floorWasEnabled = floor.enabled;
        if (EventSystem.current == null)
            new GameObject("XR EventSystem", typeof(EventSystem), typeof(XRUIInputModule));
        else if (EventSystem.current.GetComponent<XRUIInputModule>() == null)
        {
            foreach (var module in EventSystem.current.GetComponents<BaseInputModule>()) module.enabled = false;
            EventSystem.current.gameObject.AddComponent<XRUIInputModule>();
        }
        if (rooms != null) { rooms.OnRoomLoading += Loading; rooms.OnRoomJoined += Joined; rooms.OnRoomLeft += Left; }
        var camera = Camera.main;
        if (camera != null)
        {
            roomCamera=camera; lobbyClearFlags=camera.clearFlags; lobbyBackground=camera.backgroundColor;
            camera.nearClipPlane = .05f;
            if (UnityEngine.SceneManagement.SceneManager.GetActiveScene().name == RoomSceneFlow.Workspace)
            { camera.clearFlags = CameraClearFlags.Skybox; camera.backgroundColor = NeutralBackground; }
            // Runtime-loaded rooms have no matching baked occlusion data.
            camera.useOcclusionCulling = false;
        }
        if (rooms != null && rooms.IsJoining) Loading();
    }
    private void Joined()
    {
        EndLoading();
        ConfigureWorkspaceLighting();
#if UNITY_ANDROID && !UNITY_EDITOR
        // The user occupies one room at a time. Cap distant shadow casters on
        // standalone Quest while keeping the nearby soft shadow that anchors
        // furniture visually to the room.
        if (!shadowBudgetApplied)
        {
            previousShadowDistance = QualitySettings.shadowDistance;
            shadowBudgetApplied = true;
        }
        QualitySettings.shadowDistance = Mathf.Min(previousShadowDistance, 12f);
#endif
        if (roomCamera != null) roomCamera.clearFlags = CameraClearFlags.Skybox;
        if (welcomeLobby != null) welcomeLobby.SetActive(false);
        if (floor != null) floor.enabled = false;
        var loader = ObjLoaderManager.Singleton;
        ConfigureHotelRoomFill(loader);
        if (rig != null && loader != null && loader.HasActiveRoomBounds)
        {
            var point = FindArrival(loader);
            // Open demo dioramas have an existing compatibility back wall at -Z.
            // Face that display side, without rotating the room or changing shared coordinates.
            var content=GameObject.Find("WorkspaceContent") ?? loader.ObjStore;
            if(content!=null)
                foreach(var child in content.GetComponentsInChildren<Transform>())
                    if(child.name=="GeneratedBackWall") { rig.MatchOriginUpCameraForward(Vector3.up,Vector3.back); break; }
            // Keep tracked standing/seated eye height; never force a seated user upward.
            var height = Mathf.Max(.2f, rig.CameraInOriginSpaceHeight);
            rig.MoveCameraToWorldLocation(point + Vector3.up * height);
        }
    }
    private void Loading()
    {
        if(roomCamera!=null){roomCamera.clearFlags=CameraClearFlags.SolidColor;roomCamera.backgroundColor=NeutralBackground;}
        if(welcomeLobby!=null)welcomeLobby.SetActive(false);
        if(floor!=null)floor.enabled=false;
        if (loadingRoom != null) return;
        loadingRoom = new GameObject("Loading waiting space");
        loadingRoom.transform.SetParent(transform, false);
        var eye = roomCamera != null ? roomCamera.transform.position : Vector3.zero;
        loadingRoom.transform.position = new Vector3(eye.x, 0f, eye.z);
        loadingMaterial = new Material(Shader.Find("Universal Render Pipeline/Unlit"));
        loadingMaterial.color = new Color(.24f, .25f, .27f);
        LoadingSurface("Waiting floor", new Vector3(0, -.04f, 0), new Vector3(12, .06f, 12));
        LoadingSurface("Waiting back", new Vector3(0, 2, 6), new Vector3(12, 4, .08f));
        LoadingSurface("Waiting front", new Vector3(0, 2, -6), new Vector3(12, 4, .08f));
        LoadingSurface("Waiting left", new Vector3(-6, 2, 0), new Vector3(.08f, 4, 12));
        LoadingSurface("Waiting right", new Vector3(6, 2, 0), new Vector3(.08f, 4, 12));
    }
    private void LoadingSurface(string title, Vector3 position, Vector3 scale)
    {
        var part = GameObject.CreatePrimitive(PrimitiveType.Cube); part.name = title;
        part.transform.SetParent(loadingRoom.transform, false);
        part.transform.localPosition = position; part.transform.localScale = scale;
        part.GetComponent<Renderer>().sharedMaterial = loadingMaterial;
        var collider = part.GetComponent<Collider>(); collider.enabled = false; Destroy(collider);
    }
    private void EndLoading()
    {
        if (loadingRoom != null) { loadingRoom.SetActive(false); Destroy(loadingRoom); loadingRoom = null; }
        if (loadingMaterial != null) { Destroy(loadingMaterial); loadingMaterial = null; }
    }
    private static Vector3 FindArrival(ObjLoaderManager loader)
    {
        var bounds=loader.ActiveRoomBounds;
        var shells=RoomSceneFlow.Container("RoomShells");
        var furniture=loader.ObjStore!=null?loader.ObjStore.transform:null;
        Physics.SyncTransforms();
        // Prefer the center, then inspect a small grid inside the room footprint.
        for(int i=0;i<26;i++)
        {
            float x=i==0?0:((i-1)%5-2)/2f;
            float z=i==0?0:((i-1)/5-2)/2f;
            var p=new Vector3(bounds.center.x+x*Mathf.Max(0,bounds.extents.x-.65f),0,
                bounds.center.z+z*Mathf.Max(0,bounds.extents.z-.65f));
            bool blocked=false;
            foreach(var collider in Physics.OverlapCapsule(p+Vector3.up*.5f,p+Vector3.up*1.5f,.3f,~0,QueryTriggerInteraction.Ignore))
                if(((shells!=null && collider.transform.IsChildOf(shells)) || (furniture!=null && collider.transform.IsChildOf(furniture))) && collider.bounds.max.y>.2f)
                {blocked=true;break;}
            if(!blocked)return p;
        }
        Debug.LogWarning("[RoomArrival] 未找到无碰撞出生点，回退到户型中心；请检查扫描模型碰撞数据。");
        return new Vector3(bounds.center.x,0,bounds.center.z);
    }
    private void Left()
    {
        EndLoading();
        ClearHotelRoomFill();
        RestoreShadowBudget();
        if(roomCamera!=null){roomCamera.clearFlags=lobbyClearFlags;roomCamera.backgroundColor=lobbyBackground;}
        if (welcomeLobby != null) welcomeLobby.SetActive(true);
        if (floor != null) floor.enabled = floorWasEnabled;
        if (rig != null) { rig.transform.position = originalPosition; rig.transform.rotation = originalRotation; }
        VRMenuController.Instance?.ShowMenu();
    }
    private void OnDestroy()
    {
        EndLoading();
        ClearHotelRoomFill();
        RestoreShadowBudget();
        if (rooms != null) { rooms.OnRoomLoading -= Loading; rooms.OnRoomJoined -= Joined; rooms.OnRoomLeft -= Left; }
    }

    private void RestoreShadowBudget()
    {
        if (!shadowBudgetApplied) return;
        QualitySettings.shadowDistance = previousShadowDistance;
        shadowBudgetApplied = false;
    }

    private void ConfigureHotelRoomFill(ObjLoaderManager loader)
    {
        if (rooms == null || string.IsNullOrEmpty(rooms.SceneId) ||
            loader == null || !loader.HasActiveRoomBounds)
        {
            ClearHotelRoomFill();
            return;
        }
        ClearHotelRoomFill();
        // Runtime room lighting comes from the sun and shared furniture lamps.
    }

    public static GameObject CreateRoomLighting(Bounds bounds)
    {
        var root = new GameObject("Room interior fill");
        bool alongX = bounds.size.x > bounds.size.z;
        for (int i = 0; i < 2; i++)
        {
            var lamp = new GameObject("Warm ceiling fill " + i, typeof(Light));
            lamp.transform.SetParent(root.transform, false);
            var p = bounds.center;
            p.y = bounds.min.y + Mathf.Clamp(bounds.size.y - .3f, 1.8f, 4f);
            if (alongX) p.x += (i == 0 ? -.22f : .22f) * bounds.size.x;
            else p.z += (i == 0 ? -.22f : .22f) * bounds.size.z;
            lamp.transform.position = p;
            lamp.transform.rotation = Quaternion.Euler(90, 0, 0);
            var light = lamp.GetComponent<Light>();
            light.type = LightType.Spot; light.spotAngle = 145f; light.innerSpotAngle = 100f;
            light.color = new Color(1f, .95f, .87f); light.intensity = 1.6f;
            light.range = Mathf.Clamp(Mathf.Max(bounds.size.x, bounds.size.z), 5f, 12f);
            light.shadows = LightShadows.None;
        }
        return root;
    }

    public static void ConfigureLobbyLighting(GameObject lobby)
    {
        ConfigureWorkspaceLighting();
        foreach (var light in lobby.GetComponentsInChildren<Light>(true))
            if (light.name == "Lobby soft key light") light.enabled = false;
        var existing = lobby.transform.Find("Room interior fill");
        var fill = existing != null ? existing.gameObject : CreateRoomLighting(new Bounds(new Vector3(0, 2.2f, 1f), new Vector3(11, 4.4f, 11)));
        fill.transform.SetParent(lobby.transform, true);
        var lights = fill.GetComponentsInChildren<Light>();
        for (int i = 0; i < lights.Length; i++)
        {
            lights[i].transform.position = new Vector3(i == 0 ? -3f : 3f, 3.7f, -.5f);
            lights[i].transform.LookAt(new Vector3(i == 0 ? -2f : 2f, 1.4f, 4.5f));
            lights[i].intensity = 2.2f; lights[i].range = 11f;
            lights[i].spotAngle = 125f; lights[i].innerSpotAngle = 90f;
            lights[i].color = new Color(1f, .96f, .90f);
        }
    }

    public static void DisableLegacyRoomFill(GameObject root)
    {
        // Only our old generated point light; preserve authored decorative lamps.
        foreach (var light in root.GetComponentsInChildren<Light>(true))
            if (light.name == "RoomInteriorFill") light.enabled = false;
    }

    // Shared by runtime and the editor preview. No realtime reflection capture,
    // screen-space refraction or additional shadow maps on standalone Quest.
    public static GameObject CreateHotelLighting(Bounds bounds)
    {
        var root = new GameObject("Hotel interior lighting");
        Vector3[] points = {
            new Vector3(bounds.center.x, bounds.min.y + 2.45f, bounds.center.z - bounds.size.z * .18f),
            new Vector3(bounds.max.x - 1.15f, bounds.min.y + 2.35f, bounds.max.z - 1.15f)
        };
        for (int i = 0; i < points.Length; i++)
        {
            var item = new GameObject(i == 0 ? "Guest room ceiling fill" : "Bathroom ceiling fill", typeof(Light));
            item.transform.SetParent(root.transform, false);
            item.transform.position = points[i];
            var light = item.GetComponent<Light>();
            light.type = LightType.Spot;
            item.transform.rotation = Quaternion.Euler(90f, 0f, 0f);
            light.spotAngle = 140f;
            light.innerSpotAngle = 100f;
            light.color = new Color(1f, .93f, .83f);
            light.intensity = i == 0 ? 1.8f : 1.1f;
            light.range = i == 0 ? Mathf.Max(5f, bounds.size.z * .8f) : 3.2f;
            light.shadows = LightShadows.None;
        }
        return root;
    }

    private void ClearHotelRoomFill()
    {
        if (hotelRoomFillLight == null) return;
        Destroy(hotelRoomFillLight);
        hotelRoomFillLight = null;
    }
}
