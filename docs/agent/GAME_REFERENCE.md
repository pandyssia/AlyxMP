# Half-Life: Alyx (Source 2) scripting and engine reference for AlyxMP

Agent-oriented reference for the AlyxMP mod (co-op VR). Written December 2026 from the sources listed below.
Item tags: `[wiki]` Valve Developer Community Scripting API (Wayback 2024/2025 copies; 626 function names, identical in both),
`[wiki-lua]` Valve wiki Lua Scripting pages, `[alyxlib-src]` FrostSource/alyxlib Lua source (MIT), `[alyxlib-docs]`
frostsource.github.io/alyxlib, `[game:hlvr]` / `[game:core]` files read from the game's VPKs, `[dll:server]` /
`[dll:client]` printable strings in server.dll / client.dll, `[core-vscript]` Valve's own shipped vscripts (core VPK),
`[existing]` already in docs/agent/VR_FACTS.md. Anything not confirmed in a real HL:Alyx session is marked **unverified**.
Nothing here was tested in the game. Signatures are the wiki's; the wiki is a 2024 snapshot and may be stale.

Keep this file next to VR_FACTS.md: VR_FACTS has the confirmed bugs and what breaks in VR; this file is the API and
engine reference. Do not duplicate VR_FACTS content here.

## 0. How to regenerate the game-file parts
Paths: `<HLA>` = `D:\SteamLibrary\steamapps\common\Half-Life Alyx`. Use `python -I` and keep outputs out of the repo.
- Event files: `python -I devtools/vpkgrep.py "<HLA>/game/hlvr/pak01_dir.vpk" get resource/game.gameevents <out>`
  and the same with `"<HLA>/game/core/pak01_dir.vpk"` and `resource/core.gameevents`. Parse: strip `//` comments, read
  quoted tokens and braces; blocks at brace depth 2 are event names; inside each, `key "type"` pairs are fields.
- Valve vscripts: `vpkgrep.py "<HLA>/game/core/pak01_dir.vpk" list scripts/vscripts` (19 files, all in core, none in hlvr).
  `vpkgrep.py ... list ""` lists everything (hlvr has about 46,900 files, core about 1,280).
- DLL strings: read `<HLA>/game/hlvr/bin/win64/server.dll` and `client.dll` as bytes; collect runs of 5+ printable ASCII
  bytes and runs of UTF-16LE printable characters; sort unique. Script-binding names appear as exact lines (for example
  `GetHMDAvatar`). Help text is not reliably adjacent to names.
- In-game (for a complete typed list): Valve's own `scripts/vscripts/init.lua` defines `DumpScriptBindings()`, which
  prints every registered function (`FDesc`), enum (`EDesc`) and class (`CDesc`) with signatures. Calling it from a
  script in a running session should produce the authoritative list. **Unverified** here; the game was not started.
- Entity keyvalues and I/O for a map: `devtools/ents.py` (see docs/agent/VR_FACTS.md "Map entities").

## 1. Sources and what was reachable
| Source | URL | Status |
|---|---|---|
| Valve Scripting API (main list) | https://developer.valvesoftware.com/wiki/Half-Life:_Alyx_Workshop_Tools/Scripting_API | Direct WebFetch: 403. **Wayback 2024 copy used**; Wayback 2025 copy has the same 626 function names. |
| Valve Lua Scripting | https://developer.valvesoftware.com/wiki/Half-Life:_Alyx_Workshop_Tools/Lua_scripting | Wayback 2025: read |
| Lua Scripting / Getting Started | https://developer.valvesoftware.com/wiki/Half-Life:_Alyx_Workshop_Tools/Lua_Scripting/Getting_Started | Wayback 2025: read (last edited 2020) |
| Workshop Tools index | https://developer.valvesoftware.com/wiki/Half-Life:_Alyx_Workshop_Tools | Wayback: read |
| Level design | https://developer.valvesoftware.com/wiki/Half-Life:_Alyx_Workshop_Tools/Level_design | Wayback: read, nothing VScript-specific |
| Command line options | https://developer.valvesoftware.com/wiki/Command_Line_Options | Wayback: read (generic Source; not HLA-specific) |
| How Lua works with the API | https://developer.valvesoftware.com/wiki/Half-Life:_Alyx_Workshop_Tools/Level_Design/Lua_Scripting/How_Lua_Works_With_The_Api | **Not reached**: WebFetch 403; Wayback rate-limited (429) |
| VConsole | https://developer.valvesoftware.com/wiki/Vconsole | **Not reached**: Wayback rate-limited (429) |
| prop_animinteractable, Game events, Entities (wiki sub-pages) | Half-Life:_Alyx_Workshop_Tools/... | **Not reachable**: 404 on Wayback (titles probably differ) |
| AlyxLib repo | https://github.com/FrostSource/alyxlib | Read via GitHub API tree and raw files (`scripts/vscripts/alyxlib/*.lua`). The repo has **no separate typings file**; the Lua sources are the API. |
| AlyxLib docs | https://frostsource.github.io/alyxlib/ | WebFetch: read (index and components/player.html). Wayback: 404. |
| HLA VScript typings / HEV Suit VScript for HLA | https://github.com/Frank01001/HEV-Suit-VScript-for-HLA | Search result only; not fetched |
| CS2RemoteConsole (VConsole2 protocol, CS2) | https://github.com/theokyr/CS2RemoteConsole | Search result only; not fetched. It targets CS2, not HLA. |
| Game files (VPK) | hlvr/pak01_dir.vpk, core/pak01_dir.vpk | Read |
| FGD (entity definitions) | game/core/tools/*.fgd | Only faceposer.fgd and workshop_addoninfo_base.fgd exist; **no HLA entity FGD found**. resource/toolhelp_hlvr_fgd_english.txt has one help entry. |
| NoVR scripts | https://raw.githubusercontent.com/HLANoVR/HLA-NoVR/main/game/hlvr/scripts/vscripts/useextra.lua | Already in VR_FACTS; not re-fetched |

## 2. Lua / VScript runtime (entity scripts)
- Lua 5.1 API: Valve's own scripts use `getfenv`, `unpack`, `math.pow`. `[core-vscript]` (inferred; not tested).
- `[wiki-lua]` says only entity scripts are supported; map and game-mode scripts are not. The wiki calls the HLA VScript
  feature set "very limited" because the main game does not use VScript. The mod works in practice, so treat this as a
  caution about what is supported, not as proof the mod cannot run.
- Load and reload: `script_reload_code <path relative to vscripts>` and `cl_script_reload_code` (server and client).
  `[existing]`, `[wiki-lua]`, `[dll:server]`/`[dll:client]`.
- Console debugging commands present in the DLLs: `script_help`, `script_reload`, `script_reload_code`,
  `cl_script_help`, `cl_script_reload`, `cl_script_reload_code`, `cl_script_reload_entity_code`, `cl_script_dump_all`,
  `cl_script_find`, `cl_script_add_watch`, `cl_script_add_watch_pattern`, `cl_script_trace_enable`, `cl_script_debug`,
  `cl_script_attach_debugger`, `cl_script_resurrect_unreachable` `[dll:client]`. Their behavior is **unverified**.
- Entity-script hooks the engine calls (`[wiki]` Hooks section): `Spawn(spawnkeys)`, `Precache(context)`,
  `Activate(activateType)` (types: 0 initial creation, 1 datachanged creation [unclear], 2 restored from save),
  `OnTakeDamage(table)` (only confirmed for prop_physics and prop_dynamic), `OnBreak(inflictor)`, `OnEntText()`,
  `UpdateOnRemove()`.
- `[core-vscript]` `utils/vscriptinit.lua` `__RegisterGameEventListeners(scope)`: any function named
  `OnGameEvent_<eventname>` in a script scope is registered as `ListenToGameEvent(eventname, fn, scope)` automatically.
  The mod could use this instead of `listen()` wrappers. (Unverified whether HLA runs it on the mod's global scope.)
- `[core-vscript]` `EntFire(self, target, action, value, delay, activator)` wraps `DoEntFire`; the activator and caller
  default to `self.thisEntity` when present. `EntFireByHandle(self, target, ...)` wraps `DoEntFireByInstanceHandle`.
- `[core-vscript]` `DumpScriptBindings()` (see section 0). `ScriptFunctionHelp`, `ScriptDebugTextPrint`, `ScriptDebugAddTrace` also exist there.
- `[core-vscript]` `Dynamic_Wrap(mt, name)`: when the `developer` convar is set, calls go through an assert wrapper that
  errors on undefined functions; otherwise it returns the function directly.
- `[core-vscript]` `DoIncludeScript`, `IncludeScript(name, scope)`; `UniqueString(root)` (`[wiki]`) for table keys.
- `[wiki]` `Convars:GetInt`/`GetFloat`/`GetStr` return nil for a missing convar. `Convars:GetCommandClient()` returns the
  player who ran a console command (useful for the mod's command handlers).

## 3. Global functions (`[wiki]`, 2024 snapshot; signatures as listed there)

- `float AngleDiff(float ang1, float ang2)`
- `Vector AnglesToVector(QAngle angle)`
- `Quaternion AxisAngleToQuaternion(Vector axis, float angle)`
- `Vector CalcClosestPointOnEntityOBB(handle entity, Vector position)`
- `float CalcDistanceBetweenEntityOBB(handle entity1, handle entity2)`
- `Vector CrossVectors(Vector v1, Vector v2)`
- `float CalcDistanceToLineSegment2D(Vector P, Vector vLineA, Vector vLineB)`
- `float ExponentialDecay(float decayTo, float decayTime, float dt)`
- `Vector LerpVectors(Vector v1, Vector v2, float t)`
- `float RandomFloat(float min, float max)`
- `int RandomInt(int min, int max)`
- `QAngle RotateOrientation(QAngle angle1, QAngle angle2)`
- `Vector RotatePosition(Vector rotationOrigin, QAngle rotationAngle, Vector vectorToRotate)`
- `Quaternion RotateQuaternionByAxisAngle(Quaternion quat, Vector axis, float angle)`
- `QAngle RotationDelta(Qangle src, Qangle dest,)`
- `Vector RotationDeltaAsAngularVelocity(Qangle angle1, Qangle angle2,)`
- `Quaternion SplineQuaternions(Quaternion q0, Quaternion q1, float 't')`
- `Vector SplineVectors(Vector v0, Vector v1, float t)`
- `QAngle VectorToAngles(Vector input)`
- `float abs(float val)`
- `float Clamp(float val, float min, float max)`
- `float Deg2Rad(float deg)`
- `float Rad2Deg(float rad)`
- `float Lerp(float t, float a, float b)`
- `float max(float x, float x)`
- `float min(float x, float x)`
- `table Merge(table t1, table t2)`
- `float RemapVal(float input, float a, float b, float c, float d)`
- `float RemapValClamped(float input, float a, float b, float c, float d)`
- `float VectorDistanceSq(Vector v1, Vector v2)`
- `float VectorDistance(Vector v1, Vector v2)`
- `Vector VectorLerp(float t, Vector v1, Vector v2)`
- `bool VectorIsZero(Vector vec)`
- `void AppendToLogFile(string string_1, string string_2)`
- `void DebugDrawBox(Vector origin, Vector mins, Vector maxs, int r, int g, int b, int a, float duration)`
- `void DebugDrawBoxDirection(Vector origin, Vector mins, Vector maxs, Vector orientation, Vector rgb, float a, float duration)`
- `void DebugDrawCircle(Vector origin, Vector rgb, float a, float radius, bool noDepthTest, float duration)`
- `void DebugDrawClear()`
- `void DebugDrawLine(Vector origin, Vector target, int r, int g, int b, bool noDepthTest, float duration)`
- `void DebugDrawLine_vCol(Vector Vector_1, Vector Vector_2, Vector Vector_3, bool bool_4, float float_5)`
- `void DebugDrawScreenTextLine(float float_1, float float_2, int int_3, string string_4, int int_5, int int_6, int int_7, int int_8, float float_9)`
- `void DebugDrawSphere(Vector Vector_1, Vector Vector_2, float float_3, float float_4, bool bool_5, float float_6)`
- `void DebugDrawText(Vector Vector_1, string string_2, bool bool_3, float float_4)`
- `void DebugScreenTextPretty(float float_1, float float_2, int int_3, string string_4, int int_5, int int_6, int int_7, int int_8, float float_9, string string_10, int int_11, bool bool_12)`
- `void Msg(string message)`
- `void PrintLinkedConsoleMessage(string string_1, string string_2)`
- `void Say(handle entity, string message, bool teamOnly)`
- `void ShowMessage(string string_1)`
- `void UTIL_MessageText(int playerId, string message, int r, int g, int b, int a)`
- `void UTIL_MessageText_WithContext(int playerId, string message, int r, int g, int b, int a, table context)`
- `void UTIL_MessageTextAll(string message, int r, int g, int b, int a)`
- `void UTIL_MessageTextAll_WithContext(string message, int r, int g, int b, int a, table context)`
- `void UTIL_ResetMessageText(int playerId)`
- `void UTIL_ResetMessageTextAll()`
- `void Warning(string "msg")`
- `void CancelEntityIOEvents(EHANDLE entityEhandle)`
- `void ConnectOutputs(table scope)`
- `bool CreateEffect(table keys)`
- `handle CreateSceneEntity(string sceneName)`
- `handle CreateTrigger(Vector origin, Vector mins, Vector maxs)`
- `handle CreateTriggerRadiusApproximate(Vector origin, float radius)`
- `void DestroyDamageInfo(CTakeDamageInfo info)`
- `void DoEntFire(string target, string action, string value, float delay, handle activator, handle caller)`
- `void DoEntFireByInstanceHandle(handle target, string action, string value, float delay, handle activator, handle caller)`
- `void EntFire(table scope, string target, string action, string value = "", float delay = 0.0, handle activator = scope.thisEntity)`
- `void EntFireByHandle(handle self, handle target, string action, string value = "", float delay = 0.0, handle activator = self)`
- `handle EntIndexToHScript(int entindex)`
- `void FireEntityIOInputNameOnly(EHANDLE entityEhandle, string inputName)`
- `void FireEntityIOInputString(EHANDLE entityEhandle, string inputName, string value)`
- `void FireEntityIOInputVec(EHANDLE entityEhandle, string inputName, Vector value)`
- `float GetMaxOutputDelay(EHANDLE entityEhandle, string inputName)`
- `Vector GetPhysAngularVelocity(CBaseEntity entity)`
- `Vector GetPhysVelocity(CBaseEntity entity)`
- `bool IsValidEntity(CBaseEntity entity)`
- `handle PlayerInstanceFromIndex(int index)`
- `void PrecacheEntityFromTable(string classname, table spawnKeys, handle context)`
- `void PrecacheEntityListFromTable(table groupSpawnTables, handle context)`
- `void PrecacheModel(string modelName, handle context)`
- `void PrecacheResource(string resourceType, string resourcePath, handle context)`
- `void SetPhysAngularVelocity(CBaseEntity entity, Vector angVel)`
- `void SetRenderingEnabled(EHANDLE entityEhandle, bool enabled)`
- `void SpawnEntityFromTableAsynchronous(string classname, table spawnKeys, function callback, handle unknown)`
- `handle SpawnEntityFromTableSynchronous(string classname, table spawnKeys)`
- `bool SpawnEntityGroupFromTable(table groupSpawnTables, bool bAsync, handle callback)`
- `int SpawnEntityListFromTableAsynchronous(table groupSpawnTables, handle callback)`
- `handle SpawnEntityListFromTableSynchronous((table groupSpawnTables)`
- `void StopEffect(handle entity, string effectName)`
- `void UTIL_Remove(handle entity)`
- `void UTIL_RemoveImmediate(handle entity)`
- `bool TraceCollideable(table parameters)`
- `bool TraceHull(table parameters)`
- `bool TraceLine(table parameters)`
- `void EmitGlobalSound(string soundName)`
- `void EmitSoundOn(string string_1, handle handle_2)`
- `void EmitSoundOnClient(string string_1, handle handle_2)`
- `void SetOpvarFloatAll(string string_1, string string_2, string string_3, float float_4)`
- `void SetOpvarFloatPlayer(string string_1, string string_2, string string_3, float float_4, handle handle_5)`
- `void StartSoundEvent(string string_1, handle handle_2)`
- `void StartSoundEventFromPosition(string string_1, Vector Vector_2)`
- `void StartSoundEventFromPositionReliable(string string_1, Vector Vector_2)`
- `void StartSoundEventFromPositionUnreliable(string string_1, Vector Vector_2)`
- `void StartSoundEventReliable(string string_1, handle handle_2)`
- `void StartSoundEventUnreliable(string string_1, handle handle_2)`
- `void StopSoundEvent(string string_1, handle handle_2)`
- `void StopSoundOn(string soundName, handle playingEntity)`
- `float cvar_getf(string string_1)`
- `bool cvar_setf(string string_1, float float_2)`
- `void DebugBreak()`
- `bool DoIncludeScript(string scriptFileName, handle scope)`
- `void DoScriptAssert(bool assertion, string message)`
- `string DoUniqueString(string root)`
- `void FireGameEvent(string eventName, handle parameterTable)`
- `void FireGameEventLocal(string string_1, handle handle_2)`
- `float FrameTime()`
- `int GetActiveSpawnGroupHandle()`
- `int GetFrameCount()`
- `handle GetListenServerHost()`
- `string GetMapName()`
- `bool IncludeScript(string scriptFileName, handle scope = nil)`
- `void InitLogFile(string string_1, string string_2)`
- `bool IsClient()`
- `bool IsDedicatedServer()`
- `bool IsMarkedForDeletion(handle handle_1)`
- `bool IsServer()`
- `bool IsInToolsMode()`
- `int ListenToGameEvent(string eventname, function callback, table context)`
- `table LoadKeyValues(string string_1)`
- `table LoadKeyValuesFromString(string string_1)`
- `table LocalTime()`
- `int MakeStringToken(string string_1)`
- `void ManuallyTriggerSpawnGroupCompletion(int int_1)`
- `void RegisterSpawnGroupFilterProxy(string string_1)`
- `void ReloadMOTD()`
- `void RemoveSpawnGroupFilterProxy(string string_1)`
- `bool rr_AddDecisionRule(handle handle_1)`
- `bool rr_CommitAIResponse(handle handle_1, handle handle_2)`
- `handle rr_GetResponseTargets()`
- `bool rr_QueryBestResponse(handle handle_1, handle handle_2, handle handle_3)`
- `void ScreenShake(Vector Vector_1, float float_2, float float_3, float float_4, float float_5, int int_6, bool bool_7)`
- `void ScriptAssert(bool assertion, string message = "")`
- `void SendToConsole(string string_1)`
- `void SendToServerConsole(string string_1)`
- `void SetQuestName(string string_1)`
- `void SetQuestPhase(int int_1)`
- `void StopListeningToAllGameEvents(table context)`
- `bool StopListeningToGameEvent(int eventlistener)`
- `float Time()`
- `string UniqueString(string root = "")`
- `void UnloadSpawnGroup(string string_1)`
- `void UnloadSpawnGroupByHandle(int int_1)`
- `void UpdateEventPoints(handle handle_1)`

Other globals `[wiki]` (names only, see wiki for text): `Entities` (CEntities, below), `Convars`, `GlobalSys`, `Decider`, `ScriptPrecache*`, `ParticleManager` (CScriptParticleManager), `CustomGameEventManager`, `DebugDraw` and `Debug*`, `EmitSoundOn`, `StartSoundEvent*`, `StopSoundEvent`, `SetOpvarFloatPlayer`, `vlua` (Lua library helpers, `[core-vscript]`), `ScriptPlayScene`, `CreateSceneEntity`, `FindCamera`, `ScreenShake`.

## 4. Classes and methods (`[wiki]`, 2024 snapshot; signatures only, see wiki for descriptions)
Inheritance per wiki: CBaseEntity <- CEntityInstance (`ConnectOutput`, `RedirectOutput`, `FireOutput`, `GetName`, `entindex`); CBaseEntity <- CBaseModelEntity; CBaseModelEntity <- CBaseAnimating <- CBaseFlex <- CBaseCombatCharacter <- CBasePlayer <- CHL2_Player. The HMD avatar (CPropHMDAvatar) and VR hands (CPropVRHand) are separate classes.

Notes from the wiki (paraphrased): `ConnectOutput` is reported not to work in HLA scripts. Use `RedirectOutput(output, fn, thisEntity)` instead (wiki note; the redirect target is the third argument). `GetBoundingMins/Maxs` are relative to the entity centre. `SetParent(handle, attachmentName)` takes an optional attachment name (empty string means none). `SetThink(fn, name, delay)` and `SetContextThink(name, fn, interval)` schedule thinkers; `StopThink(name)` stops one.

### CBaseEntity `[wiki]`
- `void AddEffects(int nFlags)`
- `void ApplyAbsVelocityImpulse(Vector vecImpulse)`
- `void ApplyLocalAngularVelocityImpulse(Vector angImpulse)`
- `float Attribute_GetFloatValue(string pName, float flDefault)`
- `float Attribute_GetIntValue(string pName, int nDefault)`
- `void Attribute_SetFloatValue(string pName, float flValue)`
- `void Attribute_SetIntValue(string pName, int nValue)`
- `void DeleteAttribute(string pName)`
- `void EmitSound(string soundName)`
- `void EmitSoundParams(string soundName, int pitch, float volume, float soundTime)`
- `QAngle EyeAngles()`
- `Vector EyePosition()`
- `handle FirstMoveChild()`
- `void FollowEntity(handle hEntity, bool bBoneMerge)`
- `void GatherCriteria(handle hResult)`
- `Vector GetAbsOrigin()`
- `float GetAbsScale()`
- `QAngle GetAngles()`
- `Vector GetAnglesAsVector()`
- `Vector GetAngularVelocity()`
- `Vector GetBaseVelocity()`
- `Vector GetBoundingMaxs()`
- `Vector GetBoundingMins()`
- `table GetBounds()`
- `Vector GetCenter()`
- `table GetChildren()`
- `table GetContext(string name)`
- `Vector GetForwardVector()`
- `int GetHealth()`
- `QAngle GetLocalAngularVelocity()`
- `QAngle GetLocalAngles()`
- `Vector GetLocalOrigin()`
- `float GetLocalScale()`
- `Vector GetLocalVelocity()`
- `float GetMass()`
- `int GetMaxHealth()`
- `string GetModelName()`
- `handle GetMoveParent()`
- `Vector GetOrigin()`
- `handle GetOwner()`
- `handle GetOwnerEntity()`
- `Vector GetRightVector()`
- `handle GetRootMoveParent()`
- `float GetSoundDuration(string soundName, string actormodelname)`
- `int GetSpawnGroupHandle()`
- `int GetTeam()`
- `int GetTeamNumber()`
- `Vector GetUpVector()`
- `Vector GetVelocity()`
- `bool HasAttribute(string pName)`
- `bool IsAlive()`
- `bool IsNPC()`
- `bool IsNull()`
- `bool IsPlayer()`
- `void Kill()`
- `handle NextMovePeer()`
- `void OverrideFriction(float duration, float friction)`
- `void PrecacheScriptSound(string soundname)`
- `void RemoveEffects(int nFlags)`
- `void SetAbsAngles(float fPitch, float fYaw, float fRoll)`
- `void SetAbsOrigin(Vector origin)`
- `void SetAbsScale(float scale)`
- `void SetAngles(float pitch, float yaw, float roll)`
- `void SetAngularVelocity(float pitch, float yaw, float roll)`
- `void SetConstraint(Vector vPos)`
- `void SetContext(string pName, string pValue, float duration)`
- `void SetContextNum(string pName, float fValue, float duration)`
- `void SetContextThink(string pszContextName, handle hThinkFunc, float flInterval)`
- `void SetEntityName(string name)`
- `void SetForwardVector(Vector forwardVec)`
- `void SetFriction(float flFriction)`
- `void SetGravity(float flGravity)`
- `void SetHealth(int hp)`
- `void SetLocalAngles(float pitch, float yaw, float roll)`
- `void SetLocalOrigin(Vector origin)`
- `void SetLocalScale(float scale)`
- `void SetMass(float flMass)`
- `void SetMaxHealth(int maxHP)`
- `void SetOrigin(Vector origin)`
- `void SetOwner(handle owningEntity)`
- `void SetParent(handle hParent, string pAttachmentname)`
- `void SetTeam(int team)`
- `void SetThink(function thinkFunction, string thinkName, float initialDelay)`
- `void SetVelocity(Vector vecVelocity)`
- `void StopSound(string soundName)`
- `int TakeDamage(damageinfo hInfo)`
- `Vector TransformPointEntityToWorld(Vector vPoint)`
- `Vector TransformPointWorldToEntity(Vector vPoint)`
- `void Trigger()`
- `void ValidatePrivateScriptScope()`
- `void Activate(int activateType)`
- `void OnBreak(CBaseEntity inflictor)`
- `string OnEntText()`
- `void Precache(CScriptPrecacheContext context)`
- `void Spawn(CScriptKeyValues spawnkeys)`
- `void UpdateOnRemove()`

### CEntityInstance `[wiki]`
- `void ConnectOutput(string output, string functionName)`
- `void Destroy()`
- `void DisconnectOutput(string output, string functionName)`
- `void DisconnectRedirectedOutput(string output, string functionName, CBaseEntity entity)`
- `int entindex()`
- `void FireOutput(string outputName, handle activator, handle caller, table args, float delay)`
- `string GetClassname()`
- `string GetDebugName()`
- `ehandle GetEntityHandle()`
- `int GetEntityIndex()`
- `int GetIntAttr(string key)`
- `string GetName()`
- `handle GetOrCreatePrivateScriptScope()`
- `handle GetOrCreatePublicScriptScope()`
- `handle GetPrivateScriptScope()`
- `handle GetPublicScriptScope()`
- `void RedirectOutput(string output, string functionName, CBaseEntity entity)`
- `void RemoveSelf()`
- `void SetIntAttr(string key, int value)`

### CBaseModelEntity `[wiki]`
- `unsigned GetMaterialGroupHash()`
- `<unknown> GetMaterialGroupMask()`
- `int GetRenderAlpha()`
- `Vector GetRenderColor()`
- `void SetBodygroup(int iGroup, int iValue)`
- `void SetBodygroupByName(int iGroup, int iValue)`
- `void SetLightGroup(string pLightGroup)`
- `void SetMaterialGroup(string pMaterialGroup)`
- `void SetMaterialGroupHash(uint32 nHash)`
- `void SetMaterialGroupMask(uint64 nMeshGroupMask)`
- `void SetModel(string pModelName)`
- `void SetRenderAlpha(int nAlpha)`
- `void SetRenderColor(int red, int green, int blue)`
- `void SetRenderMode(int nMode)`
- `void SetSingleMeshGroup(string pMeshGroupName)`
- `void SetSize(Vector mins, Vector maxs)`
- `void SetSkin(int iSkin)`

### CBasePlayer `[wiki]`
- `bool AreChaperoneBoundsVisible()`
- `Vector GetAnalogActionPositionForHand(int nLiteralHandType, int nAnalogAction)`
- `handle GetHMDAnchor()`
- `CPropHMDAvatar GetHMDAvatar()`
- `Vector GetPlayArea(int nPoint)`
- `int GetUserID()`
- `int GetVRControllerType()`
- `bool IsDigitalActionOnForHand(int nLiteralHandType, int nDigitalAction)`
- `bool IsNoclipping()`
- `bool IsUsePressed()`
- `bool IsVRControllerButtonPressed(int nButton)`
- `bool IsVRDashboardShowing()`

### CHL2_Player `[wiki]`
- `bool PlayerCounter_CanModifyValue(string name, int delta)`
- `int PlayerCounter_SetMax(string name, int max)`
- `int PlayerCounter_ModifyValue(string name, int delta)`
- `int PlayerCounter_SetMin(string name, int min)`
- `int PlayerCounter_SetMinMax(string name, int min, int max)`
- `int PlayerCounter_SetValue(string name, int value)`
- `int PlayerCounter_GetValue(string name)`

### CBaseAnimating `[wiki]`
- `float ActiveSequenceDuration()`
- `Vector GetAttachmentAngles(int iAttachment)`
- `Vector GetAttachmentForward(int iAttachment)`
- `Vector GetAttachmentOrigin(int iAttachment)`
- `float GetCycle()`
- `table GetGraphParameter(string pszParam)`
- `float GetModelScale()`
- `string GetSequence()`
- `bool IsSequenceFinished()`
- `void RegisterAnimTagListener(handle hAnimTagListenerFunc)`
- `void ResetSequence(string pSequenceName)`
- `int ScriptLookupAttachment(string pAttachmentName)`
- `float SequenceDuration(string pSequenceName)`
- `void SetGraphLookTarget(Vector vValue)`
- `void SetGraphParameter(string pszParam, table svArg)`
- `void SetGraphParameterBool(string szName, bool bValue)`
- `void SetGraphParameterEnum(string szName, int nValue)`
- `void SetGraphParameterFloat(string szName, float flValue)`
- `void SetGraphParameterInt(string szName, int nValue)`
- `void SetGraphParameterVector(string szName, Vector vValue)`
- `void SetModelScale(float scale)`
- `float SetPoseParameter(string szName, float fValue)`
- `void SetSequence(string pSequenceName)`
- `void StopAnimation()`
- `void UnregisterAnimTagListener(table hScript)`

### CBaseFlex `[wiki]`
- `int FindFlexController(string pszFlexControllerName)`
- `handle GetCurrentScene()`
- `float GetFlexWeight(int nFlexControllerIndex)`
- `handle GetSceneByIndex(int index)`
- `float ScriptPlayScene(string pszSceneFile, float flDelay)`
- `void SetFlexWeight(int nFlexControllerIndex, float flWeight)`

### CBaseCombatCharacter `[wiki]`
- `table GetEquippedWeapons()`
- `int GetFaction()`
- `int GetWeaponCount()`
- `Vector ShootPosition(int nHand)`

### CBodyComponent `[wiki]`
- `void AddImpulseAtPosition(Vector Vector_1, Vector Vector_2)`
- `void AddVelocity(Vector Vector_1, Vector Vector_2)`
- `void DetachFromParent()`
- `<unknown> GetSequence()`
- `bool IsAttachedToParent()`
- `<unknown> LookupSequence(string string_1)`
- `float SequenceDuration(string string_1)`
- `void SetAngularVelocity(Vector Vector_1)`
- `void SetAnimation(string string_1)`
- `void SetBodyGroup(string string_1)`
- `void SetMaterialGroup(utlstringtoken utlstringtoken_1)`
- `void SetVelocity(Vector velocity)`

### CEntities `[wiki]`
- `handle CreateByClassname(string className)`
- `table FindAllByClassname(string className)`
- `table FindAllByClassnameWithin(string className, Vector origin, float maxRadius)`
- `table FindAllByModel(string modelName)`
- `table FindAllByName(string name)`
- `table FindAllByNameWithin(string name, Vector origin, float maxRadius)`
- `table FindAllByTarget(string targetName)`
- `table FindAllInSphere(Vector origin, float maxRadius)`
- `handle FindByClassname(handle startFrom, string className)`
- `handle FindByClassnameNearest(string className, Vector origin, float maxRadius)`
- `handle FindByClassnameWithin(handle startFrom, string className, Vector origin, float maxRadius)`
- `handle FindByModel(handle startFrom, string modelName)`
- `handle FindByModelWithin(handle startFrom, string modelName, Vector origin, float maxRadius)`
- `handle FindByName(handle lastEnt, string searchString)`
- `handle FindByNameNearest(string name, Vector origin, float maxRadius)`
- `handle FindByNameWithin(handle startFrom, string name, Vector origin, float maxRadius)`
- `handle FindByTarget(handle startFrom, string targetName)`
- `handle FindInSphere(handle startFrom, Vector origin, float maxRadius)`
- `handle First()`
- `handle GetLocalPlayer()`
- `handle Next(handle startFrom)`
- `handle GetSquad()`
- `void NpcForceGoPosition(Vector vPos, bool bRun, float flSuccessTolerance)`
- `void NpcNavClearGoal()`
- `Vector NpcNavGetGoalPosition()`
- `bool NpcNavGoalActive()`

### CBaseTrigger `[wiki]`
- `void Disable()`
- `void Enable()`
- `bool IsTouching(handle hEnt)`
- `float GetFloat(utilstringtoken unknown, float unknown)`
- `Vector GetVector(utilstringtoken unknown, Vector unknown)`
- `void SpawnEntity()`
- `void SpawnEntityAtEntityOrigin(handle hEntity)`
- `void SpawnEntityAtLocation(Vector vecAlternateOrigin, Vector vecAlternateAngles)`
- `void SpawnEntityAtNamedEntityOrigin(string pszName)`

### CEntityScriptFramework `[wiki]`
- `void CreateEntity(string className, handle instance)`
- `bool DispatchActivate(handle entity)`
- `bool DispatchInput(string inputName, table target,unknown args)`
- `void DispatchPrecache(handle entity, CScriptPrecacheContext context)`
- `void DispatchSpawn(handle entity, CScriptKeyValuesspawnkeys)`
- `bool DispatchUpdateOnRemove(handle entity)`
- `string GetClassNameOverride(string className)`
- `string GetDesignerNameForScriptClass(string className,handle instance)`
- `table GetInputsForScriptClass(string scriptClassName)`
- `string GetNativeClassForScriptClass(string scriptClassName)`
- `CNativeOutputs GetNativeOutputsForClass(string scriptClassName)`
- `string GetScriptClassForDesignerName(string designerName)`
- `void InstallClasses()`
- `void HideWorldLayer()`
- `void ShowWorldLayer()`

### CLogicRelay `[wiki]`
- `void Trigger(handle hActivator, handle hCaller)`
- `bool HasTag(string pszTagName)`
- `void AddResource(string string_1)`
- `variable GetValue(string key)`

### CScriptKeyValues `[wiki]`
- `variable GetValue(string key)`

### CNativeOutputs `[wiki]`
- `void CNativeOutputs()`
- `void AddOutput(string outputName, string description)`
- `void Init(int numOutputs)`
- `void SetFarRange(float flRange)`
- `void SetLinearAttenuation(float flAtten)`
- `void SetNearRange(float flRange)`
- `void SetQuadraticAttenuation(float flAtten)`
- `void SetVolumetrics(bool bOn, float flIntensity, float flNoise, int nPlanes, float flPlaneOffset)`
- `Vector QueryColor(utlstringtoken tok, Vector vDefault)`
- `float QueryFloat(utlstringtoken tok, float flDefault)`
- `int QueryInt(utlstringtoken tok, int nDefault)`
- `float QueryNumber(utlstringtoken tok, float flDefault)`
- `string QueryString(utlstringtoken tok, string pDefault)`
- `Vector QueryVector(utlstringtoken tok, Vector vDefault)`

### CPhysicsProp `[wiki]`
- `void SetDynamicVsDynamicContinuous(bool bIsDynamicVsDynamicContinuousEnabled)`
- `void DisableMotion()`
- `void EnableMotion()`
- `void Axis(Vector Vector_1, Quaternion Quaternion_2, float float_3, bool bool_4, float float_5)`
- `void Box(Vector Vector_1, Vector Vector_2, int int_3, int int_4, int int_5, int int_6, bool bool_7, float float_8)`
- `void BoxAngles(Vector Vector_1, Vector Vector_2, Vector Vector_3, Quaternion Quaternion_4, int int_5, int int_6, int int_7, int int_8, bool bool_9, float float_10)`
- `void Capsule(Vector Vector_1, Quaternion Quaternion_2, float float_3, float float_4, int int_5, int int_6, int int_7, int int_8, bool bool_9, float float_10)`
- `void Circle(Vector Vector_1, Quaternion Quaternion_2, float float_3, int int_4, int int_5, int int_6, int int_7, bool bool_8, float float_9)`
- `void CircleScreenOriented(Vector Vector_1, float float_2, int int_3, int int_4, int int_5, int int_6, bool bool_7, float float_8)`
- `void Cone(Vector Vector_1, Vector Vector_2, float float_3, float float_4, int int_5, int int_6, int int_7, int int_8, bool bool_9, float float_10)`
- `void Cross(Vector Vector_1, float float_2, int int_3, int int_4, int int_5, int int_6, bool bool_7, float float_8)`
- `void Cross3D(Vector Vector_1, float float_2, int int_3, int int_4, int int_5, int int_6, bool bool_7, float float_8)`
- `void Cross3DOriented(Vector Vector_1, Quaternion Quaternion_2, float float_3, int int_4, int int_5, int int_6, int int_7, bool bool_8, float float_9)`
- `void DrawTickMarkedLine(Vector Vector_1, Vector Vector_2, float float_3, int int_4, int int_5, int int_6, int int_7, int int_8, bool bool_9, float float_10)`
- `void EntityAttachments(ehandle ehandle_1, float float_2, float float_3)`
- `void EntityAxis(ehandle ehandle_1, float float_2, bool bool_3, float float_4)`
- `void EntityBounds(ehandle ehandle_1, int int_2, int int_3, int int_4, int int_5, bool bool_6, float float_7)`
- `void EntitySkeleton(ehandle ehandle_1, float float_2)`
- `void EntityText(ehandle ehandle_1, int int_2, string string_3, int int_4, int int_5, int int_6, int int_7, float float_8)`
- `void FilledRect2D(Vector2D Vector2D_1, Vector2D Vector2D_2, int int_3, int int_4, int int_5, int int_6, float float_7)`
- `void HorzArrow(Vector Vector_1, Vector Vector_2, float float_3, int int_4, int int_5, int int_6, int int_7, bool bool_8, float float_9)`
- `void Line(Vector Vector_1, Vector Vector_2, int int_3, int int_4, int int_5, int int_6, bool bool_7, float float_8)`
- `void Line2D(Vector2D Vector2D_1, Vector2D Vector2D_2, int int_3, int int_4, int int_5, int int_6, float float_7)`
- `void PopDebugOverlayScope()`
- `void PushAndClearDebugOverlayScope(utlstringtoken utlstringtoken_1)`
- `void PushDebugOverlayScope(utlstringtoken utlstringtoken_1)`
- `void RemoveAllInScope(utlstringtoken utlstringtoken_1)`
- `void SolidCone(Vector Vector_1, Vector Vector_2, float float_3, float float_4, int int_5, int int_6, int int_7, int int_8, bool bool_9, float float_10)`
- `void Sphere(Vector Vector_1, float float_2, int int_3, int int_4, int int_5, int int_6, bool bool_7, float float_8)`
- `void SweptBox(Vector Vector_1, Vector Vector_2, Vector Vector_3, Vector Vector_4, Quaternion Quaternion_5, int int_6, int int_7, int int_8, int int_9, float float_10)`
- `void Text(Vector Vector_1, int int_2, string string_3, float float_4, int int_5, int int_6, int int_7, int int_8, float float_9)`
- `void Texture(string string_1, Vector2D Vector2D_2, Vector2D Vector2D_3, int int_4, int int_5, int int_6, int int_7, Vector2D Vector2D_8, Vector2D Vector2D_9, float float_10)`
- `void Triangle(Vector point1, Vector point2, Vector point3, int red, int green, int blue, int alpha, bool disableDepthCheck, float seconds)`
- `void UnitTestCycleOverlayRenderType()`
- `void VectorText3D(Vector Vector_1, Quaternion Quaternion_2, string string_3, int int_4, int int_5, int int_6, int int_7, bool bool_8, float float_9)`
- `void VertArrow(Vector Vector_1, Vector Vector_2, float float_3, int int_4, int int_5, int int_6, int int_7, bool bool_8, float float_9)`
- `void YawArrow(Vector Vector_1, float float_2, float float_3, float float_4, int int_5, int int_6, int int_7, int int_8, bool bool_9, float float_10)`

### CSceneEntity `[wiki]`
- `void AddBroadcastTeamTarget(int int_1)`
- `void Cancel()`
- `float EstimateLength()`
- `handle FindCamera()`
- `handle FindNamedEntity(string string_1)`
- `bool IsPaused()`
- `bool IsPlayingBack()`
- `bool LoadSceneFromString(string string_1, string string_2)`
- `void RemoveBroadcastTeamTarget(int int_1)`
- `void Start(handle handle_1)`

### CCustomGameEventManager `[wiki]`
- `int RegisterListener(string string_1, handle handle_2)`
- `void Send_ServerToAllClients(string string_1, handle handle_2)`
- `void Send_ServerToPlayer(handle handle_1, string string_2, handle handle_3)`
- `void Send_ServerToTeam(int int_1, string string_2, handle handle_3)`
- `void UnregisterListener(int int_1)`
- `void AcceptUserInput()`
- `void AddCSSClasses(string classes)`
- `void IgnoreUserInput()`
- `void IsGrabbable()`
- `void RemoveCSSClasses(string classes)`

### CPointTemplate `[wiki]`
- `void DeleteCreatedSpawnGroups()`
- `void ForceSpawn()`
- `handle GetSpawnedEntities()`
- `void SetSpawnCallback(handle hCallbackFunc, handle hCallbackScope)`
- `void SetMessage(string pMessage)`

### CPropHMDAvatar `[wiki]`
- `CPropVRHand GetVRHand(int nHandID)`

### CPropVRHand `[wiki]`
- `void AddHandAttachment(handle attachment)`
- `void AddHandModelOverride(string modelName)`
- `handle FindHandModelOverride(string pModelName)`
- `void FireHapticPulse(int strength)`
- `void FireHapticPulsePrecise(int nPulseDuration)`
- `handle GetHandAttachment()`
- `int GetHandID()`
- `int GetLiteralHandType()`
- `CBasePlayer GetPlayer()`
- `Vector GetVelocity()`
- `void RemoveAllHandModelOverrides()`
- `void RemoveHandAttachmentByHandle(handle hAttachment)`
- `void RemoveHandModelOverride(string pModelName)`
- `void SetHandAttachment(handle hAttachment)`

### CScriptParticleManager `[wiki]`
- `int CreateParticle(string particleName, int particleAttach, handle owningEntity)`
- `int CreateParticleForPlayer(string particleName, int particleAttach, handle owningEntity, handle owningPlayer)`
- `void DestroyParticle(int particleID, bool immediately)`
- `string GetParticleReplacement(string string_1, handle handle_2)`
- `void ReleaseParticleIndex(int particleId)`
- `void SetParticleAlwaysSimulate(int int_1)`
- `void SetParticleControl(int particleId, int controlIndex, Vector controlData)`
- `void SetParticleControlEnt(int particleId, int controlIndex, handle entity, ParticleAttachment_t attachType, string attachment, Vector origin, bool unknown)`
- `void SetParticleControlForward(int FXIndex, int controlIndex, Vector forward)`
- `void SetParticleControlOffset(int iIndex, int iPoint, Vector vecOffset)`
- `void SetParticleControlOrientation(int FXIndex, int controlIndex, Vector forward, Vector right, Vector up)`
- `void SetParticleControlOrientationFLU(int FXIndex, int controlIndex, Vector forward, Vector left, Vector up)`

### SteamInfo `[wiki]`
- `bool IsPublicUniverse()`

### CTakeDamageInfo `[wiki]`
- `void AddDamage(float addAmount)`
- `void  AddDamageType(int bitsDamageType)`
- `bool AllowFriendlyFire()`
- `bool BaseDamageIsValid()`
- `bool CanBeBlocked()`
- `int GetAmmoType()`
- `CBaseEntity GetAttacker()`
- `float GetBaseDamage()`
- `float GetDamage()`
- `int GetDamageCustom()`
- `Vector GetDamageForce()`
- `int GetDamagePosition()`
- `float GetDamageTaken()`
- `int GetDamageType()`
- `CBaseEntity GetInflictor()`
- `float GetMaxDamage()`
- `float GetOriginalDamage()`
- `float GetRadius()`
- `Vector GetReportedPosition()`
- `float GetStabilityDamage()`
- `bool HasDamageType(int bitsToTest)`
- `void ScaleDamage(float scaleAmount)`
- `void SetAllowFriendlyFire(bool allow)`
- `void SetAmmoType(intammoType)`
- `void SetAttacker(CBaseEntity attacker)`
- `void SetCanBeBlocked(bool block)`
- `void SetDamage(float damage)`
- `void SetDamageCustom(int damageCustom)`
- `void SetDamageForce(Vector damageForce)`
- `void SetDamagePosition(Vector damagePosition)`
- `void SetDamageTaken(int damageTaken)`
- `void SetDamageType(int bitsDamageType)`
- `void SetMaxDamage(float maxDamage)`
- `void SetOriginalDamage(float originalDamage)`
- `void SetRadius(float radius)`
- `void SetReportedPosition(Vector reportedPosition)`
- `void SetStabilityDamage(float stabilityDamage)`

### Convars `[wiki]`
- `table GetBool(string variableName)`
- `handle GetCommandClient()`
- `table GetFloat(string name)`
- `table GetInt(string string_1)`
- `table GetStr(string variableName)`
- `void RegisterCommand(string variableName, handle function, string helpText, int flags)`
- `void RegisterConvar(string name, string defaultValue, string helpText, int flags)`
- `void SetBool(string variableName, bool value)`
- `void SetFloat(string variableName, float value)`
- `void SetInt(string string_1, int int_2)`
- `void SetStr(string string_1, string string_2)`

### Decider `[wiki]`
- `bool AddRule(CRule rule)`
- `handle FindAllMatches(handle query, float leeway)`
- `handle FindBestMatch(handle query)`

### GlobalSys `[wiki]`
- `bool CommandLineCheck(string name)`
- `float CommandLineFloat(string name)`
- `int CommandLineInt(string name)`
- `string CommandLineStr(string name)`

### Uint64 `[wiki]`
- `int BitwiseAnd(Uint64 operand)`
- `int BitwiseOr(Uint64 operand)`
- `int BitwiseXor(Uint64 operand)`
- `int BitwiseNot(Uint64 operand)`
- `int ClearBit(int bitvalue)`
- `bool IsBitSet(int bitvalue)`
- `int SetBit(int bitvalue)`
- `int ToggleBit(int bitvalue)`
- `string ToHexString()`

### QAngle `[wiki]`
- `QAngle __add(QAngle a, QAngle b)`
- `bool __eq(QAngle a, QAngle b)`
- `string __tostring()`
- `Vector Forward()`
- `Vector Left()`
- `Vector Up()`

### Vector `[wiki]`
- `Vector __add(Vector a, Vector b)`
- `Vector __div(Vector a, Vector b)`
- `bool __eq(Vector a, Vector b)`
- `float __len()`
- `Vector __mul(Vector a, Vector b)`
- `Vector __sub(Vector a, Vector b)`
- `string __tostring()`
- `Vector __unm()`
- `Vector Cross(Vector a, Vector b)`
- `float Dot(Vector a, Vector b)`
- `float Length()`
- `float Length2D()`
- `Vector Lerp(Vector target, float t)`
- `Vector Normalized()`

Enumerations `[wiki]`: VR controller types (0 unknown, 1 X360, 2 Vive, 3 Touch, 4 Rift S, 6 Knuckles, 7 WMR, 8 WMR Samsung, 9 generic tracked, 10 Cosmos). The wiki says these enum names are **missing from the scripting environment**; use the numbers. Analog actions: 0 hand curl, 1 trigger pull, 2 squeeze (Xen grenade), 3 teleport turn (X,Y), 4 continuous turn (X,Y). Digital actions (for `IsDigitalActionOnForHand`): 0 toggle menu, 1 menu interact, 2 menu dismiss, 3 use, 4 use grip, 5 show inventory, 6 gravity glove lock, 7 fire, 8 alt fire, 9 reload, 10 eject magazine, 11 slide release, 12 open chamber, 13 toggle laser sight, 14 toggle burst fire, 15 toggle health pen, 16 arm grenade, 17 arm Xen grenade, 18 teleport, 19 turn left, 20 turn right, 21 move back, 22 walk, 23 jump, 24 mantle, 25 crouch toggle, 26 stand toggle, 27 adjust height. Damage types (DMG_*) and ParticleAttachment_t values are on the wiki (PATTACH_ABSORIGIN 0 ... PATTACH_POINT 4, PATTACH_POINT_FOLLOW 5, PATTACH_WORLDORIGIN 8, and others). Some of the wiki's enum names are marked as missing from the environment.

### AlyxLib additions on top of the engine `[alyxlib-src]` `[alyxlib-docs]`
These are not engine functions. They are Lua helpers AlyxLib adds to handles; check them before assuming they exist in a plain script.
- Player object (after `player_activate`/`vr_player_ready`): `Player`, `Player.Hands[1]` (left) / `[2]` (right), `Player.PrimaryHand`, `SecondaryHand`, `HMDAvatar`, `HMDAnchor`, `Items` (ammo/weapons/resin picked up; **not** true totals), `GetResin()`, `GetImmediateItems()` (held and wrist-pocket items), `HasWeaponEquipped`, `GetWeapon`, `HasItemHolder`, `HasGrabbityGloves`, `GetFlashlight`, `HasWeaponUpgrade(name)`, `GetPistolUpgrades/GetRapidfireUpgrades/GetShotgunUpgrades`, `IsHolding(ent)`, `GrabByHandle(ent, hand)`, `DropByHandle(ent)`, `SetAnchorOriginAroundPlayer(pos)`.
- Hand (CPropVRHand): `ItemHeld`, `LastItemGrabbed`, `LastClassGrabbed`, `LastItemDropped`, `LastClassDropped`, `WristItem`, `Opposite`, `Literal`, `IsHoldingItem()`, `Grab(hand)` on entities, `Drop()` on entities.
- `ListenToPlayerEvent(name, callback, ctx?)` / `StopListeningToPlayerEvent(id)`. Events: `novr_player`, `player_activate`, `vr_player_ready`, `item_pickup` (gives `event.item` and `event.hand`), `item_released` (gives `event.hand`), `primary_hand_changed`, `player_drop_ammo_in_backpack`, `player_retrieved_backpack_clip`, `player_stored_item_in_itemholder`, `player_removed_item_from_itemholder`, `player_drop_resin_in_backpack`, `weapon_switch`.
- `[alyxlib-src]` `physgun_pickup` carries `entindex`; AlyxLib uses it to name the grabbed entity in the same frame as `item_pickup`.

## 5. Game events (from the game's own files)
Listen with `ListenToGameEvent(name, fn, ctx)` (`[wiki]`; the wiki says names come from core.gameevents, and the hlvr events are listened to the same way `[alyxlib-src]`). Event names must have no spaces and be at most 32 characters; the total data must be under 1024 bytes (file header comment). Field types: `short`, `byte`, `long`, `float`, `string`, `bool`, `local`/`none` (not networked). Listed as `name(field:type, ...)`. A field's entity or user ID is a slot, not a handle: `userid` is the player's user ID; `entindex` is a raw index for `EntIndexToHScript`.
Source: `[game:hlvr]` = resource/game.gameevents (128 events, hlvr VPK). `[game:core]` = resource/core.gameevents (96 events, core VPK). Event sets are the engine's game event definitions; whether each one fires in HLA gameplay is **unverified** for the events not already used by the mod.

```
## hlvr: 128 events (`hlvr/pak01_dir.vpk:resource/game.gameevents`)
barnacle_grabbed_grenade()
barnacle_grabbed_zombie()
barnacle_killed_by_grenade()
change_level_activated(map_name:string, landmark_name:string, landmark_height:float, landmark_yaw:float)
charger_killed_while_shield_up()
close_to_blindzombie(userid:short)
combine_tank_moved_by_player(userid:short, entindex:long)
commentary_started(title:string, speaker:string, nodeid:short, nodeidmax:short, start_time:float, end_time:float, transitioned:short)
commentary_stopped(nodeid:short)
friendly_npc_spawned(npc_entidex:long, npc_is_friendly:bool)
game_option_changed(userid:short, game_option_name:string, game_option_value:string, map_name:string)
game_saved()
grabbity_glove_catch(userid:short, entindex:long, item:string, hand_is_primary:bool, vr_tip_attachment:short)
grabbity_glove_highlight_start(userid:short, entindex:long, hand_is_primary:bool, vr_tip_attachment:short)
grabbity_glove_highlight_stop(userid:short, entindex:long, hand_is_primary:bool, vr_tip_attachment:short)
grabbity_glove_locked_on_start(userid:short, entindex:long, hand_is_primary:bool, vr_tip_attachment:short)
grabbity_glove_locked_on_stop(userid:short, entindex:long, hand_is_primary:bool, vr_tip_attachment:short, highlight_active:bool)
grabbity_glove_pull(userid:short, item:string, item_name:string, entindex:long, hand_is_primary:bool, vr_tip_attachment:short, wasparentedto:string)
health_pen_teach_storage(userid:short, vr_tip_attachment:short, hint_target:long)
health_station_open()
health_vial_teach_storage(userid:short, vr_tip_attachment:short, hint_target:long)
item_attachment(userid:short, item:string)
item_pickup(userid:short, item:string, item_name:string, wasparentedto:string, vr_tip_attachment:short, otherhand_vr_tip_attachment:short, controller_type:byte)
item_released(userid:short, item:string, item_name:string, vr_tip_attachment:short)
movement_hand_changed(userid:short, movement_is_primary_hand:bool)
npc_ragdoll_created(npc_entidex:long, ragdoll_entindex:long)
opened_weapon_switch(userid:short)
player_armed_grenade(userid:short)
player_attached_flashlight(userid:short)
player_attempted_invalid_pistol_clip_storage(userid:short, vr_tip_attachment:short)
player_attempted_invalid_storage(userid:short, vr_tip_attachment:short)
player_closed_game_menu()
player_continuous_jump_finish(userid:short)
player_continuous_mantle_finish(userid:short)
player_covered_mouth(userid:short)
player_crouch_toggle_finish(userid:short)
player_drop_ammo_in_backpack(userid:short, ammotype:string)
player_drop_resin_in_backpack(userid:short)
player_eject_clip(userid:short, holding_ammo:short)
player_gestured(userid:short, item:string)
player_grabbed_by_barnacle(userid:short)
player_grabbed_ladder(userid:short)
player_health_pen_prepare(userid:short)
player_health_pen_retract(userid:short)
player_health_pen_used(userid:short)
player_looking_at_wristhud(userid:short)
player_opened_game_menu()
player_picked_up_flashlight(userid:short)
player_picked_up_flashlight_single_controller(userid:short, entindex:long)
player_picked_up_weapon_off_hand(userid:short, picked_up:short)
player_picked_up_weapon_off_hand_crafting(userid:short)
player_pickedup_insertable_clip(userid:short, vr_tip_attachment:short, otherhand_vr_tip_attachment:short)
player_pickedup_storable_clip(userid:short, vr_tip_attachment:short, otherhand_vr_tip_attachment:short)
player_pistol_armed_charged_clip(userid:short)
player_pistol_bought_burstfire(userid:short)
player_pistol_bought_lasersight(userid:short)
player_pistol_chambered_round(userid:short)
player_pistol_clip_charge_ended(userid:short)
player_pistol_clip_inserted(userid:short, bullet_count:short)
player_pistol_empty_chamber(userid:short, bullet_count:short, controller_type:byte)
player_pistol_empty_clip(userid:short)
player_pistol_pickedup_charged_clip(userid:short)
player_pistol_slide_lock(userid:short)
player_pistol_toggle_burstfire(userid:short)
player_pistol_toggle_lasersight(userid:short)
player_quick_turned(userid:short, map_name:string)
player_rapidfire_capsule_chamber_empty(userid:short, hint_target:long)
player_rapidfire_closed_casing(userid:short)
player_rapidfire_cycled_capsule(userid:short)
player_rapidfire_energy_ball_can_charge(userid:short)
player_rapidfire_energy_ball_can_pick_up(userid:short, hint_target:long)
player_rapidfire_energy_ball_fully_charged(userid:short)
player_rapidfire_energy_ball_not_fully_charged(userid:short)
player_rapidfire_energy_ball_picked_up(userid:short)
player_rapidfire_explode_button_not_ready(userid:short)
player_rapidfire_explode_button_pressed(userid:short)
player_rapidfire_explode_button_ready(userid:short)
player_rapidfire_inserted_capsule_in_chamber(userid:short)
player_rapidfire_inserted_capsule_in_magazine(userid:short, num_capsules_in_magazine:short)
player_rapidfire_magazine_empty(userid:short)
player_rapidfire_opened_casing(userid:short)
player_rapidfire_stun_grenade_not_ready(userid:short)
player_rapidfire_stun_grenade_picked_up(userid:short)
player_rapidfire_stun_grenade_ready(userid:short)
player_rapidfire_upgrade_can_charge(userid:short)
player_rapidfire_upgrade_can_not_charge(userid:short)
player_rapidfire_upgrade_fired(userid:short)
player_rapidfire_upgrade_fully_charged(userid:short)
player_rapidfire_upgrade_not_fully_charged(userid:short)
player_rapidfire_upgrade_selector_can_use(userid:short)
player_rapidfire_upgrade_selector_used(userid:short)
player_released_by_barnacle(userid:short)
player_removed_item_from_itemholder(userid:short, item:string, vr_tip_attachment:short)
player_retrieved_backpack_clip(userid:short)
player_shoot_weapon(userid:short)
player_shotgun_autoloader_shells_added(userid:short, shellcount:short, hint_target:long)
player_shotgun_autoloader_state(userid:short, state:short, hint_target:long)
player_shotgun_is_ready(userid:short)
player_shotgun_loaded_shells(userid:short)
player_shotgun_open(userid:short)
player_shotgun_shell_loaded(userid:short, shellcount:short, hint_target:long)
player_shotgun_state_changed(userid:short, shotgun_state:short, ammo_count:short, hint_target:long)
player_shotgun_upgrade_grenade_launcher_state(userid:short, state:short, hint_target:long)
player_shotgun_upgrade_grenade_long(userid:short)
player_shotgun_upgrade_quickfire(userid:short)
player_stand_toggle_finish(userid:short)
player_started_2h_levitate(userid:short)
player_stored_item_in_itemholder(userid:short, item:string, item_name:string)
player_teleport_finish(userid:short, positionX:float, positionY:float, positionZ:float, map_name:string)
player_teleport_start(userid:short, positionX:float, positionY:float, positionZ:float, map_name:string)
player_upgraded_weapon(weapon:string, num_upgrades:short)
player_using_healthstation(userid:short)
primary_hand_changed(is_primary_left:bool)
save_game_loaded(sub_directory:string)
single_controller_mode_changed(userid:short, is_single_controller_mode:bool, is_primary_left:bool)
soldier_killed_by_gastank_explosion()
steal_xen_grenade()
tripmine_hack_started(userid:short)
tripmine_hacked(userid:short)
two_hand_pistol_grab_end(userid:short)
two_hand_pistol_grab_start(userid:short)
two_hand_rapidfire_grab_end(userid:short)
two_hand_rapidfire_grab_start(userid:short)
two_hand_shotgun_grab_end(userid:short)
two_hand_shotgun_grab_start(userid:short)
vr_controller_hint_create(hint_name:string, hint_dominant_hand:bool)
weapon_switch(userid:short, item:string)
zombie_killed_by_grenade()
## core: 96 events (`core/pak01_dir.vpk:resource/core.gameevents`)
achievement_earned(player:byte, achievement:short)
achievement_event(achievement_name:string, cur_val:short, max_val:short)
achievement_write_failed()
bonus_updated(numadvanced:short, numbronze:short, numsilver:short, numgold:short)
break_breakable(entindex:long, userid:short, material:byte)
break_prop(entindex:long, userid:short, player_held:bool, player_thrown:bool, player_dropped:bool)
cart_updated()
clientside_lesson_closed(lesson_name:string)
demo_skip(local:1, playback_tick:long, skipto_tick:long, user_message_list:local, dota_hero_chase_list:local)
demo_start(local:1, dota_combatlog_list:local, dota_hero_chase_list:local, dota_pick_hero_list:local)
demo_stop()
difficulty_changed(newDifficulty:short, oldDifficulty:short, strDifficulty:string)
door_close(userid:short, checkpoint:bool)
door_open(userid:short, checkpoint:bool, closed:bool)
door_unlocked(userid:short, checkpoint:bool)
drop_rate_modified()
dynamic_shadow_light_changed()
entity_killed(entindex_killed:long, entindex_attacker:long, entindex_inflictor:long, damagebits:long)
entity_visible(userid:short, subject:long, classname:string, entityname:string)
event_ticket_modified()
finale_start(rushes:short)
flare_ignite_npc(entindex:long)
game_message(target:byte, text:string)
game_newmap(mapname:string, transition:bool)
gameinstructor_draw()
gameinstructor_nodraw()
gc_connected()
helicopter_grenade_punt_miss()
hltv_cameraman(index:short)
hltv_chase(target1:short, target2:short, distance:short, theta:short, phi:short, inertia:byte, ineye:byte)
hltv_chat(text:string)
hltv_fixed(posx:long, posy:long, posz:long, theta:short, phi:short, offset:short, fov:float, target:short)
hltv_message(text:string)
hltv_rank_camera(index:byte, rank:float, target:short)
hltv_rank_entity(index:short, rank:float, target:short)
hltv_status(clients:long, slots:long, proxies:short, master:string)
hltv_title(text:string)
hltv_versioninfo(version:long)
hostname_changed(hostname:string)
instructor_close_lesson(userid:short, hint_name:string)
instructor_server_hint_create(userid:short, hint_entindex:long, hint_name:string, hint_replace_key:string, hint_target:long, hint_activator_userid:short, hint_timeout:short, hint_icon_onscreen:string, hint_icon_offscreen:string, hint_caption:string, hint_activator_caption:string, hint_color:string, hint_icon_offset:float, hint_range:float, hint_flags:long, hint_binding:string, hint_allow_nodraw_target:bool, hint_nooffscreen:bool, hint_forcecaption:bool, hint_local_player_only:bool, hint_start_sound:string, hint_layoutfile:string, hint_vr_panel_type:short, hint_vr_height_offset:float, hint_vr_offset_x:float, hint_vr_offset_y:float, hint_vr_offset_z:float)
instructor_server_hint_stop(hint_name:string, hint_entindex:long)
instructor_start_lesson(userid:short, hint_name:string, hint_target:long, vr_movement_type:byte, vr_single_controller:bool, vr_controller_type:byte)
inventory_updated(itemdef:short, itemid:long)
item_schema_initialized()
local_player_team()
map_shutdown()
map_transition()
physgun_pickup(entindex:long)
player_activate(userid:short)
player_changename(userid:short, oldname:string, newname:string)
player_chat(teamonly:bool, userid:short, playerid:short, text:string)
player_class(userid:short, class:string)
player_connect(name:string, index:byte, userid:short, networkid:string, address:string, bot:bool)
player_connect_full(userid:short, index:byte, PlayerID:short)
player_death(userid:short, attacker:short)
player_disconnect(userid:short, reason:short, name:string, networkid:string, PlayerID:short)
player_footstep(userid:short)
player_full_update(userid:short, count:short)
player_hintmessage(hintmessage:string)
player_hurt(userid:short, attacker:short, health:byte)
player_info(name:string, index:byte, userid:short, networkid:string, bot:bool)
player_say(userid:short, text:string)
player_score(userid:short, kills:short, deaths:short, score:short)
player_shoot(userid:short, weapon:byte, mode:byte)
player_spawn(userid:short)
player_stats_updated(forceupload:bool)
player_team(userid:short, team:byte, oldteam:byte, disconnect:bool, autoteam:bool, silent:bool, name:string, isbot:bool)
player_use_miss(userid:short)
ragdoll_dissolved(entindex:long)
round_end(winner:byte, reason:byte, message:string, time:float)
round_freeze_end()
round_start(timelimit:long, fraglimit:long, objective:string)
round_start_post_nav()
round_start_pre_entity()
server_addban(name:string, userid:short, networkid:string, ip:string, duration:string, by:string, kicked:bool)
server_cvar(cvarname:string, cvarvalue:string)
server_message(text:string)
server_pre_shutdown(reason:string)
server_removeban(networkid:string, ip:string, by:string)
server_shutdown(reason:string)
server_spawn(hostname:string, address:string, port:short, game:string, mapname:string, addonname:string, maxplayers:long, os:string, dedicated:bool, password:bool)
set_instructor_group_enabled(group:string, enabled:short)
spec_target_updated()
store_pricesheet_updated()
team_info(teamid:byte, teamname:string)
team_score(teamid:byte, score:short)
teamplay_broadcast_audio(team:byte, sound:string)
teamplay_round_start(full_reset:bool)
user_data_downloaded()
vote_cast_no(team:byte, entityid:long)
vote_cast_yes(team:byte, entityid:long)
vote_changed(yesVotes:byte, noVotes:byte, potentialVotes:byte)
vote_failed(team:byte, reliable:1)
vote_passed(details:string, param1:string, team:byte, reliable:1)
vote_started(issue:string, param1:string, votedata:string, team:byte, initiator:long, reliable:1)
```

## 6. Entity classes and I/O
- `[dll:server]` string table contains about 1,760 class-like names. The list below is filtered to prefixes, not verified against an FGD: many are keyvalue or output names (for example `item_name`, `item_flags`).
- Authoritative per-map wiring: `devtools/ents.py` (classes, names, origins, keyvalues and outputs from the map's compiled entity lumps). Use it before guessing an output name.
- Entities the mod already handles (VR_FACTS, docs/agent/SCRIPTED_MOMENTS.md): `trigger_once`, `func_door`, `func_movelinear`, `func_physical_button`, `prop_animinteractable`, `prop_door_rotating_physics`, `item_healthcharger`, `item_health_station_charger`, `item_healthcharger_internals`, `item_hlvr_health_station_vial`, `hlvr_hand_item_holder`, `hlvr_prop_renderable_glove`, `prop_grabbity_gloves`.
- `[wiki]`/`[alyxlib-src]`: `CBaseTrigger:IsTouching(entity)` tells whether an entity is inside a trigger's volume (`Enable`/`Disable` also exist). This could replace the position-math test for a remote `trigger_once` (VR_FACTS bug 3).
- `[alyxlib-src]`: the wrist pocket holder is `hlvr_hand_item_holder`, a child of the hand (or of the HMD avatar in one-handed mode); wrist props attach to the glove `hlvr_prop_renderable_glove` at `item_holder_l` / `item_holder_r`.
- Class names (filtered from dll:server strings):
```
env_airstrike_indoors env_airstrike_outdoors env_alyxemp env_beam env_beverage env_blood env_bubbles env_clock env_clock_timescale env_combined_light_probe_volume env_credits env_cubemap env_cubemap_box env_cubemap_fog env_debughistory env_detail_controller env_dof_controller env_dustpuff env_effectscript env_entity_dissolver env_entity_igniter env_entity_maker env_explosion env_fade env_fire env_fire_trail env_firesensor env_firesource env_flare env_fog_controller env_funnel env_global env_glow env_gradient_fog env_gunfire env_headcrabcanister env_hudhint env_instructor_hint env_instructor_vr_hint env_laser env_laserdot env_light_probe_volume env_lightglow env_message env_microphone env_muzzleflash env_particle_performance_monitor env_particlelight env_physexplosion env_physimpact env_physwire env_player_surface_trigger env_portal_path_track env_projectedtexture env_rotorshooter env_rotorwash_emitter env_screeneffect env_screenoverlay env_shake env_shooter env_sky env_soundscape env_soundscape_proxy env_soundscape_triggerable env_spark env_spherical_vignette env_splash env_sprite env_sprite_oriented env_sun env_texturetoggle env_tilt env_time_of_day env_tonemap_controller env_tonemap_controller2 env_tracer env_viewpunch env_volumetric_fog_controller env_volumetric_fog_volume env_wind env_zoom func_areaportal func_areaportalwindow func_break_max_pieces func_break_reduction_factor func_breakable func_breakable_surf func_breakdmg_bullet func_breakdmg_club func_breakdmg_explosive func_brush func_button func_button_timed func_clip_interaction_layer func_clip_vphysics func_combine_barrier func_conveyor func_distance_occluder func_door func_door_rotating func_dry_erase_board func_dustcloud func_dustmotes func_electrified_volume func_elevator func_fish_pool func_guntarget func_healthcharger func_hlvr_nav_markup func_illusionary func_l4d_nav_markup func_ladder func_ladderendpoint func_lod func_monitor func_movelinear func_nav_avoidance_obstacle func_nav_blocker func_nav_connection_blocker func_nav_markup func_nav_markup_citadel func_occluder func_physbox func_physical_button func_plat func_platrot func_playerinfected_clip func_precipitation func_precipitation_blocker func_proprrespawnzone func_pushable func_rot_button func_rotating func_shatterglass func_simpleladder func_tank func_tank_combine_cannon func_tank_gatling func_tank_gatling_approach_speed func_tank_gatling_max_fire_rate func_tank_gatling_min_fire_rate func_tankairboatgun func_tankapcrocket func_tanklaser func_tankmortar func_tankphyscannister func_tankpulselaser func_tankrocket func_tanktrain func_timescale func_trackautochange func_trackchange func_tracktrain func_train func_traincontrols func_useableladder func_vehicleclip func_wall func_wall_toggle func_water func_water_analog info_hlvr_equip_player info_hlvr_holo_hacking_plug info_hlvr_holo_hacking_spawn_target info_hlvr_offscreen_particle_texture info_hlvr_toner_junction info_hlvr_toner_path info_hlvr_toner_path_node info_hlvr_toner_port item_0_item_healthvial item_1_item_healthvial item_ammo_357 item_ammo_357_large item_ammo_ar2 item_ammo_ar2_altfire item_ammo_ar2_large item_ammo_crate item_ammo_crossbow item_ammo_flechette item_ammo_pistol item_ammo_pistol_large item_ammo_smg1 item_ammo_smg1_grenade item_ammo_smg1_large item_ammo_uranium item_ar2_grenade item_battery item_battery_server item_box_buckshot item_box_flare_rounds item_box_lrounds item_box_mrounds item_box_sniper_rounds item_box_srounds item_combine_console item_combine_tank_locker item_dynamic_resupply item_flare_round item_generic item_generic_trigger_helper item_health_station_charger item_healthcharger item_healthcharger_internals item_healthcharger_reservoir item_healthkit item_healthkit_server item_healthvial item_hlvr_clip_ item_hlvr_clip_base item_hlvr_clip_energygun item_hlvr_clip_energygun_multiple item_hlvr_clip_generic_pistol item_hlvr_clip_generic_pistol_multiple item_hlvr_clip_rapidfire item_hlvr_clip_shotgun_multiple item_hlvr_clip_shotgun_shellgroup item_hlvr_clip_shotgun_shells_pair item_hlvr_clip_shotgun_single item_hlvr_clip_shotgun_speedloader item_hlvr_combine_console_rack item_hlvr_combine_console_tank item_hlvr_crafting_currency item_hlvr_crafting_currency_large item_hlvr_crafting_currency_small item_hlvr_grenade item_hlvr_grenade_bomb item_hlvr_grenade_frag item_hlvr_grenade_remote_sticky item_hlvr_grenade_sticky item_hlvr_grenade_stun_rapidfire item_hlvr_grenade_xen item_hlvr_headcrab_gland item_hlvr_health_station_vial item_hlvr_multitool item_hlvr_prop_ammobag item_hlvr_prop_battery item_hlvr_prop_discovery item_hlvr_prop_flashlight item_hlvr_weapon_energygun item_hlvr_weapon_generic_pistol item_hlvr_weapon_grabbity_glove item_hlvr_weapon_grabbity_slingshot item_hlvr_weapon_radio item_hlvr_weapon_rapidfire item_hlvr_weapon_shotgun item_hlvr_weapon_tripmine item_hlvr_weaponmodule_guidedmissle item_hlvr_weaponmodule_guidedmissle_cluster item_hlvr_weaponmodule_physcannon item_hlvr_weaponmodule_rapidfire item_hlvr_weaponmodule_ricochet item_hlvr_weaponmodule_snark item_hlvr_weaponmodule_zapper item_item_crate item_large_box_lrounds item_large_box_mrounds item_large_box_srounds item_ml_grenade item_pickup item_released item_rpg_round item_sodacan item_suit logic_achievement logic_active_autosave logic_auto logic_autosave logic_branch logic_branch_listener logic_case logic_choreographed_scene logic_collision_pair logic_compare logic_distance_autosave logic_door_barricade logic_game_event logic_gameevent_listener logic_handsup_listener logic_lineto logic_measure_movement logic_multilight_proxy logic_navigation logic_npc_counter_aabb logic_npc_counter_debug logic_npc_counter_obb logic_npc_counter_radius logic_playerproxy logic_proximity logic_relay logic_scene_list_manager logic_script logic_timer point_aimat point_anglesensor point_angularvelocitysensor point_antlion_repellant point_bonusmaps_accessor point_broadcastclientcommand point_camera point_clientcommand point_clientui_dialog point_clientui_world_movie_panel point_clientui_world_panel point_clientui_world_text_panel point_commentary_node point_commentary_viewpoint point_enable_motion_fixup point_entity_fader point_entity_finder point_flesh_effect_target point_follow point_gamestats_counter point_grabbable point_grabbable_debug point_grabbable_disengagedist_buffer point_grabbable_maxdist_buffer point_hint_ui point_hlvr_player_input_modifier point_hlvr_strip_player point_hmd_anchor point_hurt point_imposter_set point_instructor_event point_lightmodifier point_message point_player_speak point_playermoveconstraint point_posecontroller point_prefab point_proximity_sensor point_push point_render_attr_curve point_servercommand point_soundevent point_spotlight point_teleport point_template point_tesla point_training_gravity_gloves point_value_remapper point_velocitysensor point_viewcontrol point_viewcontrol_multiplayer point_vort_energy point_vr_anchor_override point_worldtext point_zombie_noise_generator prop_animating_breakable prop_animinteractable prop_combine_ball prop_contexts prop_data prop_debug prop_debug_vr_collision prop_door prop_door_rotating prop_door_rotating_physics prop_dropship_container prop_dry_erase_marker prop_dynamic prop_dynamic_create prop_dynamic_ornament prop_dynamic_override prop_explode prop_explode_field prop_flashlight prop_grabbity_gloves prop_grabbity_gloves_server prop_grabbity_slingshot prop_grabbity_slingshot_server prop_handpose prop_hlvr_crafting_station prop_hlvr_crafting_station_console prop_hlvr_holo_hacking_base prop_hlvr_holo_hacking_core_search prop_hlvr_holo_hacking_core_search_core prop_hlvr_holo_hacking_core_search_enemy prop_hlvr_holo_hacking_point_drag prop_hlvr_holo_hacking_point_match prop_hlvr_holo_hacking_point_match_core prop_hlvr_holo_hacking_point_search prop_hlvr_holo_hacking_point_search_globe prop_hlvr_holo_hacking_rod_pull prop_hlvr_holo_hacking_sphere_trace prop_hmd_avatar prop_item_healthvial_capsule prop_liquid_debug prop_liquid_debug_gravity prop_liquid_foam_settle_duration prop_liquid_gravity_interpolation prop_liquid_gravity_velocity_scale prop_liquid_settle_duration prop_liquid_velocity_additive_power prop_liquid_velocity_dampening prop_liquid_velocity_foam_additive_power prop_liquid_velocity_foam_dampening prop_liquid_velocity_foam_max_agitation prop_liquid_velocity_max_agitation prop_nav_ignore_small_props prop_nav_ignore_small_props_mass prop_nav_use_connection_blocker prop_npc_bottle prop_physics prop_physics_create prop_physics_interactive prop_physics_override prop_physics_respawnable prop_ragdoll prop_ragdoll_attached prop_reviver_heart prop_russell_headset prop_talker prop_teleporttarget prop_vehicle prop_vehicle_airboat prop_vehicle_apc prop_vehicle_driveable prop_vehicle_jeep prop_vr_hand prop_vr_tracked_object prop_welded_physics prop_welded_physics_target prop_welded_physics_to_target prop_zipline trigger_active_weapon_detect trigger_autosave trigger_blind_zombie_player_teleport trigger_blind_zombie_player_touch trigger_blind_zombie_sound_area trigger_blind_zombie_wander_area trigger_brush trigger_callback trigger_changelevel trigger_combine_tank trigger_crafting_station_object_placement trigger_detect_bullet_fire trigger_detect_explosion trigger_flashlight_hologram_touch trigger_fog trigger_foliage_interaction trigger_gravity trigger_guard trigger_hc_interrupt trigger_hurt trigger_hurt_ghost trigger_impact trigger_lerp_object trigger_look trigger_multiple trigger_once trigger_physics trigger_player_out_of_ammo trigger_player_peephole trigger_playermovement trigger_proximity trigger_push trigger_radius trigger_remove trigger_resource_analyzer trigger_rpgfire trigger_serverragdoll trigger_snd_sos_opvar trigger_sound trigger_soundscape trigger_teleport trigger_togglesave trigger_tonemap trigger_transition trigger_traversal_base trigger_traversal_base_tp_interrupt trigger_traversal_invalid_spot trigger_traversal_modifier trigger_traversal_modifier_to_line trigger_traversal_no_teleport trigger_traversal_tp_interrupt trigger_turret_citizen_battery trigger_xen_flora_intercept trigger_xen_foliage_interaction trigger_zap_module
```

## 7. Console commands and convars (names from DLL strings; help text and defaults unknown unless noted)
- Known help text from the earlier pass (VR_FACTS): `hlvr_setresources <pistol> <rapid> <shotgun> <crafting>`, `hlvr_addresources`, `hlvr_energygun_grant_upgrade X`, `hlvr_shotgun_grant_upgrade X`, `hlvr_rapidfire_grant_upgrade X`, `hlvr_give_flashlight`.
- `hlvr_getall` and `hlvr_setall <a> <b> <c>` (`[dll:server]` help strings): "only works in VR mode"; "not robust in single hand mode, switch to two-handed mode first". Purpose and effect **unverified**.
- `ent_*` (engine entity commands, `[dll:server]`/`[dll:client]`): ent_absbox ent_actornames ent_actornames_font ent_actornames_fontsize ent_animgraph_debug ent_animgraph_record ent_animgraph_setvar ent_attachments ent_autoaim ent_bbox ent_call ent_cancelpendingentfires ent_characterize ent_clear_debug_overlays ent_create ent_debug_anim ent_debug_draw_thinkers ent_debug_origin_changes ent_debugkeys ent_ehandle ent_find ent_find_index ent_fire ent_fire_output ent_grab ent_hitbox ent_index ent_info ent_joint_axis_size ent_joint_names ent_joint_only_ik_joints ent_joints ent_messages ent_messages_draw ent_name ent_orient ent_picker ent_pivot ent_pivot_size ent_rbox ent_remove ent_remove_all ent_revert_dormancy_change ent_rotate ent_scale ent_script_dump ent_select ent_setang ent_setname ent_setpos ent_show_contexts ent_show_response_criteria ent_skeleton ent_skeleton_only_ik_joints ent_steadystate_batchsize ent_steadystate_cooldown ent_steadystate_delay ent_steadystate_enable ent_steadystate_interval ent_teleport ent_test_interpolation ent_text ent_text256 ent_text_clear ent_text_filter ent_text_flags_active ent_text_no_name_really_i_mean_it ent_text_radius ent_text_sticky_add ent_text_sticky_clear ent_text_sticky_dump ent_text_sticky_remove ent_ungrab ent_vcollide_wireframe ent_viewoffset.
- `ent_fire`, `ent_fire_output`, `ent_call`, `ent_info`, `ent_messages`, `ent_remove`, `ent_teleport`, `ent_create` exist (`[dll:server]`). `ent_fire` lets a console user fire an input at an entity. Whether it bypasses the mod's security boundary is a design question; do not route peer data through it (see CLAUDE.md invariant). Effects **unverified**.
- `cl_ent_*` and `cl_script_*` debug commands (`[dll:client]`): the `cl_` set mirrors `ent_*` for the client.
- `hlvr_*` (`[dll:server]`, `[dll:client]`), exact names only:
```
hlvr_active_area_entity_think_secs_min hlvr_active_area_use_legacy_radius_query hlvr_addresources hlvr_adjust_height_mode hlvr_adjust_height_option hlvr_adjust_turn_option hlvr_antlion_abdomen_damage_scale hlvr_antlion_ai_drives_head_only hlvr_antlion_animated_death_chance hlvr_antlion_flanking_enabled hlvr_antlion_front_leg_health hlvr_antlion_hiss_warning_min_time hlvr_antlion_hit_test_width hlvr_antlion_jump_forward hlvr_antlion_jump_height hlvr_antlion_legs_enable hlvr_antlion_legs_npc_cheat_prob hlvr_antlion_next_jump_chance hlvr_antlion_next_jump_close_scalar hlvr_antlion_next_jump_jumped_scalar hlvr_antlion_next_jump_max hlvr_antlion_next_jump_min hlvr_antlion_rear_leg_health hlvr_antlion_scuttle_back_chance hlvr_antlion_scuttle_enable hlvr_antlion_scuttle_forward_chance hlvr_antlion_scuttle_inner_chance hlvr_antlion_scuttle_inner_distance hlvr_antlion_scuttle_middle_chance hlvr_antlion_scuttle_middle_distance hlvr_antlion_scuttle_outer_chance hlvr_antlion_scuttle_outer_distance hlvr_antlion_scuttle_side_chance hlvr_antlion_scuttle_test_fail_time hlvr_antlion_scuttle_test_time_max hlvr_antlion_scuttle_test_time_min hlvr_antlion_strafe_distance hlvr_antlion_strafe_enable hlvr_antlion_turtle_chance hlvr_antlion_turtle_distance_to_enemy hlvr_antlion_turtle_min_interval hlvr_auto_dismiss_loading hlvr_backpack_debug hlvr_backpack_lerp_speed hlvr_backpack_snap_threshold hlvr_backpack_wait_time_on_deposit hlvr_client_ui_hand_debug hlvr_client_ui_hand_max_movement hlvr_client_ui_hand_point_finger_distance hlvr_client_ui_hand_pointer_forward_offset hlvr_client_ui_hand_pointer_pos_lh_x hlvr_client_ui_hand_pointer_pos_lh_y hlvr_client_ui_hand_pointer_pos_lh_z hlvr_client_ui_hand_pointer_pos_x hlvr_client_ui_hand_pointer_pos_y hlvr_client_ui_hand_pointer_pos_z hlvr_client_ui_hand_pointer_rot_lh_x hlvr_client_ui_hand_pointer_rot_lh_y hlvr_client_ui_hand_pointer_rot_lh_z hlvr_client_ui_hand_pointer_rot_x hlvr_client_ui_hand_pointer_rot_y hlvr_client_ui_hand_pointer_rot_z hlvr_client_ui_hand_pointer_threshold hlvr_client_ui_hand_use_wmr_offset hlvr_client_ui_hand_wmr_pos_x hlvr_client_ui_hand_wmr_pos_y hlvr_client_ui_hand_wmr_pos_z hlvr_client_ui_hand_wmr_rot_x hlvr_client_ui_hand_wmr_rot_y hlvr_client_ui_hand_wmr_rot_z hlvr_clip_base hlvr_closed_caption_type hlvr_combine_barrier_cell_spacing hlvr_commentary_removal_trigger_maxs hlvr_commentary_removal_trigger_mins hlvr_console_lerp_object hlvr_continuous_combat_speed hlvr_continuous_normal_speed hlvr_crafting_station_bghud_depthsortbias hlvr_crafting_station_fghud_depthsortbias hlvr_crafting_station_moviehud_depthsortbias hlvr_crafting_station_weapon_min_exit_time hlvr_crouch_on_offhand hlvr_crouch_stand_offset_rate hlvr_crouch_stand_offset_rate_blink hlvr_crouch_toggle_enable hlvr_crouch_toggle_height hlvr_crouch_toggle_time hlvr_dead_postprocess_fadein hlvr_dead_respawn_min_time hlvr_debug_hud hlvr_debug_player_speech hlvr_did_warn_low_virtual_mem hlvr_dry_erase_debug hlvr_dry_erase_eraser_grid_size hlvr_dry_erase_eraser_height hlvr_dry_erase_eraser_width hlvr_dry_erase_marker_sound_max_speed hlvr_dry_erase_marker_write_distance hlvr_dry_erase_marker_write_start_distance hlvr_dry_erase_num_stamp_frames hlvr_dry_erase_stamp_player_visibility_distance hlvr_dry_erase_stamp_size hlvr_dry_erase_texel_size hlvr_dry_erase_texture_size_list hlvr_energygun_grant_upgrade hlvr_fade_to_steamvr hlvr_fall_or_mantle_debug hlvr_fall_or_mantle_enable hlvr_flashlight_attachment hlvr_flashlight_hologram_attachment hlvr_force_vr_entity_transitions hlvr_generic_pistol_slide_interactable hlvr_getall hlvr_give_flashlight hlvr_global_opvars hlvr_glow_behind hlvr_glow_behind_depth_feather hlvr_glow_behind_depth_tolerance hlvr_grab_target_facing_dot hlvr_grab_target_wiggle hlvr_gravity_glove_ammo_panel hlvr_grenade_fired_timer hlvr_grenade_module_velocity hlvr_grenade_shake_range hlvr_grenade_vel_delta hlvr_guided_missle hlvr_hand_item_holder hlvr_hand_nudge_force hlvr_hand_nudge_vel hlvr_hat_attach_maxspeed hlvr_hat_debug hlvr_hat_removal_trigger_maxs hlvr_hat_removal_trigger_mins hlvr_hat_trigger_maxs hlvr_hat_trigger_mins hlvr_head_autofix_delay_until_auto_reposition hlvr_head_autofix_invalid_pos hlvr_health_alarm_health_fraction hlvr_health_animation_time hlvr_health_facing_dot hlvr_health_heartbeat_beattime hlvr_health_heartbeat_rate hlvr_health_pen_adjust_lookdown hlvr_health_pen_adjust_lookup hlvr_health_pen_body_size hlvr_health_pen_debug hlvr_health_pen_hmd_size hlvr_health_station_holograms hlvr_health_vial_amount hlvr_health_vial_hand_inject_time hlvr_health_vial_inject_time hlvr_heartbeat_active_volume hlvr_heartbeat_default_volume hlvr_heartbeat_enable hlvr_heartbeat_full_health_lubdub_spacing hlvr_heartbeat_haptic_scale hlvr_heartbeat_high_health_bpm hlvr_heartbeat_low_health_bpm hlvr_heartbeat_low_health_lubdub_spacing hlvr_heartbeat_only_when_health_is_low hlvr_heartbeat_reset_to_default_volume_seconds hlvr_holo_hacking_intro_model hlvr_holo_hacking_plug_trigger hlvr_hud_update_ticks hlvr_inventoryitem_base hlvr_launch_energy_ball hlvr_launch_tag_dart hlvr_left_hand_primary hlvr_level_transition_blink hlvr_level_transition_ticks_to_pause hlvr_level_transition_time_delay hlvr_main_menu_activate_enter_vignette hlvr_main_menu_activate_exit_vignette hlvr_main_menu_delay hlvr_main_menu_delay_with_intro hlvr_main_menu_delay_with_intro_and_saves hlvr_main_menu_max_save_slots hlvr_main_menu_render_play_area hlvr_main_menu_set_test_level hlvr_main_menu_shown hlvr_main_menu_test hlvr_main_menu_toggle_handshader hlvr_map_filter hlvr_menu_dashboard_ticks_to_pause hlvr_menu_hand_activate_distance hlvr_menu_hand_interact_offset hlvr_menu_knockknock_interval hlvr_menu_map_preview_playrate hlvr_menu_map_transition_time hlvr_menu_open_time hlvr_menu_panel_beam_length hlvr_menu_pause_main_menu hlvr_menu_pause_playarea_width hlvr_menu_ticks_to_autosave hlvr_menu_touch_distance_repeat hlvr_menu_touch_lock_distance hlvr_menu_touch_time hlvr_menu_vignette_exit_on_transition_tick hlvr_menu_vignette_max_distance hlvr_menu_vignette_pause_far hlvr_menu_vignette_pause_near hlvr_menu_vignette_transition_far hlvr_menu_vignette_transition_near hlvr_move_edge_dist hlvr_move_ladder_bloat hlvr_move_ladder_continuous hlvr_move_ladder_continuous_skip_timer hlvr_move_ladder_must_reach_top hlvr_move_ladder_search_dist hlvr_move_ladder_search_dist2 hlvr_move_mantle_dist hlvr_move_mantle_hand_dist hlvr_move_mantle_hand_to_head_dist hlvr_move_post_ladderwindow_time hlvr_move_sample_normal_debug hlvr_movetype_default hlvr_multitool hlvr_multitool_debug_log hlvr_multitool_hacking_glove_sphere_radius hlvr_multitool_hacking_pose_debug hlvr_multitool_hacking_pose_dont_begin hlvr_multitool_hacking_pose_enter_angle_max hlvr_multitool_hacking_pose_enter_angle_min hlvr_multitool_hacking_pose_enter_distance_max hlvr_multitool_hacking_pose_enter_distance_min hlvr_multitool_hacking_pose_exit_angle_max hlvr_multitool_hacking_pose_exit_angle_min hlvr_multitool_hacking_pose_exit_distance_max hlvr_multitool_hacking_pose_exit_distance_min hlvr_multitool_hacking_pose_hack_start_distance_delta hlvr_multitool_hacking_pose_plug_snap_percent hlvr_multitool_hacking_pose_return_time hlvr_multitool_hacking_pose_snap_percent hlvr_multitool_hacking_pose_twist_angle hlvr_multitool_hacking_pose_twist_animate_angle_diff hlvr_multitool_holo_hack_start_distance hlvr_multitool_interactable_search_dist hlvr_multitool_toner_haptic_decay_time hlvr_multitool_toner_haptic_max_highlight hlvr_multitool_toner_haptic_max_interval hlvr_multitool_toner_haptic_max_pulse hlvr_multitool_toner_haptic_min_highlight hlvr_multitool_toner_haptic_min_interval hlvr_multitool_toner_haptic_min_pulse hlvr_multitool_toner_trace_down_distance hlvr_multitool_toner_trace_down_threshold hlvr_multitool_toner_trace_horizontal_distance hlvr_option_graphics_audio hlvr_option_graphics_characters hlvr_option_graphics_fog hlvr_option_graphics_level hlvr_option_graphics_particles hlvr_option_graphics_rendering_api hlvr_option_graphics_shadows hlvr_option_graphics_textures hlvr_pause_after_loadsavegame hlvr_pause_after_realmap hlvr_pause_postprocess_fadein hlvr_photo_mode_picture hlvr_physcannon_forward_offset hlvr_piano hlvr_piano_black_key_max_angle hlvr_piano_black_key_min_angle hlvr_piano_black_key_play_threshold hlvr_piano_debug hlvr_piano_hand_trigger hlvr_piano_hands hlvr_piano_key_model hlvr_piano_sound_decay_time hlvr_piano_white_key_max_angle hlvr_piano_white_key_min_angle hlvr_piano_white_key_play_threshold hlvr_player_ammobal_chance_mult_pistol hlvr_player_ammobal_chance_mult_rapidfire hlvr_player_ammobal_chance_mult_shotgun hlvr_player_ammobal_dist_close hlvr_player_ammobal_dist_curve hlvr_player_ammobal_dist_far hlvr_player_ammobal_drain_pistol hlvr_player_ammobal_drain_rapidfire hlvr_player_ammobal_drain_shotgun hlvr_player_ammobal_max_chance_close hlvr_player_ammobal_max_chance_far hlvr_player_ammobal_max_pistol hlvr_player_ammobal_max_rapidfire hlvr_player_ammobal_max_shotgun hlvr_player_ammobal_min_pistol hlvr_player_ammobal_min_rapidfire hlvr_player_ammobal_min_shotgun hlvr_player_ammobal_removeat_pistol hlvr_player_ammobal_removeat_rapidfire hlvr_player_ammobal_removeat_shotgun hlvr_player_cough_count hlvr_player_cough_debug hlvr_player_cough_enable hlvr_player_cough_interval hlvr_player_cough_suppressor_distance hlvr_player_cough_use_handpose hlvr_player_valid_position_debug hlvr_player_valid_position_no_overlap hlvr_playername hlvr_prop_alyxwatch hlvr_prop_calibration_target hlvr_prop_discovery_lookangle hlvr_prop_discovery_lookdist_far hlvr_prop_discovery_lookdist_near hlvr_prop_discovery_looktime hlvr_prop_renderable_glove hlvr_radio_trigger_maxs hlvr_radio_trigger_mins hlvr_rapidfire_grant_upgrade hlvr_resourceanalyzer_add_data_from hlvr_resourceanalyzer_debug hlvr_resourceanalyzer_discard_alldata hlvr_resourceanalyzer_discard_alldata_except_for hlvr_resourceanalyzer_discard_alldata_for hlvr_resourceanalyzer_discard_leveldata_for hlvr_resourceanalyzer_discard_now hlvr_resourceanalyzer_dump hlvr_resourceanalyzer_load_data_from hlvr_resourceanalyzer_save_data_to hlvr_resourceanalyzer_save_now hlvr_resourceanalyzer_show_removable hlvr_resourceanalyzer_togglevis hlvr_resourceanalyzer_vis_ammo_only hlvr_resourceanalyzer_vis_by_class hlvr_resourceanalyzer_vis_color_by_type hlvr_resourceanalyzer_vis_only hlvr_resourceanalyzer_visrange hlvr_respirator_trigger_maxs hlvr_respirator_trigger_mins hlvr_saveslot_filter hlvr_setall hlvr_setresources hlvr_shotgun_ammo_counter hlvr_shotgun_extra_shell_grab_range hlvr_shotgun_extra_shell_grab_range_moving hlvr_shotgun_extra_shell_gravity_glove_range hlvr_shotgun_give hlvr_shotgun_grant_upgrade hlvr_shotgun_slide_interactable hlvr_simple_loading_diorama hlvr_single_controller_mode hlvr_skip_credits hlvr_slide_interactable hlvr_spawn_calibration_target hlvr_spectator_hud_render_to_steamvr_overlay hlvr_spectator_hud_size hlvr_stand_on_offhand hlvr_stand_toggle_enable hlvr_stand_toggle_height hlvr_stand_toggle_time hlvr_steamvr_transition_color_b hlvr_steamvr_transition_color_g hlvr_steamvr_transition_color_r hlvr_suppress_attack_after_pause hlvr_teleport_attract_blind_zombie_enable hlvr_teleport_footstep_debug hlvr_teleport_footstep_debug_duration hlvr_teleport_footstep_distance_1 hlvr_teleport_footstep_distance_2 hlvr_teleport_footstep_distance_3 hlvr_teleport_footstep_interval hlvr_teleport_footstep_trace_distance hlvr_teleport_interrupt_trigger_debug hlvr_teleport_proxy_lifetime hlvr_teleport_proxy_min_step hlvr_teleport_push_impulse_z hlvr_teleport_renderables hlvr_teleport_sound_radius hlvr_teleport_zero_move_epsilon hlvr_test_explosiondeath hlvr_tip_force_map hlvr_toggle_dev_teleport hlvr_toner_cylinder_radius hlvr_toner_junction_use_dot hlvr_toner_junction_use_pct hlvr_toner_path_debug hlvr_toner_path_intensity_radius hlvr_toner_path_particle_distance hlvr_toner_play_sound hlvr_toner_tip_offset hlvr_toner_trace_debug hlvr_training_gg_aim hlvr_training_gg_aim_rare hlvr_training_gg_catch hlvr_training_gg_cheer hlvr_training_gg_flick hlvr_training_gg_grab hlvr_training_gg_intro hlvr_training_gg_repeat hlvr_transition_pause_always hlvr_tripmine_hacking_aperture hlvr_tripmine_wall hlvr_upgrade_hopper hlvr_use_valve_startup_stage hlvr_vault_tractor_beam_console hlvr_vault_tractor_beam_console_lever hlvr_watch_alarm_health_fraction hlvr_watch_animation_time hlvr_watch_facing_dot hlvr_watch_heartbeat_beattime hlvr_watch_heartbeat_rate hlvr_weapon_base hlvr_weapon_crowbar hlvr_weapon_crowbar_physics hlvr_weapon_energygun hlvr_weapon_generic_pistol hlvr_weapon_module hlvr_weapon_pistol hlvr_weapon_pistol_slide hlvr_weapon_radio hlvr_weapon_rapidfire hlvr_weapon_rapidfire_ammo_capsule hlvr_weapon_rapidfire_bullets_manager hlvr_weapon_rapidfire_energy_ball hlvr_weapon_rapidfire_extended_magazine hlvr_weapon_rapidfire_tag_dart hlvr_weapon_rapidfire_tag_marker hlvr_weapon_rapidfire_upgrade_model hlvr_weapon_shotgun hlvr_weapon_upgrade_burst_fire hlvr_weaponmodule_guidedmissle hlvr_weaponmodule_guidedmissle_cluster hlvr_weaponmodule_itemproxy hlvr_weaponmodule_physcannon hlvr_weaponmodule_rapidfire hlvr_weaponmodule_ricochet hlvr_weaponmodule_snark hlvr_weaponmodule_zapper hlvr_weaponswitch_colinear_up_angle hlvr_weaponswitch_controller hlvr_weaponswitch_controller_model hlvr_weaponswitch_debug_selection hlvr_weaponswitch_depth_gap hlvr_weaponswitch_fixed_dist hlvr_weaponswitch_follow_position_speed hlvr_weaponswitch_follow_rotation_speed hlvr_weaponswitch_hmd_hand_height_blend hlvr_weaponswitch_menu_mode hlvr_weaponswitch_orientation hlvr_weaponswitch_selection_dist hlvr_weaponswitch_selection_hide_sec hlvr_weaponswitch_stayopen hlvr_weaponswitch_weapon_zpos hlvr_window_trigger_debug hlvr_workshop_sort hlvr_wristhud
```
- `vr_*` names in the DLLs: vr_affordance_left vr_affordance_right vr_align_to_grabline vr_always_teleport_player vr_alyxgun_clip vr_alyxgun_short_clip_grip vr_alyxgun_slide_anim vr_alyxgun_slide_anim_alt vr_alyxgun_slide_fire_single vr_anchor_allow_non_up_floor vr_aoproxy_enable vr_aperture_main vr_author_refpt vr_background_citizen_optimizations vr_backpack_deposit_vertical_dist_from_hmd vr_backpack_distance_from_model vr_backpack_distance_from_model_drop vr_backpack_drop_width_addon vr_backpack_grab_window vr_backpack_insert_window vr_backpack_max_vertical_diff vr_backpack_max_width vr_backpack_min_vertical_diff vr_backpack_min_width vr_barnacle_tp_interrupt vr_carry_type vr_chaperone_enable vr_chaperone_fade_dist vr_chaperone_hardbounds_disabled vr_chaperone_max_x vr_chaperone_max_y vr_chaperone_max_z vr_chaperone_min_x vr_chaperone_min_y vr_chaperone_min_z vr_character_level_placeholder vr_combine_interface vr_commentaryhud_offset vr_commentaryhud_rotation vr_console_merged_rack_anim vr_continuous_aircontrol_scale vr_continuous_approach_dampen_speed vr_continuous_approach_up_speed vr_continuous_cached_ladderlist vr_continuous_dampen_enable vr_continuous_dampen_height vr_continuous_dampen_rate_max vr_continuous_dampen_rate_min vr_continuous_dampen_rate_type vr_continuous_directly_debug vr_continuous_directly_mantle_debug vr_continuous_directly_mantle_noslide vr_continuous_drop_xyspeed_max vr_continuous_drop_xyspeed_min vr_continuous_head_dampen_enable vr_continuous_input_debug vr_continuous_mantle_bump_dist vr_continuous_pitch_adjust vr_continuous_show_stuck_props vr_continuous_stuck_delta vr_continuous_unsticky_enable vr_controller_energy vr_controller_forward_point vr_controller_gg_hold vr_controller_grabbity_gun_forward_pull vr_controller_held_left vr_controller_held_right vr_controller_hint_create vr_controller_hold vr_controller_root vr_controller_root_left vr_controller_root_right vr_controller_type vr_controller_use vr_createhmdavatar vr_crowbar_angularjointfreq vr_crowbar_debug vr_crowbar_do_teleport vr_crowbar_impact_large vr_crowbar_linearjointfreq vr_crowbar_maxforce vr_crowbar_maxtorque vr_crowbar_min_position_iterations vr_crowbar_min_velocity_iterations vr_crowbar_minimum_haptic_fire_repeat_time vr_crowbar_prying_haptic_deadzone vr_crowbar_prying_repeat_rate_high_tension vr_crowbar_prying_repeat_rate_low_tension vr_crowbar_renderphysicsonly vr_debug_actions vr_debug_overlay vr_debug_panel_manipulation vr_debug_velocity vr_depth_prepass vr_disable_skeletal vr_disable_view_override vr_door_allow_gravity_pull vr_door_handle_interact_hold_distance vr_door_handle_interact_start_distance vr_door_latch_release_delay vr_door_latch_suppress_range vr_door_lerp_on_unlatch vr_door_lighting_debug vr_door_mass vr_door_max_damage_force vr_door_noise_event_speed vr_draw_hand vr_enable_cached_lights vr_enable_fake_vr vr_enable_fake_vr_test vr_enable_interactio_debug vr_energygun_ammo_per_clip vr_energygun_ammo_per_large_clip vr_energygun_bottom_grip_disengage vr_energygun_bottom_grip_max_dist vr_energygun_bottom_grip_min_dist vr_energygun_bulletcount_anim_rate vr_energygun_burstdmg vr_energygun_burstfire_rof vr_energygun_chamber_light_angle vr_energygun_chamber_light_blink_rate vr_energygun_chamber_light_brightness vr_energygun_chamber_light_color vr_energygun_chamber_light_nearz vr_energygun_chamber_light_offset vr_energygun_chamber_light_range vr_energygun_chamber_light_upgrade_angle vr_energygun_clip_grab_dist vr_energygun_dmg vr_energygun_grenade_modules_enabled vr_energygun_handcannon_dmg vr_energygun_handcannon_force_scale vr_energygun_handcannon_pellet_count vr_energygun_handcannon_spread vr_energygun_hopper_size vr_energygun_laser_interact_max_dist vr_energygun_laser_interact_min_dist vr_energygun_laser_offtime vr_energygun_laserrange vr_energygun_max_shell_dist vr_energygun_min_shell_dist vr_energygun_rof vr_energygun_slide_interact_max_dist vr_energygun_slide_interact_min_dist vr_energygun_weapon_modules_enabled vr_environment_interaction_rate vr_error_glove_enabled vr_error_glove_full_opaque_distance vr_error_glove_interact_full_opaque_distance vr_error_glove_interact_start_fadein_distance vr_error_glove_start_fadein_distance vr_fakebind_force_threshold vr_fakebind_hand0_grip_press vr_fakebind_hand0_grip_release vr_fakebind_hand0_gripanalog_press vr_fakebind_hand0_gripanalog_release vr_fakebind_hand0_menu_dn vr_fakebind_hand0_menu_up vr_fakebind_hand0_pad_down_press vr_fakebind_hand0_pad_down_release vr_fakebind_hand0_pad_left_press vr_fakebind_hand0_pad_left_release vr_fakebind_hand0_pad_press vr_fakebind_hand0_pad_release vr_fakebind_hand0_pad_right_press vr_fakebind_hand0_pad_right_release vr_fakebind_hand0_pad_touch_press vr_fakebind_hand0_pad_up_press vr_fakebind_hand0_pad_up_release vr_fakebind_hand0_touch_pad_release vr_fakebind_hand0_trigger_press vr_fakebind_hand0_trigger_release vr_fakebind_hand1_grip_press vr_fakebind_hand1_grip_release vr_fakebind_hand1_gripanalog_press vr_fakebind_hand1_gripanalog_release vr_fakebind_hand1_menu_dn vr_fakebind_hand1_menu_up vr_fakebind_hand1_pad_down_press vr_fakebind_hand1_pad_down_release vr_fakebind_hand1_pad_left_press vr_fakebind_hand1_pad_left_release vr_fakebind_hand1_pad_press vr_fakebind_hand1_pad_release vr_fakebind_hand1_pad_right_press vr_fakebind_hand1_pad_right_release vr_fakebind_hand1_pad_up_press vr_fakebind_hand1_pad_up_release vr_fakebind_hand1_touch_pad_press vr_fakebind_hand1_touch_pad_release vr_fakebind_hand1_trigger_press vr_fakebind_hand1_trigger_release vr_fakebind_quadrant_threshold vr_fakebind_spew_pad vr_fakebind_trigger_threshold vr_fakehands_hand_forward_left vr_fakehands_hand_forward_right vr_fakehands_hand_seperation vr_fakehands_hand_vertical_left vr_fakehands_hand_vertical_right vr_fakehands_rotate_x_left vr_fakehands_rotate_x_right vr_fakehands_rotate_y_left vr_fakehands_rotate_y_right vr_fakehands_rotate_z_left vr_fakehands_rotate_z_right vr_fakemove_mlook_speed vr_fakemove_speed vr_fakevr_lockhands vr_fast_hologram vr_flashlight_bounce_half_range vr_flashlight_bounce_intensity vr_flashlight_bounce_range vr_flashlight_forward_offset vr_flashlight_fov vr_flashlight_spot_intensity vr_flashlight_spot_near_clip_plane vr_flashlight_spot_range vr_flip_shotgun_offhand_pickup vr_fog_delay_update vr_fog_megastrong_fog vr_freemove_ahead_incremental_enable vr_freemove_avoid_moving_physics vr_freemove_hand_filter vr_freemove_input_type vr_freemove_lookahead_debug vr_freemove_show_jump vr_freemove_show_redirects vr_freemove_slide_debug vr_freemove_speed_control vr_freemove_steep_debug vr_freemove_yaw_clamp vr_game_menu_bg_depthsortbias vr_game_menu_bg_zoffset vr_game_menu_disable_transition_time vr_game_menu_distance vr_game_menu_doubletap_window vr_game_menu_dpi vr_game_menu_fg_depthsortbias vr_game_menu_height vr_game_menu_height_frac vr_game_menu_interact_dist vr_game_menu_sibling_bg_depthsortbias vr_game_menu_sibling_fg_depthsortbias vr_game_menu_width vr_game_message_dpi vr_game_message_height vr_game_message_width vr_general_screen_fade_disable vr_gg_activate_time vr_gg_deactivate_time vr_gg_draw_target_box vr_gg_fov_center_vert_offset vr_gg_fov_debug vr_gg_fov_max_for_target vr_gg_fov_max_vert_for_target vr_gg_gesture_pull vr_gg_heavy_drag_damp_ang_scale vr_gg_heavy_drag_damp_speed_scale vr_gg_heavy_drag_max_angular vr_gg_heavy_drag_max_speed vr_gg_hover_upgrade vr_gg_launch_gesture vr_gg_launch_speed vr_gg_levitate vr_gg_levitate_damp_ang_scale vr_gg_levitate_damp_factor vr_gg_levitate_damp_speed_scale vr_gg_levitate_max_angular vr_gg_levitate_max_speed vr_gg_levitate_maxdist vr_gg_levitate_maxpull vr_gg_levitate_throwvel_max vr_gg_levitate_throwvel_min vr_gg_levitate_throwvel_threshold_max vr_gg_levitate_throwvel_threshold_min vr_gg_levitate_travel_time vr_gg_lock_release_delay vr_gg_lockon vr_gg_max_ragdoll_carry_mass vr_gg_max_ragdoll_carry_mass_large vr_gg_pull_gesture_speed vr_gg_ragdoll_large_body_mass_override vr_gg_target_change_time vr_gg_target_select_time vr_gg_taser_ability vr_gg_taser_gesture_speed vr_gg_taser_radius vr_gg_taser_range vr_gg_taser_recharge_time vr_gg_taser_stun_duration vr_gg_throw_sound_speed vr_gg_throw_speed_peak vr_glove_bonemerge vr_grabittyglove_light_fov vr_grenade_arm_anim vr_grenade_arm_idle vr_grenade_blastforce vr_grenade_detonate_timer vr_grenade_launch_force vr_hack_cont_postx vr_hack_cont_posty vr_hack_cont_postz vr_hack_cont_prex vr_hack_cont_prey vr_hack_cont_prez vr_hack_cont_rotx vr_hack_cont_roty vr_hack_cont_rotz vr_hacking_affirmation_speech_chance vr_hacking_autocomplete vr_hacking_core_move_haptic_distance_max vr_hacking_core_move_haptic_distance_min vr_hacking_core_move_haptic_strength_max vr_hacking_core_move_haptic_strength_min vr_hacking_core_move_passive_haptic_interval vr_hacking_core_move_passive_haptic_strength vr_hacking_core_search_core_count vr_hacking_core_search_core_move_haptic_distance_max vr_hacking_core_search_core_move_haptic_distance_min vr_hacking_core_search_core_move_haptic_strength_max vr_hacking_core_search_core_move_haptic_strength_min vr_hacking_core_search_core_radius vr_hacking_core_search_enemy_count vr_hacking_core_search_enemy_move_speed_max vr_hacking_core_search_enemy_move_speed_min vr_hacking_core_search_enemy_radius vr_hacking_core_search_outer_point_count vr_hacking_core_search_outer_point_radius vr_hacking_core_search_passive_haptic_interval vr_hacking_core_search_passive_haptic_strength vr_hacking_core_search_puzzle_radius vr_hacking_core_search_restrict_outer_points_to_core vr_hacking_core_search_rolloff_haptic_strength vr_hacking_core_search_rollover_haptic_strength vr_hacking_core_search_solution_radius_max vr_hacking_core_search_solution_radius_min vr_hacking_debug_draw vr_hacking_debug_intro_lookat vr_hacking_difficulty_log vr_hacking_difficulty_override vr_hacking_fast_completion_time vr_hacking_generate_puzzle vr_hacking_globe_rotate_haptic_angle_max vr_hacking_globe_rotate_haptic_angle_min vr_hacking_globe_rotate_haptic_strength_max vr_hacking_globe_rotate_haptic_strength_min vr_hacking_hack_finished_display_time vr_hacking_hand_hint_offset vr_hacking_hand_hint_show_time_first vr_hacking_hand_hint_show_time_repeat vr_hacking_max_player_distance vr_hacking_max_plug_distance vr_hacking_multitool_hint_show_time_first vr_hacking_multitool_hint_show_time_repeat vr_hacking_plug_puzzle_spawn_debug vr_hacking_plug_puzzle_spawn_forward_offset vr_hacking_plug_puzzle_spawn_up_offset vr_hacking_point_drag_beam_safe_distance vr_hacking_point_drag_circle_active_radius vr_hacking_point_drag_circle_count vr_hacking_point_drag_circle_inactive_radius vr_hacking_point_drag_circle_passed_haptic_strength vr_hacking_point_drag_core_radius vr_hacking_point_drag_enemy_first_segment_time vr_hacking_point_drag_interact_distance vr_hacking_point_drag_move_haptic_distance_max vr_hacking_point_drag_move_haptic_distance_min vr_hacking_point_drag_move_haptic_strength_max vr_hacking_point_drag_move_haptic_strength_min vr_hacking_point_drag_move_passive_haptic_interval vr_hacking_point_drag_move_passive_haptic_strength vr_hacking_point_drag_num_nodes_max vr_hacking_point_drag_num_nodes_min vr_hacking_point_drag_path_particle_distance vr_hacking_point_drag_point_grab_distance vr_hacking_point_drag_point_hover_haptic_interval vr_hacking_point_drag_point_hover_haptic_strength vr_hacking_point_drag_point_rolloff_haptic_strength vr_hacking_point_drag_point_rollover_haptic_strength vr_hacking_point_drag_spline_num_segments vr_hacking_point_drag_spline_tangent_distance vr_hacking_point_drag_start_dead_zone vr_hacking_point_match_disc_rotate_speed vr_hacking_point_match_globe_haptic_angle_max vr_hacking_point_match_globe_haptic_angle_min vr_hacking_point_match_globe_haptic_strength_max vr_hacking_point_match_globe_haptic_strength_min vr_hacking_point_match_holohand_offset_x vr_hacking_point_match_holohand_offset_y vr_hacking_point_match_line_move_haptic_distance_max vr_hacking_point_match_line_move_haptic_distance_min vr_hacking_point_match_line_move_haptic_strength_max vr_hacking_point_match_line_move_haptic_strength_min vr_hacking_point_match_matched_haptic_strength vr_hacking_point_match_passive_haptic_interval vr_hacking_point_match_passive_haptic_strength vr_hacking_point_match_point_radius vr_hacking_point_match_point_show_color_time vr_hacking_point_match_puzzle_radius vr_hacking_point_match_rolloff_haptic_strength vr_hacking_point_match_rollover_haptic_strength vr_hacking_point_search_core_hover_haptic_interval vr_hacking_point_search_core_hover_haptic_strength vr_hacking_point_search_core_radius vr_hacking_point_search_core_safe_distance vr_hacking_point_search_inner_distance_from_out_portal_min vr_hacking_point_search_inner_distance_percent_max vr_hacking_point_search_inner_distance_percent_min vr_hacking_point_search_inner_point_in_radius vr_hacking_point_search_inner_point_out_radius vr_hacking_point_search_outer_point_safe_distance vr_hacking_point_search_outer_radius vr_hacking_point_search_portal_distance vr_hacking_point_search_portal_pair_count vr_hacking_point_search_portal_radius vr_hacking_point_search_restrict_inner_points_to_core vr_hacking_point_search_rolloff_haptic_strength vr_hacking_point_search_rollover_haptic_strength vr_hacking_point_search_solution_radius_max vr_hacking_point_search_solution_radius_min vr_hacking_point_search_sphere_angular_damping vr_hacking_reload_difficulty_values vr_hacking_rod_pull_circle_decay_rate_max vr_hacking_rod_pull_circle_decay_rate_min vr_hacking_rod_pull_circle_distance vr_hacking_rod_pull_circle_fail_count vr_hacking_rod_pull_circle_passed_haptic_strength vr_hacking_rod_pull_circle_pie_angle vr_hacking_rod_pull_circle_radius vr_hacking_rod_pull_dead_zone vr_hacking_rod_pull_interact_distance vr_hacking_rod_pull_move_haptic_distance_max vr_hacking_rod_pull_move_haptic_distance_min vr_hacking_rod_pull_move_haptic_strength_max vr_hacking_rod_pull_move_haptic_strength_min vr_hacking_rod_pull_rod_pie_angle vr_hacking_rod_pull_show_axis_debug vr_hacking_rod_pull_start_zone vr_hacking_rod_pull_twist_angle_scale vr_hacking_rod_pull_twist_haptic_angle_max vr_hacking_rod_pull_twist_haptic_angle_min vr_hacking_rod_pull_twist_haptic_strength_max vr_hacking_rod_pull_twist_haptic_strength_min vr_hacking_show_solution vr_hacking_sphere_trace_active_haptic_distance_max vr_hacking_sphere_trace_active_haptic_distance_min vr_hacking_sphere_trace_active_haptic_strength_max vr_hacking_sphere_trace_active_haptic_strength_min vr_hacking_sphere_trace_hack_finished_haptic_strength vr_hacking_sphere_trace_interact_distance vr_hacking_sphere_trace_passive_haptic_interval vr_hacking_sphere_trace_passive_haptic_strength vr_hacking_sphere_trace_point_touching_distance vr_hacking_sphere_trace_retarget_count vr_hacking_sphere_trace_retarget_max_count vr_hacking_sphere_trace_retarget_speed_multiplier vr_hacking_sphere_trace_retarget_time vr_hacking_sphere_trace_rolloff_haptic_strength vr_hacking_sphere_trace_rollover_haptic_strength vr_hacking_sphere_trace_sphere_angular_damping vr_hacking_sphere_trace_sphere_linear_damping vr_hacking_sphere_trace_sphere_radius vr_hacking_sphere_trace_trail_touching_distance vr_hacking_sphere_trace_valid_point_touching_distance vr_hand_bubble_max vr_hand_bubble_min vr_hand_bubble_radius vr_hand_button_debug vr_hand_catch_speed_scalar vr_hand_cloth_collider vr_hand_collide_fingers_debug vr_hand_collision_haptic_time vr_hand_conform_debug vr_hand_conform_fingers_debug vr_hand_conform_fingers_debug_time vr_hand_conform_sample_count vr_hand_conform_sensor_debug vr_hand_conform_sensor_enable vr_hand_conform_sensor_quantize_reset_time vr_hand_conform_sensor_radius vr_hand_conform_sensor_square_quantize_threshold vr_hand_conform_trace_segments vr_hand_debug vr_hand_debugdraw vr_hand_disable_animation vr_hand_disable_item_pickup_events vr_hand_drag_force_drop_time vr_hand_drag_throw_max_vel vr_hand_drag_throw_max_vel_z vr_hand_fingertip_radius vr_hand_force_detach_dist vr_hand_force_drop_max_speed vr_hand_force_sequence vr_hand_glove_respects_physics vr_hand_grab_attachment_horizontal vr_hand_grab_attachment_tilt vr_hand_grab_attachment_vertical vr_hand_invalid_bubble_divergence_max vr_hand_invalid_bubble_divergence_min vr_hand_invalid_bubble_radius_max vr_hand_invalid_bubble_radius_min vr_hand_item_holder_activate_scale_duration vr_hand_item_holder_allowed vr_hand_item_holder_debug vr_hand_item_holder_discard_duration vr_hand_item_holder_enter_radius vr_hand_item_holder_hand_activate_enter_radius vr_hand_item_holder_hand_activate_exit_radius vr_hand_item_holder_hand_pose_weight_threshold vr_hand_item_holder_insert_delay vr_hand_item_holder_insert_duration vr_hand_item_holder_item_activate_enter_radius vr_hand_item_holder_item_activate_exit_radius vr_hand_item_holder_max_alpha vr_hand_item_holder_max_scale vr_hand_item_holder_min_alpha vr_hand_item_holder_min_scale vr_hand_item_holder_move_icon_into_hand vr_hand_item_holder_reflex_clone_fall_duration vr_hand_item_holder_show_bubble_on_pickup vr_hand_item_holder_single_handed_x_offset vr_hand_item_holder_single_handed_y_offset vr_hand_item_holder_single_handed_z_offset vr_hand_item_holder_vive_controller_radius_multiplier vr_hand_knuckles_use_grip vr_hand_left_attachment_rotation vr_hand_left_offset_angles vr_hand_left_offset_origin vr_hand_model vr_hand_model_override vr_hand_origin vr_hand_pickup_door_lerp_duration vr_hand_pickup_lock_to_object vr_hand_pickup_pose_slerp vr_hand_pickup_pose_slerp_duration vr_hand_pickup_show_offset vr_hand_pose_debug vr_hand_pose_refresh_interval vr_hand_pull_acceleration_debug vr_hand_pull_acceleration_max vr_hand_pull_acceleration_shutoff_time vr_hand_pull_acceleration_start_time vr_hand_pull_angle_far vr_hand_pull_angle_far_distance vr_hand_pull_angle_near vr_hand_pull_angle_near_distance vr_hand_pull_catch_vibrate_time vr_hand_pull_cone vr_hand_pull_conelength vr_hand_pull_coneoffset vr_hand_pull_debug vr_hand_pull_detach_cone vr_hand_pull_dynamic_min_gravity_scale vr_hand_pull_dynamic_min_time_of_flight vr_hand_pull_mindist vr_hand_pull_test_segments vr_hand_pull_traveltime_max vr_hand_pull_traveltime_max_distance vr_hand_pull_traveltime_min vr_hand_pull_traveltime_min_distance vr_hand_reduced_carry_mass vr_hand_regrab_time vr_hand_release_impulse_scale vr_hand_right_attachment_offset vr_hand_right_offset_angles vr_hand_right_offset_origin vr_hand_scale vr_hand_skewer vr_hand_skewer_speed vr_hand_speed vr_hand_swap_interaction_dist vr_hand_teleport_if_virtual_arms_cant_reach_hmd vr_hand_teleport_if_virtual_arms_cant_reach_hmd_debug vr_hand_thumbtip_radius vr_hand_use_compression_locally vr_hand_use_debug vr_hand_use_distance vr_hand_use_distance_door_edge vr_hand_use_distance_fast vr_hand_use_door_distance vr_hand_use_sweep_radius vr_hand_use_sweep_radius_large vr_hand_velocity_window vr_hand_verify_debug vr_handinfo_history_ignore_size vr_handinfo_history_size vr_haptic_pulse_light vr_haptic_pulse_medium vr_haptic_pulse_strong vr_haptics_amplitude vr_haptics_debug_fire vr_haptics_debug_log vr_haptics_disable vr_haptics_frequency_max vr_haptics_frequency_min vr_haptics_graph_duration vr_haptics_init_all_effects vr_haptics_list_effects vr_haptics_max_amplitude vr_haptics_max_audio_intensity vr_haptics_min_amplitude vr_haptics_min_input_intensity vr_haptics_min_input_percent vr_haptics_normalize_window_size vr_haptics_parse_length vr_haptics_play_effect vr_haptics_play_effect_number vr_haptics_play_pulse vr_haptics_show_graph vr_haptics_single_frame_frequency vr_haptics_single_pulse_duration_max vr_haptics_single_pulse_duration_min vr_haptics_trigger_haptic_pulse vr_haptics_use_controller_action vr_head_bubble_fade_enable vr_head_bubble_glass_enable vr_head_bubble_max vr_head_bubble_min vr_head_bubble_view_fade_color vr_head_invalid_bubble_embedded_dist vr_head_invalid_bubble_full_occlusion_dist vr_head_invalid_bubble_interpolation vr_head_invalid_bubble_max vr_head_invalid_bubble_max_fade vr_head_invalid_bubble_min vr_head_invalid_bubble_min_fade vr_head_invalid_bubble_movement_tweak_percent vr_head_invalid_bubble_speed_compensation_max vr_head_invalid_bubble_speed_compensation_min vr_head_invalid_clip_effect_z_offset vr_headcrab_runner_attached_dmg_scale vr_headcrab_runner_attached_health vr_headcrab_runner_attached_hit_count vr_headcrab_runner_attached_location_count vr_headcrab_runner_attached_move_time_max vr_headcrab_runner_attached_move_time_min vr_headcrab_runner_entry_offset vr_headcrab_runner_facehug_offset vr_headcrab_runner_flee_cooldown vr_headcrab_runner_hide_dist_max vr_headcrab_runner_hide_dist_min vr_headcrab_runner_player_max_dist_from_zombie vr_headcrab_runner_player_min_dist_from_zombie vr_headcrab_runner_smokebomb_dist_min vr_headcrab_runner_spit_offset vr_headcrab_runner_unragdoll_timeout vr_held_object_color_ghost vr_held_object_color_undroppable vr_held_object_use_particle_glow vr_hidden_pixels_use_depth vr_hide_viewmodel vr_hip_left vr_hip_right vr_hmd_brightness_adaptation_rate vr_hmd_brightness_debug vr_hmd_brightness_enable vr_hmd_brightness_force vr_hmd_brightness_force_brightness_level vr_hmd_brightness_force_level vr_hmd_helmet_no_rotate_model vr_hmd_helmet_pitch_model vr_hmd_helmet_roll_model vr_hmd_helmet_roll_pitch_model vr_hmd_helmet_yaw_model vr_hmd_helmet_yaw_pitch_model vr_hmd_helmet_yaw_roll_model vr_hmd_helmet_yaw_roll_pitch_model vr_hmd_positions_debug vr_hmd_tracking_passthrough vr_hold_angular_stiffness_decay vr_hold_dynamic_joint_max_separation vr_hold_linear_stiffness_decay vr_hold_max_stiffness_decay_delta vr_hold_ragdoll_large_biped_counter_spring_freq vr_hold_ragdoll_large_biped_grab_ang_freq vr_hold_ragdoll_large_biped_grab_linear_freq vr_hold_ragdoll_large_biped_grab_strength vr_hold_ragdoll_large_counter_spring_freq vr_hold_ragdoll_large_grab_ang_freq vr_hold_ragdoll_large_grab_linear_freq vr_hold_ragdoll_large_grab_strength vr_hold_ragdoll_large_grab_torque vr_hud_dist vr_interact_clip vr_interaction_anglediff vr_interaction_debug vr_interaction_deltaspeed vr_interaction_dist_break vr_interaction_dist_search vr_interaction_dist_start vr_lesson_highlight_override_enabled vr_lesson_highlight_override_pos_x vr_lesson_highlight_override_pos_y vr_lesson_highlight_override_pos_z vr_main_menu_attention_force_on vr_main_menu_attention_window_height vr_main_menu_attention_window_modal_x vr_main_menu_attention_window_modal_y vr_main_menu_attention_window_modal_z vr_main_menu_attention_window_width vr_main_menu_carousel_debug vr_main_menu_carousel_dpi vr_main_menu_carousel_forward_offset vr_main_menu_carousel_height_offset vr_main_menu_carousel_interact_dist vr_main_menu_carousel_max_horizontal_distancesq vr_main_menu_carousel_max_main_menu_x_dist_inner vr_main_menu_carousel_max_main_menu_x_dist_max vr_main_menu_carousel_max_main_menu_x_dist_outer vr_main_menu_carousel_max_main_menu_z_dist_inner vr_main_menu_carousel_max_main_menu_z_dist_max vr_main_menu_carousel_max_main_menu_z_dist_outer vr_main_menu_carousel_max_main_menu_z_floor vr_main_menu_carousel_max_vertical_distance vr_main_menu_carousel_transition_time vr_main_menu_class_update_debug vr_main_menu_days_only_display vr_main_menu_debug_save_state vr_main_menu_disable_gridnodes vr_main_menu_disable_mappreview vr_main_menu_dpi vr_main_menu_grid_playrate vr_main_menu_grid_z vr_main_menu_height vr_main_menu_horizontal_offset vr_main_menu_interact_dist vr_main_menu_map_scale vr_main_menu_modal_anim_dist vr_main_menu_modal_anim_time vr_main_menu_modal_bg_depthsortbias vr_main_menu_modal_fg_depthsortbias vr_main_menu_modal_height vr_main_menu_modal_width vr_main_menu_post_grid_delay vr_main_menu_scroll_scale vr_main_menu_scroll_touchpad_scale vr_main_menu_to_player_distance vr_main_menu_unlock_all_chapters vr_main_menu_width vr_manhack_deploy_velocity_threshold vr_manhack_punch_mult vr_manhack_punch_speed vr_min_chaperonearea_radius vr_movement_type vr_movetype_set vr_multitool_hmd_targeting_mode vr_object_detach_gesture_speed vr_palm vr_panel_view_focus_max_distance vr_peephole_debug vr_peephole_debug_duration vr_perf_mode_override2 vr_photo_mode_camera_grab_radius vr_photo_mode_camera_offset vr_photo_mode_frame_forward_offset vr_photo_mode_frame_side_offset vr_photo_mode_hover_haptic_interval vr_photo_mode_hover_haptic_strength vr_photo_mode_move_haptic_distance_max vr_photo_mode_move_haptic_distance_min vr_photo_mode_move_haptic_strength_max vr_photo_mode_move_haptic_strength_min vr_photo_mode_move_passive_haptic_interval vr_photo_mode_move_passive_haptic_strength vr_photo_mode_panel_dpi vr_photo_mode_panel_forward_offset vr_photo_mode_panel_height vr_photo_mode_panel_interact_dist vr_photo_mode_panel_side_offset vr_photo_mode_panel_width vr_pickup_ignore_mass_and_size vr_pickup_maxmass vr_pickup_maxmass_onehanded_rigid vr_pickup_maxmass_onehanded_soft vr_pickup_maxmass_twohanded_drag vr_pickup_maxmass_twohanded_drag_planar vr_pickup_maxmass_twohanded_pickup vr_pickup_maxsize vr_pickup_maxsize_onehanded_rigid vr_pickup_maxsize_onehanded_soft vr_pickup_show_carry_types vr_player_continuous vr_player_grenade_fuse_time vr_player_grenade_grabbity_arm_immunity_time vr_player_movement vr_pose_map_always_refresh vr_pose_map_debug vr_pose_map_origin_offset vr_pose_map_trace_increments vr_pose_map_trace_offset vr_props_debris vr_props_interactive_debris vr_proto_overlay vr_puck0_fake_offset vr_puck1_fake_offset vr_puck_hand_interaction_dist vr_quick_turn_continuous_enable vr_quick_turn_continuous_speed vr_rangefinder vr_rapidfire_ammo_per_capsule vr_rapidfire_bottom_grip_disengage_distance vr_rapidfire_bottom_grip_max_distance vr_rapidfire_bottom_grip_min_distance vr_rapidfire_bottom_grip_recoil_reduction vr_rapidfire_bottom_grip_spread_reduction vr_rapidfire_bullet_spread_bias vr_rapidfire_bullet_spread_decay_duration vr_rapidfire_bullet_spread_max vr_rapidfire_bullet_spread_min vr_rapidfire_bullet_spread_per_shot vr_rapidfire_chamber_light_angle vr_rapidfire_chamber_light_brightness vr_rapidfire_chamber_light_color_1 vr_rapidfire_chamber_light_color_2 vr_rapidfire_chamber_light_debug vr_rapidfire_chamber_light_frequency vr_rapidfire_chamber_light_nearz vr_rapidfire_chamber_light_range vr_rapidfire_chamber_light_turn_on_time vr_rapidfire_debug_level vr_rapidfire_dmg vr_rapidfire_energy_ball_auto_aim_threshold_dot vr_rapidfire_energy_ball_auto_aim_time vr_rapidfire_energy_ball_bounce_min_time vr_rapidfire_energy_ball_cost vr_rapidfire_energy_ball_debug vr_rapidfire_energy_ball_dissolve_float_linear_dampening vr_rapidfire_energy_ball_dissolve_float_rotation_dampening vr_rapidfire_energy_ball_dissolve_float_xy_scale vr_rapidfire_energy_ball_dissolve_float_z_add vr_rapidfire_energy_ball_dissolve_float_z_scale vr_rapidfire_energy_ball_dissolve_time_fade vr_rapidfire_energy_ball_dissolve_time_kill vr_rapidfire_energy_ball_lerp_amount vr_rapidfire_energy_ball_lerp_time vr_rapidfire_energy_ball_mass vr_rapidfire_energy_ball_max_speed vr_rapidfire_energy_ball_min_dist_to_hand vr_rapidfire_energy_ball_min_lifetime vr_rapidfire_energy_ball_min_speed vr_rapidfire_energy_ball_search_radius vr_rapidfire_energy_ball_total_lifetime vr_rapidfire_exploding_bullet_cost vr_rapidfire_exploding_bullet_dmg vr_rapidfire_exploding_bullet_max_linkage_count vr_rapidfire_exploding_bullet_speed vr_rapidfire_exploding_bullet_spread_per_shot vr_rapidfire_exploding_bullets_rof vr_rapidfire_exploding_bullets_show_toggle_icon vr_rapidfire_exploding_bullets_trigger_delay_time vr_rapidfire_exploding_cluster_allow_on_npcs vr_rapidfire_exploding_cluster_bullet_count_large vr_rapidfire_exploding_cluster_bullet_count_medium vr_rapidfire_exploding_cluster_bullet_count_single vr_rapidfire_exploding_cluster_bullet_count_small vr_rapidfire_exploding_cluster_damage vr_rapidfire_exploding_cluster_damage_large vr_rapidfire_exploding_cluster_damage_medium vr_rapidfire_exploding_cluster_damage_radius vr_rapidfire_exploding_cluster_damage_radius_large vr_rapidfire_exploding_cluster_damage_radius_medium vr_rapidfire_exploding_cluster_damage_radius_single vr_rapidfire_exploding_cluster_damage_radius_small vr_rapidfire_exploding_cluster_damage_single vr_rapidfire_exploding_cluster_damage_small vr_rapidfire_exploding_cluster_explosion_delay_interval vr_rapidfire_exploding_cluster_explosion_delay_min vr_rapidfire_exploding_cluster_explosion_delay_start vr_rapidfire_exploding_cluster_life_time vr_rapidfire_exploding_cluster_linkage_distance vr_rapidfire_exploding_cluster_stop_moving_count vr_rapidfire_hinge_debug vr_rapidfire_hinge_friction vr_rapidfire_hinge_max_angle vr_rapidfire_hinge_min_angle vr_rapidfire_projectile_bullet_life_time vr_rapidfire_projectile_bullet_max_scale vr_rapidfire_projectile_bullet_max_scale_distance vr_rapidfire_projectile_bullet_min_scale vr_rapidfire_projectile_bullet_min_scale_distance vr_rapidfire_projectile_bullet_speed vr_rapidfire_projectile_bullet_stopped_time vr_rapidfire_projectile_bullets_debug vr_rapidfire_projectile_bullets_log vr_rapidfire_recoil_bias vr_rapidfire_recoil_decay vr_rapidfire_recoil_max vr_rapidfire_recoil_per_shot vr_rapidfire_reload_capsule_eject_speed vr_rapidfire_reload_clip_eject_speed vr_rapidfire_reload_dissolve_attached_clip vr_rapidfire_reload_dist_chambered_capsule vr_rapidfire_reload_dist_extended_magazine vr_rapidfire_reload_dot vr_rapidfire_reload_fast_action vr_rapidfire_reload_hold_empty_clip vr_rapidfire_rof vr_rapidfire_tag_dart_cost vr_rapidfire_tag_dart_damage vr_rapidfire_tag_dart_debug vr_rapidfire_tag_dart_explosion_radius vr_rapidfire_tag_dart_life_time vr_rapidfire_tag_dart_mass vr_rapidfire_tag_dart_radius vr_rapidfire_tag_dart_speed vr_rapidfire_tag_dart_test vr_rapidfire_tag_dart_timeout vr_rapidfire_tag_marker_npc_life_time vr_rapidfire_tag_marker_world_life_time vr_rapidfire_targeting_bullet_dir_lerp_time vr_rapidfire_targeting_bullet_life_time vr_rapidfire_targeting_bullet_max_speed vr_rapidfire_targeting_bullet_min_speed vr_rapidfire_targeting_bullet_npc_preference vr_rapidfire_targeting_bullet_offset_radius vr_rapidfire_targeting_bullet_speed_lerp_time vr_rapidfire_targeting_bullet_spread vr_rapidfire_upgrade_bullets_per_second vr_rapidfire_upgrade_cable_highlight_time vr_rapidfire_upgrade_charge_haptic_max vr_rapidfire_upgrade_charge_haptic_min vr_rapidfire_upgrade_icon_display_time vr_rapidfire_use_projectile_bullets vr_reflex_sight_dampening vr_reflex_sight_dampening_range vr_rollergrenade_damage vr_rollergrenade_lifetime vr_rollergrenade_radius vr_rollergrenade_stun_duration vr_screenshake_scale vr_shadow_level_placeholder vr_shake_gesture_speed vr_shotgun_bottom_grip_disengage_distance vr_shotgun_bottom_grip_max_distance vr_shotgun_bottom_grip_min_distance vr_shotgun_chamber_light_angle vr_shotgun_chamber_light_blink_rate vr_shotgun_chamber_light_brightness vr_shotgun_chamber_light_color vr_shotgun_chamber_light_nearz vr_shotgun_chamber_light_offset vr_shotgun_chamber_light_range vr_shotgun_debug_spew vr_shotgun_grenade_attach_distsqr vr_shotgun_grenade_lerp_ang vr_shotgun_hinge_debug vr_shotgun_hinge_disable vr_shotgun_hinge_friction_max vr_shotgun_hinge_friction_min vr_shotgun_hinge_max_angle vr_shotgun_hinge_min_angle vr_shotgun_hinge_min_close_speed vr_shotgun_hinge_motor_velocity vr_shotgun_itemeater_door_speed vr_shotgun_itemeater_lerp_pos vr_shotgun_quickfire_rof vr_shotgun_reloader_idle vr_shotgun_rof vr_shotgun_slide_force_light vr_shotgun_speedloader_autoload_accel vr_shotgun_speedloader_autoload_time vr_shotgun_speedloader_interact_dist vr_shotgun_speedloader_lerp_ang vr_shotgun_speedloader_lerp_pos vr_shotgun_speedloader_spew vr_shotgun_speedloader_throw_dist vr_single_controller vr_single_light_fast_path_sun_cascade_0_texels_per_world vr_single_light_fast_path_sun_cascade_1_texels_per_world vr_slingshot_activation_complete_distance vr_slingshot_activation_start_distance vr_slingshot_allowed vr_slingshot_max_launch_speed vr_slingshot_max_pullback_distance vr_slingshot_max_strength_distance vr_slingshot_min_launch_speed vr_spawn_at_player_start vr_spectator_remove_roll vr_spectator_remove_roll_halflife vr_spectator_roll vr_stealth_decay vr_stealth_idle_decay vr_stealth_idle_spot_time_max vr_stealth_idle_spot_time_min vr_stealth_spot_dist_max vr_stealth_spot_dist_min vr_stealth_spot_time_max vr_stealth_spot_time_min vr_stealth_teleport_forcepeek_time vr_stencil_hidden_pixels vr_stun_grenade_rapidfire_detonate_timer vr_stun_grenade_rapidfire_radius vr_stun_grenade_rapidfire_stun_duration vr_teleport_action_ladder_continuous_time vr_teleport_action_ladder_time vr_teleport_action_window_time vr_teleport_arc2_enable vr_teleport_arc_dont_split_distance vr_teleport_arc_downward_increment vr_teleport_arc_downward_increment_scalar vr_teleport_arc_draw_debug vr_teleport_arc_end_debug vr_teleport_arc_forward_increment vr_teleport_arc_hand_filter vr_teleport_arc_hand_filter_ang vr_teleport_arc_hand_filter_dist vr_teleport_arc_jump_offset vr_teleport_arc_magnet_radius vr_teleport_arc_max_pitch vr_teleport_arc_pitch_offset vr_teleport_blend_interrupt_path vr_teleport_blend_speed_enable vr_teleport_blend_speed_ludicrous vr_teleport_blend_speed_max vr_teleport_blend_speed_min vr_teleport_blend_speed_rate vr_teleport_button_debug vr_teleport_cached_ladderlist vr_teleport_clip_fade_distance_max vr_teleport_clip_fade_enable vr_teleport_controller_fadein vr_teleport_debug vr_teleport_delay_time vr_teleport_dev_scale vr_teleport_feet_distance vr_teleport_feet_elevation vr_teleport_feet_fixed_lightness vr_teleport_feet_pointyoutiness vr_teleport_feet_rotation vr_teleport_feet_skipcount_run vr_teleport_feet_skipcount_walk vr_teleport_feet_step_speed vr_teleport_headsweep_debug vr_teleport_headsweep_enable vr_teleport_icon_forward vr_teleport_in_solid_debug vr_teleport_in_solid_reset vr_teleport_jump_bounds_scale vr_teleport_lastvalidspot_distance_debug vr_teleport_lastvalidspot_distance_enable vr_teleport_lastvalidspot_distance_sqr vr_teleport_lerp vr_teleport_max_elevation_blend vr_teleport_path_autovis_dist_sqr vr_teleport_path_backoff_distance vr_teleport_path_corner_enable vr_teleport_path_debug vr_teleport_path_end_step_height vr_teleport_path_head_height_debug vr_teleport_path_hmd_separation_distance vr_teleport_path_mantle_percentage vr_teleport_path_no_feet_radius vr_teleport_path_sample_scalar vr_teleport_path_show_flipped vr_teleport_path_show_fraction vr_teleport_path_show_jump vr_teleport_path_show_valid_end vr_teleport_path_show_vistest vr_teleport_path_too_high_remove_distance vr_teleport_primaryhand_yaw_adjust vr_teleport_quick_back_debug vr_teleport_quick_back_distance vr_teleport_quick_turn_angle vr_teleport_quick_turn_enable vr_teleport_shift_debug vr_teleport_shift_debug_log vr_teleport_shift_debug_log_show vr_teleport_shift_ladder_velocity vr_teleport_shift_velocity vr_teleport_show_navignore_solvers vr_teleport_slope_sample_debug vr_teleport_slope_sample_distance vr_teleport_spamhint vr_teleport_suppress_delta_pose vr_teleport_unstuck_debug vr_teleport_viewsmooth vr_teleport_viewsmooth_force_duration vr_teleport_viewsmooth_velocity vr_temporary_platform vr_test_head_fade vr_text_handattach_offset vr_text_hmdattach_offset vr_throw_ang_scale vr_throw_calculation_debug vr_throw_client_debug vr_throw_velocity_scale vr_throw_velocity_scale_debug vr_throw_velocity_type vr_throw_wmr_velocity_scale vr_tip_attachment vr_toggle_teleport_clip vr_track_lost_hand_bug_debug vr_tracked_object_client_can_be_authoritative_for_transform vr_tracked_object_positions_debug vr_tracked_object_post_projection vr_tracked_objects_solid vr_tripmine_tp_interrupt vr_two_handed_throw_interval vr_ui_message_distance_outer vr_ui_message_distance_stop vr_ui_message_speed vr_ui_message_up_angle vr_use_pucks vr_vort_charged_hands_max_interval vr_vort_charged_hands_min_dist vr_vort_charged_hands_min_interval vr_vort_energy_allow_no_target vr_vort_energy_attack_delay vr_vort_energy_combined_attack vr_vort_energy_cone vr_vort_energy_cone_distance vr_vort_energy_cone_dot_inanimate vr_vort_energy_core_force vr_vort_energy_core_radius vr_vort_energy_core_searchradius vr_vort_energy_ignition_chance vr_vort_energy_ignition_refire vr_vort_energy_knock_speed vr_vort_energy_lock_beam vr_vort_energy_min_one_handed_distance vr_vort_energy_pull vr_vort_energy_pull_cone vr_vort_energy_pull_range vr_vort_energy_speed vr_vrfly_does_noclip vr_weapon_force_dlc_off vr_weapon_reload_state_t vr_world_scale vr_world_scale_change vr_worldui_interact_controller_drawoffset vr_worldui_interact_controller_maxrange vr_worldui_interact_haptic_pulse vr_worldui_interact_touch_panels_activate_distance vr_worldui_interact_touch_panels_dot vr_worldui_interact_touch_panels_enabled vr_worldui_interact_touch_panels_haptic vr_worldui_interact_touch_panels_hover_distance vr_wristhud_disable vr_wristhud_offset vr_wristhud_offset_inside vr_wristhud_rotation vr_wristhud_rotation_inside.
- Engine convars of interest (`[dll:server]`, `[dll:client]`): `sv_cheats` (not searched for behavior), `developer`, `con_enable`, `autosave`, `autosave_fully_async`, `autosavedangerous`, `autosavedangerousissafe`, `cl_display_game_events`, `cl_net_showevents`, `cl_net_showeventlisteners`, `cl_names_debug`.
- Whether any of these need `sv_cheats 1`: **unknown**. Check the convar flags at runtime (`Convars` API) before relying on one.

## 8. Command-line options (`[wiki]` generic Source page; applicability to HLA unverified except where noted)
- `-condebug`: logs console output to `console.log` (Source docs; the mod's Debug log uses this, `[existing]`). `-conclearlog`: clears console.log at start (only with `-condebug`).
- `-console`: opens the developer console even when `con_enable` is 0. `-dev`: enables the `developer` convar (prints debug output to the top-left of the screen; disables background-map loading). `-allowdebug`: loads debug modules in games that disable them (wiki wording; `-nodev` cancels the related behavior).
- `-novid`: skips intro movies. `-tools`: tools mode (not used by the mod). `-game <dir>`: game folder (HLA: hlvr).
- `+sv_lan 1`: LAN flag; `+map <name>`: starts a map; `-nosound`, `-windowed` and similar are the usual Source flags (not checked for HLA).
- `-novr` (mod-specific): read by the mod's `IS_VR` `[existing]`. `-amplan`, `-ampdebug`, `-condebug` are the mod's launch options `[existing]`.
- `GlobalSys:CommandLineCheck(name)`, `CommandLineFloat`, `CommandLineInt`, `CommandLineStr` read these from the script `[wiki]`.

## 9. VConsole and external console
- `[wiki]` (Scripting API): `SendToConsole(string)` sends a client console command; `SendToServerConsole(string)` sends a server command.
- VConsole page was not reached (see section 1). The only other evidence is a third-party library, CS2RemoteConsole, which implements the VConsole2 protocol for CS2 and says CS2 must run in `-tools` mode. **Unverified** for HLA. Do not assume HLA exposes the same TCP socket without checking the game's own console logs.
- The mod's VConsole path is the launcher's own connection (see docs/agent/ARCHITECTURE.md); this file does not change it.

## 10. VR specifics (`[wiki]`, `[alyxlib-docs]`, `[existing]`)
- Player head/hands: `GetHMDAvatar()`, `GetHMDAnchor()` (moves with teleports), `GetVRHand(0|1)` (0 left, 1 right; `[existing]`), `GetHandID()`, `GetLiteralHandType()`, `GetPlayer()`, `GetHandAttachment()` (the gun or tool in the hand), `SetHandAttachment`, `AddHandAttachment`, `RemoveHandAttachmentByHandle`, `AddHandModelOverride(name)`, `FindHandModelOverride`, `RemoveHandModelOverride`, `RemoveAllHandModelOverrides`, `FireHapticPulse(0..2)`, `FireHapticPulsePrecise(microseconds)`, `GetVelocity()` (filtered controller velocity).
- Player input: `IsVRControllerButtonPressed(button)`, `IsDigitalActionOnForHand(literalHand, action)`, `GetAnalogActionPositionForHand(literalHand, action)`, `IsUsePressed()`, `GetVRControllerType()`, `IsVRDashboardShowing()`, `GetPlayArea(0..3)` (four floor points), `AreChaperoneBoundsVisible()`.
- `[alyxlib-docs]`: `IsDigitalActionOnForHand` and similar report input only while the headset is awake; a controller that loses tracking still transmits input.
- `[alyxlib-docs]`: setting the player origin does not work; move the player by moving `HMDAnchor` (`SetAbsOrigin` on the anchor, keeping the relative offset). This is how AlyxLib's `SetAnchorOriginAroundPlayer` does it.
- `[alyxlib-docs]`: Player.Items does not count ammo from `info_hlvr_equip_player` or `hlvr_*resources`. There is no reliable script-side read of total ammo or resin (`GetResin()` is more accurate than `Items.resin`). Upgrade state is per weapon (`HasWeaponUpgrade`) and cannot detect the shotgun Quick Fire upgrade.
- `[alyxlib-docs]`: `Drop()` on an entity fires `item_released`; a scripted drop looks like a real release to the event handler.
- `[alyxlib-docs]`: `item_pickup` and `item_released` are typically accurate but may be estimated or may not fire in some cases.
- `[alyxlib-docs]`: `player_activate`, `novr_player`, `vr_player_ready`: `ListenToPlayerEvent` warns and never fires if the player has already spawned. A listener added after spawn should use the `vr_player_ready` path.
- `[existing]` `grabbity_glove_*` events carry `entindex`; `item_pickup` does not.

## 11. Known quirks and limitations (collected; mostly from `[wiki]` notes and `[alyxlib-docs]`)
1. Only entity scripts are supported per the wiki; map and game-mode scripts are not (`[wiki-lua]`). The mod's global script works in practice `[existing]`.
2. `ConnectOutput` reported not to work in HLA; use `RedirectOutput` (`[wiki]`).
3. `OnTakeDamage` confirmed only for prop_physics and prop_dynamic (`[wiki]`).
4. Enum names (VR controller types, some PATTACH values) are missing from the script environment; use numbers (`[wiki]`).
5. Ammo and resin totals cannot be read reliably from script (`[alyxlib-docs]`).
6. Player origin cannot be set; move HMDAnchor instead (`[alyxlib-docs]`).
7. `player_activate` and VR-ready listeners fire once; late listeners never fire (`[alyxlib-docs]`).
8. Script `Drop()` triggers `item_released` (`[alyxlib-docs]`).
9. Hand input only while the headset is awake (`[alyxlib-docs]`).
10. Several `CBasePlayer` methods exist but are **unverified** in HLA (e.g. `PlayerCounter_*`, `GetAnalogActionPositionForHand`).
11. Lua 5.1 API; avoid 5.2+ features (`[core-vscript]`, inferred).

## 12. Unverified or open items
- Exact event firing in HLA gameplay for every event in section 5. No session has confirmed any of them yet; the mod's events are only exercised in the fake-engine tests.
- Whether `door_open`/`door_close`/`door_unlocked` (core events, with `checkpoint` and `closed`) fire for HLA doors. They are in core.gameevents but unconfirmed.
- Whether `player_teleport_start` fires with `positionX/Y/Z` in HLA (listed in game.gameevents) and whether it could replace the mod's teleport detection. **Unverified.**
- Whether `DumpScriptBindings()` (core vscripts) runs in HLA and prints the full typed API.
- VConsole protocol and `-vconsole` (not found in the DLLs).
- The `hlvr_getall` / `hlvr_setall` behavior and whether they need `sv_cheats`.
- Default values of `hlvr_*` convars (not in the DLL string table; a runtime `Convars:GetStr` or `cl_...` dump is needed).

