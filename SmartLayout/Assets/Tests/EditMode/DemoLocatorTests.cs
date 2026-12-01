using NUnit.Framework;
using UnityEngine;

namespace SmartLayout.Tests
{
    /// <summary>
    /// Pins the <c>demopart:&lt;scene&gt;:&lt;child-index path&gt;</c> locator
    /// contract on the Unity side.
    ///
    /// Baked furniture is addressed by child indices, never by node name, because
    /// importers are free to rewrite names. Every failure of this contract is
    /// silent: the prop still renders, it just stops being draggable, deletable
    /// or hideable. That is why the paths are pinned here rather than trusted.
    /// </summary>
    public class DemoLocatorTests
    {
        [TestCase("demopart:Guest_room:0.1.0", true)]
        [TestCase("DEMOPART:Guest_room:0.1.0", true)]
        [TestCase("demopart:", true)]
        [TestCase("demo:Guest_room", false)]
        [TestCase("demopart", false)]
        [TestCase("Guest_room", false)]
        [TestCase("3f2a9c11-0d4e-4b1a-9a2c-8e7d6c5b4a39", false)]
        [TestCase("", false)]
        [TestCase(null, false)]
        public void IsDemoPrefab_recognisesOnlyTheBakedLocatorPrefix(string prefab, bool expected)
        {
            Assert.That(Gameplay.MatchesDemoPrefab(prefab), Is.EqualTo(expected));
        }

        [TestCase("demopart:")]
        [TestCase("demopart:Guest_room")]
        [TestCase("demopart::0")]
        [TestCase("demopart:Guest_room:")]
        [TestCase("demopart:Guest_room:a")]
        [TestCase("demopart:Guest_room:0.b")]
        [TestCase("Guest_room:0")]
        [TestCase("")]
        [TestCase(null)]
        public void TryResolveDemoNode_rejectsMalformedLocators(string prefab)
        {
            using (var harness = new LoaderHarness())
            {
                // A real scene root is present, so a rejection cannot be an
                // artefact of the "no shell loaded" early-out.
                Transform root = harness.Child(harness.Host.transform, "SceneRoot");
                harness.Child(root, "OriginalStructure");
                harness.Child(root, "OriginalFurniture");
                harness.ClaimSceneRoot(root, "demo-Guest_room");

                Assert.That(harness.TryResolve(prefab, out Transform node), Is.False, prefab);
                Assert.That(node, Is.Null);
            }
        }

        [Test]
        public void TryResolveDemoNode_walksChildrenByIndex()
        {
            using (var harness = new LoaderHarness())
            {
                Transform root = harness.Child(harness.Host.transform, "SceneRoot");
                Transform structure = harness.Child(root, "OriginalStructure");
                Transform furniture = harness.Child(root, "OriginalFurniture");
                Transform chairA = harness.Child(furniture, "Chair_A");
                Transform chairB = harness.Child(furniture, "Chair_B");
                harness.ClaimSceneRoot(root, "demo-Guest_room");

                Assert.That(harness.TryResolve("demopart:Guest_room:0", out Transform first), Is.True);
                Assert.AreSame(structure, first);

                // The first index addresses the scene-root list, which is why the
                // Unity shell must sit one level below a holder: the prefab root
                // plays the glTF scene-root role, and OriginalFurniture is its
                // child 1 in exporter group order.
                Assert.That(harness.TryResolve("demopart:Guest_room:1", out Transform second), Is.True);
                Assert.AreSame(furniture, second);

                Assert.That(harness.TryResolve("demopart:Guest_room:1.1", out Transform secondChild), Is.True);
                Assert.AreSame(chairB, secondChild);

                Assert.That(harness.TryResolve("demopart:Guest_room:1.0", out Transform firstChild), Is.True);
                Assert.AreSame(chairA, firstChild);
            }
        }

        [TestCase("demopart:Guest_room:3")]
        [TestCase("demopart:Guest_room:99")]
        [TestCase("demopart:Guest_room:-1")]
        [TestCase("demopart:Guest_room:1.2")]
        [TestCase("demopart:Guest_room:1.1.0")]
        public void TryResolveDemoNode_rejectsOutOfRangeIndices(string prefab)
        {
            using (var harness = new LoaderHarness())
            {
                Transform root = harness.Child(harness.Host.transform, "SceneRoot");
                harness.Child(root, "OriginalStructure");
                Transform furniture = harness.Child(root, "OriginalFurniture");
                harness.Child(furniture, "Chair_A");
                harness.Child(furniture, "Chair_B");
                harness.ClaimSceneRoot(root, "demo-Guest_room");

                Assert.That(harness.TryResolve(prefab, out _), Is.False, prefab);
            }
        }

        [Test]
        public void TryResolveDemoNode_cannotAddressTheShellPartsThisCodeGenerates()
        {
            using (var harness = new LoaderHarness())
            {
                Transform root = harness.Child(harness.Host.transform, "SceneRoot");
                harness.Child(root, "OriginalStructure");
                harness.Child(root, "OriginalFurniture");
                harness.ClaimSceneRoot(root, "demo-Guest_room");

                // PrepareRoomModel appends a generated floor and walls to the same
                // parent after claiming the root. The locator space is the child
                // count captured at claim time, so those must stay unreachable:
                // otherwise a prop path could resolve to geometry this code made.
                harness.Child(root, "RoomPlacementFloorCollider");
                harness.Child(root, "GeneratedWall_0");
                Assert.That(root.childCount, Is.EqualTo(4));

                Assert.That(harness.TryResolve("demopart:Guest_room:2", out _), Is.False);
                Assert.That(harness.TryResolve("demopart:Guest_room:3", out _), Is.False);
                Assert.That(harness.TryResolve("demopart:Guest_room:1", out Transform furniture), Is.True);
                Assert.That(furniture.name, Is.EqualTo("OriginalFurniture"));
            }
        }

        [Test]
        public void TryResolveDemoNode_foldsTheDemoPrefixExactlyOnce()
        {
            using (var harness = new LoaderHarness())
            {
                Transform root = harness.Child(harness.Host.transform, "SceneRoot");
                harness.Child(root, "OriginalStructure");
                harness.ClaimSceneRoot(root, "demo-Guest_room");

                // Locators carry the bare scene id while rooms load as
                // "demo-<scene>"; folding the prefix is what makes them meet.
                Assert.That(harness.TryResolve("demopart:Guest_room:0", out _), Is.True);

                // Folding twice would make the id never match, so the prefixed
                // form must not be accepted as well.
                Assert.That(harness.TryResolve("demopart:demo-Guest_room:0", out _), Is.False);

                // Shells are matched case-insensitively, as elsewhere on the wire.
                harness.ClaimSceneRoot(root, "Kitchen");
                Assert.That(harness.TryResolve("demopart:kitchen:0", out _), Is.True);
            }
        }

        [Test]
        public void TryResolveDemoNode_refusesLocatorsForAnotherRoomsShell()
        {
            using (var harness = new LoaderHarness())
            {
                Transform root = harness.Child(harness.Host.transform, "SceneRoot");
                harness.Child(root, "OriginalStructure");
                harness.ClaimSceneRoot(root, "demo-Guest_room");

                Assert.That(harness.TryResolve("demopart:Kitchen:0", out Transform node), Is.False);
                Assert.That(node, Is.Null);
            }
        }

        [Test]
        public void TryResolveDemoNode_returnsFalseBeforeAShellIsLoaded()
        {
            using (var harness = new LoaderHarness())
            {
                Assert.That(harness.TryResolve("demopart:Guest_room:0", out Transform node), Is.False);
                Assert.That(node, Is.Null);
            }
        }
    }
}
