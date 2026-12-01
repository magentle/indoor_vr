#if UNITY_EDITOR
using System;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
public static class SplitRoomScenes
{
    [MenuItem("Tools/SmartLayout/Create Separated Room Scenes")]
    public static void Build()
    {
        if(EditorApplication.isPlaying)throw new InvalidOperationException("Exit Play first");
        var source=UnityEngine.SceneManagement.SceneManager.GetActiveScene();
        if(source.name!="Empty Platform")throw new InvalidOperationException("Open accepted Empty Platform first");
        const string lobby="Assets/Scenes/WelcomeLobby.unity", workspace="Assets/Scenes/RoomWorkspace.unity";
        if(System.IO.File.Exists(lobby)||System.IO.File.Exists(workspace))throw new InvalidOperationException("Split scenes already exist; will not overwrite");
        // Save a COPY of the live scene, including unsaved user edits; original remains untouched.
        EditorSceneManager.SaveScene(source,lobby,true);
        var working=EditorSceneManager.OpenScene(lobby,OpenSceneMode.Single);
        EditorSceneManager.SaveScene(working,workspace,true);
        working=EditorSceneManager.OpenScene(workspace,OpenSceneMode.Single);
        foreach(var go in working.GetRootGameObjects())if(go.name!="XR-objects")UnityEngine.Object.DestroyImmediate(go);
        var root=new GameObject("WorkspaceContent");
        foreach(var name in new[]{"RoomShells","SharedFurniture","Players","UserInterface"})new GameObject(name).transform.SetParent(root.transform,false);
        var xr=GameObject.Find("XR-objects");if(xr!=null)xr.transform.SetParent(root.transform.Find("Players"),true);
        var c=Camera.main;if(c!=null){c.clearFlags=CameraClearFlags.SolidColor;c.backgroundColor=new Color(.19f,.20f,.22f);}
        PrototypeRoomEnvironment.ConfigureWorkspaceLighting();
        EditorSceneManager.SaveScene(working);
        var scenes=EditorBuildSettings.scenes.ToList();
        scenes.Add(new EditorBuildSettingsScene(lobby,true));scenes.Add(new EditorBuildSettingsScene(workspace,true));
        EditorBuildSettings.scenes=scenes.ToArray();
        EditorSceneManager.OpenScene(lobby,OpenSceneMode.Single);
        AssetDatabase.SaveAssets();
    }
}
#endif
