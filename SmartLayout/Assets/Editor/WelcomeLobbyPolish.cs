#if UNITY_EDITOR
using System;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

/// <summary>Non-destructive, repeatable polish of the accepted lobby.</summary>
public static class WelcomeLobbyPolish
{
    const string Folder="Assets/SmartLayoutLobby/";
    [MenuItem("Tools/SmartLayout/Polish Welcome Lobby")]
    public static void Apply()
    {
        if(EditorApplication.isPlaying) throw new InvalidOperationException("Stop Play mode first");
        var root=GameObject.Find("SmartLayout Welcome Lobby");
        if(root==null) throw new InvalidOperationException("Open the welcome lobby first");
        Undo.RegisterFullObjectHierarchyUndo(root,"Polish lobby layout");
        AssetDatabase.Refresh();
        var wood=Surface("Natural oak","wood_table.jpg",new Color(.92f,.86f,.74f),.25f);
        var stone=Surface("Stone floor","white_plaster_02.jpg",new Color(.65f,.69f,.65f),.12f);
        var plaster=Surface("Warm plaster","white_plaster_02.jpg",new Color(.95f,.95f,.86f),.08f);
        var fabric=AssetDatabase.LoadAssetAtPath<Material>(Folder+"Sage upholstery.mat");
        fabric.SetTexture("_BumpMap",Texture("denim_normal.jpg",true));
        fabric.EnableKeyword("_NORMALMAP"); fabric.SetFloat("_BumpScale",.18f);
        fabric.SetFloat("_Smoothness",.05f); EditorUtility.SetDirty(fabric);
        var rug=AssetDatabase.LoadAssetAtPath<Material>(Folder+"Woven rug.mat");
        if(rug==null){rug=new Material(fabric);AssetDatabase.CreateAsset(rug,Folder+"Woven rug.mat");}
        rug.color=new Color(.23f,.34f,.31f); EditorUtility.SetDirty(rug);
        var nodes=root.GetComponentsInChildren<Transform>(true);
        // Group existing geometry once; keep objects and their names editable.
        if(root.transform.Find("Explore zone")==null)
        {
            var explore=new GameObject("Explore zone").transform;
            explore.SetParent(root.transform,false); explore.position=new Vector3(-3.65f,0,1.4f);
            foreach(var t in nodes.Where(t=>t.parent==root.transform &&
                ((t.position.x < -2 && t.position.x > -5 && t.position.z > .3f && t.position.z < 2.5f) &&
                 (t.name.StartsWith("Model")||t.name.StartsWith("Study")||t.name.StartsWith("Sofa")||t.GetComponent<TextMesh>()!=null)))) t.SetParent(explore,true);
            explore.position=new Vector3(-3.25f,0,2.15f); explore.rotation=Quaternion.Euler(0,12,0);
        }
        if(root.transform.Find("Guide zone")==null)
        {
            var guide=new GameObject("Guide zone").transform;
            guide.SetParent(root.transform,false); guide.position=new Vector3(3.7f,0,-.1f);
            foreach(var t in nodes.Where(t=>t.parent==root.transform && Mathf.Abs(t.position.x-3.7f)<.01f && t.position.z<0 &&
                (t.name=="Guide plaque"||t.GetComponent<TextMesh>()!=null)))t.SetParent(guide,true);
            guide.position=new Vector3(3.35f,0,.7f); guide.rotation=Quaternion.Euler(0,32,0);
        }
        var guideRoot=root.transform.Find("Guide zone");
        guideRoot.position=new Vector3(3.5f,0,1.3f);
        foreach(var label in guideRoot.GetComponentsInChildren<TextMesh>())
        {
            var mesh=label.GetComponent<MeshRenderer>();
            float h=label.text.StartsWith("1 ")?.86f:label.text.StartsWith("从")?.2f:.12f;
            var bounds=mesh.localBounds.size;
            float factor=Mathf.Min(1f,Mathf.Min(1.98f/Mathf.Max(.001f,bounds.x),h/Mathf.Max(.001f,bounds.y)));
            label.characterSize*=factor;
        }
        foreach(var t in root.GetComponentsInChildren<Transform>(true))
        {
            if(t.name=="Floor joint") t.gameObject.SetActive(false); // Remove high-contrast grid clutter.
            if(t.name=="Welcome carpet"){t.localPosition=new Vector3(0,.012f,-.8f);t.localScale=new Vector3(3.1f,.015f,4.8f);}
            if(t.name=="Lounge rug"||t.name=="Welcome carpet")t.GetComponent<Renderer>().sharedMaterial=rug;
            var mf=t.GetComponent<MeshFilter>(); var renderer=t.GetComponent<Renderer>();
            if(mf==null||renderer==null||mf.sharedMesh==null||mf.sharedMesh.vertexCount!=24) continue;
            var mat=renderer.sharedMaterial;
            if(mat!=wood&&mat!=stone&&mat!=plaster&&mat!=fabric&&mat!=rug)continue;
            // Planar UVs per cube face at physical scale: thin posts must not stretch a whole wood image.
            var mesh=UnityEngine.Object.Instantiate(mf.sharedMesh);
            var vertices=mesh.vertices;var normals=mesh.normals;var uv=new Vector2[vertices.Length];
            float meters=mat==wood?1.5f:mat==fabric||mat==rug?.35f:2.5f;
            for(int i=0;i<uv.Length;i++)
            {
                var p=Vector3.Scale(vertices[i],t.lossyScale);var n=normals[i];
                uv[i]=(Mathf.Abs(n.y)>.5f?new Vector2(p.x,p.z):Mathf.Abs(n.x)>.5f?new Vector2(p.z,p.y):new Vector2(p.x,p.y))/meters;
            }
            mesh.uv=uv;mesh.RecalculateTangents();
            string path=Folder+"LobbyUV_"+t.GetInstanceID()+".asset";
            // Reuse previously generated asset when polishing again.
            string existing=AssetDatabase.GetAssetPath(mf.sharedMesh);
            if(existing.StartsWith(Folder+"LobbyUV_")){EditorUtility.CopySerialized(mesh,mf.sharedMesh);UnityEngine.Object.DestroyImmediate(mesh);}
            else{AssetDatabase.CreateAsset(mesh,path);mf.sharedMesh=mesh;}
        }
        var s=UnityEngine.SceneManagement.SceneManager.GetActiveScene();
        EditorSceneManager.MarkSceneDirty(s);AssetDatabase.SaveAssets();EditorSceneManager.SaveScene(s);
        Debug.Log("[SmartLayout] Lobby surfaces and circulation polished.");
    }
    static Texture2D Texture(string file,bool normal=false)
    {
        string path=Folder+"Textures/"+file;
        var importer=(TextureImporter)AssetImporter.GetAtPath(path);
        if(importer==null)throw new InvalidOperationException("Missing texture: "+path);
        importer.textureType=normal?TextureImporterType.NormalMap:TextureImporterType.Default;
        importer.maxTextureSize=1024;importer.mipmapEnabled=true;importer.filterMode=FilterMode.Trilinear;
        importer.anisoLevel=4;importer.wrapMode=TextureWrapMode.Repeat;
        importer.textureCompression=TextureImporterCompression.Compressed;importer.SaveAndReimport();
        return AssetDatabase.LoadAssetAtPath<Texture2D>(path);
    }
    static Material Surface(string name,string file,Color tint,float smoothness)
    {
        var mat=AssetDatabase.LoadAssetAtPath<Material>(Folder+name+".mat");
        Undo.RecordObject(mat,"Apply lobby texture");mat.SetTexture("_BaseMap",Texture(file));
        mat.SetColor("_BaseColor",tint);mat.SetFloat("_Smoothness",smoothness);
        mat.enableInstancing=true;EditorUtility.SetDirty(mat);return mat;
    }
}
#endif
