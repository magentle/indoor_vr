using Cysharp.Threading.Tasks;
using UnityEngine;
using UnityEngine.SceneManagement;

public static class RoomSceneFlow
{
    public const string Lobby="WelcomeLobby";
    public const string Workspace="RoomWorkspace";
    public static bool Returning { get; private set; }
    public static async UniTask OpenWorkspace()
    {
        if(!Application.CanStreamedLevelBeLoaded(Workspace))throw new System.Exception("RoomWorkspace 未加入构建场景");
        await UnityEngine.SceneManagement.SceneManager.LoadSceneAsync(Workspace,LoadSceneMode.Single);
        await UniTask.Yield(); // scene-local Start subscriptions must be ready before loading events.
        foreach(var name in new[]{"RoomShells","SharedFurniture"})
        {
            var container=Container(name);
            if(container==null || container.position.sqrMagnitude>.000001f || Quaternion.Angle(container.rotation,Quaternion.identity)>.01f || (container.lossyScale-Vector3.one).sqrMagnitude>.000001f)
                throw new System.Exception("工作区坐标框架无效："+name+" 必须位于原点、无旋转、缩放为 1");
        }
    }
    public static async UniTask ReturnToLobby()
    {
        if(Returning)return;
        Returning=true;
        try {
            if(UnityEngine.SceneManagement.SceneManager.GetActiveScene().name!=Lobby)
                await UnityEngine.SceneManagement.SceneManager.LoadSceneAsync(Lobby,LoadSceneMode.Single);
            await UniTask.Yield();
            VRMenuController.Instance?.ShowMenu();
        } finally {Returning=false;}
    }
    public static Transform Container(string name)
    {
        var root=GameObject.Find("WorkspaceContent");
        return root!=null?root.transform.Find(name):null;
    }
}
