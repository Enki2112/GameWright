using System;
using System.Text.RegularExpressions;
using UnityEngine;
using UnityEngine.Rendering;

namespace Enki.GameWright.Editor
{
    public static class GameWrightUtil
    {
        /// <summary>The "?" text; the Unreal panel shows the same steps.</summary>
        public const string HelpText =
            "1. Run the GameWright CLI on your GDD:\n   python -m gamewright GDD.md --out <folder> --project <this project>\n" +
            "2. Pick that folder here; review the GDD lint and the suggested systems.\n" +
            "3. Open each 2D plan and Approve it. Nothing is built from a draft plan.\n" +
            "4. Blockout: rooms, doors, stairs, NavMesh, lights and VFX. Preview shows it in 3D.\n" +
            "5. Dress: python -m gamewright dress <folder> --catalog <dress_catalog.json>, then Dress.\n" +
            "6. Wire: python -m gamewright wire <folder>, then Wire (mission, triggers, locks, spawners, music, SFX, HUD).\n" +
            "7. Validate: python -m gamewright validate <folder>, then Validate, then Play to watch the playtest bot.";

        /// <summary>An EditorPrefs key for this project only (EditorPrefs are shared by every project on the machine).</summary>
        public static string ProjectKey(string key) => key + "." + ProjectId;

        static string projectId;
        static string ProjectId
        {
            get
            {
                if (projectId != null) return projectId;
                uint h = 2166136261;                                  // FNV-1a of the project path: stable across sessions
                foreach (var c in UnityEngine.Application.dataPath.ToLowerInvariant()) { h ^= c; h *= 16777619; }
                return projectId = h.ToString("x8");
            }
        }

        /// <summary>A per-project string pref; falls back once to the old machine-wide key so existing settings carry over.</summary>
        public static string GetProjectString(string key, string fallback)
        {
            var k = ProjectKey(key);
            return UnityEditor.EditorPrefs.HasKey(k) ? UnityEditor.EditorPrefs.GetString(k) : UnityEditor.EditorPrefs.GetString(key, fallback);
        }

        public static void SetProjectString(string key, string value) => UnityEditor.EditorPrefs.SetString(ProjectKey(key), value);

        /// <summary>The file next to a plan with another suffix: Sibling("a/lvl.plan.json", ".wire.json") is "a/lvl.wire.json".</summary>
        public static string Sibling(string planPath, string suffix) => planPath.Substring(0, planPath.Length - ".plan.json".Length) + suffix;

        /// <summary>Tells the user something went wrong: a dialog in the editor, an error in the log in batch mode.</summary>
        public static void Fail(string message)
        {
            if (UnityEngine.Application.isBatchMode) UnityEngine.Debug.LogError("[GameWright] " + message);
            else UnityEditor.EditorUtility.DisplayDialog("GameWright", message, "OK");
        }

        /// <summary>A lit material for the active render pipeline, never null (custom pipelines fall back to their default).</summary>
        public static UnityEngine.Material MakeMaterial(string name, UnityEngine.Color color)
        {
            var shader = UnityEngine.Shader.Find(LitShader()) ?? UnityEngine.Shader.Find("Standard");
            if (shader == null && UnityEngine.Rendering.GraphicsSettings.defaultRenderPipeline != null)
                shader = UnityEngine.Rendering.GraphicsSettings.defaultRenderPipeline.defaultMaterial.shader;
            if (shader == null) shader = UnityEngine.Shader.Find("Sprites/Default");
            return new UnityEngine.Material(shader) { name = name, color = color };
        }

        /// <summary>Creates an Assets/... folder and its parents if missing.</summary>
        public static void EnsureFolder(string path)
        {
            path = path.Replace('\\', '/').TrimEnd('/');
            if (UnityEditor.AssetDatabase.IsValidFolder(path)) return;
            int cut = path.LastIndexOf('/');
            string parent = path.Substring(0, cut);
            EnsureFolder(parent);
            UnityEditor.AssetDatabase.CreateFolder(parent, path.Substring(cut + 1));
        }

        /// <summary>builtin | urp | hdrp | custom</summary>
        public static string Pipeline()
        {
            var rp = GraphicsSettings.currentRenderPipeline;
            if (rp == null) return "builtin";
            var t = rp.GetType().Name;
            return t.Contains("HD") ? "hdrp" : t.Contains("Universal") ? "urp" : "custom";
        }

        public static string LitShader()
        {
            var p = Pipeline();
            return p == "hdrp" ? "HDRP/Lit" : p == "urp" ? "Universal Render Pipeline/Lit" : "Standard";
        }

        [Serializable] class PlanFlags { public bool approved; }
        static readonly Regex ApprovedField = new Regex(@"(""approved""\s*:\s*)(true|false)");

        /// <summary>Reads "approved" by parsing the plan JSON (any formatting); unreadable plans count as not approved.</summary>
        public static bool PlanApproved(string json)
        {
            if (string.IsNullOrEmpty(json)) return false;
            try { return JsonUtility.FromJson<PlanFlags>(json).approved; }
            catch (ArgumentException) { return false; }
        }

        /// <summary>Sets "approved" without touching anything else in the file. Returns null if the JSON has no approved field.</summary>
        public static string SetPlanApproved(string json, bool approved)
        {
            if (json == null || !ApprovedField.IsMatch(json)) return null;
            return ApprovedField.Replace(json, m => m.Groups[1].Value + (approved ? "true" : "false"), 1);
        }
    }
}
