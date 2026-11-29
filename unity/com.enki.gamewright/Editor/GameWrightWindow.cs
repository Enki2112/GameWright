using System.IO;
using UnityEditor;
using UnityEngine;

namespace Enki.GameWright.Editor
{
    /// <summary>
    /// Window > GameWright. Stage 1 here: load the GameSpec + 2D plans produced by
    /// `python -m gamewright <GDD.md> --out <folder> --project <this project>`, show lint, systems
    /// and plans, and approve a plan. Later stages (blockout, dress, wire, validate) are added by Claude Code
    /// following docs/SPEC.md; their buttons are shown disabled until then.
    /// </summary>
    public class GameWrightWindow : EditorWindow
    {
        string folder;
        Vector2 scroll;
        string specJson, lintMd, systemsMd;
        string[] plans = new string[0];
        Texture2D planPreview;

        const string IconDir = "Packages/com.enki.gamewright/Editor/Icons/";
        static Texture2D Tex(string n) => AssetDatabase.LoadAssetAtPath<Texture2D>(IconDir + n + ".png");
        static GUIContent Btn(string text, string icon, string tip) => new GUIContent(" " + text, Tex(icon), tip);

        [MenuItem("Window/GameWright")]
        static void Open()
        {
            var w = GetWindow<GameWrightWindow>();
            w.titleContent = new GUIContent("GameWright", Tex("logo"));
            w.minSize = new Vector2(420, 420);
        }

        void OnEnable() { folder = EditorPrefs.GetString("GameWright.OutputFolder", ""); Load(); }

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
            var header = Tex("header");
            if (header != null)
            {
                var r = GUILayoutUtility.GetRect(position.width, Mathf.Min(96f, position.width * 96f / 720f));
                GUI.DrawTexture(r, header, ScaleMode.ScaleAndCrop);
            }
            else EditorGUILayout.LabelField("GameWright", EditorStyles.boldLabel);
            EditorGUILayout.Space(4);
            EditorGUILayout.HelpBox("1 Read GDD → 2 Systems → 3 2D plan (approve) → 4 Blockout → 5 Dress → 6 Wire → 7 Validate.\n" +
                                    "Run the GameWright CLI on your GDD, then pick its output folder here.", MessageType.Info);
            using (new EditorGUILayout.HorizontalScope())
            {
                EditorGUILayout.LabelField(new GUIContent("Output folder", "Folder written by python -m gamewright"), GUILayout.Width(90));
                EditorGUILayout.SelectableLabel(string.IsNullOrEmpty(folder) ? "(none)" : folder, GUILayout.Height(18));
                if (GUILayout.Button(Btn("Browse", "gdd", "Pick the GameWright output folder"), GUILayout.Width(70)))
                {
                    var f = EditorUtility.OpenFolderPanel("GameWright output", folder, "");
                    if (!string.IsNullOrEmpty(f)) { folder = f; EditorPrefs.SetString("GameWright.OutputFolder", f); Load(); }
                }
                if (GUILayout.Button(Btn("Reload", "revert", "Read the files again"), GUILayout.Width(60))) Load();
            }
            scroll = EditorGUILayout.BeginScrollView(scroll);
            if (lintMd != null) { EditorGUILayout.LabelField(new GUIContent(" GDD lint", Tex("lint")), EditorStyles.boldLabel); EditorGUILayout.TextArea(lintMd, GUILayout.MinHeight(60)); }
            if (systemsMd != null) { EditorGUILayout.LabelField(new GUIContent(" Systems (installed and suggested)", Tex("systems")), EditorStyles.boldLabel); EditorGUILayout.TextArea(systemsMd, GUILayout.MinHeight(80)); }
            EditorGUILayout.LabelField(new GUIContent(" 2D plans", Tex("plan")), EditorStyles.boldLabel);
            foreach (var p in plans)
            {
                using (new EditorGUILayout.HorizontalScope())
                {
                    var approved = File.ReadAllText(p).Contains("\"approved\": true");
                    EditorGUILayout.LabelField(Path.GetFileName(p), approved ? "approved" : "draft");
                    if (GUILayout.Button(Btn("Open", "plan", "Open the top-down plan in your browser"), GUILayout.Width(96), GUILayout.Height(22)))
                        Application.OpenURL("file:///" + p.Replace(".plan.json", ".plan.svg").Replace("\\", "/"));
                    GUI.enabled = !approved;
                    if (GUILayout.Button(Btn("Approve", "approve", "Mark this 2D plan approved so blockout may use it"), GUILayout.Width(96), GUILayout.Height(22)))
                    {
                        File.WriteAllText(p, File.ReadAllText(p).Replace("\"approved\": false", "\"approved\": true"));
                        Load();
                    }
                    GUI.enabled = approved;
                    if (GUILayout.Button(Btn("Blockout", "blockout", "Build grey-box rooms, corridors and stairs from the approved plan"), GUILayout.Width(96), GUILayout.Height(22)))
                        BlockoutBuilder.Build(p);
                    GUI.enabled = true;
                }
            }
            using (new EditorGUI.DisabledScope(true))
            {
                EditorGUILayout.Space();
                GUILayout.Button(Btn("Dress with project assets (next)", "dress", "Replace blockout with tagged assets"));
                GUILayout.Button(Btn("Wire missions, triggers, music, UI (next)", "wire", "Mission state machine, trigger volumes, music zones, menus"));
                GUILayout.Button(Btn("Validate + playtest bot (next)", "validate", "Navmesh agent walks the critical path and records video"));
            }
            EditorGUILayout.EndScrollView();
        }
    }
}
