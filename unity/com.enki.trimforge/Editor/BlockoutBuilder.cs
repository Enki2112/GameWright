using System;
using System.IO;
using UnityEditor;
using UnityEngine;

namespace Enki.TrimForge.Editor
{
    /// <summary>Grey-box blockout from an approved *.plan.json (metres; plan X → Unity X, plan Y → Unity -Z).</summary>
    public static class BlockoutBuilder
    {
        [Serializable] class Room { public string id, name, kind; public float x, y, w, d, height; public int floor; public string[] tags; public string music; }
        [Serializable] class Corridor { public string a, b; public float width; public int floor; public float[][] points; }
        [Serializable] class Plan { public string level; public Room[] rooms; public bool approved; }

        const float FloorHeight = 3.6f, Wall = 0.2f;

        public static void Build(string planPath)
        {
            var json = File.ReadAllText(planPath);
            var plan = JsonUtility.FromJson<Plan>(json);
            if (!plan.approved) { EditorUtility.DisplayDialog("TrimForge", "Approve the 2D plan first.", "OK"); return; }
            var root = new GameObject("Blockout_" + plan.level);
            Undo.RegisterCreatedObjectUndo(root, "TrimForge Blockout");
            var pipe = TrimForgeAssetBuilder.Pipeline();
            var mat = new Material(Shader.Find(pipe == "hdrp" ? "HDRP/Lit" : pipe == "urp" ? "Universal Render Pipeline/Lit" : "Standard"))
            { color = new Color(.62f, .64f, .67f), name = "M_Blockout" };
            foreach (var r in plan.rooms)
            {
                var g = new GameObject(r.name);
                g.transform.SetParent(root.transform);
                float y0 = r.floor * FloorHeight;
                var c = new Vector3(r.x + r.w / 2f, y0, -(r.y + r.d / 2f));
                Box(g, "Floor", c + Vector3.down * 0.1f, new Vector3(r.w, 0.2f, r.d), mat);
                if (r.kind != "outdoor")
                {
                    Box(g, "Wall_N", c + new Vector3(0, r.height / 2f, r.d / 2f), new Vector3(r.w, r.height, Wall), mat);
                    Box(g, "Wall_S", c + new Vector3(0, r.height / 2f, -r.d / 2f), new Vector3(r.w, r.height, Wall), mat);
                    Box(g, "Wall_E", c + new Vector3(r.w / 2f, r.height / 2f, 0), new Vector3(Wall, r.height, r.d), mat);
                    Box(g, "Wall_W", c + new Vector3(-r.w / 2f, r.height / 2f, 0), new Vector3(Wall, r.height, r.d), mat);
                }
                if (Array.IndexOf(r.tags ?? new string[0], "start") >= 0) new GameObject("PlayerStart").transform.SetPositionAndRotation(c + Vector3.up * 0.1f, Quaternion.identity);
            }
            // Corridors and door openings are cut by the next pass (CSG/ProBuilder) — see docs/SPEC.md stage 4.
            Selection.activeGameObject = root;
            Debug.Log("[TrimForge] Blockout built for " + plan.level + " (" + plan.rooms.Length + " rooms). Doors/corridors: next pass.");
        }

        static void Box(GameObject parent, string name, Vector3 centre, Vector3 size, Material m)
        {
            var b = GameObject.CreatePrimitive(PrimitiveType.Cube);
            b.name = name;
            b.transform.SetParent(parent.transform);
            b.transform.position = centre;
            b.transform.localScale = size;
            b.GetComponent<Renderer>().sharedMaterial = m;
        }
    }
}
