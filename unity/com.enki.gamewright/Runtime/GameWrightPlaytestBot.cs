using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using UnityEngine.AI;

namespace Enki.GameWright
{
    /// <summary>
    /// Stage 7 playtest bot. Walks the route from &lt;level&gt;.validate.json on the real NavMesh, does each objective's action
    /// (take, interact, talk, defeat; reach rooms by walking in), and checks the mission moves on. It counts as the player
    /// (GameWrightPlayer), so locks open when it holds the key. Writes &lt;level&gt;.playtest.json and logs what happened;
    /// a leg it cannot finish is reported with where the bot got stuck. Defeat is scripted: the bot defeats the spawned
    /// actors itself, since GameWright does not know your combat.
    /// </summary>
    [RequireComponent(typeof(NavMeshAgent))]
    public class GameWrightPlaytestBot : MonoBehaviour
    {
        [Serializable]
        public class Leg
        {
            public string objective, text, action, trigger;
            public List<string> targets = new List<string>();
            public List<Vector3> points = new List<Vector3>();     // waypoints, then the goal (Unity space)
        }

        [Serializable]
        public class Result
        {
            public string level, objective, status;
            public bool passed;
            public float seconds, metres;
            public List<string> log = new List<string>();
        }

        public string level;
        public List<Leg> legs = new List<Leg>();
        [Tooltip("Seconds a single walk may take before the bot reports it stuck.")] public float stepTimeout = 45f;
        [Tooltip("How close (m) counts as arrived.")] public float reach = 0.9f;
        [Tooltip("Where to write the result; empty for the console only.")] public string reportPath;
        [Tooltip("Run faster than real time.")] public float timeScale = 2f;

        public Result result = new Result();
        NavMeshAgent agent;
        Vector3 last;
        float started;

        void Awake()
        {
            agent = GetComponent<NavMeshAgent>();
            if (GetComponent<GameWrightPlayer>() == null) gameObject.AddComponent<GameWrightPlayer>();
            var body = GetComponent<Rigidbody>();                     // trigger volumes need a rigidbody on one side
            if (body == null) body = gameObject.AddComponent<Rigidbody>();
            body.isKinematic = true;
            if (GetComponent<Collider>() == null)
            {
                var c = gameObject.AddComponent<CapsuleCollider>();
                c.radius = agent.radius; c.height = agent.height; c.center = new Vector3(0, agent.height / 2, 0);
            }
        }

        IEnumerator Start()
        {
            result = new Result { level = level, status = "running" };
            started = Time.time;
            last = transform.position;
            if (timeScale > 0) Time.timeScale = timeScale;
            yield return null;                                         // let the mission start
            var mission = GameWrightMission.Active;
            if (mission == null) { Finish(false, "no GameWrightMission in the scene; run Wire first."); yield break; }
            if (!agent.isOnNavMesh && NavMesh.SamplePosition(transform.position, out var hit, 3f, NavMesh.AllAreas)) agent.Warp(hit.position);
            if (!agent.isOnNavMesh) { Finish(false, "the bot's start is not on the NavMesh; bake it (Blockout) first."); yield break; }

            foreach (var leg in legs)
            {
                result.objective = leg.objective;
                if (mission.complete) break;
                if (mission.CurrentId != leg.objective)
                {
                    Note("skip \"" + leg.text + "\": the mission is on " + mission.CurrentId + " already.");
                    continue;
                }
                Note("objective: " + leg.text);
                for (int i = 0; i < leg.points.Count; i++)
                {
                    bool arrived = false;
                    yield return Walk(leg.points[i], ok => arrived = ok);
                    if (!arrived)
                    {
                        Finish(false, string.Format("stuck on \"{0}\" walking to {1} ({2} of {3}); {4}.", leg.text, leg.points[i], i + 1,
                            leg.points.Count, agent.pathStatus == NavMeshPathStatus.PathPartial ? "the NavMesh path stops short (closed door, gap or missing link?)" : "no progress"));
                        yield break;
                    }
                }
                Act(leg);
                float wait = Time.time + 3f;
                while (Time.time < wait && !mission.complete && mission.CurrentId == leg.objective) yield return null;
                if (!mission.complete && mission.CurrentId == leg.objective)
                {
                    Finish(false, "\"" + leg.text + "\" did not complete after the bot did it (" + leg.action + "); check its trigger.");
                    yield break;
                }
            }
            if (mission.complete) Finish(true, "mission complete.");
            else Finish(false, "the route ended but the mission is on " + mission.CurrentId + ".");
        }

        IEnumerator Walk(Vector3 target, Action<bool> done)
        {
            if (NavMesh.SamplePosition(target, out var hit, 2.5f, NavMesh.AllAreas)) target = hit.position;
            target = Reachable(transform.position, target);
            float until = Time.time + stepTimeout, retarget = 0, lastMove = Time.time;
            Vector3 lastPos = transform.position;
            while (Time.time < until)
            {
                if (Time.time >= retarget) { agent.SetDestination(target); retarget = Time.time + 1f; }   // repath when locks open
                Track();
                if (!agent.pathPending && Flat(transform.position - target) <= reach) { done(true); yield break; }
                if ((transform.position - lastPos).sqrMagnitude > 0.01f) { lastPos = transform.position; lastMove = Time.time; }
                else if (Time.time - lastMove > 6f) break;
                yield return null;
            }
            done(false);
        }

        void Act(Leg leg)
        {
            var triggers = FindObjectsByType<GameWrightTrigger>(FindObjectsSortMode.None);
            switch (leg.action)
            {
                case "take":
                    foreach (var t in triggers)
                        if (t.type == "pickup" && t.enabled && (leg.targets.Contains(t.triggerId.Replace("trigger_", "")) || t.objectiveId == leg.objective)) t.Take();
                    break;
                case "interact":
                case "talk":
                    foreach (var t in triggers)
                        if (t.triggerId == leg.trigger || t.objectiveId == leg.objective) { t.playerInside = true; t.Interact(); }
                    break;
                case "defeat":
                    foreach (var t in triggers)
                        if (t.triggerId == leg.trigger)
                            foreach (var s in t.spawners)
                                if (s != null)
                                    foreach (var a in s.alive.ToArray())
                                    {
                                        var spawned = a != null ? a.GetComponent<GameWrightSpawned>() : null;
                                        if (spawned != null) spawned.Defeat(); else if (a != null) Destroy(a);
                                    }
                    Note("defeated the spawned actors (scripted).");
                    break;
            }
        }

        void Track()
        {
            result.metres += Vector3.Distance(last, transform.position);
            last = transform.position;
        }

        static float Flat(Vector3 v) { v.y *= 0.25f; return v.magnitude; }

        /// <summary>
        /// The goal, or where a partial path ends when that is right beside it: a goal on or next to a prop (a generator,
        /// a console) is reached by walking up to it.
        /// </summary>
        public static Vector3 Reachable(Vector3 from, Vector3 target, float near = 2.5f)
        {
            var path = new NavMeshPath();
            if (!NavMesh.CalculatePath(from, target, NavMesh.AllAreas, path) || path.status != NavMeshPathStatus.PathPartial || path.corners.Length == 0)
                return target;
            var end = path.corners[path.corners.Length - 1];
            var d = end - target;
            return new Vector2(d.x, d.z).magnitude <= near && Mathf.Abs(d.y) <= 1.2f ? end : target;
        }

        void Note(string line)
        {
            var s = string.Format("[{0,6:0.0}s] {1}", Time.time - started, line);
            result.log.Add(s);
            Debug.Log("[GameWright] Playtest: " + s);
        }

        void Finish(bool passed, string why)
        {
            Note(why);
            result.passed = passed;
            result.status = passed ? "passed" : "failed";
            result.seconds = Time.time - started;
            Time.timeScale = 1f;
            agent.isStopped = true;
            if (!passed) Debug.LogWarning("[GameWright] Playtest FAILED: " + why);
            if (!string.IsNullOrEmpty(reportPath))
            {
                try { File.WriteAllText(reportPath, JsonUtility.ToJson(result, true)); Note("report: " + reportPath); }
                catch (Exception e) { Debug.LogWarning("[GameWright] Playtest: could not write " + reportPath + ": " + e.Message); }
            }
        }

        void OnGUI()
        {
            if (string.IsNullOrEmpty(result.status)) return;
            var text = "Playtest bot: " + result.status + (result.log.Count > 0 ? "\n" + result.log[result.log.Count - 1] : "");
            GUI.Box(new Rect(10, Screen.height - 70, 560, 60), text);
        }
    }
}
