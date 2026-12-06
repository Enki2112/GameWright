#if GAMEWRIGHT_AI_NAVIGATION
using System.IO;
using Unity.AI.Navigation;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.AI;

namespace Enki.GameWright.Editor.NavigationSupport
{
    /// <summary>
    /// Compiled only when com.unity.ai.navigation is installed (see this folder's asmdef). Bakes a NavMeshSurface over the
    /// blockout and saves its data the way the AI Navigation package does (NavMesh-*.asset next to the scene).
    /// </summary>
    [InitializeOnLoad]
    static class NavMeshBake
    {
        static NavMeshBake()
        {
            BlockoutBuilder.NavMeshBaker = Bake;
            BlockoutBuilder.NavMeshLinker = Link;
            WireBuilder.NavExclude = go =>
            {
                var m = go.GetComponent<NavMeshModifier>();
                if (m == null) m = go.AddComponent<NavMeshModifier>();
                m.ignoreFromBuild = true;
                m.applyToChildren = true;
            };
        }

        /// <summary>One two-way NavMeshLink per door opening and stair flight, for the agent type the surface was baked with.</summary>
        static int Link(GameObject root, BlockoutBuilder.NavLinkSpec[] links)
        {
            var surface = root.GetComponent<NavMeshSurface>();
            int agent = surface != null ? surface.agentTypeID : NavMesh.GetSettingsByIndex(0).agentTypeID;
            var parent = new GameObject("NavMesh Links").transform;
            Undo.RegisterCreatedObjectUndo(parent.gameObject, "GameWright NavMesh links");
            parent.SetParent(root.transform, false);
            foreach (var l in links)
            {
                var go = new GameObject("NavLink_" + l.name);
                go.transform.SetParent(parent, false);
                var mid = (l.start + l.end) / 2;
                go.transform.position = mid;
                var link = go.AddComponent<NavMeshLink>();
                link.agentTypeID = agent;
                link.startPoint = go.transform.InverseTransformPoint(l.start);
                link.endPoint = go.transform.InverseTransformPoint(l.end);
                link.width = l.width;
                link.bidirectional = true;
                link.UpdateLink();
            }
            return links.Length;
        }

        static string Bake(BlockoutBuilder.NavBakeRequest req)
        {
            var surface = req.root.GetComponent<NavMeshSurface>();   // not ??: Unity's fake-null objects defeat it
            if (surface == null) surface = Undo.AddComponent<NavMeshSurface>(req.root);
            surface.collectObjects = CollectObjects.Children;          // only the blockout; door trigger boxes have no mesh
            surface.useGeometry = NavMeshCollectGeometry.RenderMeshes;
            surface.agentTypeID = PickAgent(req, out var agentNote);
            surface.BuildNavMesh();
            if (surface.navMeshData == null) return "the bake produced no data.";

            var folder = TargetFolder();
            var assetPath = folder + "/NavMesh-Blockout_" + req.level + ".asset";
            if (AssetDatabase.LoadAssetAtPath<NavMeshData>(assetPath) != null) AssetDatabase.DeleteAsset(assetPath);
            AssetDatabase.CreateAsset(surface.navMeshData, assetPath);
            EditorSceneManager.MarkSceneDirty(req.root.scene);
            Debug.Log("[GameWright] NavMesh baked to " + assetPath + ". " + agentNote);
            return null;
        }

        /// <summary>The agent type that fits the plan's capsule most closely without being smaller; the first type otherwise.</summary>
        static int PickAgent(BlockoutBuilder.NavBakeRequest req, out string note)
        {
            int best = NavMesh.GetSettingsByIndex(0).agentTypeID;
            float bestRadius = float.MaxValue;
            for (int i = 0; i < NavMesh.GetSettingsCount(); i++)
            {
                var s = NavMesh.GetSettingsByIndex(i);
                if (s.agentRadius + 1e-3f >= req.radius && s.agentHeight + 1e-3f >= req.height && s.agentRadius < bestRadius)
                {
                    best = s.agentTypeID;
                    bestRadius = s.agentRadius;
                }
            }
            var chosen = NavMesh.GetSettingsByID(best);
            note = string.Format("Agent '{0}': radius {1:0.00} m, height {2:0.00} m, step {3:0.00} m, slope {4:0}°; the plan's capsule is radius {5:0.00} m, height {6:0.00} m, step {7:0.00} m.",
                NavMesh.GetSettingsNameFromID(best), chosen.agentRadius, chosen.agentHeight, chosen.agentClimb, chosen.agentSlope,
                req.radius, req.height, req.maxStep);
            if (chosen.agentRadius + 1e-3f < req.radius || chosen.agentHeight + 1e-3f < req.height)
                note += " No agent type is as big as the capsule; add one in Window > AI > Navigation > Agents for an exact bake.";
            return best;
        }

        static string TargetFolder()
        {
            var scenePath = EditorSceneManager.GetActiveScene().path;
            var folder = string.IsNullOrEmpty(scenePath) ? "Assets/GameWright"
                : Path.Combine(Path.GetDirectoryName(scenePath), Path.GetFileNameWithoutExtension(scenePath)).Replace('\\', '/');
            if (!Directory.Exists(folder)) Directory.CreateDirectory(folder);
            return folder;
        }
    }
}
#endif
