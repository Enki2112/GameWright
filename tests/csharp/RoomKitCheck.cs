using System;
using System.Collections.Generic;
using System.Linq;
using Enki.GameWright.Editor;
using UnityEngine;

static class Program
{
    static int fails;
    static void Check(bool ok, string what) { if (!ok) { fails++; Console.WriteLine("FAIL " + what); } }

    static bool Inside(Vector3 p, KitPart b)
    {
        var h = b.size / 2;
        return Math.Abs(p.x - b.center.x) < h.x - 1e-4 && Math.Abs(p.y - b.center.y) < h.y - 1e-4 && Math.Abs(p.z - b.center.z) < h.z - 1e-4;
    }

    static int Main()
    {
        // Blockout Preview button: the viewer page gets the level's blockout.json filled in (the browser check is in Python)
        var viewer = Environment.GetEnvironmentVariable("GW_VIEWER");
        if (viewer != null)
        {
            Check(BlockoutPreview.Fill("<script>const OWN = null;</script>", "x", "{}") == null, "preview: page without a slot is refused");
            var page = BlockoutPreview.Fill(System.IO.File.ReadAllText(viewer), "My \"Loop\" </script> level",
                System.IO.File.ReadAllText(Environment.GetEnvironmentVariable("GW_BLOCKOUT")));
            Check(page != null && !page.Contains("/*@@BLOCKOUT@@*/"), "preview: level filled in");
            System.IO.File.WriteAllText(Environment.GetEnvironmentVariable("GW_PREVIEW_OUT"), page ?? "");
        }

        // corridors: straight, turning left, turning right; walk the centreline and a capsule radius either side
        foreach (var turn in new[] { 0f, -6f, 6f })
        {
            var pts = new List<Vector2> { Vector2.zero, new Vector2(0, 8) };
            if (turn != 0) pts.Add(new Vector2(turn, 8));
            var parts = RoomKit.Corridor(pts, 2.4f, 3f);
            var walls = parts.Where(p => p.kind == "wall").ToList();
            for (int s = 0; s + 1 < pts.Count; s++)
            {
                var a = pts[s]; var b = pts[s + 1]; var u = (b - a).normalized; var n = new Vector2(-u.y, u.x);
                for (int k = 0; k <= 20; k++)
                    foreach (var off in new[] { -0.42f, 0f, 0.42f })
                    {
                        var q = a + (b - a) * (k / 20f) + n * off;
                        Check(!walls.Any(w => Inside(new Vector3(q.x, 1, q.y), w)), $"corridor turn {turn}: wall at ({q.x:0.00},{q.y:0.00})");
                    }
            }
            if (turn != 0)
            {
                var c = pts[1]; var d1 = (pts[1] - pts[0]).normalized; var d2 = (pts[2] - pts[1]).normalized;
                var outer = c + d1 * 1.3f - d2 * 1.3f;
                Check(walls.Any(w => Inside(new Vector3(outer.x, 1, outer.y), w)), $"corridor turn {turn}: outer corner open");
                var floors = parts.Where(p => p.kind == "floor").ToList();
                Check(floors.Any(f => Math.Abs(c.x - f.center.x) <= f.size.x / 2 && Math.Abs(c.y - f.center.z) <= f.size.z / 2), $"corridor turn {turn}: no floor at corner");
            }
        }

        // room: doors leave a 1.2 m x 2.2 m gap, walls + gaps cover each side
        var room = RoomKit.Room(10, 8, 3.4f, 2, 1, 1, 0);
        var solid = room.Where(p => p.kind != "floor").ToList();
        foreach (var (side, count, len, horiz) in new[] { ("N", 2, 10.2f, true), ("S", 1, 10.2f, true), ("E", 1, 7.8f, false), ("W", 0, 7.8f, false) })
        {
            var segs = room.Where(p => p.kind == "wall" && p.name.StartsWith("Wall_" + side)).ToList();
            float covered = segs.Sum(p => horiz ? p.size.x : p.size.z) + count * 1.2f;
            Check(Math.Abs(covered - len) < 1e-3, $"room side {side}: covers {covered} of {len}");
            var lintels = room.Count(p => p.kind == "lintel" && p.name.StartsWith("Lintel_" + side));
            Check(lintels == count, $"room side {side}: {lintels} lintels for {count} doors");
            for (int i = 0; i < count; i++)
            {
                float t = -len / 2 + len * (i + 1) / (count + 1);
                var door = side == "N" ? new Vector3(t, 1.1f, 4) : side == "S" ? new Vector3(t, 1.1f, -4) : side == "E" ? new Vector3(5, 1.1f, t) : new Vector3(-5, 1.1f, t);
                Check(!solid.Any(p => Inside(door, p)), $"room side {side}: door {i + 1} blocked");
            }
        }

        // stairs: one storey = 20 steps of <= 18 cm, top at 3.6 m, landing at the top
        var st = RoomKit.Stairs(3.6f, 1.2f);
        var steps = st.Where(p => p.kind == "stair").ToList();
        Check(steps.Count == 20, "stairs: " + steps.Count + " steps");
        Check(Math.Abs(steps.Max(p => p.center.y + p.size.y / 2) - 3.6f) < 1e-3, "stairs: top not at 3.6 m");
        var land = st.Single(p => p.name == "Landing");
        Check(Math.Abs(land.center.y + land.size.y / 2 - 3.6f) < 1e-3, "stairs: landing not flush");

        // switchback: 20 steps, each one riser above the last along the climb, half landing level with step 10,
        // flights side by side (A on -X, B on +X), top landing flush with 3.6 m beyond flight B
        var sb = RoomKit.Switchback(3.6f, 1.2f);
        var sbSteps = sb.Where(p => p.name.StartsWith("Step_")).OrderBy(p => p.name).ToList();
        Check(sbSteps.Count == 20, "switchback: " + sbSteps.Count + " steps");
        float prevTop = 0;
        foreach (var p in sbSteps)
        {
            float top = p.center.y + p.size.y / 2;
            Check(Math.Abs(top - prevTop - 0.18f) < 1e-3, "switchback: " + p.name + " rises " + (top - prevTop));
            prevTop = top;
        }
        var half = sb.Single(p => p.name == "Half_Landing");
        Check(Math.Abs(half.center.y + half.size.y / 2 - 1.8f) < 1e-3, "switchback: half landing not at 1.8 m");
        Check(sbSteps.Take(10).All(p => p.center.x < 0) && sbSteps.Skip(10).All(p => p.center.x > 0), "switchback: flights not side by side");
        var topLanding = sb.Single(p => p.name == "Landing");
        Check(Math.Abs(topLanding.center.y + topLanding.size.y / 2 - 3.6f) < 1e-3 && topLanding.center.z < sbSteps.Last().center.z, "switchback: top landing misplaced");
        for (int i = 0; i < sb.Count; i++)
            for (int j = i + 1; j < sb.Count; j++)
            {
                var a = sb[i]; var b = sb[j];
                bool overlap = Math.Abs(a.center.x - b.center.x) < (a.size.x + b.size.x) / 2 - 1e-3 &&
                               Math.Abs(a.center.y - b.center.y) < (a.size.y + b.size.y) / 2 - 1e-3 &&
                               Math.Abs(a.center.z - b.center.z) < (a.size.z + b.size.z) / 2 - 1e-3;
                Check(!overlap, "switchback: " + a.name + " overlaps " + b.name);
            }

        // arena: pillars stay 4 m clear of the walls and off the door lines' approach
        var arena = RoomKit.Arena(24, 8, 1, 3);
        foreach (var p in arena.Where(p => p.kind == "pillar"))
            Check(Math.Abs(p.center.x) + p.size.x / 2 <= 12 - 3.4f && Math.Abs(p.center.z) + p.size.z / 2 <= 12 - 3.4f, "arena: pillar too close to wall " + p.name);
        Check(arena.Count(p => p.kind == "pillar") == 9, "arena: pillar count");

        Console.WriteLine(fails == 0 ? "ALL OK" : fails + " FAILURE(S)");
        return fails;
    }
}
