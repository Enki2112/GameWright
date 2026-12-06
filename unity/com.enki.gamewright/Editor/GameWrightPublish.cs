using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEngine;

namespace Enki.GameWright.Editor
{
    /// <summary>
    /// One-click publishing from the GameWright window: build every platform listed in publish.json,
    /// then run `python -m gamewright publish`, which checks the build and uploads it to Steam, itch.io
    /// and Epic. Uploads go to TEST destinations unless "Go live" is confirmed. Secrets never pass through
    /// Unity: the Python tool reads them from environment variables or cached store logins.
    /// </summary>
    public static class GameWrightPublish
    {
        public static string ProjectRoot => Path.GetDirectoryName(Application.dataPath);
        public static string ConfigPath
        {
            get => GameWrightUtil.GetProjectString("GameWright.PublishConfig", Path.Combine(ProjectRoot, "publish.json"));
            set => GameWrightUtil.SetProjectString("GameWright.PublishConfig", value);
        }
        public static string Python
        {
            get => EditorPrefs.GetString("GameWright.Python", "python");
            set => EditorPrefs.SetString("GameWright.Python", value);
        }
        /// <summary>Folder that contains the gamewright Python package (the GameWright repo).</summary>
        public static string CliRoot
        {
            get => GameWrightUtil.GetProjectString("GameWright.CliRoot", "");
            set => GameWrightUtil.SetProjectString("GameWright.CliRoot", value);
        }

        public static readonly StringBuilder Log = new StringBuilder();
        static Process running;
        public static bool Busy => running != null && !running.HasExited;

        /// <summary>platform -> build folder, read from the "builds" block of publish.json.</summary>
        public static Dictionary<string, string> Builds()
        {
            var result = new Dictionary<string, string>();
            if (!File.Exists(ConfigPath)) return result;
            var json = File.ReadAllText(ConfigPath);
            var block = Regex.Match(json, "\"builds\"\\s*:\\s*\\{([^}]*)\\}");
            if (!block.Success) return result;
            foreach (Match m in Regex.Matches(block.Groups[1].Value, "\"(windows|linux|mac|web)\"\\s*:\\s*\"([^\"]+)\""))
            {
                var p = m.Groups[2].Value.Replace("\\\\", "\\");
                result[m.Groups[1].Value] = Path.IsPathRooted(p) ? p : Path.Combine(Path.GetDirectoryName(ConfigPath), p);
            }
            return result;
        }

        static (BuildTarget target, BuildTargetGroup group, string file)? TargetFor(string platform)
        {
            var name = PlayerSettings.productName;
            switch (platform)
            {
                case "windows": return (BuildTarget.StandaloneWindows64, BuildTargetGroup.Standalone, name + ".exe");
                case "linux": return (BuildTarget.StandaloneLinux64, BuildTargetGroup.Standalone, name + ".x86_64");
                case "mac": return (BuildTarget.StandaloneOSX, BuildTargetGroup.Standalone, name + ".app");
                case "web": return (BuildTarget.WebGL, BuildTargetGroup.WebGL, "");
                default: return null;
            }
        }

        /// <summary>Build every configured platform into its folder. Returns false on the first failure.</summary>
        public static bool BuildAll()
        {
            var scenes = new List<string>();
            foreach (var s in EditorBuildSettings.scenes) if (s.enabled) scenes.Add(s.path);
            if (scenes.Count == 0) { Append("Blocked: add scenes to File > Build Profiles / Build Settings first."); return false; }
            foreach (var kv in Builds())
            {
                var t = TargetFor(kv.Key);
                if (t == null) continue;
                if (!BuildPipeline.IsBuildTargetSupported(t.Value.group, t.Value.target))
                {
                    Append("Blocked: the " + kv.Key + " build support module isn't installed (Unity Hub > Installs > Add modules).");
                    return false;
                }
                Directory.CreateDirectory(kv.Value);
                var opts = new BuildPlayerOptions
                {
                    scenes = scenes.ToArray(),
                    target = t.Value.target,
                    targetGroup = t.Value.group,
                    locationPathName = string.IsNullOrEmpty(t.Value.file) ? kv.Value : Path.Combine(kv.Value, t.Value.file),
                    options = BuildOptions.None,
                };
                Append("Building " + kv.Key + " → " + kv.Value);
                var report = BuildPipeline.BuildPlayer(opts);
                if (report.summary.result != BuildResult.Succeeded)
                {
                    Append("Build failed for " + kv.Key + ": " + report.summary.result + " (" + report.summary.totalErrors + " errors). See the Console.");
                    return false;
                }
                Append(string.Format("  built {0:0.0} MB in {1:0}s", report.summary.totalSize / 1e6, report.summary.totalTime.TotalSeconds));
            }
            return true;
        }

        public static void Append(string line)
        {
            lock (Log) Log.AppendLine(line);
        }

        /// <summary>Run `python -m gamewright publish ...` without blocking the editor; output goes to Log.</summary>
        public static void RunCli(string args)
        {
            if (Busy) { Append("Already running."); return; }
            if (args != "--init") args += " --version \"" + PlayerSettings.bundleVersion + "\"";
            var psi = new ProcessStartInfo(Python, "-m gamewright publish --config \"" + ConfigPath + "\" " + args)
            {
                UseShellExecute = false,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                CreateNoWindow = true,
                WorkingDirectory = Path.GetDirectoryName(ConfigPath),
            };
            if (!string.IsNullOrEmpty(CliRoot))
                psi.EnvironmentVariables["PYTHONPATH"] = CliRoot + Path.PathSeparator + (System.Environment.GetEnvironmentVariable("PYTHONPATH") ?? "");
            psi.EnvironmentVariables["PYTHONUNBUFFERED"] = "1";
            try
            {
                running = new Process { StartInfo = psi, EnableRaisingEvents = true };
                running.OutputDataReceived += (_, e) => { if (e.Data != null) Append(e.Data); };
                running.ErrorDataReceived += (_, e) => { if (e.Data != null) Append(e.Data); };
                running.Exited += (_, __) => Append(running.ExitCode == 0 ? "Finished." : "Stopped (exit code " + running.ExitCode + ").");
                running.Start();
                running.BeginOutputReadLine();
                running.BeginErrorReadLine();
            }
            catch (System.Exception ex)
            {
                Append("Couldn't start Python (" + Python + "): " + ex.Message + ". Set the Python path in the Publish section.");
                running = null;
            }
        }

        public static void CreateConfig()
        {
            if (File.Exists(ConfigPath)) { EditorUtility.RevealInFinder(ConfigPath); return; }
            RunCli("--init");
        }

        /// <summary>Check only: show what would be uploaded, upload nothing.</summary>
        public static void Check() => RunCli("--dry-run");

        public static void PublishTest(bool build)
        {
            if (build && !BuildAll()) return;
            RunCli("");
        }

        public static void PublishLive(bool build)
        {
            var ok = EditorUtility.DisplayDialog("Publish live?",
                "This uploads " + PlayerSettings.productName + " " + PlayerSettings.bundleVersion +
                " to the LIVE destinations in publish.json (Steam live branch, itch.io live page, Epic Live label).\n\n" +
                "Steam's default branch is still set live by you in Steamworks.",
                "Publish live", "Cancel");
            if (!ok) return;
            if (build && !BuildAll()) return;
            RunCli("--live --yes");
        }
    }
}
