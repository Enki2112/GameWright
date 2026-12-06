using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;
using UnityEngine.AI;

namespace Enki.GameWright.Editor
{
    /// <summary>
    /// Stage 6, Wire: builds &lt;level&gt;.wire.json (python -m gamewright wire) into GameWright's runtime components under
    /// the blockout: the mission state machine, triggers, locked doors, spawners, pickups, checkpoints, music zones with
    /// crossfades, the SFX map, cutscene hooks and a HUD. Prefabs, clips and UI templates are used when the project has an
    /// asset with the right name (actor id, item id, music_&lt;zone&gt;, sfx_&lt;id&gt;, UI_&lt;Screen&gt;); otherwise placeholders.
    /// </summary>
    public static class WireBuilder
    {
        [Serializable] public class Objective { public string id, text, kind, room, item, next, trigger; public int count = 1; public string[] targets; }
        [Serializable] public class Mission { public string id, name, start; public Objective[] objectives; public string[] rewards; }
        [Serializable] public class Trigger { public string id, type, objective, room, item, actor; public float[] center, size; public string[] spawners; public int count = 1; }
        [Serializable] public class Lock { public string id, door, room, to, key, why; public float[] center, size; }
        [Serializable] public class Checkpoint { public string id, room, why, on; public float[] position; }
        [Serializable] public class Spawner { public string id, actor, name, role, room, behaviour; public int count; }   // points: SpawnPoints()
        [Serializable] public class Pickup { public string id, item, name, kind, room, objective; public float[] position; }
        [Serializable] public class Companion { public string id, actor, name, follow; public float[] position; }
        [Serializable] public class Music { public string id, room, zone, why; public float[] center, size; public float crossfade; }
        [Serializable] public class Sfx { public string id, name, trigger, @event, why, clip; }
        [Serializable] public class Screen { public string id, name, kind, template; }
        [Serializable] public class Save { public int slots; public string[] autosave_on, data; }
        [Serializable] public class Cutscene { public string id, name, @event, exit; }
        [Serializable]
        public class Wire
        {
            public string level, signature; public float[] player_start;
            public Mission[] missions; public Trigger[] triggers; public Lock[] locks; public Checkpoint[] checkpoints;
            public Spawner[] spawners; public Pickup[] pickups; public Companion[] companions; public Music[] music; public Sfx[] sfx; public Screen[] ui;
            public Save save; public Cutscene[] cutscenes; public string[] notes;
        }

        public static string DataPath(string planPath) => planPath.Substring(0, planPath.Length - ".plan.json".Length) + ".wire.json";

        /// <summary>Keeps a subtree out of NavMesh bakes (a NavMeshModifier set to ignore); set by the AI Navigation assembly.
        /// Locked doors carve the NavMesh at runtime instead, so the opening comes back when they unlock.</summary>
        public static Action<GameObject> NavExclude;

        static Vector3 U(float[] v) => v == null || v.Length < 3 ? Vector3.zero : new Vector3(v[0], v[2], -v[1]);
        static Vector3 USize(float[] v) => v == null || v.Length < 3 ? Vector3.one : new Vector3(v[0], v[2], v[1]);

        public static void Build(string planPath)
        {
            var path = DataPath(planPath);
            if (!File.Exists(path)) { GameWrightUtil.Fail("No " + Path.GetFileName(path) + ". Run: python -m gamewright wire <out>"); return; }
            var text = File.ReadAllText(path);
            var data = JsonUtility.FromJson<Wire>(text);
            var root = data != null ? GameObject.Find("Blockout_" + data.level) : null;
            if (root == null) { GameWrightUtil.Fail("Build the blockout first (Blockout button)."); return; }
            Debug.Log("[GameWright] Wire: " + Build(root, data, SpawnPoints(text), JsonNames.Read(text, "names")));
        }

        /// <summary>Spawner points are nested arrays, which JsonUtility cannot read: parse them by hand, by spawner id.</summary>
        public static Dictionary<string, List<Vector3>> SpawnPoints(string json)
        {
            var map = new Dictionary<string, List<Vector3>>();
            int at = json.IndexOf("\"spawners\"", StringComparison.Ordinal);
            if (at < 0) return map;
            var rx = new System.Text.RegularExpressions.Regex("\"id\"\\s*:\\s*\"([^\"]+)\"[^{}]*?\"points\"\\s*:\\s*\\[((?:\\s*\\[[^\\]]*\\]\\s*,?)*)\\s*\\]");
            int end = json.IndexOf("\"pickups\"", at, StringComparison.Ordinal);
            var section = json.Substring(at, (end > at ? end : json.Length) - at);
            foreach (System.Text.RegularExpressions.Match m in rx.Matches(section))
            {
                var pts = new List<Vector3>();
                foreach (System.Text.RegularExpressions.Match p in System.Text.RegularExpressions.Regex.Matches(m.Groups[2].Value, "\\[([^\\]]*)\\]"))
                {
                    var v = p.Groups[1].Value.Split(',').Select(s => float.Parse(s.Trim(), System.Globalization.CultureInfo.InvariantCulture)).ToArray();
                    if (v.Length == 3) pts.Add(U(v));
                }
                map[m.Groups[1].Value] = pts;
            }
            return map;
        }

        public static string Build(GameObject root, Wire data, Dictionary<string, List<Vector3>> spawnPoints, IDictionary<string, string> names)
        {
            var old = root.transform.Find("Wire");
            if (old != null) Undo.DestroyObjectImmediate(old.gameObject);
            var wire = new GameObject("Wire").transform;
            wire.SetParent(root.transform, false);
            NavExclude?.Invoke(wire.gameObject);       // markers, pickups and locked doors stay out of NavMesh bakes
            string Room(string id) => id != null && names.TryGetValue(id, out var n) ? n : id;
            Transform Child(string name) { var t = new GameObject(name).transform; t.SetParent(wire, false); return t; }
            var used = new List<string>();

            // mission + HUD + music + sfx live on one "Game" object
            var game = Child("Game").gameObject;
            var m0 = data.missions != null && data.missions.Length > 0 ? data.missions[0] : null;
            if (m0 != null)
            {
                var mission = game.AddComponent<GameWrightMission>();
                mission.missionId = m0.id; mission.missionName = m0.name;
                mission.rewards = (m0.rewards ?? new string[0]).ToList();
                mission.autosaveOn = (data.save?.autosave_on ?? new string[0]).ToList();
                foreach (var o in m0.objectives ?? new Objective[0])
                    mission.objectives.Add(new GameWrightMission.Objective { id = o.id, text = o.text, kind = o.kind, room = o.room, item = o.item, next = o.next, count = Mathf.Max(1, o.count) });
            }
            if (data.missions != null && data.missions.Length > 1)
                Debug.LogWarning("[GameWright] Wire: " + data.missions.Length + " missions in this level; the first runs, chain the rest from mission.complete.");
            var hud = game.AddComponent<GameWrightHUD>();
            foreach (var s in data.ui ?? new Screen[0])
            {
                var prefab = Find<GameObject>(s.template, "t:Prefab");
                if (prefab != null) used.Add(s.template);
                hud.screens.Add(new GameWrightHUD.Screen { id = s.id, name = s.name, kind = s.kind, template = s.template });
            }
            var music = game.AddComponent<GameWrightMusic>();
            foreach (var zone in (data.music ?? new Music[0]).Select(z => z.zone).Distinct())
            {
                var clip = Find<AudioClip>("music_" + Slug(zone), "t:AudioClip") ?? Find<AudioClip>(zone, "t:AudioClip");
                music.zones.Add(new GameWrightMusic.Zone { name = zone, clip = clip });
            }
            var sfx = game.AddComponent<GameWrightSfxMap>();
            foreach (var s in data.sfx ?? new Sfx[0])
                sfx.bindings.Add(new GameWrightSfxMap.Binding { sfxId = s.id, eventName = s.@event, clip = Find<AudioClip>(s.clip, "t:AudioClip") });

            // spawners first, so defeat triggers can point at them
            var spawners = new Dictionary<string, GameWrightSpawner>();
            var spawnRoot = Child("Spawners");
            foreach (var sp in data.spawners ?? new Spawner[0])
            {
                var go = new GameObject(Room(sp.room) + " " + sp.name);
                go.transform.SetParent(spawnRoot, false);
                var s = go.AddComponent<GameWrightSpawner>();
                s.spawnerId = sp.id; s.actorId = sp.actor; s.role = sp.role; s.behaviour = sp.behaviour;
                s.prefab = Find<GameObject>(sp.actor, "t:Prefab");
                s.points = spawnPoints.TryGetValue(sp.id, out var pts) ? pts : new List<Vector3>();
                if (s.points.Count > 0) go.transform.position = s.points[0];
                spawners[sp.id] = s;
            }

            var trigRoot = Child("Triggers");
            int triggers = 0;
            var objectivePickups = new HashSet<string>();
            foreach (var t in data.triggers ?? new Trigger[0])
            {
                var go = Box(trigRoot, (t.type + " " + (Room(t.room) ?? "")).Trim(), t.center, t.size ?? new[] { 1f, 1f, 1f });
                var tr = go.AddComponent<GameWrightTrigger>();
                tr.triggerId = t.id; tr.type = t.type; tr.objectiveId = t.objective; tr.room = t.room; tr.item = t.item; tr.actorId = t.actor;
                tr.count = t.count;
                foreach (var id in t.spawners ?? new string[0]) if (spawners.TryGetValue(id, out var s)) tr.spawners.Add(s);
                if (t.type == "pickup") { tr.visual = Visual(go.transform, t.item, new Color(1f, .85f, .2f)); objectivePickups.Add(t.id); }
                if (t.type == "interact" || t.type == "talk") Visual(go.transform, null, new Color(.3f, .9f, 1f), .3f);
                triggers++;
            }
            foreach (var p in data.pickups ?? new Pickup[0])
            {
                if (objectivePickups.Contains("trigger_" + p.id)) continue;
                var c = new[] { p.position[0], p.position[1], p.position[2] + .5f };
                var go = Box(trigRoot, "pickup " + p.name, c, new[] { 1f, 1f, 1f });
                var tr = go.AddComponent<GameWrightTrigger>();
                tr.triggerId = "trigger_" + p.id; tr.type = "pickup"; tr.item = p.item; tr.room = p.room;
                tr.visual = Visual(go.transform, p.item, new Color(.4f, 1f, .5f));
                triggers++;
            }

            var lockRoot = Child("Locks");
            foreach (var l in data.locks ?? new Lock[0])
            {
                var grow = new[] { l.size[0] + 3f, l.size[1] + 3f, l.size[2] };
                var go = Box(lockRoot, "Lock " + Room(l.room) + " -> " + Room(l.to), l.center, grow);
                var lk = go.AddComponent<GameWrightLock>();
                lk.lockId = l.id; lk.key = l.key; lk.toRoom = l.to;
                var door = GameObject.CreatePrimitive(PrimitiveType.Cube);
                door.name = "Locked door (" + l.key + ")";
                door.transform.SetParent(go.transform, false);
                door.transform.position = U(l.center);
                door.transform.localScale = USize(l.size) + new Vector3(.02f, 0, .02f);
                lk.blocker = door.GetComponent<Collider>();
                var r = door.GetComponent<Renderer>();
                r.sharedMaterial = Material(new Color(.85f, .15f, .15f));
                var obstacle = door.AddComponent<NavMeshObstacle>();
                obstacle.carving = true; obstacle.shape = NavMeshObstacleShape.Box; obstacle.size = Vector3.one;
            }

            var cpRoot = Child("Checkpoints");
            foreach (var c in data.checkpoints ?? new Checkpoint[0])
            {
                if (c.position == null || c.position.Length < 3) continue;          // objective autosaves are on the mission
                var go = Box(cpRoot, "Checkpoint " + Room(c.room), new[] { c.position[0], c.position[1], c.position[2] + 1f }, new[] { 2.5f, 2.5f, 2f });
                var cp = go.AddComponent<GameWrightCheckpoint>();
                cp.checkpointId = c.id; cp.room = c.room;
            }

            var musicRoot = Child("Music Zones");
            foreach (var z in data.music ?? new Music[0])
            {
                var go = Box(musicRoot, Room(z.room) + " (" + z.zone + ")", z.center, z.size);
                var mz = go.AddComponent<GameWrightMusicZone>();
                mz.zone = z.zone; mz.room = z.room; mz.crossfade = z.crossfade;
            }

            var npcRoot = Child("Companions");
            foreach (var c in data.companions ?? new Companion[0])
            {
                var prefab = Find<GameObject>(c.actor, "t:Prefab");
                var go = prefab != null ? (GameObject)PrefabUtility.InstantiatePrefab(prefab) : GameObject.CreatePrimitive(PrimitiveType.Capsule);
                go.name = c.name;
                go.transform.SetParent(npcRoot, false);
                go.transform.position = U(c.position) + (prefab != null ? Vector3.zero : Vector3.up);
                if (go.GetComponent<NavMeshAgent>() == null) { var a = go.AddComponent<NavMeshAgent>(); a.baseOffset = prefab != null ? 0f : 1f; a.speed = 3.5f; }
                go.AddComponent<GameWrightFollow>();
            }

            var csRoot = Child("Cutscenes");
            foreach (var c in data.cutscenes ?? new Cutscene[0])
            {
                var go = new GameObject(c.name);
                go.transform.SetParent(csRoot, false);
                var hook = go.AddComponent<GameWrightCutsceneHook>();
                hook.cutsceneId = c.id; hook.eventName = c.@event;
            }

            bool player = GameWrightPlayer.Find() != null;
            Undo.RegisterCreatedObjectUndo(wire.gameObject, "GameWright Wire");
            foreach (var n in data.notes ?? new string[0]) Debug.Log("[GameWright] Wire note: " + n);
            return string.Format("{0} objective(s), {1} triggers, {2} locks, {3} spawners, {4} checkpoints, {5} music zones, {6} SFX ({7} with clips){8}",
                m0?.objectives?.Length ?? 0, triggers, data.locks?.Length ?? 0, spawners.Count, cpRoot.childCount, musicRoot.childCount,
                sfx.bindings.Count, sfx.bindings.Count(b => b.clip != null),
                player ? "" : ". No player yet: add your controller tagged \"Player\" (or a GameWrightPlayer component) at the start room");
        }

        static GameObject Box(Transform parent, string name, float[] center, float[] size)
        {
            var go = new GameObject(name);
            go.transform.SetParent(parent, false);
            go.transform.position = U(center);
            var box = go.AddComponent<BoxCollider>();
            box.isTrigger = true;
            box.size = USize(size);
            return go;
        }

        static GameObject Visual(Transform parent, string item, Color color, float size = .35f)
        {
            var prefab = string.IsNullOrEmpty(item) ? null : Find<GameObject>(item, "t:Prefab");
            var go = prefab != null ? (GameObject)PrefabUtility.InstantiatePrefab(prefab) : GameObject.CreatePrimitive(PrimitiveType.Cube);
            go.name = string.IsNullOrEmpty(item) ? "Marker" : item;
            go.transform.SetParent(parent, false);
            go.transform.localPosition = Vector3.zero;
            if (prefab == null)
            {
                go.transform.localScale = Vector3.one * size;
                UnityEngine.Object.DestroyImmediate(go.GetComponent<Collider>());
                go.GetComponent<Renderer>().sharedMaterial = Material(color);
            }
            return go;
        }

        static readonly Dictionary<Color, Material> mats = new Dictionary<Color, Material>();
        static Material Material(Color c)
        {
            if (mats.TryGetValue(c, out var m) && m != null) return m;
            m = GameWrightUtil.MakeMaterial("M_Wire", c);
            return mats[c] = m;
        }

        static T Find<T>(string name, string filter) where T : UnityEngine.Object
        {
            if (string.IsNullOrEmpty(name)) return null;
            foreach (var guid in AssetDatabase.FindAssets(name + " " + filter))
            {
                var p = AssetDatabase.GUIDToAssetPath(guid);
                if (string.Equals(Path.GetFileNameWithoutExtension(p), name, StringComparison.OrdinalIgnoreCase)) return AssetDatabase.LoadAssetAtPath<T>(p);
            }
            return null;
        }

        static string Slug(string s) => System.Text.RegularExpressions.Regex.Replace(s.ToLowerInvariant(), "[^a-z0-9]+", "_").Trim('_');
    }

    /// <summary>Reads a flat {"id": "name"} object, which JsonUtility cannot.</summary>
    public static class JsonNames
    {
        public static Dictionary<string, string> Read(string json, string key)
        {
            var map = new Dictionary<string, string>();
            int i = json.IndexOf("\"" + key + "\"", StringComparison.Ordinal);
            if (i < 0) return map;
            int open = json.IndexOf('{', i), close = open < 0 ? -1 : json.IndexOf('}', open);
            if (open < 0 || close < 0) return map;
            foreach (System.Text.RegularExpressions.Match m in System.Text.RegularExpressions.Regex.Matches(
                         json.Substring(open, close - open), "\"((?:[^\"\\\\]|\\\\.)*)\"\\s*:\\s*\"((?:[^\"\\\\]|\\\\.)*)\""))
                map[System.Text.RegularExpressions.Regex.Unescape(m.Groups[1].Value)] = System.Text.RegularExpressions.Regex.Unescape(m.Groups[2].Value);
            return map;
        }
    }
}
