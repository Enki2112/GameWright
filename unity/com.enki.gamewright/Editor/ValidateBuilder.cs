using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using UnityEditor;
using UnityEngine;
using UnityEngine.AI;

namespace Enki.GameWright.Editor
{
    /// <summary>
    /// Stage 7, Validate, in Unity. Reads &lt;level&gt;.validate.json (python -m gamewright validate), shows its findings,
    /// walks every leg of the route on the baked NavMesh (NavMesh.CalculatePath; locked doors count as open, as the bot
    /// would hold the key) and places a playtest bot at the player start. Press Play and the bot runs the mission and
    /// writes &lt;level&gt;.playtest.json.
    /// </summary>
    public static class ValidateBuilder
    {
        [Serializable] public class Summary { public int errors, warnings, objectives, completed; }
        [Serializable] public class Check { public string id, severity, message, fix; }
        [Serializable] public class Agent { public float radius = .4f, height = 1.8f; }
        [Serializable]
        public class BotLeg
        {
            public string objective, text, action, trigger;
            public string[] targets;
            public float[] points;
        }
        [Serializable]
        public class Data
        {
            public string level, signature, start;
            public bool ok;
            public Summary summary;
            public Agent agent;
            public float[] player_start;
            public BotLeg[] bot;
            public Check[] checks;
        }

        public const string BotName = "GameWright Playtest Bot";

        public static string DataPath(string planPath) => GameWrightUtil.Sibling(planPath, ".validate.json");
        public static string ReportPath(string planPath) => GameWrightUtil.Sibling(planPath, ".playtest.json");

        static Vector3 U(float x, float y, float z) => new Vector3(x, z, -y);

        public static void Build(string planPath)
        {
            var path = DataPath(planPath);
            if (!File.Exists(path)) { GameWrightUtil.Fail("No " + Path.GetFileName(path) + ". Run: python -m gamewright validate <out>"); return; }
            var data = JsonUtility.FromJson<Data>(File.ReadAllText(path));
            if (data == null) { GameWrightUtil.Fail("Could not read " + Path.GetFileName(path) + "."); return; }
            var nav = NavCheck(data);
            var bot = data.bot != null && data.bot.Length > 0 ? PlaceBot(data, ReportPath(planPath)) : null;
            var sb = new StringBuilder();
            var s = data.summary ?? new Summary();
            sb.AppendLine(string.Format("{0}: {1}. The route completes {2} of {3} objectives; {4} error(s), {5} warning(s).",
                data.level, data.ok ? "playable on paper" : "NOT playable", s.completed, s.objectives, s.errors, s.warnings));
            foreach (var c in data.checks ?? new Check[0])
            {
                if (c.severity == "info") continue;
                sb.AppendLine("- " + c.severity + ": " + c.message);
                (c.severity == "error" ? (Action<string>)Debug.LogError : Debug.LogWarning)("[GameWright] Validate: " + c.message + (string.IsNullOrEmpty(c.fix) ? "" : " Fix: " + c.fix));
            }
            sb.AppendLine(nav.Count == 0 ? "NavMesh: every leg of the route has a full path." : "NavMesh: " + nav.Count + " leg(s) have no full path:");
            foreach (var n in nav.Take(6)) sb.AppendLine("- " + n);
            if (bot != null) sb.AppendLine("\nA playtest bot is at the player start. Press Play to watch it run the mission; it writes " + Path.GetFileName(ReportPath(planPath)) + ".");
            Debug.Log("[GameWright] Validate\n" + sb);
            if (!Application.isBatchMode) EditorUtility.DisplayDialog("GameWright Validate", sb.ToString(), "OK");
        }

        /// <summary>Paths between consecutive route points on the baked NavMesh; returns the legs that fail.</summary>
        public static List<string> NavCheck(Data data)
        {
            var problems = new List<string>();
            if (data.bot == null || data.bot.Length == 0) return problems;
            var path = new NavMeshPath();
            Vector3? from = null;
            if (data.player_start != null && data.player_start.Length >= 3)
                from = Sample(U(data.player_start[0], data.player_start[1], data.player_start[2]));
            if (from == null) { problems.Add("no NavMesh at the player start; bake it with the Blockout button."); return problems; }
            foreach (var leg in data.bot)
            {
                for (int i = 0; i + 2 < leg.points.Length; i += 3)
                {
                    var target = U(leg.points[i], leg.points[i + 1], leg.points[i + 2]);
                    var to = Sample(target);
                    if (to == null) { problems.Add(string.Format("\"{0}\": no NavMesh near {1}.", leg.text, target)); continue; }
                    to = GameWrightPlaytestBot.Reachable(from.Value, to.Value);
                    if (!NavMesh.CalculatePath(from.Value, to.Value, NavMesh.AllAreas, path) || path.status != NavMeshPathStatus.PathComplete)
                        problems.Add(string.Format("\"{0}\": no path from {1} to {2} ({3}).", leg.text, from.Value, to.Value, path.status));
                    from = to;
                }
            }
            return problems;
        }

        static Vector3? Sample(Vector3 p) => NavMesh.SamplePosition(p, out var hit, 2.5f, NavMesh.AllAreas) ? hit.position : (Vector3?)null;

        /// <summary>The bot lives at the scene root, outside the blockout, so NavMesh bakes never pick it up.</summary>
        public static GameWrightPlaytestBot PlaceBot(Data data, string reportPath)
        {
            var old = GameObject.Find(BotName);
            if (old != null) Undo.DestroyObjectImmediate(old);
            var go = new GameObject(BotName);
            Undo.RegisterCreatedObjectUndo(go, "GameWright playtest bot");
            var start = data.player_start != null && data.player_start.Length >= 3 ? U(data.player_start[0], data.player_start[1], data.player_start[2]) : Vector3.zero;
            go.transform.position = Sample(start) ?? start;
            var a = data.agent ?? new Agent();
            var agent = go.AddComponent<NavMeshAgent>();
            agent.radius = a.radius; agent.height = a.height; agent.speed = 4.5f; agent.angularSpeed = 720; agent.acceleration = 20;
            var body = GameObject.CreatePrimitive(PrimitiveType.Capsule);
            body.name = "Body";
            UnityEngine.Object.DestroyImmediate(body.GetComponent<Collider>());
            body.transform.SetParent(go.transform, false);
            body.transform.localPosition = new Vector3(0, a.height / 2, 0);
            body.transform.localScale = new Vector3(a.radius * 2, a.height / 2, a.radius * 2);
            var r = body.GetComponent<Renderer>();
            r.sharedMaterial = GameWrightUtil.MakeMaterial("M_PlaytestBot", new Color(.2f, .9f, .5f));
            var bot = go.AddComponent<GameWrightPlaytestBot>();
            bot.level = data.level;
            bot.reportPath = reportPath;
            foreach (var leg in data.bot)
            {
                var l = new GameWrightPlaytestBot.Leg { objective = leg.objective, text = leg.text, action = leg.action, trigger = leg.trigger };
                l.targets.AddRange(leg.targets ?? new string[0]);
                for (int i = 0; i + 2 < leg.points.Length; i += 3) l.points.Add(U(leg.points[i], leg.points[i + 1], leg.points[i + 2]));
                bot.legs.Add(l);
            }
            Selection.activeGameObject = go;
            return bot;
        }
    }
}
