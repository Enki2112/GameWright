using System;
using System.Text.RegularExpressions;
using UnityEngine;
using UnityEngine.Rendering;

namespace Enki.GameWright.Editor
{
    public static class GameWrightUtil
    {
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
