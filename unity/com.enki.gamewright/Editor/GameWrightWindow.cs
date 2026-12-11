using System.Collections.Generic;
using System.IO;
using UnityEditor;
using UnityEngine;

namespace Enki.GameWright.Editor
{
    /// <summary>
    /// Window > GameWright: loads the GameSpec and 2D plans written by
    /// `python -m gamewright <GDD.md> --out <folder> --project <this project>`, shows lint, systems and plans, approves a
    /// plan, and runs each later stage from its data file: Blockout, Dress, Wire and Validate (with the playtest bot).
    /// Layout follows Unity's own windows: a toolbar, a quiet stage line, foldout sections, plain list rows.
    /// </summary>
    public class GameWrightWindow : EditorWindow
    {
        static readonly string[] Stages = { "Read GDD", "Systems", "2D plan", "Blockout", "Dress", "Wire", "Validate" };

        string folder;
        Vector2 scroll;
        string specJson, lintMd, systemsMd;
        string[] plans = new string[0];
        readonly Dictionary<string, bool> approvedCache = new Dictionary<string, bool>();
        bool showLint, showSystems = true, showPlans = true, showPublish, buildFirst = true;
        Vector2 logScroll;

        const string IconDir = "Packages/com.enki.gamewright/Editor/Icons/";
        static Texture2D Tex(string n) => AssetDatabase.LoadAssetAtPath<Texture2D>(IconDir + n + ".png");

        // Original branded look (header banner, icons on buttons) is the default; native editor style is optional.
        const string LookKey = "GameWright.ClassicLook";
        static bool Classic => EditorPrefs.GetBool(LookKey, true);
        static GUIContent C(string text, string icon, string tip) =>
            Classic ? new GUIContent(" " + text, Tex(icon), tip) : new GUIContent(text, tip);

        [MenuItem("Window/GameWright")]
        static void Open()
        {
            var w = GetWindow<GameWrightWindow>();
            w.titleContent = new GUIContent("GameWright", Tex("logo"));
            w.minSize = new Vector2(380, 320);
        }

        void OnEnable()
        {
            folder = GameWrightUtil.GetProjectString("GameWright.OutputFolder", "");
            showLint = EditorPrefs.GetBool("GameWright.ShowLint", false);
            showSystems = EditorPrefs.GetBool("GameWright.ShowSystems", true);
            showPlans = EditorPrefs.GetBool("GameWright.ShowPlans", true);
            showPublish = EditorPrefs.GetBool("GameWright.ShowPublish", false);
            buildFirst = EditorPrefs.GetBool("GameWright.BuildFirst", true);
            Load();
        }

        void OnInspectorUpdate() { if (GameWrightPublish.Busy) Repaint(); }

        void PublishSection()
        {
            using (new EditorGUI.DisabledScope(GameWrightPublish.Busy))
            {
                using (new EditorGUILayout.HorizontalScope())
                {
                    EditorGUILayout.LabelField(new GUIContent("Config", GameWrightPublish.ConfigPath), GUILayout.Width(60));
                    EditorGUILayout.SelectableLabel(Path.GetFileName(GameWrightPublish.ConfigPath), GUILayout.Height(18));
                    if (GUILayout.Button(new GUIContent(File.Exists(GameWrightPublish.ConfigPath) ? "Show" : "Create",
                            "Create publish.json (stores, app ids, build folders) or show it"), EditorStyles.miniButton, GUILayout.Width(56)))
                        GameWrightPublish.CreateConfig();
                    if (GUILayout.Button(new GUIContent("…", "Choose a different publish.json"), EditorStyles.miniButton, GUILayout.Width(24)))
                    {
                        var f = EditorUtility.OpenFilePanel("publish.json", GameWrightPublish.ProjectRoot, "json");
                        if (!string.IsNullOrEmpty(f)) GameWrightPublish.ConfigPath = f;
                    }
                }
                GameWrightPublish.Python = EditorGUILayout.TextField(new GUIContent("Python", "Python 3 used to run the GameWright publisher"), GameWrightPublish.Python);
                using (new EditorGUILayout.HorizontalScope())
                {
                    GameWrightPublish.CliRoot = EditorGUILayout.TextField(new GUIContent("GameWright folder",
                        "Folder that contains the gamewright Python package (the GameWright repo)"), GameWrightPublish.CliRoot);
                    if (GUILayout.Button("…", EditorStyles.miniButton, GUILayout.Width(24)))
                    {
                        var f = EditorUtility.OpenFolderPanel("GameWright folder", GameWrightPublish.CliRoot, "");
                        if (!string.IsNullOrEmpty(f)) GameWrightPublish.CliRoot = f;
                    }
                }
                var b = EditorGUILayout.ToggleLeft(new GUIContent("Build before publishing", "Build every platform listed in publish.json first"), buildFirst);
                if (b != buildFirst) { buildFirst = b; EditorPrefs.SetBool("GameWright.BuildFirst", b); }
                var ready = File.Exists(GameWrightPublish.ConfigPath);
                using (new EditorGUI.DisabledScope(!ready))
                using (new EditorGUILayout.HorizontalScope())
                {
                    if (GUILayout.Button(new GUIContent("Check", "Check the build and show what would be uploaded. Uploads nothing."), EditorStyles.miniButtonLeft))
                        GameWrightPublish.Check();
                    if (GUILayout.Button(new GUIContent("Publish to test", "Build (optional), check, and upload to the test destinations: Steam beta branch, itch.io test project, Epic (not labelled)"),
                            EditorStyles.miniButtonMid))
                        GameWrightPublish.PublishTest(buildFirst);
                    if (GUILayout.Button(new GUIContent("Go live…", "Upload to the live destinations after you confirm"), EditorStyles.miniButtonRight))
                        GameWrightPublish.PublishLive(buildFirst);
                }
                if (!ready) EditorGUILayout.LabelField("Create publish.json and fill in your store ids first.", EditorStyles.miniLabel);
            }
            string log;
            lock (GameWrightPublish.Log) log = GameWrightPublish.Log.ToString();
            if (log.Length > 0)
            {
                logScroll = EditorGUILayout.BeginScrollView(logScroll, GUILayout.MinHeight(80), GUILayout.MaxHeight(220));
                EditorGUILayout.SelectableLabel(log, EditorStyles.wordWrappedMiniLabel, GUILayout.ExpandHeight(true));
                EditorGUILayout.EndScrollView();
                using (new EditorGUILayout.HorizontalScope())
                {
                    GUILayout.FlexibleSpace();
                    if (GUILayout.Button("Clear", EditorStyles.miniButton, GUILayout.Width(50))) lock (GameWrightPublish.Log) GameWrightPublish.Log.Clear();
                }
            }
        }

        void Load()
        {
            specJson = lintMd = systemsMd = null; plans = new string[0]; approvedCache.Clear();
            if (string.IsNullOrEmpty(folder) || !Directory.Exists(folder)) return;
            string R(string f) { var p = Path.Combine(folder, f); return File.Exists(p) ? File.ReadAllText(p) : null; }
            specJson = R("gamespec.json"); lintMd = R("gdd_lint.md"); systemsMd = R("systems.md");
            plans = Directory.GetFiles(folder, "*.plan.json");
            foreach (var p in plans) approvedCache[p] = GameWrightUtil.PlanApproved(File.ReadAllText(p));
        }

        // Cached at Load() so OnGUI does not read every plan file on each repaint.
        bool IsApproved(string plan) => approvedCache.TryGetValue(plan, out var a) && a;

        /// <summary>The stage to do next (earlier ones show ticked), from the files the furthest approved plan has.</summary>
        int CurrentStage()
        {
            if (specJson == null) return 0;
            if (plans.Length == 0) return 1;
            int best = 2;
            foreach (var p in plans)
                if (IsApproved(p)) best = System.Math.Max(best, PlanStage(p));
            return best;
        }

        static int PlanStage(string plan)
        {
            var playtest = GameWrightUtil.Sibling(plan, ".playtest.json");
            if (File.Exists(playtest) && File.ReadAllText(playtest).Contains("\"passed\": true")) return 7;
            if (File.Exists(GameWrightUtil.Sibling(plan, ".validate.json"))) return 6;
            if (File.Exists(GameWrightUtil.Sibling(plan, ".wire.json"))) return 5;
            if (File.Exists(GameWrightUtil.Sibling(plan, ".dress.json"))) return 4;
            return 3;
        }

        void BrowseFolder()
        {
            var f = EditorUtility.OpenFolderPanel("GameWright output", folder, "");
            if (string.IsNullOrEmpty(f)) return;
            folder = f; GameWrightUtil.SetProjectString("GameWright.OutputFolder", f); Load();
        }

        static bool Section(bool open, string title, string key)
        {
            var now = EditorGUILayout.Foldout(open, title, true, EditorStyles.foldoutHeader);
            if (now != open) EditorPrefs.SetBool(key, now);
            return now;
        }

        void OnGUI()
        {
            if (Classic)
            {
                var header = Tex("header");
                if (header != null)
                    GUI.DrawTexture(GUILayoutUtility.GetRect(position.width, Mathf.Min(96f, position.width * 96f / 720f)), header, ScaleMode.ScaleAndCrop);
            }
            using (new EditorGUILayout.HorizontalScope(EditorStyles.toolbar))
            {
                var label = string.IsNullOrEmpty(folder) ? "Choose output folder…" : Path.GetFileName(folder);
                if (GUILayout.Button(new GUIContent(label, string.IsNullOrEmpty(folder)
                        ? "Pick the folder written by python -m gamewright" : folder), EditorStyles.toolbarButton)) BrowseFolder();
                if (GUILayout.Button(new GUIContent("Reload", "Read the files again"), EditorStyles.toolbarButton)) Load();
                GUILayout.FlexibleSpace();
                if (GUILayout.Button(new GUIContent("Look", "Native editor style or the classic GameWright look"), EditorStyles.toolbarDropDown))
                {
                    var m = new GenericMenu();
                    m.AddItem(new GUIContent("Native (match Unity)"), !Classic, () => { EditorPrefs.SetBool(LookKey, false); Repaint(); });
                    m.AddItem(new GUIContent("Classic GameWright"), Classic, () => { EditorPrefs.SetBool(LookKey, true); Repaint(); });
                    m.ShowAsContext();
                }
                if (GUILayout.Button(new GUIContent("?", "How GameWright works"), EditorStyles.toolbarButton))
                    EditorUtility.DisplayDialog("GameWright",
                        GameWrightUtil.HelpText, "OK");
            }

            // Quiet stage line instead of a banner: done stages dim, current stage bold.
            var stage = CurrentStage();
            using (new EditorGUILayout.HorizontalScope())
            {
                for (int i = 0; i < Stages.Length; i++)
                {
                    var style = new GUIStyle(i == stage ? EditorStyles.miniBoldLabel : EditorStyles.miniLabel);
                    if (i > stage) style.normal.textColor = new Color(style.normal.textColor.r, style.normal.textColor.g, style.normal.textColor.b, 0.45f);
                    GUILayout.Label((i < stage ? "✓ " : "") + Stages[i], style);
                    if (i < Stages.Length - 1) GUILayout.Label("›", EditorStyles.miniLabel);
                }
                GUILayout.FlexibleSpace();
            }

            if (string.IsNullOrEmpty(folder) || !Directory.Exists(folder))
            {
                EditorGUILayout.Space(8);
                EditorGUILayout.LabelField("Run the GameWright CLI on your GDD, then choose its output folder.", EditorStyles.wordWrappedMiniLabel);
                if (GUILayout.Button("Choose output folder…", GUILayout.Width(170))) BrowseFolder();
                // Publishing works for any finished game, with or without a GDD plan.
                EditorGUILayout.Space(8);
                if (showPublish = Section(showPublish, "Publish (Steam, itch.io, Epic)", "GameWright.ShowPublish")) PublishSection();
                return;
            }

            scroll = EditorGUILayout.BeginScrollView(scroll);
            if (lintMd != null && (showLint = Section(showLint, "GDD lint", "GameWright.ShowLint")))
                EditorGUILayout.TextArea(lintMd, EditorStyles.wordWrappedLabel);
            if (systemsMd != null && (showSystems = Section(showSystems, "Systems: installed and suggested", "GameWright.ShowSystems")))
                EditorGUILayout.TextArea(systemsMd, EditorStyles.wordWrappedLabel);

            if (showPlans = Section(showPlans, "2D plans (" + plans.Length + ")", "GameWright.ShowPlans"))
            {
                if (plans.Length == 0) EditorGUILayout.LabelField("No plans in this folder yet.", EditorStyles.miniLabel);
                foreach (var p in plans)
                {
                    var approved = IsApproved(p);
                    using (new EditorGUILayout.HorizontalScope())
                    {
                        EditorGUILayout.LabelField(new GUIContent(Path.GetFileName(p).Replace(".plan.json", ""), p), GUILayout.MinWidth(100));
                        GUILayout.Label(approved ? "Approved" : "Draft", EditorStyles.miniLabel, GUILayout.Width(56));
                        if (GUILayout.Button(C("Open", "plan", "Open the top-down plan in your browser"), EditorStyles.miniButtonLeft, GUILayout.Width(Classic ? 70 : 48)))
                            Application.OpenURL("file:///" + p.Replace(".plan.json", ".plan.svg").Replace("\\", "/"));
                        using (new EditorGUI.DisabledScope(approved))
                        {
                            if (GUILayout.Button(C("Approve", "approve", "Mark this 2D plan approved so blockout may use it"),
                                    EditorStyles.miniButtonRight, GUILayout.Width(Classic ? 84 : 60)))
                            {
                                var updated = GameWrightUtil.SetPlanApproved(File.ReadAllText(p), true);
                                if (updated == null)
                                    EditorUtility.DisplayDialog("GameWright", Path.GetFileName(p) + " has no \"approved\" field. Re-run the GameWright CLI to regenerate it.", "OK");
                                else
                                    File.WriteAllText(p, updated);
                                Load();
                            }
                        }
                    }
                    // The stage buttons get their own row so the window stays usable at its minimum width.
                    using (new EditorGUILayout.HorizontalScope())
                    {
                        GUILayout.Space(16);
                        using (new EditorGUI.DisabledScope(!approved))
                        {
                            if (GUILayout.Button(C("Blockout", "blockout", "Build grey-box rooms, walls with door openings, corridors and stairs from the approved plan (ProBuilder meshes when ProBuilder is installed)"),
                                    EditorStyles.miniButtonLeft, GUILayout.Width(Classic ? 88 : 64)))
                                BlockoutBuilder.Build(p);
                        }
                        using (new EditorGUI.DisabledScope(!File.Exists(BlockoutPreview.DataPath(p))))
                        {
                            if (GUILayout.Button(C("Preview", "preview", "Look at this level's blockout.json in 3D in your browser (walls, doors, stairs, NavMesh links, lights, VFX). Changes nothing in the scene."),
                                    EditorStyles.miniButtonMid, GUILayout.Width(Classic ? 84 : 60)))
                                BlockoutPreview.Open(p);
                        }
                        if (GUILayout.Button("LevelForge", EditorStyles.miniButtonMid))
                        {
                            var package = UnityEditor.PackageManager.PackageInfo.FindForAssembly(typeof(GameWrightWindow).Assembly);
                            if (package != null)
                                Application.OpenURL(new System.Uri(Path.Combine(package.resolvedPath, "Documentation~/LevelForge.html")).AbsoluteUri);
                        }
                        using (new EditorGUI.DisabledScope(!approved || !File.Exists(DressBuilder.DataPath(p))))
                        {
                            if (GUILayout.Button(C("Dress", "dress", "Place the tagged assets from <level>.dress.json (python -m gamewright dress) over the blockout; boxes with no asset stay"),
                                    EditorStyles.miniButtonMid, GUILayout.Width(Classic ? 76 : 52)))
                                DressBuilder.Build(p);
                        }
                        using (new EditorGUI.DisabledScope(!approved || !File.Exists(WireBuilder.DataPath(p))))
                        {
                            if (GUILayout.Button(C("Wire", "missions", "Place the mission, triggers, locked doors, spawners, pickups, checkpoints, music zones, SFX map, HUD and cutscene hooks from <level>.wire.json (python -m gamewright wire). One undo removes it."),
                                    EditorStyles.miniButtonMid, GUILayout.Width(Classic ? 70 : 46)))
                                WireBuilder.Build(p);
                        }
                        using (new EditorGUI.DisabledScope(!approved || !File.Exists(ValidateBuilder.DataPath(p))))
                        {
                            if (GUILayout.Button(C("Validate", "playtest", "Show <level>.validate.json's findings (python -m gamewright validate), walk its route on the baked NavMesh and place a playtest bot; press Play to watch it run the mission"),
                                    EditorStyles.miniButtonRight, GUILayout.Width(Classic ? 86 : 62)))
                                ValidateBuilder.Build(p);
                        }
                    }
                }
            }
            if (showPublish = Section(showPublish, "Publish (Steam, itch.io, Epic)", "GameWright.ShowPublish")) PublishSection();
            EditorGUILayout.EndScrollView();
        }
    }
}
