#pragma once

#include "CoreMinimal.h"

/** Calls into the plugin's Python (Content/Python). The tabs only collect settings; the building happens there. */
namespace GameWrightPython
{
	/** A Python string literal for any text (paths with backslashes, quotes or spaces). */
	FString Literal(const FString& Text);

	/** Runs one Python statement. Reports a missing Python plugin in a dialog and returns false. */
	bool Run(const FString& Command);
}

/** Plan files, the same rules as GameWrightUtil in the Unity package. */
namespace GameWrightPlans
{
	/** Reads "approved" from the plan JSON; unreadable plans count as not approved. */
	bool IsApproved(const FString& Json);

	/** Sets "approved" without touching anything else in the file. False if the file has no approved field. */
	bool SetApproved(FString& Json, bool bApproved);

	/** <Project>/GameWright, the folder the menus and the Unreal blockout use by default. */
	FString DefaultFolder();
}
