using UnrealBuildTool;

// Runtime module: GameWright's engine-neutral gameplay pieces (stage 6, Wire). The editor Python places them from
// <level>.wire.json; they need no controller or AI plugin (the player is any player-controlled pawn or actor tagged Player).
public class GameWrightRuntime : ModuleRules
{
	public GameWrightRuntime(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		PublicDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine" });
		PrivateDependencyModuleNames.AddRange(new string[] { "NavigationSystem", "AIModule", "LevelSequence", "MovieScene" });
	}
}
