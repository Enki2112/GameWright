using System;
using System.Globalization;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;

namespace Enki.GameWright.Editor
{
    /// <summary>
    /// Grey-box blockout from an approved *.plan.json and the matching *.blockout.json the GameWright CLI writes
    /// (gamewright/blockout.py: rooms, walls split around door openings, lintels, corridors with closed corners,
    /// stair flights between floors with the opening cut in the floor above).
    /// Plan space is metres, x right, y down the page, z up; Unity position = (x, z, -y).
    /// With ProBuilder installed every part is an editable ProBuilder mesh (see ProBuilder/ProBuilderBoxes.cs);
    /// without it, plain cubes.
    /// </summary>
    public static class BlockoutBuilder
    {
        [Serializable] class Room { public string id, name, kind; public double x, y, w, d, height; public int floor; public string[] tags; }
        [Serializable] class Metrics { public double door_w = 1.2, corridor_w = 2.4; }
        [Serializable] class Plan { public string level; public Room[] rooms; public Metrics metrics; public bool approved; }
        [Serializable] class Part { public string group, name, kind, room, to, side; public float[] center, size; }
        [Serializable] class NavAgent { public float radius = 0.42f, height = 1.92f, max_step = 0.45f, max_slope = 45f; }
        [Serializable] class NavRoom { public string id, name; public float[] point; }
        [Serializable] class NavLink { public string name, kind, room, to; public float[] start, end; public float width; }
        [Serializable] class Nav { public NavAgent agent; public string start; public NavRoom[] rooms; public NavLink[] links; }
        [Serializable] class Blockout { public string level, signature; public Part[] parts, doors; public float[] player_start; public string[] warnings; public Nav nav; public AtmosphereBuilder.Atmosphere atmosphere; }

        /// <summary>Makes one box of the given size (centred pivot). Replaced by the ProBuilder factory when ProBuilder is installed.</summary>
        public static Func<string, Vector3, Material, GameObject> BoxFactory = CubeBox;
        public static string BoxKind = "cubes";

        /// <summary>What a NavMesh bake gets: the blockout root and the plan's player capsule (metres, degrees).</summary>
        public class NavBakeRequest { public GameObject root; public string level; public float radius, height, maxStep, maxSlope; }

        /// <summary>Bakes a NavMesh over the blockout and returns null, or a reason it could not. Set by the AI Navigation
        /// assembly (Navigation/NavMeshBake.cs) when com.unity.ai.navigation is installed.</summary>
        public static Func<NavBakeRequest, string> NavMeshBaker;

        /// <summary>A two-way NavMesh link (Unity space): through a door opening or up a stair flight.</summary>
        public struct NavLinkSpec { public string name, kind; public Vector3 start, end; public float width; }

        /// <summary>Adds NavMesh links under the blockout root and returns how many; set by the AI Navigation assembly.</summary>
        public static Func<GameObject, NavLinkSpec[], int> NavMeshLinker;

        public static void Build(string planPath)
        {
            var plan = JsonUtility.FromJson<Plan>(File.ReadAllText(planPath));
            if (plan == null || plan.rooms == null) { Fail("Could not read " + Path.GetFileName(planPath) + "."); return; }
            if (!plan.approved) { Fail("Approve the 2D plan first."); return; }

            var dataPath = planPath.Substring(0, planPath.Length - ".plan.json".Length) + ".blockout.json";
            if (!File.Exists(dataPath)) { Fail("No " + Path.GetFileName(dataPath) + " next to the plan. Run the GameWright CLI to generate it."); return; }
            var data = JsonUtility.FromJson<Blockout>(File.ReadAllText(dataPath));
            if (data == null || data.parts == null) { Fail("Could not read " + Path.GetFileName(dataPath) + "."); return; }
            if (data.signature != Signature(plan))
            {
                Fail(Path.GetFileName(dataPath) + " was made from a different version of this plan (rooms or door/corridor widths changed). " +
                     "Run the GameWright CLI again so the blockout matches what you approved.");
                return;
            }

            var rootName = "Blockout_" + plan.level;
            var existing = GameObject.Find(rootName);
            if (existing != null)
            {
                if (!EditorUtility.DisplayDialog("GameWright", rootName + " already exists in the scene. Replace it?", "Replace", "Cancel")) return;
                Undo.DestroyObjectImmediate(existing);
            }

            var root = new GameObject(rootName);
            Undo.RegisterCreatedObjectUndo(root, "GameWright Blockout");
            var mats = new System.Collections.Generic.Dictionary<string, Material>
            {
                ["floor"] = Mat("M_Blockout_Floor", new Color(.46f, .48f, .52f)),
                ["wall"] = Mat("M_Blockout_Wall", new Color(.66f, .68f, .71f)),
                ["lintel"] = Mat("M_Blockout_Lintel", new Color(.58f, .60f, .64f)),
                ["stair"] = Mat("M_Blockout_Stair", new Color(.80f, .62f, .30f)),
                ["prop"] = Mat("M_Blockout_Prop", new Color(.36f, .61f, .79f)),   // GDD props: grey-box proxies at real size
            };
            var names = plan.rooms.ToDictionary(r => r.id, r => r.name);
            var groups = new System.Collections.Generic.Dictionary<string, Transform>();
            Transform Group(string id)
            {
                if (groups.TryGetValue(id, out var t)) return t;
                t = new GameObject(names.TryGetValue(id, out var n) ? n : id).transform;
                t.SetParent(root.transform, false);
                return groups[id] = t;
            }

            foreach (var p in data.parts)
            {
                var size = ToUnitySize(p.size);
                if (size.x <= 0f || size.y <= 0f || size.z <= 0f) continue;
                var go = BoxFactory(p.name, size, mats.TryGetValue(p.kind, out var m) ? m : mats["wall"]);
                go.transform.SetParent(Group(p.group), false);
                go.transform.position = ToUnity(p.center);
            }
            foreach (var d in data.doors ?? new Part[0])
            {
                // Opening marker for the Wire stage (door logic, triggers); a trigger volume, never solid.
                var go = new GameObject(names.TryGetValue(d.to ?? "", out var to) ? "Door_to_" + to : d.name);
                go.transform.SetParent(Group(d.room ?? d.group), false);
                go.transform.position = ToUnity(d.center);
                var col = go.AddComponent<BoxCollider>();
                col.size = ToUnitySize(d.size);
                col.isTrigger = true;
            }
            if (data.player_start != null && data.player_start.Length == 3)
            {
                var start = new GameObject("PlayerStart");
                start.transform.SetParent(root.transform, false);
                start.transform.position = ToUnity(data.player_start) + Vector3.up * 0.1f;
            }

            Selection.activeGameObject = root;
            foreach (var w in data.warnings ?? new string[0]) Debug.LogWarning("[GameWright] " + w);
            Debug.Log(string.Format("[GameWright] Blockout built for {0}: {1} rooms, {2} parts ({3}), {4} door openings, {5} stair flight(s).",
                plan.level, plan.rooms.Length, data.parts.Length, BoxKind, data.doors?.Length ?? 0, data.parts.Count(p => p.kind == "stair" && p.name.EndsWith("_01"))));
            Debug.Log("[GameWright] Lighting and VFX: " + AtmosphereBuilder.Build(root, data.atmosphere, names) + ".");
            BakeAndCheck(root, plan.level, data.nav);
        }

        static void BakeAndCheck(GameObject root, string level, Nav nav)
        {
            if (nav == null || nav.rooms == null) { Debug.LogWarning("[GameWright] No NavMesh data in the blockout file; re-run the GameWright CLI."); return; }
            if (NavMeshBaker == null)
            {
                Debug.LogWarning("[GameWright] NavMesh not baked: install AI Navigation (com.unity.ai.navigation) and build the blockout again.");
                return;
            }
            var a = nav.agent ?? new NavAgent();
            var error = NavMeshBaker(new NavBakeRequest { root = root, level = level, radius = a.radius, height = a.height, maxStep = a.max_step, maxSlope = a.max_slope });
            if (error != null) { Debug.LogWarning("[GameWright] NavMesh: " + error); return; }
            // first on foot only, so a doorway or stair too tight for the agent shows up instead of being hidden by a link
            var onFoot = CheckReachability(nav, false);
            var links = (nav.links ?? new NavLink[0]).Select(l => new NavLinkSpec
                { name = l.name, kind = l.kind, start = ToUnity(l.start), end = ToUnity(l.end), width = l.width }).ToArray();
            int made = NavMeshLinker != null && links.Length > 0 ? NavMeshLinker(root, links) : 0;
            if (made == 0) { CheckReachability(nav, true); return; }
            var linked = CheckReachability(nav, true);
            Debug.Log(string.Format("[GameWright] NavMesh links: {0} ({1} doors, {2} stairs). Rooms reachable on foot: {3}; with links: {4} of {5}.",
                made, links.Count(l => l.kind == "door"), links.Count(l => l.kind == "stairs"), onFoot, linked, nav.rooms.Length));
            if (linked > onFoot)
                Debug.LogWarning(string.Format("[GameWright] NavMesh: {0} room(s) are only reachable through links, so a doorway, corridor or stair is " +
                    "too tight for the agent to walk (agent radius vs {1:0.0} m doors). Widen it in the plan or bake with a smaller agent.",
                    linked - onFoot, links.Where(l => l.kind == "door").Select(l => l.width).DefaultIfEmpty(1.2f).Min()));
        }

        /// <summary>Paths from the start room to every room's check point. With report, logs each unreachable room and a summary.
        /// Returns how many rooms are reachable.</summary>
        static int CheckReachability(Nav nav, bool report)
        {
            var startRoom = nav.rooms.FirstOrDefault(r => r.id == nav.start) ?? nav.rooms.FirstOrDefault();
            if (startRoom == null) return 0;
            if (!UnityEngine.AI.NavMesh.SamplePosition(ToUnity(startRoom.point), out var from, 1.5f, UnityEngine.AI.NavMesh.AllAreas))
            {
                if (report) Debug.LogWarning("[GameWright] NavMesh: no NavMesh at the start room " + startRoom.name + "; check the bake.");
                return 0;
            }
            var path = new UnityEngine.AI.NavMeshPath();
            int reachable = 0;
            foreach (var r in nav.rooms)
            {
                string why = null;
                if (!UnityEngine.AI.NavMesh.SamplePosition(ToUnity(r.point), out var to, 1.5f, UnityEngine.AI.NavMesh.AllAreas))
                    why = "no NavMesh near its floor centre";
                else if (!UnityEngine.AI.NavMesh.CalculatePath(from.position, to.position, UnityEngine.AI.NavMesh.AllAreas, path) ||
                         path.status != UnityEngine.AI.NavMeshPathStatus.PathComplete)
                    why = "no complete path from " + startRoom.name + " (a doorway, corridor or stair may be too tight for the agent)";
                if (why == null) reachable++;
                else if (report) Debug.LogWarning("[GameWright] NavMesh: " + r.name + " is not reachable: " + why + ".");
            }
            if (report) Debug.Log(string.Format("[GameWright] NavMesh: {0} of {1} rooms reachable from {2}.", reachable, nav.rooms.Length, startRoom.name));
            return reachable;
        }

        /// <summary>Same text as gamewright/blockout.py signature(): rooms then door/corridor widths, 3 decimals, invariant culture.</summary>
        static string Signature(Plan plan)
        {
            string F(double v) => (v == 0 ? 0.0 : v).ToString("F3", CultureInfo.InvariantCulture);
            var m = plan.metrics ?? new Metrics();
            var rooms = string.Join(";", plan.rooms.Select(r => string.Format(CultureInfo.InvariantCulture, "{0}:{1},{2},{3},{4},{5},{6}",
                r.id, F(r.x), F(r.y), F(r.w), F(r.d), r.floor, F(r.height))));
            return rooms + "|" + F(m.door_w) + "," + F(m.corridor_w);
        }

        static Vector3 ToUnity(float[] v) => new Vector3(v[0], v[2], -v[1]);
        static Vector3 ToUnitySize(float[] v) => new Vector3(v[0], v[2], v[1]);

        internal static Material Mat(string name, Color c) => new Material(Shader.Find(GameWrightUtil.LitShader())) { color = c, name = name };

        static GameObject CubeBox(string name, Vector3 size, Material m)
        {
            var b = GameObject.CreatePrimitive(PrimitiveType.Cube);
            b.name = name;
            b.transform.localScale = size;
            b.GetComponent<Renderer>().sharedMaterial = m;
            return b;
        }

        static void Fail(string message) => EditorUtility.DisplayDialog("GameWright", message, "OK");
    }
}
