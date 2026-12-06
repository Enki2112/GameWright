using System;
using System.Collections.Generic;
using System.IO;
using UnityEditor;
using UnityEngine;

namespace Enki.GameWright.Editor
{
    /// <summary>
    /// Stage 5, Dress: places the tagged assets from &lt;level&gt;.dress.json (python -m gamewright dress) over the blockout.
    /// Each asset is fitted to its box (bounds scaled to the target size, then centred), so pivots do not matter.
    /// Replaced blockout boxes stop rendering but keep their colliders, so NavMesh and gameplay still work; parts with no
    /// tagged asset, or whose asset is not in the project, keep their box and are listed in the Console.
    /// </summary>
    public static class DressBuilder
    {
        [Serializable] public class AssetRef { public string id, unity, unreal; public float yaw_offset; }
        [Serializable] public class Instance { public string id, group, part, role; public AssetRef asset; public float[] center, size, local_size; public float yaw; }
        [Serializable] public class PartRef { public string group, part; }
        [Serializable] public class Kept { public string group, part, role, why; }
        [Serializable] class NameEntry { public string id, name; }
        [Serializable] public class Dress { public string level, signature; public Instance[] instances; public PartRef[] hidden; public Kept[] kept; }

        public static string DataPath(string planPath) => planPath.Substring(0, planPath.Length - ".plan.json".Length) + ".dress.json";

        public static void Build(string planPath)
        {
            var path = DataPath(planPath);
            if (!File.Exists(path)) { GameWrightUtil.Fail("No " + Path.GetFileName(path) + ". Run: python -m gamewright dress <out> --catalog <dress_catalog.json>"); return; }
            var text = File.ReadAllText(path);
            var data = JsonUtility.FromJson<Dress>(text);
            if (data == null || data.instances == null) { GameWrightUtil.Fail("Could not read " + Path.GetFileName(path) + "."); return; }
            var names = ReadNames(text);
            var root = GameObject.Find("Blockout_" + data.level);
            if (root == null) { GameWrightUtil.Fail("Build the blockout for " + data.level + " first (Blockout button)."); return; }
            Debug.Log("[GameWright] Dress: " + Build(root, data, names));
        }

        /// <summary>"names": {id: name} is a plain object, which JsonUtility cannot read; pull the pairs out by hand.</summary>
        static Dictionary<string, string> ReadNames(string json)
        {
            var map = new Dictionary<string, string>();
            int i = json.IndexOf("\"names\"", StringComparison.Ordinal);
            if (i < 0) return map;
            int open = json.IndexOf('{', i), close = json.IndexOf('}', open);
            if (open < 0 || close < 0) return map;
            foreach (System.Text.RegularExpressions.Match m in System.Text.RegularExpressions.Regex.Matches(
                         json.Substring(open, close - open), "\"((?:[^\"\\\\]|\\\\.)*)\"\\s*:\\s*\"((?:[^\"\\\\]|\\\\.)*)\""))
                map[System.Text.RegularExpressions.Regex.Unescape(m.Groups[1].Value)] = System.Text.RegularExpressions.Regex.Unescape(m.Groups[2].Value);
            return map;
        }

        static Vector3 ToUnity(float[] v) => new Vector3(v[0], v[2], -v[1]);

        /// <summary>Builds Dress_&lt;level&gt; under the blockout root and hides the boxes it replaces. Returns a summary.</summary>
        public static string Build(GameObject root, Dress data, IDictionary<string, string> names)
        {
            string Room(string id) => names != null && names.TryGetValue(id, out var n) ? n : id;
            // One undo step puts everything back: the assets go and the hidden boxes show again.
            Undo.IncrementCurrentGroup();
            int undoGroup = Undo.GetCurrentGroup();
            Undo.SetCurrentGroupName("GameWright Dress");
            var old = root.transform.Find("Dress");
            if (old != null) Undo.DestroyObjectImmediate(old.gameObject);
            var boxes = root.GetComponentsInChildren<Renderer>(true);
            Undo.RecordObjects(boxes, "GameWright Dress");
            foreach (var r in boxes) r.enabled = true;   // a re-run starts from the boxes

            var dressRoot = new GameObject("Dress").transform;
            dressRoot.SetParent(root.transform, false);
            var groups = new Dictionary<string, Transform>();
            Transform Group(string id)
            {
                if (groups.TryGetValue(id, out var t)) return t;
                t = new GameObject(Room(id)).transform;
                t.SetParent(dressRoot, false);
                return groups[id] = t;
            }

            var cache = new Dictionary<string, GameObject>();
            var missing = new HashSet<string>();
            var failedParts = new HashSet<string>();
            int placed = 0;
            foreach (var inst in data.instances)
            {
                var prefab = Resolve(inst.asset, cache);
                if (prefab == null) { missing.Add(inst.asset.id); failedParts.Add(inst.group + "/" + inst.part); continue; }
                var go = (GameObject)PrefabUtility.InstantiatePrefab(prefab);
                go.name = inst.asset.id;
                go.transform.SetParent(Group(inst.group), false);
                if (!Fit(go, inst)) { UnityEngine.Object.DestroyImmediate(go); missing.Add(inst.asset.id + " (no renderers)"); failedParts.Add(inst.group + "/" + inst.part); continue; }
                placed++;
            }
            int hidden = 0;
            foreach (var h in data.hidden ?? new PartRef[0])
            {
                if (failedParts.Contains(h.group + "/" + h.part)) continue;          // its asset is missing: keep the box
                var box = root.transform.Find(Room(h.group) + "/" + h.part);
                if (box == null) continue;
                foreach (var r in box.GetComponentsInChildren<Renderer>()) r.enabled = false;
                hidden++;
            }
            Undo.RegisterCreatedObjectUndo(dressRoot.gameObject, "GameWright Dress");
            Undo.CollapseUndoOperations(undoGroup);
            UnityEditor.SceneManagement.EditorSceneManager.MarkSceneDirty(root.scene);
            if (missing.Count > 0)
                Debug.LogWarning("[GameWright] Dress: not found in the project, so those boxes stay: " + string.Join(", ", missing));
            if (data.kept != null && data.kept.Length > 0)
                Debug.Log("[GameWright] Dress: " + data.kept.Length + " part(s) have no tagged asset and stay as blockout (see " + data.level + ".dress.md).");
            return string.Format("{0} assets placed, {1} blockout boxes hidden (colliders kept), {2} kept as blockout{3}", placed, hidden,
                (data.kept?.Length ?? 0) + failedParts.Count, missing.Count > 0 ? ", " + missing.Count + " asset(s) missing" : "");
        }

        /// <summary>An asset path (Assets/... or Packages/...), else a prefab or model found by name.</summary>
        static GameObject Resolve(AssetRef a, Dictionary<string, GameObject> cache)
        {
            var key = string.IsNullOrEmpty(a.unity) ? a.id : a.unity;
            if (cache.TryGetValue(key, out var hit)) return hit;
            GameObject go = null;
            if (key.StartsWith("Assets/") || key.StartsWith("Packages/")) go = AssetDatabase.LoadAssetAtPath<GameObject>(key);
            if (go == null)
            {
                var name = Path.GetFileNameWithoutExtension(key);
                foreach (var filter in new[] { " t:Prefab", " t:Model" })
                {
                    foreach (var guid in AssetDatabase.FindAssets(name + filter))
                    {
                        var p = AssetDatabase.GUIDToAssetPath(guid);
                        if (Path.GetFileNameWithoutExtension(p) == name) { go = AssetDatabase.LoadAssetAtPath<GameObject>(p); break; }
                    }
                    if (go != null) break;
                }
            }
            return cache[key] = go;
        }

        /// <summary>Scales the object so its renderer bounds match local_size [along, across, up], turns it by yaw and
        /// centres its bounds on the target centre. False when it has nothing to measure.</summary>
        public static bool Fit(GameObject go, Instance inst)
        {
            var t = go.transform;
            t.localRotation = Quaternion.identity;
            t.localScale = Vector3.one;
            t.position = Vector3.zero;
            if (!Bounds(go, out var b)) return false;
            var want = new Vector3(inst.local_size[0], inst.local_size[2], inst.local_size[1]);
            var off = inst.asset != null ? inst.asset.yaw_offset : 0f;
            // An offset of 90/270 swaps which mesh axis runs along the wall: measure the mesh the way it will stand.
            bool swap = Mathf.Abs(Mathf.DeltaAngle(off, 90f)) < 1f || Mathf.Abs(Mathf.DeltaAngle(off, 270f)) < 1f;
            var size = swap ? new Vector3(b.size.z, b.size.y, b.size.x) : b.size;
            var s = new Vector3(Ratio(want.x, size.x), Ratio(want.y, size.y), Ratio(want.z, size.z));
            t.localScale = swap ? new Vector3(s.z, s.y, s.x) : s;
            t.rotation = Quaternion.Euler(0f, inst.yaw + off, 0f);
            Bounds(go, out b);
            t.position += ToUnity(inst.center) - b.center;
            return true;
        }

        static float Ratio(float want, float have) => have > 1e-4f ? want / have : 1f;

        static bool Bounds(GameObject go, out Bounds b)
        {
            b = default;
            bool any = false;
            foreach (var r in go.GetComponentsInChildren<Renderer>())
            {
                if (r is ParticleSystemRenderer) continue;
                if (!any) { b = r.bounds; any = true; } else b.Encapsulate(r.bounds);
            }
            return any;
        }
    }
}
