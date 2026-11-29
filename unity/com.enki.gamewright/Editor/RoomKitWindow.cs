using System;
using System.Collections.Generic;
using UnityEditor;
using UnityEngine;

namespace Enki.GameWright.Editor
{
    /// <summary>One blockout box in Unity space (metres, y up, centred).</summary>
    public struct KitPart
    {
        public string name, kind;   // kind: floor | wall | lintel | stair | pillar
        public Vector3 center, size;
        public KitPart(string name, string kind, Vector3 center, Vector3 size) { this.name = name; this.kind = kind; this.center = center; this.size = size; }
    }

    /// <summary>
    /// Parametric blockout pieces. Same metrics as gamewright/blockout.py (0.2 m walls, 2.2 m doors, 18 cm risers, 28 cm treads),
    /// built around the origin: north is +Z, east is +X.
    /// </summary>
    public static class RoomKit
    {
        public const float Wall = 0.2f, Slab = 0.2f, RiserMax = 0.18f, Tread = 0.28f;

        /// <summary>A room with evenly spaced door openings per side (N, S, E, W) and lintels above them.</summary>
        public static List<KitPart> Room(float w, float d, float h, int doorsN, int doorsS, int doorsE, int doorsW, float doorW = 1.2f, float doorH = 2.2f)
        {
            var parts = new List<KitPart> { new KitPart("Floor", "floor", new Vector3(0, -Slab / 2, 0), new Vector3(w, Slab, d)) };
            Side(parts, "N", doorsN, w + Wall, doorW, doorH, h, t => new Vector3(t, 0, d / 2), true);
            Side(parts, "S", doorsS, w + Wall, doorW, doorH, h, t => new Vector3(t, 0, -d / 2), true);
            Side(parts, "E", doorsE, d - Wall, doorW, doorH, h, t => new Vector3(w / 2, 0, t), false);
            Side(parts, "W", doorsW, d - Wall, doorW, doorH, h, t => new Vector3(-w / 2, 0, t), false);
            return parts;
        }

        static void Side(List<KitPart> parts, string side, int doors, float length, float doorW, float doorH, float h, Func<float, Vector3> at, bool alongX)
        {
            doors = Mathf.Clamp(doors, 0, Mathf.Max(0, Mathf.FloorToInt(length / (doorW + 0.6f))));
            float dw = Mathf.Min(doorW, length - 0.4f), dh = Mathf.Min(doorH, h);
            var cuts = new List<Vector2>();
            for (int i = 0; i < doors; i++)
            {
                float c = -length / 2 + length * (i + 1) / (doors + 1);
                cuts.Add(new Vector2(c - dw / 2, c + dw / 2));
            }
            float cursor = -length / 2;
            int k = 0;
            void Box(string name, string kind, float a, float b, float z0, float z1)
            {
                var mid = at((a + b) / 2);
                mid.y = (z0 + z1) / 2;
                var size = alongX ? new Vector3(b - a, z1 - z0, Wall) : new Vector3(Wall, z1 - z0, b - a);
                parts.Add(new KitPart(name, kind, mid, size));
            }
            foreach (var c in cuts)
            {
                if (c.x - cursor > 1e-4f) Box("Wall_" + side + "_" + (++k), "wall", cursor, c.x, 0, h);
                if (h - dh > 1e-4f) Box("Lintel_" + side + "_" + k, "lintel", c.x, c.y, dh, h);
                cursor = c.y;
            }
            if (length / 2 - cursor > 1e-4f) Box("Wall_" + side + "_" + (++k), "wall", cursor, length / 2, 0, h);
        }

        /// <summary>
        /// A corridor along a polyline (x, z) with a floor per segment and walls on both sides. At a turn the outer wall
        /// runs past the corner and the inner wall stops short, as in gamewright/blockout.py.
        /// </summary>
        public static List<KitPart> Corridor(IList<Vector2> pts, float width, float height)
        {
            var parts = new List<KitPart>();
            int n = pts.Count - 1;
            var dirs = new Vector2?[n];
            var lens = new float[n];
            for (int i = 0; i < n; i++)
            {
                var v = pts[i + 1] - pts[i];
                lens[i] = v.magnitude;
                dirs[i] = lens[i] > 1e-4f ? v / lens[i] : (Vector2?)null;
            }
            for (int i = 0; i < n; i++)
            {
                if (dirs[i] == null) continue;
                var u = dirs[i].Value;
                var nrm = new Vector2(-u.y, u.x);
                var prev = i > 0 ? dirs[i - 1] : null;
                var next = i + 1 < n ? dirs[i + 1] : null;
                float s0 = prev != null ? -width / 2 : 0, s1 = lens[i] + (next != null ? width / 2 : 0);
                var fm = pts[i] + u * ((s0 + s1) / 2);
                parts.Add(new KitPart("Floor_" + (i + 1), "floor", new Vector3(fm.x, -Slab / 2, fm.y),
                    new Vector3(Mathf.Abs(u.x) * (s1 - s0) + Mathf.Abs(nrm.x) * width, Slab, Mathf.Abs(u.y) * (s1 - s0) + Mathf.Abs(nrm.y) * width)));
                foreach (var sign in new[] { 1f, -1f })
                {
                    var o = nrm * sign;
                    float a = 0, b = lens[i];
                    if (prev != null) a = Vector2.Dot(o, -prev.Value) > 0 ? width / 2 : -(width / 2 + Wall);
                    if (next != null) b = Vector2.Dot(o, next.Value) > 0 ? lens[i] - width / 2 : lens[i] + width / 2 + Wall;
                    if (b - a <= 1e-4f) continue;
                    var c = pts[i] + u * ((a + b) / 2) + o * (width / 2 + Wall / 2);
                    parts.Add(new KitPart("Wall_" + (sign > 0 ? "L" : "R") + "_" + (i + 1), "wall", new Vector3(c.x, height / 2, c.y),
                        new Vector3(Mathf.Abs(u.x) * (b - a) + Mathf.Abs(o.x) * Wall, height, Mathf.Abs(u.y) * (b - a) + Mathf.Abs(o.y) * Wall)));
                }
            }
            return parts;
        }

        /// <summary>
        /// A switchback: flight A climbs half the rise towards +Z on the -X side, a half landing turns, flight B climbs the
        /// rest back towards -Z on the +X side, ending on a landing slab. Footprint: 2 x width across,
        /// ceil(steps / 2) treads + width along (the same layout gamewright/blockout.py builds in short stairwells).
        /// </summary>
        public static List<KitPart> Switchback(float rise, float width, float landing = 1.2f)
        {
            var parts = new List<KitPart>();
            int n = Mathf.Max(2, Mathf.CeilToInt(rise / RiserMax - 1e-4f));
            int n1 = (n + 1) / 2, n2 = n - n1;
            float riser = rise / n, turn = n1 * Tread;
            for (int i = 0; i < n1; i++)
            {
                float top = (i + 1) * riser;
                parts.Add(new KitPart("Step_" + (i + 1).ToString("00"), "stair", new Vector3(-width / 2, top / 2, (i + 0.5f) * Tread), new Vector3(width, top, Tread)));
            }
            parts.Add(new KitPart("Half_Landing", "stair", new Vector3(0, n1 * riser / 2, turn + width / 2), new Vector3(2 * width, n1 * riser, width)));
            for (int j = 0; j < n2; j++)
            {
                float top = (n1 + j + 1) * riser;
                parts.Add(new KitPart("Step_" + (n1 + j + 1).ToString("00"), "stair", new Vector3(width / 2, top / 2, turn - (j + 0.5f) * Tread), new Vector3(width, top, Tread)));
            }
            if (landing > 0)
                parts.Add(new KitPart("Landing", "floor", new Vector3(width / 2, rise - Slab / 2, turn - n2 * Tread - landing / 2), new Vector3(width, Slab, landing)));
            return parts;
        }

        /// <summary>A straight flight climbing towards +Z from z = 0, with a landing slab at the top.</summary>
        public static List<KitPart> Stairs(float rise, float width, float landing = 1.2f)
        {
            var parts = new List<KitPart>();
            int n = Mathf.Max(1, Mathf.CeilToInt(rise / RiserMax - 1e-4f));
            float riser = rise / n;
            for (int i = 0; i < n; i++)
            {
                float top = (i + 1) * riser;
                parts.Add(new KitPart("Step_" + (i + 1).ToString("00"), "stair", new Vector3(0, top / 2, (i + 0.5f) * Tread), new Vector3(width, top, Tread)));
            }
            if (landing > 0)
                parts.Add(new KitPart("Landing", "floor", new Vector3(0, rise - Slab / 2, n * Tread + landing / 2), new Vector3(width, Slab, landing)));
            return parts;
        }

        /// <summary>A room with doors and a grid of cover pillars kept clear of the walls and door lines.</summary>
        public static List<KitPart> Arena(float size, float h, int doorsPerSide, int pillarsPerRow, float pillar = 1.0f)
        {
            var parts = Room(size, size, h, doorsPerSide, doorsPerSide, doorsPerSide, doorsPerSide);
            if (pillarsPerRow <= 0) return parts;
            float inner = size - 8f;   // 4 m clear around the edge for the door approaches
            for (int i = 0; i < pillarsPerRow; i++)
                for (int j = 0; j < pillarsPerRow; j++)
                {
                    float x = pillarsPerRow == 1 ? 0 : -inner / 2 + inner * i / (pillarsPerRow - 1);
                    float z = pillarsPerRow == 1 ? 0 : -inner / 2 + inner * j / (pillarsPerRow - 1);
                    parts.Add(new KitPart("Pillar_" + (i + 1) + "_" + (j + 1), "pillar", new Vector3(x, h / 2, z), new Vector3(pillar, h, pillar)));
                }
            return parts;
        }
    }

    /// <summary>
    /// Window > GameWright Room Kit: drop one parametric blockout piece at the Scene view pivot. ProBuilder meshes when
    /// ProBuilder is installed. Pieces are for sketching and skip the 2D plan gate; whole levels go through GDD templates.
    /// </summary>
    public class RoomKitWindow : EditorWindow
    {
        enum Piece { Room, Corridor, Stairs, Arena }
        enum Bend { Straight, TurnLeft, TurnRight }

        Piece piece;
        float w = 10, d = 8, h = 3.4f, doorW = 1.2f, doorH = 2.2f;
        int dn = 1, ds = 1, de, dw;
        float corLen = 8, corW = 2.4f, corH = 3f, bendLen = 6;
        Bend bend;
        int stairFloors = 1;
        float stairW = 1.2f;
        bool switchback;
        float arenaSize = 24, arenaH = 8;
        int arenaDoors = 1, pillars = 3;
        bool snap = true;

        [MenuItem("Window/GameWright Room Kit")]
        static void Open() => GetWindow<RoomKitWindow>("Room Kit").minSize = new Vector2(280, 260);

        void OnGUI()
        {
            EditorGUILayout.HelpBox("Sketch pieces skip the 2D plan and approval. For whole levels, add a GDD template " +
                                    "(web planner, or `python -m gamewright template`) and build from the approved plan.", MessageType.None);
            piece = (Piece)EditorGUILayout.EnumPopup("Piece", piece);
            EditorGUILayout.Space(4);
            switch (piece)
            {
                case Piece.Room:
                    w = EditorGUILayout.Slider("Width (m)", w, 2.5f, 40);
                    d = EditorGUILayout.Slider("Depth (m)", d, 2.5f, 40);
                    h = EditorGUILayout.Slider("Height (m)", h, 2.4f, 12);
                    dn = EditorGUILayout.IntSlider("Doors north", dn, 0, 3);
                    ds = EditorGUILayout.IntSlider("Doors south", ds, 0, 3);
                    de = EditorGUILayout.IntSlider("Doors east", de, 0, 3);
                    dw = EditorGUILayout.IntSlider("Doors west", dw, 0, 3);
                    doorW = EditorGUILayout.Slider("Door width (m)", doorW, 0.9f, 4);
                    doorH = EditorGUILayout.Slider("Door height (m)", doorH, 2f, 4);
                    break;
                case Piece.Corridor:
                    corLen = EditorGUILayout.Slider("Length (m)", corLen, 1, 40);
                    corW = EditorGUILayout.Slider("Width (m)", corW, 1, 6);
                    corH = EditorGUILayout.Slider("Height (m)", corH, 2.4f, 6);
                    bend = (Bend)EditorGUILayout.EnumPopup("Shape", bend);
                    if (bend != Bend.Straight) bendLen = EditorGUILayout.Slider("After the turn (m)", bendLen, 1, 40);
                    break;
                case Piece.Stairs:
                    stairFloors = EditorGUILayout.IntSlider("Storeys (3.6 m each)", stairFloors, 1, 3);
                    stairW = EditorGUILayout.Slider("Width (m)", stairW, 0.9f, 4);
                    switchback = EditorGUILayout.Toggle(new GUIContent("Switchback", "Two half flights with a half landing; for short stairwells"), switchback);
                    int steps = Mathf.CeilToInt(stairFloors * 3.6f / RoomKit.RiserMax - 1e-4f);
                    EditorGUILayout.LabelField(switchback
                        ? string.Format("{0} steps; footprint {1:0.0} x {2:0.0} m + 1.2 m landing", steps, 2 * stairW, (steps + 1) / 2 * RoomKit.Tread + stairW)
                        : steps + " steps, " + (steps * RoomKit.Tread).ToString("0.0") + " m run + 1.2 m landing", EditorStyles.miniLabel);
                    break;
                case Piece.Arena:
                    arenaSize = EditorGUILayout.Slider("Size (m)", arenaSize, 12, 60);
                    arenaH = EditorGUILayout.Slider("Height (m)", arenaH, 4, 20);
                    arenaDoors = EditorGUILayout.IntSlider("Doors per side", arenaDoors, 0, 3);
                    pillars = EditorGUILayout.IntSlider("Pillars per row", pillars, 0, 5);
                    break;
            }
            EditorGUILayout.Space(6);
            snap = EditorGUILayout.Toggle("Snap to 1 m grid", snap);
            EditorGUILayout.LabelField("Builds as " + BlockoutBuilder.BoxKind + ".", EditorStyles.miniLabel);
            if (GUILayout.Button("Build at Scene view pivot", GUILayout.Height(28))) Build();
        }

        List<KitPart> Parts()
        {
            switch (piece)
            {
                case Piece.Room: return RoomKit.Room(w, d, h, dn, ds, de, dw, doorW, doorH);
                case Piece.Corridor:
                    var pts = new List<Vector2> { Vector2.zero, new Vector2(0, corLen) };
                    if (bend != Bend.Straight) pts.Add(new Vector2(bend == Bend.TurnLeft ? -bendLen : bendLen, corLen));
                    return RoomKit.Corridor(pts, corW, corH);
                case Piece.Stairs: return switchback ? RoomKit.Switchback(stairFloors * 3.6f, stairW) : RoomKit.Stairs(stairFloors * 3.6f, stairW);
                default: return RoomKit.Arena(arenaSize, arenaH, arenaDoors, pillars);
            }
        }

        void Build()
        {
            var at = SceneView.lastActiveSceneView != null ? SceneView.lastActiveSceneView.pivot : Vector3.zero;
            if (snap) at = new Vector3(Mathf.Round(at.x), Mathf.Round(at.y), Mathf.Round(at.z));
            var root = new GameObject("RoomKit_" + piece);
            Undo.RegisterCreatedObjectUndo(root, "GameWright Room Kit");
            root.transform.position = at;
            var mats = new Dictionary<string, Material>
            {
                ["floor"] = BlockoutBuilder.Mat("M_Blockout_Floor", new Color(.46f, .48f, .52f)),
                ["wall"] = BlockoutBuilder.Mat("M_Blockout_Wall", new Color(.66f, .68f, .71f)),
                ["lintel"] = BlockoutBuilder.Mat("M_Blockout_Lintel", new Color(.58f, .60f, .64f)),
                ["stair"] = BlockoutBuilder.Mat("M_Blockout_Stair", new Color(.80f, .62f, .30f)),
                ["pillar"] = BlockoutBuilder.Mat("M_Blockout_Pillar", new Color(.52f, .56f, .62f)),
            };
            foreach (var p in Parts())
            {
                var go = BlockoutBuilder.BoxFactory(p.name, p.size, mats.TryGetValue(p.kind, out var m) ? m : mats["wall"]);
                go.transform.SetParent(root.transform, false);
                go.transform.localPosition = p.center;
            }
            Selection.activeGameObject = root;
        }
    }
}
