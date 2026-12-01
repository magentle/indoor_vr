using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using UnityEngine;

namespace SmartLayout.Tests
{
    /// <summary>
    /// Reflection handle onto the gameplay code.
    ///
    /// The runtime scripts have no assembly definition, so they compile into the
    /// predefined <c>Assembly-CSharp</c>, and Unity forbids an assembly
    /// definition from referencing a predefined assembly. Moving 100+ files into
    /// their own asmdef would rewrite the whole reference graph, so the tests
    /// reach the gameplay types by reflection instead. The cost is that a rename
    /// is only caught when the suite runs, not by the compiler.
    /// </summary>
    internal static class Gameplay
    {
        internal const BindingFlags Any =
            BindingFlags.Instance | BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic;

        internal static readonly Assembly Assembly = Resolve();

        internal static readonly Type LoaderType = Assembly.GetType("ObjLoaderManager", throwOnError: true);

        internal static readonly MethodInfo IsDemoPrefab = Method("IsDemoPrefab");
        internal static readonly MethodInfo TryResolveDemoNode = Method("TryResolveDemoNode");
        internal static readonly MethodInfo PrepareRoomModel = Method("PrepareRoomModel");

        internal static readonly FieldInfo ActiveSceneRoot = Field("activeSceneRoot");
        internal static readonly FieldInfo ActiveSceneRootCount = Field("activeSceneRootCount");
        internal static readonly FieldInfo ActiveRoomModelId = Field("activeRoomModelId");
        internal static readonly FieldInfo PendingSceneRoot = Field("pendingSceneRoot");
        internal static readonly FieldInfo DemoShellParts = Field("demoShellParts");

        private static Assembly Resolve()
        {
            Assembly assembly = Type.GetType("ObjLoaderManager, Assembly-CSharp")?.Assembly
                ?? AppDomain.CurrentDomain.GetAssemblies()
                    .FirstOrDefault(candidate => candidate.GetName().Name == "Assembly-CSharp");
            if (assembly == null)
                throw new InvalidOperationException(
                    "Assembly-CSharp is not loaded; the gameplay scripts must compile before tests can bind.");
            return assembly;
        }

        private static MethodInfo Method(string name)
        {
            MethodInfo method = LoaderType.GetMethod(name, Any);
            if (method == null)
                throw new MissingMethodException(LoaderType.FullName, name);
            return method;
        }

        private static FieldInfo Field(string name)
        {
            FieldInfo field = LoaderType.GetField(name, Any);
            if (field == null)
                throw new MissingFieldException(LoaderType.FullName, name);
            return field;
        }

        /// <summary>Invokes the static locator predicate on the gameplay assembly.</summary>
        internal static bool MatchesDemoPrefab(string prefab) =>
            (bool)IsDemoPrefab.Invoke(null, new object[] { prefab });
    }

    /// <summary>
    /// A throw-away <c>ObjLoaderManager</c> in an empty scene graph, used to drive
    /// the locator contract without loading a room over the network.
    /// </summary>
    internal sealed class LoaderHarness : IDisposable
    {
        internal readonly GameObject Host;
        internal readonly Component Loader;

        internal LoaderHarness()
        {
            Host = new GameObject("demo-locator-test-host");
            Loader = Host.AddComponent(Gameplay.LoaderType);
        }

        /// <summary>Creates a child object and returns its transform.</summary>
        internal Transform Child(Transform parent, string name)
        {
            var child = new GameObject(name);
            child.transform.SetParent(parent, false);
            return child.transform;
        }

        /// <summary>
        /// Claims a scene root exactly the way <c>PrepareRoomModel</c> does, but
        /// without the room normalisation side effects. <paramref name="modelId"/>
        /// is the value the shell was loaded under, i.e. "demo-&lt;scene&gt;" for
        /// bundled rooms.
        /// </summary>
        internal void ClaimSceneRoot(Transform root, string modelId)
        {
            Gameplay.ActiveSceneRoot.SetValue(Loader, root);
            Gameplay.ActiveSceneRootCount.SetValue(Loader, root != null ? root.childCount : 0);
            Gameplay.ActiveRoomModelId.SetValue(Loader, modelId);
        }

        /// <summary>Runs the real locator against the current scene root.</summary>
        internal bool TryResolve(string prefab, out Transform node)
        {
            object[] arguments = { prefab, null };
            bool resolved = (bool)Gameplay.TryResolveDemoNode.Invoke(Loader, arguments);
            node = arguments[1] as Transform;
            return resolved;
        }

        internal Transform ActiveSceneRoot => (Transform)Gameplay.ActiveSceneRoot.GetValue(Loader);

        public void Dispose()
        {
            UnityEngine.Object.DestroyImmediate(Host);
        }
    }

    /// <summary>Shared assertions about a room shell that was just prepared.</summary>
    internal static class ShellHelpers
    {
        /// <summary>Names of every bundled complete-room prefab, sorted.</summary>
        internal static IEnumerable<string> RoomNames() =>
            UnityEditor.AssetDatabase
                .FindAssets("t:Prefab", new[] { "Assets/Resources/CompleteRooms" })
                .Select(UnityEditor.AssetDatabase.GUIDToAssetPath)
                .Select(System.IO.Path.GetFileNameWithoutExtension)
                .OrderBy(name => name, StringComparer.Ordinal);
    }
}
