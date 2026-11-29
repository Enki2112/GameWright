#if GAMEWRIGHT_PROBUILDER
using UnityEditor;
using UnityEngine;
using UnityEngine.ProBuilder;

namespace Enki.GameWright.Editor.ProBuilderSupport
{
    /// <summary>
    /// Compiled only when com.unity.probuilder (5.x) is installed (see this folder's asmdef). Makes every blockout
    /// part an editable ProBuilder mesh, so walls, lintels and corridors can be reshaped with ProBuilder's tools.
    /// </summary>
    [InitializeOnLoad]
    static class ProBuilderBoxes
    {
        static ProBuilderBoxes()
        {
            BlockoutBuilder.BoxFactory = Make;
            BlockoutBuilder.BoxKind = "ProBuilder meshes";
        }

        static GameObject Make(string name, Vector3 size, Material material)
        {
            var pb = ShapeGenerator.GenerateCube(PivotLocation.Center, size);
            pb.gameObject.name = name;
            pb.GetComponent<MeshRenderer>().sharedMaterial = material;
            pb.ToMesh();
            pb.Refresh();
            pb.gameObject.AddComponent<MeshCollider>().sharedMesh = pb.GetComponent<MeshFilter>().sharedMesh;
            return pb.gameObject;
        }
    }
}
#endif
