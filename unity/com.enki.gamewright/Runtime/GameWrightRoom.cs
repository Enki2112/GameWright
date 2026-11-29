using UnityEngine;

namespace Enki.GameWright
{
    /// <summary>Marks a blockout room built from a GameWright 2D plan; dressing and wiring read it.</summary>
    [DisallowMultipleComponent]
    public class GameWrightRoom : MonoBehaviour
    {
        [Tooltip("Room id from the GameSpec")] public string roomId;
        [Tooltip("Tags from the GDD: start, goal, boss, secret, checkpoint, safe")] public string[] tags;
        [Tooltip("Music zone this room belongs to")] public string musicZone;
        [Tooltip("Room size in metres (width, depth, height)")] public Vector3 sizeM;
    }
}
