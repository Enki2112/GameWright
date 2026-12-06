#include "GameWrightRuntime.h"

#include "Components/AudioComponent.h"
#include "Components/BoxComponent.h"
#include "Components/CapsuleComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/Engine.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Pawn.h"
#include "Kismet/GameplayStatics.h"
#include "LevelSequenceActor.h"
#include "LevelSequencePlayer.h"
#include "Misc/FileHelper.h"
#include "Modules/ModuleManager.h"
#include "NavigationPath.h"
#include "NavigationSystem.h"
#include "Sound/SoundBase.h"
#include "UObject/ConstructorHelpers.h"

IMPLEMENT_MODULE(FDefaultModuleImpl, GameWrightRuntime)

DEFINE_LOG_CATEGORY_STATIC(LogGameWright, Log, All);

namespace
{
	UStaticMesh* BasicShape(const TCHAR* Path)
	{
		return LoadObject<UStaticMesh>(nullptr, Path);
	}

	UBoxComponent* MakeVolume(AActor* Owner, FName Name)
	{
		UBoxComponent* Box = Owner->CreateDefaultSubobject<UBoxComponent>(Name);
		Box->SetCollisionProfileName(TEXT("Trigger"));
		Box->SetGenerateOverlapEvents(true);
		Box->SetCanEverAffectNavigation(false);
		Box->ShapeColor = FColor(80, 200, 255);
		return Box;
	}
}

// ------------------------------------------------------------------ subsystem

UGameWrightSubsystem* UGameWrightSubsystem::Get(const UObject* WorldContext)
{
	const UWorld* World = WorldContext ? WorldContext->GetWorld() : nullptr;
	return World ? World->GetSubsystem<UGameWrightSubsystem>() : nullptr;
}

void UGameWrightSubsystem::Raise(const FString& EventName)
{
	if (EventName.IsEmpty()) return;
	History.Add(EventName);
	if (History.Num() > 200) History.RemoveAt(0);
	UE_LOG(LogGameWright, Verbose, TEXT("event %s"), *EventName);
	OnEvent.Broadcast(EventName);
}

void UGameWrightSubsystem::AddItem(FName Item, int32 Count)
{
	Inventory.FindOrAdd(Item) += Count;
	Raise(FString::Printf(TEXT("item.%s.pickup"), *Item.ToString()));
}

bool UGameWrightSubsystem::IsPlayer(const AActor* Actor)
{
	if (!Actor) return false;
	if (Actor->ActorHasTag(TEXT("Player"))) return true;
	const APawn* Pawn = Cast<APawn>(Actor);
	return Pawn && Pawn->IsPlayerControlled();
}

static APawn* PlayerPawn(const UObject* Ctx)
{
	return UGameplayStatics::GetPlayerPawn(Ctx, 0);
}

void UGameWrightSubsystem::SaveGame(int32 Slot)
{
	UGameWrightSaveGame* Save = Cast<UGameWrightSaveGame>(UGameplayStatics::CreateSaveGameObject(UGameWrightSaveGame::StaticClass()));
	if (ActiveMission)
	{
		Save->Mission = ActiveMission->MissionId;
		Save->Objective = ActiveMission->CurrentId();
		Save->Progress = ActiveMission->Objectives.IsValidIndex(ActiveMission->Current) ? ActiveMission->Objectives[ActiveMission->Current].Progress : 0;
	}
	if (APawn* P = PlayerPawn(this)) Save->PlayerLocation = P->GetActorLocation();
	Save->Inventory = Inventory;
	Save->OpenLocks = OpenLocks;
	Save->Defeated = Defeated;
	UGameplayStatics::SaveGameToSlot(Save, FString::Printf(TEXT("GameWright_%d"), Slot), 0);
	Raise(TEXT("game.saved"));
}

bool UGameWrightSubsystem::LoadGame(int32 Slot)
{
	UGameWrightSaveGame* Save = Cast<UGameWrightSaveGame>(UGameplayStatics::LoadGameFromSlot(FString::Printf(TEXT("GameWright_%d"), Slot), 0));
	if (!Save) return false;
	Inventory = Save->Inventory;
	OpenLocks = Save->OpenLocks;
	Defeated = Save->Defeated;
	if (ActiveMission && ActiveMission->MissionId == Save->Mission) ActiveMission->Restore(Save->Objective, Save->Progress);
	if (APawn* P = PlayerPawn(this)) P->SetActorLocation(Save->PlayerLocation, false, nullptr, ETeleportType::TeleportPhysics);
	Raise(TEXT("game.loaded"));
	return true;
}

// ------------------------------------------------------------------ mission

AGameWrightMission::AGameWrightMission()
{
	PrimaryActorTick.bCanEverTick = false;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

void AGameWrightMission::BeginPlay()
{
	Super::BeginPlay();
	if (UGameWrightSubsystem* S = UGameWrightSubsystem::Get(this))
	{
		S->ActiveMission = this;
		S->OnEvent.AddDynamic(this, &AGameWrightMission::HandleEvent);
		StartCurrent();
	}
}
void AGameWrightMission::StartCurrent()
{
	if (bComplete || !Objectives.IsValidIndex(Current)) return;
	if (UGameWrightSubsystem* S = UGameWrightSubsystem::Get(this))
		S->Raise(FString::Printf(TEXT("objective.%s.start"), *Objectives[Current].Id));
	Announce(Objectives[Current].Text);
	CatchUp();
}
void AGameWrightMission::CatchUp()
{
	if (bComplete || !Objectives.IsValidIndex(Current)) return;
	const FGameWrightObjective O = Objectives[Current];
	const int32 Need = FMath::Max(1, O.Count);
	UGameWrightSubsystem* S = UGameWrightSubsystem::Get(this);
	if (S && O.Kind == TEXT("collect") && !O.Item.IsEmpty())
	{
		const int32 Have = FMath::Min(S->Inventory.FindRef(FName(*O.Item)), Need);
		if (Have > O.Progress && Report(O.Id, Have - O.Progress) && Have >= Need) return;
	}
	if (UWorld* W = GetWorld())
		for (TActorIterator<AGameWrightTrigger> It(W); It; ++It)
			if (It->ObjectiveId == O.Id && It->bPlayerInside && (It->TriggerType == TEXT("room") || It->TriggerType == TEXT("exit")))
			{
				Report(O.Id);
				return;
			}
}

void AGameWrightMission::HandleEvent(const FString& EventName)
{
	if (AutosaveOn.Contains(EventName))
		if (UGameWrightSubsystem* S = UGameWrightSubsystem::Get(this)) S->SaveGame(0);
}

void AGameWrightMission::Announce(const FString& Text) const
{
	// Placeholder HUD: replace with the UI screens listed in UIScreens (Common UI widgets) when they exist.
	if (GEngine) GEngine->AddOnScreenDebugMessage(INDEX_NONE, 6.f, FColor::White, Text);
	UE_LOG(LogGameWright, Log, TEXT("Objective: %s"), *Text);
}

bool AGameWrightMission::Report(const FString& ObjectiveId, int32 Amount)
{
	if (bComplete || !Objectives.IsValidIndex(Current) || Objectives[Current].Id != ObjectiveId) return false;
	UGameWrightSubsystem* S = UGameWrightSubsystem::Get(this);
	FGameWrightObjective& O = Objectives[Current];
	O.Progress += Amount;
	if (O.Progress < FMath::Max(1, O.Count))
	{
		if (S) S->Raise(FString::Printf(TEXT("objective.%s.progress"), *O.Id));
		return true;
	}
	const FString Done = O.Id;
	++Current;
	if (S) S->Raise(FString::Printf(TEXT("objective.%s.complete"), *Done));
	if (!Objectives.IsValidIndex(Current))
	{
		bComplete = true;
		if (S)
		{
			for (const FString& R : Rewards) S->AddItem(FName(*R));
			S->Raise(FString::Printf(TEXT("mission.%s.complete"), *MissionId));
			S->Raise(TEXT("mission.complete"));
		}
		Announce(TEXT("Mission complete"));
	}
	else
	{
		StartCurrent();
	}
	return true;
}

void AGameWrightMission::Restore(const FString& ObjectiveId, int32 Progress)
{
	const int32 I = Objectives.IndexOfByPredicate([&](const FGameWrightObjective& O) { return O.Id == ObjectiveId; });
	if (I == INDEX_NONE) { Current = Objectives.Num(); bComplete = true; return; }
	Current = I;
	bComplete = false;
	Objectives[I].Progress = Progress;
}

// ------------------------------------------------------------------ trigger

AGameWrightTrigger::AGameWrightTrigger()
{
	PrimaryActorTick.bCanEverTick = false;
	Box = MakeVolume(this, TEXT("Box"));
	RootComponent = Box;
	Marker = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Marker"));
	Marker->SetupAttachment(Box);
	Marker->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Marker->SetCanEverAffectNavigation(false);
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Cube(TEXT("/Engine/BasicShapes/Cube.Cube"));
	if (Cube.Succeeded()) Marker->SetStaticMesh(Cube.Object);
	Marker->SetRelativeScale3D(FVector(0.3f));
	Marker->SetVisibility(false);
}

void AGameWrightTrigger::OnConstruction(const FTransform& Transform)
{
	Super::OnConstruction(Transform);
	Box->SetBoxExtent(Extent);
	Marker->SetVisibility(bShowMarker);
}

void AGameWrightTrigger::BeginPlay()
{
	Super::BeginPlay();
	Box->OnComponentBeginOverlap.AddDynamic(this, &AGameWrightTrigger::BeginOverlap);
	Box->OnComponentEndOverlap.AddDynamic(this, &AGameWrightTrigger::EndOverlap);
	for (AGameWrightSpawner* Sp : Spawners)
		if (Sp) Sp->Defeated.AddUObject(this, &AGameWrightTrigger::OnDefeated);
}

void AGameWrightTrigger::OnDefeated(AGameWrightSpawner*)
{
	if (TriggerType != TEXT("defeat")) return;
	if (UGameWrightSubsystem* S = UGameWrightSubsystem::Get(this))
		if (S->ActiveMission) S->ActiveMission->Report(ObjectiveId);
}

void AGameWrightTrigger::BeginOverlap(UPrimitiveComponent*, AActor* Other, UPrimitiveComponent*, int32, bool, const FHitResult&)
{
	if (!UGameWrightSubsystem::IsPlayer(Other)) return;
	bPlayerInside = true;
	UGameWrightSubsystem* S = UGameWrightSubsystem::Get(this);
	if (!S) return;
	if (TriggerType == TEXT("room") || TriggerType == TEXT("exit"))
	{
		S->Raise(FString::Printf(TEXT("room.%s.enter"), *Room));
		if (S->ActiveMission) S->ActiveMission->Report(ObjectiveId);
	}
	else if (TriggerType == TEXT("pickup"))
	{
		Take();
	}
}

void AGameWrightTrigger::EndOverlap(UPrimitiveComponent*, AActor* Other, UPrimitiveComponent*, int32)
{
	if (UGameWrightSubsystem::IsPlayer(Other)) bPlayerInside = false;
}

bool AGameWrightTrigger::Interact()
{
	if (TriggerType != TEXT("interact") && TriggerType != TEXT("talk")) return false;
	UGameWrightSubsystem* S = UGameWrightSubsystem::Get(this);
	if (!S) return false;
	S->Raise(FString::Printf(TEXT("%s.%s"), TriggerType == TEXT("talk") ? TEXT("talk") : TEXT("interact"), *TriggerId));
	return S->ActiveMission && S->ActiveMission->Report(ObjectiveId);
}

void AGameWrightTrigger::Take()
{
	if (bTaken || TriggerType != TEXT("pickup")) return;
	bTaken = true;
	UGameWrightSubsystem* S = UGameWrightSubsystem::Get(this);
	if (S)
	{
		if (!Item.IsNone()) S->AddItem(Item);
		S->Raise(TEXT("item.pickup"));
		if (!ObjectiveId.IsEmpty() && S->ActiveMission) S->ActiveMission->Report(ObjectiveId);
	}
	Marker->SetVisibility(false);
	Box->SetCollisionEnabled(ECollisionEnabled::NoCollision);
}

// ------------------------------------------------------------------ lock

AGameWrightLock::AGameWrightLock()
{
	PrimaryActorTick.bCanEverTick = false;
	Unlock = MakeVolume(this, TEXT("Unlock"));
	RootComponent = Unlock;
	Door = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Door"));
	Door->SetupAttachment(Unlock);
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Cube(TEXT("/Engine/BasicShapes/Cube.Cube"));
	if (Cube.Succeeded()) Door->SetStaticMesh(Cube.Object);
	Door->SetCollisionProfileName(TEXT("BlockAll"));
	Door->SetCanEverAffectNavigation(false);   // see the class comment: the static NavMesh keeps the opening
}

void AGameWrightLock::OnConstruction(const FTransform& Transform)
{
	Super::OnConstruction(Transform);
	Unlock->SetBoxExtent(DoorExtent + FVector(150.f, 150.f, 0.f));
	Door->SetRelativeScale3D(DoorExtent / 50.f);              // the engine cube is 100 cm
}

void AGameWrightLock::BeginPlay()
{
	Super::BeginPlay();
	Unlock->OnComponentBeginOverlap.AddDynamic(this, &AGameWrightLock::BeginOverlap);
	if (UGameWrightSubsystem* S = UGameWrightSubsystem::Get(this))
		if (S->OpenLocks.Contains(LockId)) OpenLock(false);
}

void AGameWrightLock::BeginOverlap(UPrimitiveComponent*, AActor* Other, UPrimitiveComponent*, int32, bool, const FHitResult&)
{
	if (bOpen || !UGameWrightSubsystem::IsPlayer(Other)) return;
	UGameWrightSubsystem* S = UGameWrightSubsystem::Get(this);
	if (S && S->HasItem(Key)) OpenLock(true);
	else if (S) S->Raise(TEXT("door.locked"));
}

void AGameWrightLock::OpenLock(bool bAnnounce)
{
	bOpen = true;
	Door->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Door->SetVisibility(false);
	if (UGameWrightSubsystem* S = UGameWrightSubsystem::Get(this))
	{
		S->OpenLocks.Add(LockId);
		if (bAnnounce) S->Raise(TEXT("door.unlocked"));
	}
}

// ------------------------------------------------------------------ spawner

AGameWrightSpawner::AGameWrightSpawner()
{
	PrimaryActorTick.bCanEverTick = false;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

void AGameWrightSpawner::BeginPlay()
{
	Super::BeginPlay();
	UGameWrightSubsystem* S = UGameWrightSubsystem::Get(this);
	UClass* Class = ActorClass ? ActorClass.Get() : AGameWrightPlaceholder::StaticClass();
	for (int32 I = 0; I < Points.Num(); ++I)
	{
		const FString Id = FString::Printf(TEXT("%s/%d"), *SpawnerId, I);
		if (S && S->Defeated.Contains(Id)) continue;
		FActorSpawnParameters P;
		P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AdjustIfPossibleButAlwaysSpawn;
		AActor* A = GetWorld()->SpawnActor<AActor>(Class, Points[I] + FVector(0, 0, ActorClass ? 100.f : 95.f), FRotator::ZeroRotator, P);
		if (!A) continue;
		Alive.Add(A);
		Ids.Add(A, Id);
		A->OnDestroyed.AddDynamic(this, &AGameWrightSpawner::HandleDestroyed);
	}
}

void AGameWrightSpawner::HandleDestroyed(AActor* Actor)
{
	if (!GetWorld() || GetWorld()->bIsTearingDown) return;
	Alive.Remove(Actor);
	if (UGameWrightSubsystem* S = UGameWrightSubsystem::Get(this))
	{
		S->Defeated.Add(Ids.FindRef(Actor));
		S->Raise(FString::Printf(TEXT("actor.%s.defeated"), *ActorId));
	}
	Defeated.Broadcast(this);
}

AGameWrightPlaceholder::AGameWrightPlaceholder()
{
	Body = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Body"));
	RootComponent = Body;
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Cyl(TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
	if (Cyl.Succeeded()) Body->SetStaticMesh(Cyl.Object);
	Body->SetRelativeScale3D(FVector(0.8f, 0.8f, 1.9f));
	Body->SetCollisionProfileName(TEXT("Pawn"));
}

// ------------------------------------------------------------------ checkpoint, music, audio, cutscene

AGameWrightCheckpoint::AGameWrightCheckpoint()
{
	PrimaryActorTick.bCanEverTick = false;
	Box = MakeVolume(this, TEXT("Box"));
	RootComponent = Box;
}

void AGameWrightCheckpoint::OnConstruction(const FTransform& Transform)
{
	Super::OnConstruction(Transform);
	Box->SetBoxExtent(Extent);
}

void AGameWrightCheckpoint::BeginPlay()
{
	Super::BeginPlay();
	Box->OnComponentBeginOverlap.AddDynamic(this, &AGameWrightCheckpoint::BeginOverlap);
}

void AGameWrightCheckpoint::BeginOverlap(UPrimitiveComponent*, AActor* Other, UPrimitiveComponent*, int32, bool, const FHitResult&)
{
	if (!UGameWrightSubsystem::IsPlayer(Other)) return;
	if (UGameWrightSubsystem* S = UGameWrightSubsystem::Get(this))
	{
		S->Raise(TEXT("checkpoint.reached"));
		S->SaveGame(0);
	}
}

AGameWrightMusicZone::AGameWrightMusicZone()
{
	PrimaryActorTick.bCanEverTick = false;
	Box = MakeVolume(this, TEXT("Box"));
	RootComponent = Box;
}

void AGameWrightMusicZone::OnConstruction(const FTransform& Transform)
{
	Super::OnConstruction(Transform);
	Box->SetBoxExtent(Extent);
}

void AGameWrightMusicZone::BeginPlay()
{
	Super::BeginPlay();
	Box->OnComponentBeginOverlap.AddDynamic(this, &AGameWrightMusicZone::BeginOverlap);
}

void AGameWrightMusicZone::BeginOverlap(UPrimitiveComponent*, AActor* Other, UPrimitiveComponent*, int32, bool, const FHitResult&)
{
	if (!UGameWrightSubsystem::IsPlayer(Other)) return;
	if (AGameWrightAudioDirector* D = AGameWrightAudioDirector::Find(this)) D->PlayZone(Zone, Crossfade);
}

AGameWrightAudioDirector::AGameWrightAudioDirector()
{
	PrimaryActorTick.bCanEverTick = false;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	A = CreateDefaultSubobject<UAudioComponent>(TEXT("MusicA"));
	B = CreateDefaultSubobject<UAudioComponent>(TEXT("MusicB"));
	for (UAudioComponent* C : { A.Get(), B.Get() })
	{
		C->SetupAttachment(RootComponent);
		C->bAutoActivate = false;
		C->bAllowSpatialization = false;
	}
}

AGameWrightAudioDirector* AGameWrightAudioDirector::Find(const UObject* WorldContext)
{
	UWorld* World = WorldContext ? WorldContext->GetWorld() : nullptr;
	if (!World) return nullptr;
	for (TActorIterator<AGameWrightAudioDirector> It(World); It; ++It) return *It;
	return nullptr;
}

void AGameWrightAudioDirector::BeginPlay()
{
	Super::BeginPlay();
	if (UGameWrightSubsystem* S = UGameWrightSubsystem::Get(this)) S->OnEvent.AddDynamic(this, &AGameWrightAudioDirector::HandleEvent);
}

void AGameWrightAudioDirector::PlayZone(const FString& Zone, float Crossfade)
{
	if (Zone == CurrentZone) return;
	CurrentZone = Zone;
	if (UGameWrightSubsystem* S = UGameWrightSubsystem::Get(this)) S->Raise(TEXT("music.") + Zone);
	const float Fade = FMath::Max(0.01f, Crossfade);
	if (B->IsPlaying()) B->FadeOut(Fade, 0.f);
	Swap(A, B);                                    // A = incoming
	USoundBase* Sound = MusicZones.FindRef(Zone);
	if (Sound)
	{
		A->SetSound(Sound);
		A->SetVolumeMultiplier(MusicVolume);
		A->FadeIn(Fade, 1.f);
	}
}

void AGameWrightAudioDirector::HandleEvent(const FString& EventName)
{
	if (USoundBase* Sound = Sfx.FindRef(EventName)) UGameplayStatics::PlaySound2D(this, Sound);
}

void AGameWrightCutsceneHook::BeginPlay()
{
	Super::BeginPlay();
	if (UGameWrightSubsystem* S = UGameWrightSubsystem::Get(this)) S->OnEvent.AddDynamic(this, &AGameWrightCutsceneHook::HandleEvent);
}

void AGameWrightCutsceneHook::HandleEvent(const FString& Name)
{
	if (Name != EventName) return;
	if (UGameWrightSubsystem* S = UGameWrightSubsystem::Get(this)) S->Raise(FString::Printf(TEXT("cutscene.%s.play"), *CutsceneId));
	if (Sequence && Sequence->GetSequencePlayer()) Sequence->GetSequencePlayer()->Play();
}

// ------------------------------------------------------------------ playtest bot

namespace
{
	FString JsonString(const FString& In)
	{
		const FString Out = In.Replace(TEXT("\\"), TEXT("\\\\")).Replace(TEXT("\""), TEXT("\\\"")).Replace(TEXT("\n"), TEXT("\\n"));
		return TEXT("\"") + Out + TEXT("\"");
	}
}

AGameWrightPlaytestBot::AGameWrightPlaytestBot()
{
	PrimaryActorTick.bCanEverTick = true;
	Capsule = CreateDefaultSubobject<UCapsuleComponent>(TEXT("Capsule"));
	Capsule->InitCapsuleSize(42.f, 96.f);
	Capsule->SetCollisionProfileName(TEXT("OverlapAllDynamic"));
	Capsule->SetGenerateOverlapEvents(true);
	Capsule->SetCanEverAffectNavigation(false);
	RootComponent = Capsule;
	Body = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Body"));
	Body->SetupAttachment(Capsule);
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Cylinder(TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
	if (Cylinder.Succeeded()) Body->SetStaticMesh(Cylinder.Object);
	Body->SetRelativeScale3D(FVector(0.84f, 0.84f, 1.92f));
	Body->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Body->SetCanEverAffectNavigation(false);
	Tags.Add(TEXT("Player"));
}

void AGameWrightPlaytestBot::BeginPlay()
{
	Super::BeginPlay();
	Status = TEXT("running");
	if (TimeDilation > 0.f) UGameplayStatics::SetGlobalTimeDilation(this, TimeDilation);
}

void AGameWrightPlaytestBot::Note(const FString& Line)
{
	const FString S = FString::Printf(TEXT("[%6.1fs] %s"), Elapsed, *Line);
	Log.Add(S);
	UE_LOG(LogGameWright, Log, TEXT("Playtest: %s"), *S);
	if (GEngine) GEngine->AddOnScreenDebugMessage(-1, 6.f, FColor::Green, TEXT("Playtest bot: ") + Line);
}

void AGameWrightPlaytestBot::Finish(bool bOk, const FString& Why)
{
	if (bDone) return;
	Note(Why);
	bDone = true;
	bPassed = bOk;
	Status = bOk ? TEXT("passed") : TEXT("failed");
	UGameplayStatics::SetGlobalTimeDilation(this, 1.f);
	SetActorTickEnabled(false);
	if (!bOk) UE_LOG(LogGameWright, Warning, TEXT("Playtest FAILED: %s"), *Why);
	if (!ReportPath.IsEmpty())
	{
		TArray<FString> Lines;
		for (const FString& L : Log) Lines.Add(JsonString(L));
		const FString Objective = Legs.IsValidIndex(LegIndex) ? Legs[LegIndex].Objective : FString();
		const FString Json = FString::Printf(TEXT("{\n \"level\": %s,\n \"status\": %s,\n \"passed\": %s,\n \"objective\": %s,\n \"seconds\": %.1f,\n \"metres\": %.1f,\n \"log\": [%s]\n}\n"),
			*JsonString(Level), *JsonString(Status), bOk ? TEXT("true") : TEXT("false"), *JsonString(Objective), Elapsed, Metres,
			*FString::Join(Lines, TEXT(",\n  ")));
		if (FFileHelper::SaveStringToFile(Json, *ReportPath)) UE_LOG(LogGameWright, Log, TEXT("Playtest report: %s"), *ReportPath);
	}
}

bool AGameWrightPlaytestBot::PathTo(const FVector& Target)
{
	UNavigationSystemV1* Nav = FNavigationSystem::GetCurrent<UNavigationSystemV1>(GetWorld());
	const float Half = Capsule->GetScaledCapsuleHalfHeight();
	const FVector Extent(150.f, 150.f, 250.f);
	FNavLocation From, To;
	if (!Nav || !Nav->ProjectPointToNavigation(GetActorLocation() - FVector(0, 0, Half), From, Extent))
	{
		Finish(false, TEXT("the bot is not on the NavMesh; build the blockout (it builds the NavMesh) and try again."));
		return false;
	}
	// Floor first: a tall extent can snap onto the top of a prop standing on the goal (a generator, a console).
	if (!Nav->ProjectPointToNavigation(Target, To, FVector(150.f, 150.f, 60.f)) && !Nav->ProjectPointToNavigation(Target, To, Extent))
	{
		Finish(false, FString::Printf(TEXT("no NavMesh near %s for \"%s\"."), *Target.ToString(), *Legs[LegIndex].Text));
		return false;
	}
	UNavigationPath* P = UNavigationSystemV1::FindPathToLocationSynchronously(this, From.Location, To.Location, this);
	// A partial path that ends next to the goal is fine: the goal sits on or beside an obstacle the player walks up to.
	const bool bCloseEnough = P && P->IsValid() && P->PathPoints.Num() > 0
		&& FVector::Dist2D(P->PathPoints.Last(), To.Location) <= 250.f && FMath::Abs(P->PathPoints.Last().Z - To.Location.Z) <= 120.f;
	if (bCloseEnough && P->IsPartial()) To.Location = P->PathPoints.Last();
	if (!P || !P->IsValid() || (P->IsPartial() && !bCloseEnough) || P->PathPoints.Num() == 0)
	{
		Finish(false, FString::Printf(TEXT("no full NavMesh path to %s for \"%s\" (gap, missing link or blocked door?)."), *Target.ToString(), *Legs[LegIndex].Text));
		return false;
	}
	Path = P->PathPoints;
	PathIndex = 0;
	Goal = To.Location + FVector(0, 0, Half);
	BestDistance = FVector::Dist(GetActorLocation(), Goal);
	LastProgress = Elapsed;
	return true;
}

void AGameWrightPlaytestBot::StartLeg()
{
	UGameWrightSubsystem* S = UGameWrightSubsystem::Get(this);
	AGameWrightMission* M = S ? S->ActiveMission.Get() : nullptr;
	while (Legs.IsValidIndex(LegIndex) && M && !M->bComplete && M->CurrentId() != Legs[LegIndex].Objective)
	{
		Note(FString::Printf(TEXT("skip \"%s\": the mission is on %s already."), *Legs[LegIndex].Text, *M->CurrentId()));
		++LegIndex;
	}
	if (!M) { Finish(false, TEXT("no GameWright mission in the level; run Wire first.")); return; }
	if (M->bComplete) { Finish(true, TEXT("mission complete.")); return; }
	if (!Legs.IsValidIndex(LegIndex)) { Finish(false, FString::Printf(TEXT("the route ended but the mission is on %s."), *M->CurrentId())); return; }
	Note(TEXT("objective: ") + Legs[LegIndex].Text);
	PointIndex = 0;
	if (Legs[LegIndex].Points.Num() == 0) { Path.Reset(); PathIndex = 0; return; }
	PathTo(Legs[LegIndex].Points[0]);
}

void AGameWrightPlaytestBot::Act(const FGameWrightBotLeg& Leg)
{
	for (TActorIterator<AGameWrightTrigger> It(GetWorld()); It; ++It)
	{
		AGameWrightTrigger* T = *It;
		if (Leg.Action == TEXT("take"))
		{
			if (T->TriggerType == TEXT("pickup") && (Leg.Targets.Contains(T->TriggerId.Replace(TEXT("trigger_"), TEXT(""))) || T->ObjectiveId == Leg.Objective))
				T->Take();
		}
		else if (Leg.Action == TEXT("interact") || Leg.Action == TEXT("talk"))
		{
			if (T->TriggerId == Leg.Trigger || T->ObjectiveId == Leg.Objective) T->Interact();
		}
		else if (Leg.Action == TEXT("defeat") && T->TriggerId == Leg.Trigger)
		{
			for (AGameWrightSpawner* Sp : T->Spawners)
			{
				if (!Sp) continue;
				TArray<TObjectPtr<AActor>> Alive = Sp->Alive;
				for (AActor* A : Alive) if (A) A->Destroy();
			}
			Note(TEXT("defeated the spawned actors (scripted)."));
		}
	}
}

void AGameWrightPlaytestBot::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (bDone) return;
	Elapsed += DeltaSeconds;
	if (!bStarted)
	{
		// The mission's BeginPlay has run by the first tick. Play in Editor may still be building the NavMesh (Unreal
		// spawns and builds it at runtime when the level has none saved), so wait for it before walking.
		UNavigationSystemV1* Nav = FNavigationSystem::GetCurrent<UNavigationSystemV1>(GetWorld());
		FNavLocation Here;
		const bool bReady = Nav && !Nav->IsNavigationBuildInProgress() &&
			Nav->ProjectPointToNavigation(GetActorLocation() - FVector(0, 0, Capsule->GetScaledCapsuleHalfHeight()), Here, FVector(150.f, 150.f, 250.f));
		if (!bReady && Elapsed < 30.f)
		{
			if (Log.Num() == 0) Note(TEXT("waiting for the NavMesh to finish building..."));
			return;
		}
		bStarted = true;
		StartLeg();
		return;
	}
	UGameWrightSubsystem* S = UGameWrightSubsystem::Get(this);
	AGameWrightMission* M = S ? S->ActiveMission.Get() : nullptr;
	if (!M || !Legs.IsValidIndex(LegIndex)) { StartLeg(); return; }
	const FGameWrightBotLeg& Leg = Legs[LegIndex];
	if (bWaitingForMission)
	{
		if (M->bComplete || M->CurrentId() != Leg.Objective)
		{
			bWaitingForMission = false;
			++LegIndex;
			StartLeg();
		}
		else if (Elapsed > WaitUntil)
		{
			Finish(false, FString::Printf(TEXT("\"%s\" did not complete after the bot did it (%s); check its trigger."), *Leg.Text, *Leg.Action));
		}
		return;
	}
	if (PathIndex >= Path.Num())
	{
		++PointIndex;
		if (PointIndex >= Leg.Points.Num())
		{
			Act(Leg);
			bWaitingForMission = true;
			WaitUntil = Elapsed + 3.f;
		}
		else
		{
			PathTo(Leg.Points[PointIndex]);
		}
		return;
	}
	const float Half = Capsule->GetScaledCapsuleHalfHeight();
	const FVector Pos = GetActorLocation();
	const FVector Target = Path[PathIndex] + FVector(0, 0, Half);
	const FVector Delta = Target - Pos;
	const float Step = Speed * DeltaSeconds;
	FVector Next = Delta.Size() <= Step ? Target : Pos + Delta.GetSafeNormal() * Step;
	FString Blocked;
	for (TActorIterator<AGameWrightLock> It(GetWorld()); It; ++It)
	{
		if (It->bOpen || !It->Door) continue;
		const FBox Box = It->Door->Bounds.GetBox().ExpandBy(Capsule->GetScaledCapsuleRadius());
		if (!(Next - Pos).IsNearlyZero() && FMath::LineBoxIntersection(Box, Pos, Next, Next - Pos))
		{
			Blocked = It->Key.ToString();
			Next = Pos;
			break;
		}
	}
	if (Next == Target) ++PathIndex;
	Metres += FVector::Dist(Pos, Next) / 100.f;
	SetActorLocation(Next);                    // no sweep: overlaps (triggers, unlock volumes) still update
	const float D = FVector::Dist(Next, Goal);
	if (D < BestDistance - 10.f) { BestDistance = D; LastProgress = Elapsed; }
	if (Elapsed - LastProgress > StuckSeconds)
	{
		Finish(false, Blocked.IsEmpty()
			? FString::Printf(TEXT("stuck on \"%s\" at %s: no progress."), *Leg.Text, *Pos.ToString())
			: FString::Printf(TEXT("stuck on \"%s\" at a door locked with %s, which the bot does not hold."), *Leg.Text, *Blocked));
	}
}
