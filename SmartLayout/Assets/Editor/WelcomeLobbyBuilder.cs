#if UNITY_EDITOR
using System;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using Unity.XR.CoreUtils;

/// <summary>Builds real, editable scene objects; no runtime geometry generation.</summary>
public static class WelcomeLobbyBuilder
{
    const string Folder = "Assets/SmartLayoutLobby";
    static Transform root;
    static Material plaster, dark, floor, wood, green, leaf, metal, light;
    static Font font;

    [MenuItem("Tools/SmartLayout/Build Welcome Lobby")]
    public static void Build()
    {
        var scene = UnityEngine.SceneManagement.SceneManager.GetActiveScene();
        if (EditorApplication.isPlaying) throw new InvalidOperationException("Stop Play mode first.");
        if (scene.name != "Empty Platform") throw new InvalidOperationException("Open Empty Platform first.");
        if (GameObject.Find("SmartLayout Welcome Lobby") != null)
            throw new InvalidOperationException("Lobby already exists; edit its objects in Hierarchy.");
        if (!AssetDatabase.IsValidFolder(Folder)) AssetDatabase.CreateFolder("Assets", "SmartLayoutLobby");
        plaster = Mat("Warm plaster", new Color(.77f,.79f,.73f));
        dark = Mat("Deep teal", new Color(.075f,.17f,.18f));
        floor = Mat("Stone floor", new Color(.49f,.56f,.52f));
        wood = Mat("Natural oak", new Color(.55f,.38f,.23f));
        green = Mat("Sage upholstery", new Color(.32f,.52f,.44f));
        leaf = Mat("Leaves", new Color(.13f,.32f,.22f));
        metal = Mat("Dark metal", new Color(.13f,.2f,.2f));
        light = Mat("Mint light", new Color(.64f,.9f,.77f), true);
        font = AssetDatabase.LoadAssetAtPath<Font>("Assets/Resources/SmartLayout/InterfaceFont.otf");
        var owner = new GameObject("SmartLayout Welcome Lobby");
        Undo.RegisterCreatedObjectUndo(owner, "Build welcome lobby"); root=owner.transform;

        Box("Lobby floor", new Vector3(0,-.11f,1), new Vector3(12,.2f,14), floor, true);
        Box("Ceiling", new Vector3(0,4.5f,1), new Vector3(12,.15f,14), plaster);
        Box("Feature wall", new Vector3(0,2.2f,6), new Vector3(12,4.5f,.2f), plaster, true);
        Box("Left wall", new Vector3(-6,2.2f,1), new Vector3(.2f,4.5f,14), plaster, true);
        Box("Right wall", new Vector3(6,2.2f,1), new Vector3(.2f,4.5f,14), plaster, true);
        Box("Rear wall", new Vector3(0,2.2f,-6), new Vector3(12,4.5f,.2f), plaster, true);
        Box("Feature inset", new Vector3(0,2.5f,5.84f), new Vector3(6.3f,3.4f,.09f), dark);
        for(int i=-5;i<=5;i++)
            Box("Floor joint",new Vector3(i,0f,1),new Vector3(.012f,.005f,13.8f),plaster);
        for(int i=-5;i<=5;i++)
            Box("Floor joint",new Vector3(0,.001f,i),new Vector3(11.8f,.005f,.012f),plaster);
        Box("Welcome carpet",new Vector3(0,.012f,-1.3f),new Vector3(3.3f,.015f,3.8f),green);
        Box("Path left",new Vector3(-1.7f,.022f,1.5f),new Vector3(.025f,.008f,6.8f),light);
        Box("Path right",new Vector3(1.7f,.022f,1.5f),new Vector3(.025f,.008f,6.8f),light);
        for(int side=-1;side<=1;side+=2)
        {
            Box("Portal column",new Vector3(side*2.05f,1.95f,4.25f),new Vector3(.16f,3.9f,.25f),wood,true);
            Box("Portal light",new Vector3(side*1.95f,1.95f,4.1f),new Vector3(.028f,3.7f,.025f),light);
            for(int slat=0;slat<8;slat++)
                Box("Oak wall slat",new Vector3(side*(3.7f+slat*.24f),2.2f,5.8f),new Vector3(.065f,4.2f,.12f),wood);
        }
        Box("Portal lintel",new Vector3(0,3.9f,4.25f),new Vector3(4.26f,.16f,.25f),wood);
        Text("SMARTLAYOUT",new Vector3(0,3.18f,5.72f),.25f,Color.white);
        Text("XR  /  空间协作实验室",new Vector3(0,2.72f,5.71f),.12f,new Color(.71f,.88f,.78f));
        Text("在这里，开始构想你的空间",new Vector3(0,2.05f,5.7f),.125f,Color.white);
        Text("扫描户型    ·    家具布置    ·    多人共创",new Vector3(0,1.62f,5.7f),.083f,new Color(.71f,.82f,.76f));

        // Left: a small architectural study, deliberately static and separate from shared furniture.
        var table = new Vector3(-3.65f,0,1.4f);
        Box("Model plinth",table+new Vector3(0,.42f,0),new Vector3(2.45f,.84f,1.8f),plaster,true);
        Box("Model oak edge",table+new Vector3(0,.87f,0),new Vector3(2.55f,.06f,1.9f),wood);
        Box("Study floor",table+new Vector3(0,.92f,0),new Vector3(2.2f,.04f,1.5f),floor);
        Box("Study back wall",table+new Vector3(0,1.22f,.7f),new Vector3(2.2f,.6f,.04f),plaster);
        Box("Study side wall",table+new Vector3(-1.08f,1.22f,0),new Vector3(.04f,.6f,1.4f),plaster);
        Box("Study partition",table+new Vector3(.4f,1.13f,.34f),new Vector3(.035f,.42f,.7f),plaster);
        Sofa(table+new Vector3(-.45f,.94f,.2f),.42f);
        Box("Study table",table+new Vector3(-.45f,1.035f,-.33f),new Vector3(.45f,.08f,.25f),wood);
        Box("Study bedroom",table+new Vector3(.76f,1.00f,.25f),new Vector3(.4f,.12f,.55f),green);
        Text("01 / 探索空间",new Vector3(-3.65f,1.96f,2.28f),.15f,dark.color);
        Text("从自己的扫描户型或示例开始",new Vector3(-3.65f,.51f,.475f),.075f,dark.color);
        Text("空间模型展示",new Vector3(-3.65f,.29f,.475f),.06f,dark.color);

        // Right: a seating vignette and concise onboarding wall.
        Sofa(new Vector3(3.8f,0,3.45f),1f);
        Box("Lounge rug",new Vector3(3.8f,.02f,2.8f),new Vector3(3.4f,.02f,3),green);
        Box("Coffee table top",new Vector3(3.8f,.46f,2.25f),new Vector3(1.35f,.09f,.65f),wood,true);
        Box("Coffee table base",new Vector3(3.8f,.22f,2.25f),new Vector3(.75f,.44f,.36f),metal);
        Text("02 / 一起布置",new Vector3(3.8f,2.75f,4.55f),.15f,dark.color);
        Text("Web 与 VR，进入同一个房间",new Vector3(3.8f,2.39f,4.55f),.08f,dark.color);

        Box("Guide plaque",new Vector3(3.7f,1.45f,-.1f),new Vector3(2.25f,1.7f,.1f),dark);
        Text("从面板开始",new Vector3(3.7f,2.04f,-.17f),.14f,Color.white);
        Text("1  登录，选择公共房间\n\n2  指向按钮，扳机确认\n\n3  保存方案，随时继续",new Vector3(3.7f,1.39f,-.17f),.08f,Color.white);
        Text("左手菜单键 / M  呼出面板",new Vector3(3.7f,.79f,-.17f),.066f,new Color(.7f,.88f,.78f));
        Plant(new Vector3(-5.1f,0,4.35f)); Plant(new Vector3(5.15f,0,.95f));
        Plant(new Vector3(-4.7f,0,-2.4f));
        for(int x=-1;x<=1;x++)
            Box("Ceiling luminous strip",new Vector3(x*3.5f,4.39f,1),new Vector3(.09f,.018f,10),light);
        var lamp = new GameObject("Lobby soft key light",typeof(Light)); lamp.transform.SetParent(root,false);
        lamp.transform.rotation=Quaternion.Euler(45,-25,0); var l=lamp.GetComponent<Light>();
        l.type=LightType.Directional; l.color=new Color(1,.94f,.83f); l.intensity=.85f; l.shadows=LightShadows.None;

        var oldFloor=GameObject.Find("floor");
        if(oldFloor!=null){Undo.RecordObject(oldFloor,"Replace empty platform floor");oldFloor.SetActive(false);}
        var rig=UnityEngine.Object.FindObjectOfType<XROrigin>();
        if(rig!=null)
        {
            Undo.RecordObject(rig.transform,"Place lobby arrival point");
            Undo.RecordObject(rig,"Set standing eye height");
            Undo.RecordObject(rig.CameraFloorOffsetObject.transform,"Set floor offset");
            rig.transform.SetPositionAndRotation(new Vector3(0,0,-2.3f),Quaternion.identity);
            rig.CameraYOffset=1.65f;
            rig.CameraFloorOffsetObject.transform.localPosition=new Vector3(0,1.65f,0);
            PrefabUtility.RecordPrefabInstancePropertyModifications(rig);
            PrefabUtility.RecordPrefabInstancePropertyModifications(rig.transform);
            PrefabUtility.RecordPrefabInstancePropertyModifications(rig.CameraFloorOffsetObject.transform);
        }
        EditorSceneManager.MarkSceneDirty(scene); EditorSceneManager.SaveScene(scene); AssetDatabase.SaveAssets();
        Selection.activeGameObject=owner;
        Debug.Log("[SmartLayout] Welcome lobby saved. Lobby hides during shared-room sessions.");
    }
    static Material Mat(string name,Color color,bool emissive=false)
    {
        var path=Folder+"/"+name+".mat"; var material=AssetDatabase.LoadAssetAtPath<Material>(path);
        if(material==null){material=new Material(Shader.Find("Universal Render Pipeline/Lit"));AssetDatabase.CreateAsset(material,path);}
        material.color=color; material.SetFloat("_Smoothness",.18f);
        if(emissive){material.EnableKeyword("_EMISSION");material.SetColor("_EmissionColor",color*.65f);}
        EditorUtility.SetDirty(material);return material;
    }
    static GameObject Box(string name,Vector3 position,Vector3 size,Material material,bool collision=false)
    {
        var go=GameObject.CreatePrimitive(PrimitiveType.Cube);go.name=name;go.transform.SetParent(root,false);
        go.transform.localPosition=position;go.transform.localScale=size;go.GetComponent<Renderer>().sharedMaterial=material;
        go.GetComponent<Renderer>().shadowCastingMode=ShadowCastingMode.Off;
        if(!collision)UnityEngine.Object.DestroyImmediate(go.GetComponent<Collider>());
        return go;
    }
    static void Sofa(Vector3 p,float s)
    {
        Box("Sofa seat",p+new Vector3(0,.38f*s,0),new Vector3(2.35f,.24f,.85f)*s,green);
        Box("Sofa back",p+new Vector3(0,.7f*s,.35f*s),new Vector3(2.35f,.64f,.2f)*s,green);
        for(int side=-1;side<=1;side+=2)
        {
            Box("Sofa arm",p+new Vector3(side*1.16f*s,.54f*s,0),new Vector3(.19f,.48f,.88f)*s,green);
            Box("Sofa oak foot",p+new Vector3(side*.86f*s,.14f*s,0),new Vector3(.13f,.28f,.6f)*s,wood);
        }
    }
    static void Text(string value,Vector3 position,float size,Color color)
    {
        var go=new GameObject(value.Split('\n')[0],typeof(TextMesh));go.transform.SetParent(root,false);go.transform.localPosition=position;
        var t=go.GetComponent<TextMesh>();t.font=font;t.text=value;t.fontSize=80;t.characterSize=size*.25f;t.color=color;
        t.anchor=TextAnchor.MiddleCenter;t.alignment=TextAlignment.Center;t.lineSpacing=1.1f;
        if(font!=null)go.GetComponent<MeshRenderer>().sharedMaterial=font.material;
    }
    static void Plant(Vector3 position)
    {
        var pot=GameObject.CreatePrimitive(PrimitiveType.Cylinder);pot.name="Planter";pot.transform.SetParent(root,false);
        pot.transform.localPosition=position+Vector3.up*.28f;pot.transform.localScale=new Vector3(.48f,.28f,.48f);pot.GetComponent<Renderer>().sharedMaterial=plaster;
        UnityEngine.Object.DestroyImmediate(pot.GetComponent<Collider>());
        Box("Plant stem",position+Vector3.up*.95f,new Vector3(.035f,1.2f,.035f),wood);
        for(int i=0;i<7;i++)
        {
            float a=i*2.4f;var go=GameObject.CreatePrimitive(PrimitiveType.Sphere);go.name="Plant leaf";go.transform.SetParent(root,false);
            go.transform.localPosition=position+new Vector3(Mathf.Sin(a)*.2f,.8f+i*.1f,Mathf.Cos(a)*.2f);
            go.transform.localScale=new Vector3(.16f,.44f,.1f);go.transform.localRotation=Quaternion.Euler(25,i*137,35);
            go.GetComponent<Renderer>().sharedMaterial=leaf;go.GetComponent<Renderer>().shadowCastingMode=ShadowCastingMode.Off;
            UnityEngine.Object.DestroyImmediate(go.GetComponent<Collider>());
        }
    }
}
#endif
