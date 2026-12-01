using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.XR;
using Unity.XR.CoreUtils;

[Serializable] public class TrackedPose { public Vector3Data pos; public QuaternionData rot; }
[Serializable] public class PlayerPose { public TrackedPose head,left,right; }

/// <summary>Ephemeral head/hand markers; never registered as collaborative furniture.</summary>
public sealed class RemotePlayerSync : MonoBehaviour
{
    sealed class Remote {public GameObject root;public Transform head,left,right,label;public PlayerPose pose;public float seen;public bool fresh=true;}
    readonly Dictionary<string,Remote> users=new Dictionary<string,Remote>();
    NetworkManager network; XROrigin rig; float nextSend; Material vrMaterial,webMaterial;
    void Start()
    {
        network=NetworkManager.Instance;rig=FindObjectOfType<XROrigin>();
        network.OnPlayerPose+=Receive;network.OnPlayerLeft+=Remove;network.OnPlayersCleared+=Clear;
        vrMaterial=MakeMaterial(new Color(.3f,.9f,.75f));webMaterial=MakeMaterial(new Color(.95f,.7f,.3f));
    }
    Material MakeMaterial(Color color){var m=new Material(Shader.Find("Universal Render Pipeline/Unlit"));m.color=color;return m;}
    static TrackedPose Pose(Vector3 p,Quaternion q)=>new TrackedPose{pos=Vector3Data.FromVector3(p),rot=QuaternionData.FromQuaternion(q)};
    TrackedPose Hand(XRNode node)
    {
        if(rig==null || rig.CameraFloorOffsetObject==null)return null;
        var device=InputDevices.GetDeviceAtXRNode(node);
        if(!device.TryGetFeatureValue(CommonUsages.isTracked,out bool tracked)||!tracked ||
            !device.TryGetFeatureValue(CommonUsages.devicePosition,out Vector3 p) ||
            !device.TryGetFeatureValue(CommonUsages.deviceRotation,out Quaternion q))return null;
        var origin=rig.CameraFloorOffsetObject.transform;
        return Pose(origin.TransformPoint(p),origin.rotation*q);
    }
    void Update()
    {
        var camera=Camera.main;var rooms=RoomManager.Instance;
        if(network==null || !network.IsConnected){if(users.Count>0)Clear();return;}
        if(rooms!=null && rooms.IsInRoom && camera!=null && Time.unscaledTime>=nextSend)
        {
            nextSend=Time.unscaledTime+.25f;
            network.SendPlayerPose(new PlayerPose{head=Pose(camera.transform.position,camera.transform.rotation),left=Hand(XRNode.LeftHand),right=Hand(XRNode.RightHand)});
        }
        foreach(var user in users.Values)
        {
            bool visible=Time.unscaledTime-user.seen<5f;user.root.SetActive(visible);if(!visible)continue;
            float t=user.fresh?1f:1f-Mathf.Exp(-15f*Time.unscaledDeltaTime);user.fresh=false;
            Apply(user.head,user.pose.head,t);Apply(user.left,user.pose.left,t);Apply(user.right,user.pose.right,t);
            if(camera!=null){user.label.position=user.head.position+Vector3.up*.3f;user.label.rotation=Quaternion.LookRotation(user.label.position-camera.transform.position);}
        }
    }
    static void Apply(Transform target,TrackedPose pose,float t)
    {
        target.gameObject.SetActive(pose!=null);if(pose==null)return;
        target.position=Vector3.Lerp(target.position,pose.pos.ToVector3(),t);
        target.rotation=Quaternion.Slerp(target.rotation,pose.rot.ToQuaternion(),t);
    }
    void Receive(PresencePayload message)
    {
        if(message==null || string.IsNullOrEmpty(message.clientId)||message.clientId==network.CurrentClientId||message.pose?.head==null)return;
        if(!users.TryGetValue(message.clientId,out var user))
        {
            user=new Remote();user.root=new GameObject("Remote "+message.clientType+" "+message.clientId);
            user.root.transform.SetParent(RoomSceneFlow.Container("Players"),false);
            var material=message.clientType=="web"?webMaterial:vrMaterial;
            user.head=Marker(user.root.transform,"Head",.24f,material);user.left=Marker(user.root.transform,"Left hand",.11f,material);user.right=Marker(user.root.transform,"Right hand",.11f,material);
            var nose=Marker(user.head,"Forward",.05f,material);nose.localPosition=new Vector3(0,0,.7f);nose.localScale=new Vector3(.2f,.2f,.65f);
            var label=new GameObject("Name",typeof(TextMesh));label.transform.SetParent(user.root.transform,false);user.label=label.transform;
            var text=label.GetComponent<TextMesh>();text.font=Resources.Load<Font>("SmartLayout/InterfaceFont");text.fontSize=48;text.characterSize=.006f;text.anchor=TextAnchor.MiddleCenter;text.color=Color.white;text.richText=false;
            var name=message.username??"用户";if(name.Contains("@"))name=name.Split('@')[0];if(name.Length>10)name=name.Substring(0,8)+"…";
            text.text=name+" · "+(message.clientType=="web"?"Web":"VR")+" · "+message.clientId.Substring(0,Math.Min(4,message.clientId.Length));
            if(text.font!=null)label.GetComponent<Renderer>().sharedMaterial=text.font.material;
            label.GetComponent<Renderer>().shadowCastingMode=UnityEngine.Rendering.ShadowCastingMode.Off;
            label.GetComponent<Renderer>().receiveShadows=false;
            users.Add(message.clientId,user);
        }
        if(Time.unscaledTime-user.seen>=5)user.fresh=true;
        user.pose=message.pose;user.seen=Time.unscaledTime;
    }
    Transform Marker(Transform parent,string name,float size,Material material)
    {
        var go=GameObject.CreatePrimitive(PrimitiveType.Sphere);go.name=name;go.transform.SetParent(parent,false);go.transform.localScale=Vector3.one*size;
        var collider=go.GetComponent<Collider>();collider.enabled=false;Destroy(collider);
        var renderer=go.GetComponent<Renderer>();renderer.sharedMaterial=material;renderer.shadowCastingMode=UnityEngine.Rendering.ShadowCastingMode.Off;
        return go.transform;
    }
    void Remove(string id){if(id!=null&&users.TryGetValue(id,out var user)){Destroy(user.root);users.Remove(id);}}
    void Clear(){foreach(var user in users.Values)if(user.root!=null)Destroy(user.root);users.Clear();}
    void OnDestroy(){if(network!=null){network.OnPlayerPose-=Receive;network.OnPlayerLeft-=Remove;network.OnPlayersCleared-=Clear;}Clear();if(vrMaterial!=null)Destroy(vrMaterial);if(webMaterial!=null)Destroy(webMaterial);}
}
