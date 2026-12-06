using System;
using System.IO;
using UnityEditor;
using UnityEngine;

namespace Enki.GameWright.Editor
{
    /// <summary>
    /// Opens a plan's *.blockout.json in the Blockout Preview (the 3D web viewer shipped in Editor/Preview) in the
    /// default browser. Read-only: nothing in the scene changes. The viewer is copied with the level's data filled in
    /// (browsers cannot read a local file from a file:// page), under the project's Temp folder.
    /// </summary>
    public static class BlockoutPreview
    {
        const string Marker = "/*@@BLOCKOUT@@*/null";

        public static string DataPath(string planPath) =>
            planPath.Substring(0, planPath.Length - ".plan.json".Length) + ".blockout.json";

        public static void Open(string planPath)
        {
            var dataPath = DataPath(planPath);
            if (!File.Exists(dataPath)) { GameWrightUtil.Fail("No " + Path.GetFileName(dataPath) + " next to the plan. Run the GameWright CLI to generate it."); return; }
            var viewer = ViewerPath();
            if (viewer == null) { GameWrightUtil.Fail("The Blockout Preview page is missing from the GameWright package (Editor/Preview/blockout_viewer.html). Run `python web/build.py`."); return; }

            var html = File.ReadAllText(viewer);
            var name = Path.GetFileName(dataPath).Replace(".blockout.json", "") + " (your blockout.json)";
            // Later stages ride along, so the viewer shows the mission (Wire) and the playtest route (Validate).
            var stages = new System.Collections.Generic.Dictionary<string, string>();
            foreach (var stage in new[] { "dress", "wire", "validate" })
            {
                var p = GameWrightUtil.Sibling(planPath, "." + stage + ".json");
                if (File.Exists(p)) stages[stage] = File.ReadAllText(p);
            }
            var page = Fill(html, name, File.ReadAllText(dataPath), stages);
            if (page == null) { GameWrightUtil.Fail("This copy of the Blockout Preview is too old to open your own file. Run `python web/build.py`."); return; }

            var outDir = Path.Combine(Path.GetDirectoryName(Application.dataPath), "Temp", "GameWright");
            Directory.CreateDirectory(outDir);
            var outPath = Path.Combine(outDir, Path.GetFileName(dataPath).Replace(".blockout.json", ".preview.html"));
            File.WriteAllText(outPath, page);
            Application.OpenURL(new Uri(outPath).AbsoluteUri);   // escapes spaces in the path
        }

        /// <summary>The viewer page with the level filled in, or null when the page has no slot for it.</summary>
        public static string Fill(string viewerHtml, string levelName, string blockoutJson,
            System.Collections.Generic.IDictionary<string, string> stages = null)
        {
            if (viewerHtml.IndexOf(Marker, StringComparison.Ordinal) < 0) return null;
            // The data sits inside a <script>; "</" would end it early, so escape it (still valid JSON/JS).
            var payload = "{\"name\":" + JsonString(levelName) + ",\"data\":" + blockoutJson.Trim().Replace("</", "<\\/");
            if (stages != null)
                foreach (var kv in stages) payload += "," + JsonString(kv.Key) + ":" + kv.Value.Trim().Replace("</", "<\\/");
            payload += "}";
            return viewerHtml.Replace(Marker, payload);
        }

        static string JsonString(string s) =>
            "\"" + s.Replace("\\", "\\\\").Replace("\"", "\\\"").Replace("</", "<\\/") + "\"";

        static string ViewerPath()
        {
            var pkg = UnityEditor.PackageManager.PackageInfo.FindForAssembly(typeof(BlockoutPreview).Assembly);
            if (pkg == null) return null;
            var p = Path.Combine(pkg.resolvedPath, "Editor", "Preview", "blockout_viewer.html");
            return File.Exists(p) ? p : null;
        }
    }
}
