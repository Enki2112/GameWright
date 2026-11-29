using UnityEngine;

namespace Enki.TrimForge
{
    /// <summary>Provenance and size data carried from TrimForge onto the prefab.</summary>
    [DisallowMultipleComponent]
    public class TrimForgeAssetInfo : MonoBehaviour
    {
        [Tooltip("Preset used in TrimForge (e.g. Modular Kit, Hero Prop)")] public string preset;
        [Tooltip("Width, depth, height in cm as sent from the DCC")] public float[] dimsCm;
        [Tooltip("Texel density in px/m the textures were made at")] public float texelDensity;
        [Tooltip("Role assigned by the configurator (wall, door, cover, pickup, enemy...)")] public string role;
        [Tooltip("Skills (behaviours) the configurator attached")] public string[] skills;
        [Tooltip("Where the asset came from and its licence, for release checks")] public string provenance;
    }
}
