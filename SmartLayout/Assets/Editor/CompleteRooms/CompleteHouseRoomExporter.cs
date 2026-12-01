using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using GLTFast;
using GLTFast.Export;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;

/// <summary>Extracts source geometry in an editor-only assembly; never synthesizes walls.</summary>
public static class CompleteHouseRoomExporter
{
    public const string Source = "Assets/AtmosphericHouse/Scenes/House_clean_day.unity";
    public const string Destination = "Assets/Resources/CompleteRooms";
    public sealed class Room
    {
        public string name;
        public float floor;
        public Rect[] areas;
        public string[] props;
        public Room(string name, float floor, Rect[] areas, params string[] props)
        { this.name=name; this.floor=floor; this.areas=areas; this.props=props.Length==0?new[]{name}:props; }
        public Bounds Frame {
            get { var b=new Bounds(new Vector3(areas[0].xMin,floor,areas[0].yMin),Vector3.zero);
                foreach(var a in areas){b.Encapsulate(new Vector3(a.xMin,floor,a.yMin));b.Encapsulate(new Vector3(a.xMax,floor+3,a.yMax));} return b; }
        }
        public bool Contains(Vector3 p, float margin=0.18f) => areas.Any(a=>p.x>=a.xMin-margin && p.x<=a.xMax+margin && p.z>=a.yMin-margin && p.z<=a.yMax+margin);
    }
    static Rect R(float x0,float x1,float z0,float z1)=>Rect.MinMaxRect(x0,z0,x1,z1);
    public static readonly Room[] Rooms = {
        new Room("Bedroom_girl",3,new[]{R(4.5f,10.5f,-1,5)}),
        new Room("Kitchen",0,new[]{R(-1.5f,4.5f,-10,-4)}),
        new Room("Bedroom_master",3,new[]{R(-13.5f,-7.5f,2,8)}),
        new Room("Guest_room",3,new[]{R(4.5f,10.5f,-7,-1)}),
        new Room("Guest_room_closet",3,new[]{R(1.5f,4.5f,-7,-4)}),
        new Room("Dining_room",0,new[]{R(4.5f,10.5f,-7,-1)}),
        new Room("Living_room",0,new[]{R(4.5f,10.5f,-1,5),R(1.5f,4.5f,2,5)}),
        new Room("Office",3,new[]{R(-13.5f,-7.5f,-4,2)},"Office","Office_closetA","Office_closetB"),
        new Room("Laundry_room",3,new[]{R(-4.5f,1.5f,-7,-4)}),
        new Room("Bathroom_upstairs",3,new[]{R(-4.5f,-1.5f,2,5),R(-1.5f,1.5f,1,5)}),
        new Room("Bathroom_downstairs",0,new[]{R(-13.5f,-7.5f,5,8),R(-13.5f,-10.5f,4,5)}),
        new Room("TV_room",0,new[]{R(-13.5f,-7.5f,-4,2),R(-10.5f,-7.5f,2,5),R(-13.5f,-10.5f,2,3)}),
        new Room("Basement_props",-3,new[]{R(-7.5f,7.5f,-5,5)}),
        new Room("Hallway_upstairs",3,new[]{R(-7.5f,-4.5f,-7,5),R(-4.5f,-1.5f,-4,2),R(-1.5f,1.5f,-4,1),R(1.5f,4.5f,-4,5)}),
        new Room("Hallway_downstairs",0,new[]{R(-7.5f,-1.5f,-7,5),R(-1.5f,1.5f,-4,5),R(1.5f,4.5f,-4,2)},"Hallway_downstairs","Hallway_closetA","Hallway_closetB")
    };

    static bool HighestDetail(Renderer r)
    {
        if(!r.gameObject.activeInHierarchy) return false;
        if(r.name.IndexOf("visualizationhelper",StringComparison.OrdinalIgnoreCase)>=0)return false;
        var lod=r.GetComponentInParent<LODGroup>();
        if(lod!=null){var levels=lod.GetLODs();if(levels.Length>0)return levels[0].renderers.Contains(r);}
        return !System.Text.RegularExpressions.Regex.IsMatch(r.name,@"_LOD0*[1-9]\d*$",System.Text.RegularExpressions.RegexOptions.IgnoreCase);
    }
    static Transform TopGroup(Transform t,Transform house)
    { while(t.parent!=null && t.parent!=house)t=t.parent;return t; }
    static Transform PropsGroup(Transform t,Transform props)
    { while(t.parent!=null && t.parent!=props)t=t.parent;return t; }

    public static async Task<string> Export(string name, string output)
    {
        var room=Rooms.Single(r=>r.name==name);
        var scene=UnityEngine.SceneManagement.SceneManager.GetSceneByPath(Source);
        if(!scene.isLoaded)throw new InvalidOperationException("Open House_clean_day before extracting; source scene is never overwritten.");
        var house=scene.GetRootGameObjects().Single(g=>g.name=="House").transform;
        var props=house.Find("Props");
        var preview=EditorSceneManager.NewPreviewScene();
        var root=new GameObject(name);
        UnityEngine.SceneManagement.SceneManager.MoveGameObjectToScene(root,preview);
        var frame=room.Frame;
        var anchor=new Vector3(frame.center.x,room.floor,frame.center.z);
        var groups=new Dictionary<string,Transform>();
        var materials=new List<Material>();
        try {
            foreach(string group in new[]{"OriginalStructure","OriginalFurniture","OriginalLamps"}){
                var go=new GameObject(group);go.transform.SetParent(root.transform,false);groups[group]=go.transform;
            }
            foreach(var pair in new[]{("__RoomFrameMin",frame.min),("__RoomFrameMax",frame.max)}){
                var marker=new GameObject(pair.Item1);marker.transform.SetParent(root.transform,false);marker.transform.localPosition=pair.Item2-anchor;
            }
            int walls=0,floors=0,ceilings=0,count=0;
            foreach(var source in house.GetComponentsInChildren<MeshRenderer>(true)) {
                if(!HighestDetail(source))continue;
                var mf=source.GetComponent<MeshFilter>();if(mf==null||mf.sharedMesh==null)continue;
                var top=TopGroup(source.transform,house);
                bool furniture=top==props;
                bool lamp=top.name=="Lights/Lamps";
                string part=top.name;
                bool floor=part.StartsWith("Floors_");
                bool ceiling=part=="Ceilings";
                bool wall=part==("Walls_"+(room.floor<0?"basement":room.floor>0?"floor_2":"floor_1"));
                if(furniture) {
                    if(!room.props.Contains(PropsGroup(source.transform,props).name))continue;
                } else {
                    if(!floor&&!ceiling&&!wall&&!lamp)continue;
                    var b=source.bounds;
                    if(!room.Contains(b.center))continue;
                    if(floor && Mathf.Abs(b.center.y-room.floor)>0.08f)continue;
                    if(ceiling && Mathf.Abs(b.center.y-(room.floor+3))>0.4f)continue;
                    if((wall||lamp) && (b.center.y<room.floor+0.02f||b.center.y>room.floor+2.99f))continue;
                }
                string prefix=floor?"Floor_":ceiling?"Ceiling_":wall?"Wall_":"";
                var go=new GameObject(prefix+source.name);
                go.transform.SetParent(groups[furniture?"OriginalFurniture":lamp?"OriginalLamps":"OriginalStructure"],false);
                go.transform.position=source.transform.position-anchor;
                go.transform.rotation=source.transform.rotation;
                go.transform.localScale=source.transform.lossyScale;
                go.AddComponent<MeshFilter>().sharedMesh=mf.sharedMesh;
                var renderer=go.AddComponent<MeshRenderer>();
                renderer.sharedMaterials=source.sharedMaterials;
                renderer.shadowCastingMode=source.shadowCastingMode;
                renderer.receiveShadows=true;
                // Preserve the original UVs, mesh and material; only the common room origin changes.
                if(floor||wall||(furniture&&source.bounds.size.magnitude>0.5f))go.AddComponent<MeshCollider>().sharedMesh=mf.sharedMesh;
                if(wall)walls++;if(floor)floors++;if(ceiling)ceilings++;count++;
            }
            if(walls==0||floors==0||ceilings==0)throw new InvalidOperationException($"Incomplete extraction {name}: wall={walls},floor={floors},ceiling={ceilings}");
            // The source's area lights are baked-only. Separate rooms cannot use
            // the whole-house lightmap indices; provide one inexpensive indoor fill.
            var fill=new GameObject("RoomInteriorFill");fill.transform.SetParent(root.transform,false);
            fill.transform.localPosition=new Vector3(0,2.25f,0);
            var light=fill.AddComponent<Light>();light.type=LightType.Point;
            light.color=new Color(1f,0.96f,0.91f);light.intensity=1.4f;
            light.range=Mathf.Max(frame.size.x,frame.size.z)*1.5f;
            light.shadows=LightShadows.None;
            CompleteRoomPresentation.Apply(root, room);
            Directory.CreateDirectory(Destination);
            PrefabUtility.SaveAsPrefabAsset(root,$"{Destination}/{name}.prefab");
            // Native VR uses the original shaders. Web GLB gets portable PBR copies only.
            var cache=new Dictionary<Material,Material>();
            foreach(var renderer in root.GetComponentsInChildren<MeshRenderer>())renderer.sharedMaterials=renderer.sharedMaterials.Select(m=>{
                if(m==null)return m;
                if(cache.TryGetValue(m,out var copy))return copy;
                copy=new Material(m);copy.name=m.name;
                if(!m.shader.name.StartsWith("Universal Render Pipeline/")){
                    copy.shader=Shader.Find("Universal Render Pipeline/Lit");
                    if(m.HasProperty("_MainTex"))copy.SetTexture("_BaseMap",m.GetTexture("_MainTex"));
                    if(m.HasProperty("_Color"))copy.SetColor("_BaseColor",m.GetColor("_Color"));
                }
                // Imported source exterior faces must also remain visible from inside VR/glTF.
                if(copy.HasProperty("_Cull"))copy.SetFloat("_Cull",0);
                cache[m]=copy;materials.Add(copy);return copy;
            }).ToArray();
            Directory.CreateDirectory(output);
            var exporter=new GameObjectExport(new ExportSettings {
                Format=GltfFormat.Binary,ImageDestination=ImageDestination.MainBuffer,
                FileConflictResolution=FileConflictResolution.Overwrite,
                ComponentMask=~(ComponentType.Camera|ComponentType.Animation|ComponentType.Light)
            },new GameObjectExportSettings{OnlyActiveInHierarchy=false,DisabledComponents=true});
            if(!exporter.AddScene(new[]{root},name))throw new InvalidOperationException("glTF AddScene failed: "+name);
            if(!await exporter.SaveToFileAndDispose(Path.Combine(output,name+".glb")))throw new InvalidOperationException("glTF write failed: "+name);
            return $"{name}: renderers={count}, floors={floors}, walls={walls}, ceilings={ceilings}, frame={frame.size}";
        } finally {
            foreach(var material in materials)UnityEngine.Object.DestroyImmediate(material);
            UnityEngine.Object.DestroyImmediate(root);
            EditorSceneManager.ClosePreviewScene(preview);
        }
    }
}
