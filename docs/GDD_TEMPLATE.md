# Signal Lost: Game Design Document

## Overview
A short paragraph about the game.
- Genre: third-person stealth shooter
- Camera: third-person, over the shoulder
- Platform: PC
- Engine: Unity 6 URP
- Controller: ATPC
- AI: Blaze AI

## Levels
### Level: Research Station
- Setting: abandoned arctic research station at night
- Concept: concept/research_station.png
- Airlock (6 x 4 m, start) connects to Lobby
- Lobby (14 x 10 m, height 4 m, music: Tension) connects to Security Office, Server Hall, Stairwell
- Security Office (6 x 5 m) connects to Lobby
- Server Hall (18 x 12 m, height 5 m, music: Combat) connects to Lobby, Generator Room
- Generator Room (10 x 8 m) connects to Server Hall
- Stairwell (4 x 6 m, height 7 m) connects to Lobby, Roof Access
- Roof Access (12 x 12 m, outdoor, floor 1, exit) connects to Stairwell

## Missions
### Mission: Restore Power (level: Research Station)
- Find the keycard in the Security Office
- Reach the Server Hall
- Activate the generator in the Generator Room
- Escape through the Roof Access
- Rewards: Thermal goggles

## Characters
- Mara Kade: player, field engineer. Abilities: hack, climb, takedown
- Doctor Venn: companion, scientist who follows the player

## Enemies
- Station Guard: patrols, rifle, investigates noise, [[Lobby]] x2, [[Server Hall]] x2
- Hound: animal, tracks the player by scent, [[Generator Room]]

## Items
- Security keycard: opens the Server Hall, [[Security Office]]
- Medkit: restores health, [[Lobby]], [[Generator Room]]
- Suppressed pistol: weapon, [[Airlock]]

## Props
- Server rack: 0.6 x 1.0 x 2.0 m, full cover, against wall, [[Server Hall]] x8, concept: concept/props/server_rack.png
- Supply crate: 1.2 x 1.2 x 1.0 m, low cover, [[Lobby]] x3, [[Server Hall]] x2
- Security desk: 1.6 x 0.8 x 0.75 m, interactable, against wall, [[Security Office]]
- Filing cabinet: 0.5 x 0.6 x 1.3 m, against wall, [[Security Office]] x2
- Generator: 3 x 2 x 2.4 m, blocker, centre, [[Generator Room]]

## Music
- Tension: low drones, distant metal creaks [[Lobby]] [[Airlock]]
- Combat: pulsing synth percussion [[Server Hall]]

## UI
- Splash: studio logo
- Main menu
- Settings: graphics, audio, controls, accessibility
- Pause
- HUD: health, ammo, objective
- Game over

## SFX
- Footstep: on every step, by surface
- Keycard accept: when a door unlocks
- Generator start: when the generator is activated

## Cutscenes
### Cutscene: C01 Power Restored (level: Research Station)
- Trigger: Activate the generator in the Generator Room
- Participants: Mara Kade, Doctor Venn
- Boards: boards/c01_power_restored.pdf
- Lines: script/c01.txt
- Exit: player control in the Generator Room, objective 4 active

## Appendix
Lore, pitch and business notes stay here; GameWright does not parse this section.

<!--
Rules the reader understands:
- One room per bullet under "### Level: Name". Size as "W x D m"; optional "height N m", "floor N",
  tags start / goal (or exit) / boss / secret / safe / checkpoint, "music: Zone", "outdoor", "corridor", "stairwell",
  and "connects to A, B".
- One objective per bullet under "### Mission: Name (level: Level)". Verbs pick the trigger type:
  reach, collect/find, activate/hack/open, defeat, escort, survive, escape, talk, defend.
- One prop per bullet under "## Props": "Name: W x D x H m" (or cm), a role (low cover, full cover, cover,
  walkable, interactable, blocker, decor), where it goes (against wall, corner, centre) and rooms as "[[Room]] x N";
  optional "concept: path/to/image.png". GameWright writes props/<prop>.spec.json and places grey proxies in the blockout.
- Music zones list rooms in [[double brackets]].
- Anything missing is reported by GDD lint; nothing is invented.
-->
