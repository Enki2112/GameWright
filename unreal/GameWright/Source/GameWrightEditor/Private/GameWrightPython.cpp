#include "GameWrightPython.h"

#include "Dom/JsonObject.h"
#include "IPythonScriptPlugin.h"
#include "Internationalization/Regex.h"
#include "Misc/MessageDialog.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

#define LOCTEXT_NAMESPACE "GameWright"

FString GameWrightPython::Literal(const FString& Text)
{
	FString Out = Text.Replace(TEXT("\\"), TEXT("\\\\")).Replace(TEXT("'"), TEXT("\\'"));
	Out = Out.Replace(TEXT("\r"), TEXT("\\r")).Replace(TEXT("\n"), TEXT("\\n"));
	return TEXT("'") + Out + TEXT("'");
}

bool GameWrightPython::Run(const FString& Command)
{
	IPythonScriptPlugin* Python = IPythonScriptPlugin::Get();
	if (!Python || !Python->IsPythonAvailable())
	{
		FMessageDialog::Open(EAppMsgType::Ok, LOCTEXT("NoPython",
			"GameWright needs the Python Editor Script Plugin. Enable it in Edit > Plugins and restart the editor."));
		return false;
	}
	return Python->ExecPythonCommand(*Command);
}

bool GameWrightPlans::IsApproved(const FString& Json)
{
	TSharedPtr<FJsonObject> Root;
	const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(Json);
	if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid())
	{
		return false;
	}
	bool bApproved = false;
	return Root->TryGetBoolField(TEXT("approved"), bApproved) && bApproved;
}

bool GameWrightPlans::SetApproved(FString& Json, bool bApproved)
{
	const FRegexPattern Pattern(TEXT("(\"approved\"\\s*:\\s*)(true|false)"));
	FRegexMatcher Matcher(Pattern, Json);
	if (!Matcher.FindNext())
	{
		return false;
	}
	const int32 ValueStart = Matcher.GetCaptureGroupBeginning(2);
	const int32 ValueEnd = Matcher.GetCaptureGroupEnding(2);
	Json = Json.Left(ValueStart) + (bApproved ? TEXT("true") : TEXT("false")) + Json.Mid(ValueEnd);
	return true;
}

FString GameWrightPlans::DefaultFolder()
{
	return FPaths::ConvertRelativePathToFull(FPaths::Combine(FPaths::ProjectDir(), TEXT("GameWright")));
}

#undef LOCTEXT_NAMESPACE
