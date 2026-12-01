using System.Collections.Generic;
using NUnit.Framework;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;
using UnityEngine.TestTools;

namespace SmartLayout.Tests
{
    /// <summary>
    /// End-to-end checks over the bundled room shells: loads the real prefab,
    /// mirrors the demo branch of <c>ObjLoaderManager.LoadModelRemote</c>, then
    /// resolves locators against it.
    ///
    /// This is the automated version of the menu-driven
    /// <c>CompleteRoomSmokeTest</c>, which could only ever be run by a human who
    /// remembered to click it.
    /// </summary>
    public class DemoRoomShellTests
    {
        private static IEnumerable<string> RoomNames() => ShellHelpers.RoomNames();

        [Test]
        public void EveryBundledRoomHasAPrefab()
        {
            string[] rooms = new List<string>(RoomNames()).ToArray();
            Assert.That(rooms.Length, Is.EqualTo(15), string.Join(", ", rooms));
        }

        [TestCaseSource(nameof(RoomNames))]
        public void BakedLocatorsResolveAgainstTheLoadedShell(string room)
        {
            GameObject prefab = Resources.Load<GameObject>("CompleteRooms/" + room);
            Assert.That(prefab, Is.Not.Null, "missing room prefab: " + room);

            Scene preview = EditorSceneManager.NewPreviewScene();
            var host = new GameObject("room-shell-verification-" + room);
            SceneManager.MoveGameObjectToScene(host, preview);
            try
            {
                Component loader = host.AddComponent(Gameplay.LoaderType);

                var holder = new GameObject("room-shell-demo-" + room);
                holder.transform.SetParent(host.transform, false);
                GameObject shell = Object.Instantiate(prefab, holder.transform);
                PrepareShell(loader, holder, room, holder.transform);

                Assert.That((Transform)Gameplay.ActiveSceneRoot.GetValue(loader),
                    Is.SameAs(holder.transform),
                    "the claimed scene root must be the holder, not the prefab root");

                // Step 0 addresses the scene-root list, which holds the prefab root.
                Assert.That(Resolve(loader, Locator(room, "0"), out Transform sceneRoot), Is.True);
                Assert.That(sceneRoot == shell.transform, Is.True, "step 0 is not the prefab root");

                // Room normalisation appends generated parts to the holder after the
                // root was claimed; the locator space was snapshotted before that, so
                // a locator can never address them.
                Assert.That(Resolve(loader, Locator(room, "1"), out _), Is.False,
                    "a locator resolved past the captured scene-root list");

                // OriginalFurniture is child 1 of the scene root in exporter group
                // order; its child 0 is the first baked prop of the room.
                Assert.That(Resolve(loader, Locator(room, "0.1.0"), out Transform furniture), Is.True,
                    "baked furniture locator does not resolve");
                Assert.That(furniture.parent.name, Is.EqualTo("OriginalFurniture"));

                Transform lamps = shell.transform.Find("OriginalLamps");
                if (lamps != null && lamps.childCount > 0)
                {
                    Assert.That(Resolve(loader, Locator(room, "0.2.0"), out Transform lamp), Is.True,
                        "baked lamp locator does not resolve");
                    Assert.That(lamp.parent.name, Is.EqualTo("OriginalLamps"));
                }
            }
            finally
            {
                Object.DestroyImmediate(host);
                EditorSceneManager.ClosePreviewScene(preview);
            }
        }

        /// <summary>
        /// The regression behind the holder: skipping it shifts every locator by
        /// one level, which resolves to real nodes of the wrong group instead of
        /// failing, so nothing looks broken until a prop stops dragging.
        /// </summary>
        [Test]
        public void ResolvingAgainstThePrefabRootInsteadOfTheHolderShiftsEveryPath()
        {
            const string room = "Guest_room";
            GameObject prefab = Resources.Load<GameObject>("CompleteRooms/" + room);
            if (prefab == null) Assert.Ignore("room prefab not available: " + room);

            Scene preview = EditorSceneManager.NewPreviewScene();
            var host = new GameObject("room-shell-offset-trap");
            SceneManager.MoveGameObjectToScene(host, preview);
            try
            {
                Component loader = host.AddComponent(Gameplay.LoaderType);

                var holder = new GameObject("room-shell-demo-" + room);
                holder.transform.SetParent(host.transform, false);
                GameObject shell = Object.Instantiate(prefab, holder.transform);

                // The mistake: claiming the prefab root as the scene root.
                PrepareShell(loader, holder, room, shell.transform);

                Assert.That(Resolve(loader, Locator(room, "0"), out Transform shifted), Is.True);
                Assert.That(shifted.name, Is.EqualTo("OriginalStructure"),
                    "without the holder, step 0 must land on the group one level too deep");
                Assert.That(shifted == shell.transform, Is.False);
            }
            finally
            {
                Object.DestroyImmediate(host);
                EditorSceneManager.ClosePreviewScene(preview);
            }
        }

        /// <summary>
        /// Drives the production entry point the way the demo branch does.
        ///
        /// <c>PrepareRoomModel</c> rewrites wall materials per instance
        /// (<c>renderer.materials</c>, so the bundled asset is not mutated), which
        /// Unity reports as an error when it happens outside play mode. The log is
        /// expected for exactly this call, so it is suppressed only here rather
        /// than for the whole suite; exceptions still fail the test.
        /// </summary>
        private static void PrepareShell(Component loader, GameObject holder, string room, Transform sceneRoot)
        {
            Gameplay.PendingSceneRoot.SetValue(loader, sceneRoot);

            bool previous = LogAssert.ignoreFailingMessages;
            LogAssert.ignoreFailingMessages = true;
            try
            {
                Gameplay.PrepareRoomModel.Invoke(loader, new object[] { holder, "demo-" + room });
            }
            finally
            {
                LogAssert.ignoreFailingMessages = previous;
            }
        }

        private static string Locator(string room, string path) => "demopart:" + room + ":" + path;

        private static bool Resolve(Component loader, string locator, out Transform node)
        {
            object[] arguments = { locator, null };
            bool resolved = (bool)Gameplay.TryResolveDemoNode.Invoke(loader, arguments);
            node = arguments[1] as Transform;
            return resolved;
        }
    }
}
