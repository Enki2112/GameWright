using System.IO;
using UnityEditor;
using UnityEngine;

namespace Enki.TrimForge.Editor
{
    /// <summary>
    /// Window > TrimForge > Configurator. Stage 1 here: load the GameSpec + 2D plans produced by
    /// `python -m configurator <GDD.md> --out <folder> --project <this project>`, show lint, systems
    /// and plans, and approve a plan. Later stages (blockout, dress, wire, validate) are added by Claude Code
    /// following docs/SPEC.md; their buttons are shown disabled until then.
    /// </summary>
    public class ConfiguratorWindow : EditorWindow
    {
        string folder;
        Vector2 scroll;
        string specJson, lintMd, systemsMd;
        string[] plans = new string[0];
        Texture2D planPreview;

        [MenuItem("Window/TrimForge/Configurator")]
        static void Open() => GetWindow<ConfiguratorWindow>("TrimForge Configurator");

        void OnEnable() { folder = EditorPrefs.GetString("TrimForge.ConfiguratorFolder", ""); Load(); }

        void Load()
        {
            specJson = lintMd = systemsMd = null; plans = new string[0];
            if (string.IsNullOrEmpty(folder) || !Directory.Exists(folder)) return;
            string R(string f) { var p = Path.Combine(folder, f); return File.Exists(p) ? File.ReadAllText(p) : null; }
            specJson = R("gamespec.json"); lintMd = R("gdd_lint.md"); systemsMd = R("systems.md");
            plans = Directory.GetFiles(folder, "*.plan.json");
        }

        void OnGUI()
        {
            EditorGUILayout.Space(6);
            EditorGUILayout.LabelField("TrimForge Game Configurator", EditorStyles.boldLabel);
            EditorGUILayout.HelpBox("1 Read GDD → 2 Systems → 3 2D plan (approve) → 4 Blockout → 5 Dress → 6 Wire → 7 Validate.\n" +
                                    "Run the configurator CLI on your GDD, then pick its output folder here.", MessageType.Info);
            using (new EditorGUILayout.HorizontalScope())
            {
                EditorGUILayout.LabelField(new GUIContent("Output folder", "Folder written by python -m configurator"), GUILayout.Width(90));
                EditorGUILayout.SelectableLabel(string.IsNullOrEmpty(folder) ? "(none)" : folder, GUILayout.Height(18));
                if (GUILayout.Button(new GUIContent("Browse", "Pick the configurator output folder"), GUILayout.Width(70)))
                {
                    var f = EditorUtility.OpenFolderPanel("Configurator output", folder, "");
                    if (!string.IsNullOrEmpty(f)) { folder = f; EditorPrefs.SetString("TrimForge.ConfiguratorFolder", f); Load(); }
                }
                if (GUILayout.Button(new GUIContent("Reload", "Read the files again"), GUILayout.Width(60))) Load();
            }
            scroll = EditorGUILayout.BeginScrollView(scroll);
            if (lintMd != null) { EditorGUILayout.LabelField("GDD lint", EditorStyles.boldLabel); EditorGUILayout.TextArea(lintMd, GUILayout.MinHeight(60)); }
            if (systemsMd != null) { EditorGUILayout.LabelField("Systems (installed and suggested)", EditorStyles.boldLabel); EditorGUILayout.TextArea(systemsMd, GUILayout.MinHeight(80)); }
            EditorGUILayout.LabelField("2D plans", EditorStyles.boldLabel);
            foreach (var p in plans)
            {
                using (new EditorGUILayout.HorizontalScope())
                {
                    var approved = File.ReadAllText(p).Contains("\"approved\": true");
                    EditorGUILayout.LabelField(Path.GetFileName(p), approved ? "approved" : "draft");
                    if (GUILayout.Button(new GUIContent("Open SVG", "Open the top-down plan in your browser"), GUILayout.Width(80)))
                        Application.OpenURL("file:///" + p.Replace(".plan.json", ".plan.svg").Replace("\\", "/"));
                    GUI.enabled = !approved;
                    if (GUILayout.Button(new GUIContent("Approve", "Mark this 2D plan approved so blockout may use it"), GUILayout.Width(80)))
                    {
                        File.WriteAllText(p, File.ReadAllText(p).Replace("\"approved\": false", "\"approved\": true"));
                        Load();
                    }
                    GUI.enabled = approved;
                    if (GUILayout.Button(new GUIContent("Blockout", "Build grey-box rooms, corridors and stairs from the approved plan"), GUILayout.Width(80)))
                        BlockoutBuilder.Build(p);
                    GUI.enabled = true;
                }
            }
            using (new EditorGUI.DisabledScope(true))
            {
                EditorGUILayout.Space();
                GUILayout.Button(new GUIContent("Dress with project assets (next)", "Replace blockout with tagged TrimForge assets"));
                GUILayout.Button(new GUIContent("Wire missions, triggers, music, UI (next)", "Mission state machine, trigger volumes, music zones, menus"));
                GUILayout.Button(new GUIContent("Validate + playtest bot (next)", "Navmesh agent walks the critical path and records video"));
            }
            EditorGUILayout.EndScrollView();
        }
    }
}
