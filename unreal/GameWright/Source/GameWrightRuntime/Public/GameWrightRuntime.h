#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "GameFramework/SaveGame.h"
#include "Subsystems/WorldSubsystem.h"
#include "GameWrightRuntime.generated.h"

class UBoxComponent;
class UStaticMeshComponent;
class UAudioComponent;
class USoundBase;
class ALevelSequenceActor;
class AGameWrightMission;
class AGameWrightSpawner;

DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(FGameWrightEventSignature, const FString&, EventName);

/** Event bus, inventory and save state for one world. Events are strings such as "objective.<id>.complete". */
UCLASS()
class GAMEWRIGHTRUNTIME_API UGameWrightSubsystem : public UWorldSubsystem
{
	GENERATED_BODY()
public:
	static UGameWrightSubsystem* Get(const UObject* WorldContext);

	UFUNCTION(BlueprintCallable, Category = "GameWright")
	void Raise(const FString& EventName);

	UPROPERTY(BlueprintAssignable, Category = "GameWright")
	FGameWrightEventSignature OnEvent;

	UFUNCTION(BlueprintCallable, Category = "GameWright")
	void AddItem(FName Item, int32 Count = 1);

	UFUNCTION(BlueprintPure, Category = "GameWright")
	bool HasItem(FName Item) const { return Inventory.FindRef(Item) > 0; }

	UFUNCTION(BlueprintCallable, Category = "GameWright")
	void SaveGame(int32 Slot = 0);

	UFUNCTION(BlueprintCallable, Category = "GameWright")
	bool LoadGame(int32 Slot = 0);

	/** True for the player: a player-controlled pawn, or any actor tagged "Player" (bots and custom controllers). */
	static bool IsPlayer(const AActor* Actor);

	UPROPERTY(BlueprintReadOnly, Category = "GameWright") TMap<FName, int32> Inventory;
	UPROPERTY(BlueprintReadOnly, Category = "GameWright") TSet<FString> OpenLocks;
	UPROPERTY(BlueprintReadOnly, Category = "GameWright") TSet<FString> Defeated;
	UPROPERTY(BlueprintReadOnly, Category = "GameWright") TArray<FString> History;
	UPROPERTY() TObjectPtr<AGameWrightMission> ActiveMission;
};

UCLASS()
class GAMEWRIGHTRUNTIME_API UGameWrightSaveGame : public USaveGame
{
	GENERATED_BODY()
public:
	UPROPERTY() FString Mission;
	UPROPERTY() FString Objective;
	UPROPERTY() int32 Progress = 0;
	UPROPERTY() FVector PlayerLocation = FVector::ZeroVector;
	UPROPERTY() TMap<FName, int32> Inventory;
	UPROPERTY() TSet<FString> OpenLocks;
	UPROPERTY() TSet<FString> Defeated;
};

USTRUCT(BlueprintType)
struct FGameWrightObjective
{
	GENERATED_BODY()
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FString Id;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FString Text;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FString Kind;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FString Room;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FString Item;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") int32 Count = 1;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "GameWright") int32 Progress = 0;
};

/** A mission as a data-driven state machine: objectives complete in order; autosaves on the listed events. */
UCLASS()
class GAMEWRIGHTRUNTIME_API AGameWrightMission : public AActor
{
	GENERATED_BODY()
public:
	AGameWrightMission();
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FString MissionId;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FString MissionName;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") TArray<FGameWrightObjective> Objectives;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") TArray<FString> Rewards;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") TArray<FString> AutosaveOn;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") TArray<FString> UIScreens;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "GameWright") int32 Current = 0;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "GameWright") bool bComplete = false;

	/** Progress on an objective; only the current one counts, so order is enforced. */
	UFUNCTION(BlueprintCallable, Category = "GameWright")
	bool Report(const FString& ObjectiveId, int32 Amount = 1);

	UFUNCTION(BlueprintPure, Category = "GameWright")
	FString CurrentId() const { return Objectives.IsValidIndex(Current) ? Objectives[Current].Id : FString(); }

	void Restore(const FString& ObjectiveId, int32 Progress);

protected:
	virtual void BeginPlay() override;
	UFUNCTION() void HandleEvent(const FString& EventName);
	/** Raises objective.<id>.start, announces it, then completes it at once if the player already did it. */
	void StartCurrent();
	/** Holding the items a collect objective asks for (picked up early), or standing in its room, completes it. */
	void CatchUp();
	void Announce(const FString& Text) const;
};

/** Gameplay volume: room / exit (enter), pickup (enter takes the item), interact / talk (inside + Interact), defeat. */
UCLASS()
class GAMEWRIGHTRUNTIME_API AGameWrightTrigger : public AActor
{
	GENERATED_BODY()
public:
	AGameWrightTrigger();
	virtual void OnConstruction(const FTransform& Transform) override;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "GameWright") TObjectPtr<UBoxComponent> Box;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "GameWright") TObjectPtr<UStaticMeshComponent> Marker;
	/** Half size in cm. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FVector Extent = FVector(100.f);
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FString TriggerId;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FString TriggerType = TEXT("room");
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FString ObjectiveId;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FString Room;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FName Item;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FString ActorId;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") TArray<TObjectPtr<AGameWrightSpawner>> Spawners;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") bool bShowMarker = false;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "GameWright") bool bPlayerInside = false;

	/** Call from your controller's interact input (or a bot) while the player is inside. */
	UFUNCTION(BlueprintCallable, Category = "GameWright") bool Interact();
	UFUNCTION(BlueprintCallable, Category = "GameWright") void Take();

protected:
	virtual void BeginPlay() override;
	UFUNCTION() void BeginOverlap(UPrimitiveComponent* Comp, AActor* Other, UPrimitiveComponent* OtherComp, int32 Index, bool bSweep, const FHitResult& Hit);
	UFUNCTION() void EndOverlap(UPrimitiveComponent* Comp, AActor* Other, UPrimitiveComponent* OtherComp, int32 Index);
	void OnDefeated(AGameWrightSpawner* Spawner);
	bool bTaken = false;
};

/** A door locked until the player holds the key item. The door blocks movement, not the NavMesh: the blockout's
 *  NavMesh is static, so a door that cut it would leave the opening closed after it unlocks. */
UCLASS()
class GAMEWRIGHTRUNTIME_API AGameWrightLock : public AActor
{
	GENERATED_BODY()
public:
	AGameWrightLock();
	virtual void OnConstruction(const FTransform& Transform) override;
	UPROPERTY(VisibleAnywhere, Category = "GameWright") TObjectPtr<UBoxComponent> Unlock;
	UPROPERTY(VisibleAnywhere, Category = "GameWright") TObjectPtr<UStaticMeshComponent> Door;
	/** Door half size in cm; the unlock volume is 150 cm bigger each way. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FVector DoorExtent = FVector(10.f, 60.f, 110.f);
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FString LockId;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FName Key;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FString ToRoom;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "GameWright") bool bOpen = false;
	UFUNCTION(BlueprintCallable, Category = "GameWright") void OpenLock(bool bAnnounce = true);
protected:
	virtual void BeginPlay() override;
	UFUNCTION() void BeginOverlap(UPrimitiveComponent* Comp, AActor* Other, UPrimitiveComponent* OtherComp, int32 Index, bool bSweep, const FHitResult& Hit);
};

DECLARE_MULTICAST_DELEGATE_OneParam(FGameWrightDefeated, AGameWrightSpawner*);

/** Spawns an actor class (or a placeholder) at each point; a spawned actor is defeated when it is destroyed. */
UCLASS()
class GAMEWRIGHTRUNTIME_API AGameWrightSpawner : public AActor
{
	GENERATED_BODY()
public:
	AGameWrightSpawner();
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FString SpawnerId;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FString ActorId;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FString ActorRole;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FString Behaviour;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") TSubclassOf<AActor> ActorClass;
	/** World locations in cm (floor level). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") TArray<FVector> Points;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "GameWright") TArray<TObjectPtr<AActor>> Alive;
	FGameWrightDefeated Defeated;
protected:
	virtual void BeginPlay() override;
	UFUNCTION() void HandleDestroyed(AActor* Actor);
	TMap<TObjectPtr<AActor>, FString> Ids;
};

/** Stand-in for an actor with no class assigned yet: a capsule-sized cylinder. */
UCLASS()
class GAMEWRIGHTRUNTIME_API AGameWrightPlaceholder : public AActor
{
	GENERATED_BODY()
public:
	AGameWrightPlaceholder();
	UPROPERTY(VisibleAnywhere, Category = "GameWright") TObjectPtr<UStaticMeshComponent> Body;
};

UCLASS()
class GAMEWRIGHTRUNTIME_API AGameWrightCheckpoint : public AActor
{
	GENERATED_BODY()
public:
	AGameWrightCheckpoint();
	virtual void OnConstruction(const FTransform& Transform) override;
	UPROPERTY(VisibleAnywhere, Category = "GameWright") TObjectPtr<UBoxComponent> Box;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FVector Extent = FVector(125.f, 125.f, 100.f);
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FString CheckpointId;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FString Room;
protected:
	virtual void BeginPlay() override;
	UFUNCTION() void BeginOverlap(UPrimitiveComponent* Comp, AActor* Other, UPrimitiveComponent* OtherComp, int32 Index, bool bSweep, const FHitResult& Hit);
};

UCLASS()
class GAMEWRIGHTRUNTIME_API AGameWrightMusicZone : public AActor
{
	GENERATED_BODY()
public:
	AGameWrightMusicZone();
	virtual void OnConstruction(const FTransform& Transform) override;
	UPROPERTY(VisibleAnywhere, Category = "GameWright") TObjectPtr<UBoxComponent> Box;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FVector Extent = FVector(400.f);
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FString Zone;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FString Room;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") float Crossfade = 2.f;
protected:
	virtual void BeginPlay() override;
	UFUNCTION() void BeginOverlap(UPrimitiveComponent* Comp, AActor* Other, UPrimitiveComponent* OtherComp, int32 Index, bool bSweep, const FHitResult& Hit);
};

/** Music crossfades between zones (two audio components) and plays the SFX bound to runtime events. */
UCLASS()
class GAMEWRIGHTRUNTIME_API AGameWrightAudioDirector : public AActor
{
	GENERATED_BODY()
public:
	AGameWrightAudioDirector();
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") TMap<FString, TObjectPtr<USoundBase>> MusicZones;
	/** Event name -> sound. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") TMap<FString, TObjectPtr<USoundBase>> Sfx;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") float MusicVolume = 0.6f;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "GameWright") FString CurrentZone;
	UFUNCTION(BlueprintCallable, Category = "GameWright") void PlayZone(const FString& Zone, float Crossfade);
	static AGameWrightAudioDirector* Find(const UObject* WorldContext);
protected:
	virtual void BeginPlay() override;
	UFUNCTION() void HandleEvent(const FString& EventName);
	UPROPERTY() TObjectPtr<UAudioComponent> A;
	UPROPERTY() TObjectPtr<UAudioComponent> B;
};

/** Plays a Level Sequence when its trigger event is raised. */
UCLASS()
class GAMEWRIGHTRUNTIME_API AGameWrightCutsceneHook : public AActor
{
	GENERATED_BODY()
public:
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FString CutsceneId;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FString EventName;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") TObjectPtr<ALevelSequenceActor> Sequence;
protected:
	virtual void BeginPlay() override;
	UFUNCTION() void HandleEvent(const FString& Name);
};

USTRUCT(BlueprintType)
struct FGameWrightBotLeg
{
	GENERATED_BODY()
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FString Objective;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FString Text;
	/** walk, take, interact, talk or defeat */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FString Action;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FString Trigger;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") TArray<FString> Targets;
	/** Waypoints then the goal, world cm. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") TArray<FVector> Points;
};

/**
 * Stage 7 playtest bot: walks the route from <level>.validate.json on the NavMesh in Play in Editor, does each
 * objective's action (take, interact, talk; defeat is scripted) and checks the mission moves on. Tagged "Player", so
 * triggers and locks treat it as the player. Locked doors stop it until it holds the key. Writes ReportPath (JSON).
 */
UCLASS()
class GAMEWRIGHTRUNTIME_API AGameWrightPlaytestBot : public AActor
{
	GENERATED_BODY()
public:
	AGameWrightPlaytestBot();
	virtual void Tick(float DeltaSeconds) override;

	UPROPERTY(VisibleAnywhere, Category = "GameWright") TObjectPtr<class UCapsuleComponent> Capsule;
	UPROPERTY(VisibleAnywhere, Category = "GameWright") TObjectPtr<UStaticMeshComponent> Body;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FString Level;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") TArray<FGameWrightBotLeg> Legs;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") FString ReportPath;
	/** cm/s */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") float Speed = 450.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") float TimeDilation = 2.f;
	/** Seconds without progress before the bot reports itself stuck. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "GameWright") float StuckSeconds = 8.f;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "GameWright") FString Status;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "GameWright") TArray<FString> Log;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "GameWright") bool bPassed = false;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "GameWright") float Metres = 0.f;

protected:
	virtual void BeginPlay() override;
	void StartLeg();
	bool PathTo(const FVector& Target);
	void Act(const FGameWrightBotLeg& Leg);
	void Note(const FString& Line);
	void Finish(bool bOk, const FString& Why);

	int32 LegIndex = 0, PointIndex = 0, PathIndex = 0;
	TArray<FVector> Path;
	float Elapsed = 0.f, LastProgress = 0.f, WaitUntil = -1.f;
	bool bWaitingForMission = false, bDone = false, bStarted = false;
	FVector Goal = FVector::ZeroVector;
	float BestDistance = 0.f;
};
