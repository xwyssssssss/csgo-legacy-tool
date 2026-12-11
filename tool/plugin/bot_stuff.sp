#pragma semicolon 1

#include <sourcemod>
#include <sdkhooks>
#include <sdktools>
#include <cstrike>
#include <eItems>
#include <smlib/arrays>
#include <smlib/math>
#include <navmesh>
#include <dhooks>
#include <botmimic>
#include <PTaH>
#include <bot_steamids>
#include <kento_rankme/rankme>

enum
{
	DEFIDX_DEAGLE = 1,
	DEFIDX_DUALIES = 2,
	DEFIDX_FIVESEVEN = 3,
	DEFIDX_GLOCK = 4,
	DEFIDX_AK47 = 7,
	DEFIDX_AUG = 8,
	DEFIDX_AWP = 9,
	DEFIDX_FAMAS = 10,
	DEFIDX_G3SG1 = 11,
	DEFIDX_GALIL = 13,
	DEFIDX_M249 = 14,
	DEFIDX_M4A4 = 16,
	DEFIDX_MAC10 = 17,
	DEFIDX_P90 = 19,
	DEFIDX_MP5SD = 23,
	DEFIDX_UMP45 = 24,
	DEFIDX_XM1014 = 25,
	DEFIDX_BIZON = 26,
	DEFIDX_MAG7 = 27,
	DEFIDX_NEGEV = 28,
	DEFIDX_SAWEDOFF = 29,
	DEFIDX_TEC9 = 30,
	DEFIDX_P2000 = 32,
	DEFIDX_MP7 = 33,
	DEFIDX_MP9 = 34,
	DEFIDX_NOVA = 35,
	DEFIDX_P250 = 36,
	DEFIDX_SCAR20 = 38,
	DEFIDX_SG556 = 39,
	DEFIDX_SSG08 = 40,
	DEFIDX_M4A1S = 60,
	DEFIDX_USPS = 61,
	DEFIDX_CZ75 = 63,
	DEFIDX_REVOLVER = 64,
	DEFIDX_FLASH = 43,
	DEFIDX_HE = 44,
	DEFIDX_SMOKE = 45,
	DEFIDX_MOLOTOV = 46,
	DEFIDX_DECOY = 47,
	DEFIDX_INCENDIARY = 48
};

char g_szCrosshairCode[MAXPLAYERS+1][35], g_szPreviousBuy[MAXPLAYERS+1][128];
bool g_bIsBombScenario, g_bIsHostageScenario, g_bFreezetimeEnd, g_bBombPlanted, g_bHalftimeSwitch, g_bIsCompetitive;
bool g_bForceT, g_bForceCT;
bool g_bUseCZ75[MAXPLAYERS+1], g_bUseUSP[MAXPLAYERS+1], g_bUseM4A1S[MAXPLAYERS+1], g_bDontSwitch[MAXPLAYERS+1], g_bDropWeapon[MAXPLAYERS+1], g_bHasGottenDrop[MAXPLAYERS+1], g_bCheapDrop[MAXPLAYERS+1], g_bBuyingCheapDrop[MAXPLAYERS+1];
bool g_bIsProBot[MAXPLAYERS+1], g_bThrowGrenade[MAXPLAYERS+1], g_bUncrouch[MAXPLAYERS+1];
int g_iProfileRank[MAXPLAYERS+1], g_iPlayerColor[MAXPLAYERS+1], g_iTarget[MAXPLAYERS+1], g_iPrevTarget[MAXPLAYERS+1], g_iDoingSmokeNum[MAXPLAYERS+1], g_iActiveWeapon[MAXPLAYERS+1];
int g_iCurrentRound, g_iRoundsPlayed, g_iCTScore, g_iTScore;
bool g_bRestore = false, g_bRestoreApplied = false;
char g_sRestoreSteamID[64];
int g_iRestoreCT = 0, g_iRestoreT = 0, g_iRestoreKills = 0, g_iRestoreDeaths = 0, g_iRestoreMoney = 10000;
int g_iProfileRankOffset, g_iPlayerColorOffset;
int g_iBotTargetSpotOffset, g_iBotNearbyEnemiesOffset, g_iFireWeaponOffset, g_iEnemyVisibleOffset, g_iBotProfileOffset, g_iBotSafeTimeOffset, g_iBotEnemyOffset, g_iBotLookAtSpotStateOffset, g_iBotMoraleOffset, g_iBotTaskOffset, g_iBotDispositionOffset;
float g_fBotOrigin[MAXPLAYERS+1][3], g_fTargetPos[MAXPLAYERS+1][3], g_fNadeTarget[MAXPLAYERS+1][3], g_fNadeSolveTarget[MAXPLAYERS+1][3];
float g_fOriginalNoisePos[MAXPLAYERS+1][3];
float g_fRoundStart, g_fFreezeTimeEnd;
float g_fLookAngleMaxAccel[MAXPLAYERS+1], g_fReactionTime[MAXPLAYERS+1], g_fAggression[MAXPLAYERS+1], g_fShootTimestamp[MAXPLAYERS+1], g_fThrowNadeTimestamp[MAXPLAYERS+1], g_fCrouchTimestamp[MAXPLAYERS+1];
float g_fSniperRetreatCooldown[MAXPLAYERS+1];
float g_fBaseLookAngleMaxAccel[MAXPLAYERS+1], g_fBaseReactionTime[MAXPLAYERS+1], g_fBaseAggression[MAXPLAYERS+1];
int g_iRankPointsApplied = -1;
// 外部程序按玩家段位写入 configs/bot_stuff.cfg 的强度基线（<0 = 该键缺失，调用处用内置弱档兜底）
float g_fCfgProReactionMin = -1.0, g_fCfgProReactionMax = -1.0;
float g_fCfgProAccelMin = -1.0, g_fCfgProAccelMax = -1.0;
float g_fCfgProAggroMin = -1.0, g_fCfgProAggroMax = -1.0;
float g_fCfgTopReaction = -1.0, g_fCfgTopAccel = -1.0, g_fCfgTopAggro = -1.0;
// 精准度削弱（同样由外部程序按段位写入 bot_stuff.cfg）：
//   aim_tolerance = 开火容差（单位，越大 = 准星还没贴上目标就开火，越容易空枪）
//   aim_jitter    = 瞄准抖动幅度（BotCOS/BotSIN 钩子拿不到具体是哪个 bot，故全局生效）
float g_fCfgProAimTol = -1.0, g_fCfgTopAimTol = -1.0, g_fCfgAimJitter = -1.0;
float g_fAimTolerance[MAXPLAYERS+1];      // 每个 bot 的开火容差（单位）
#define BOT_DEFAULT_AIM_TOLERANCE 32.0    // 原版容差（配置缺失时用它）
#define BOT_DEFAULT_AIM_JITTER 0.45       // 原版抖动幅度（配置缺失时用它）
// 按段位削弱的两个「手感」项（同样由外部程序写入 bot_stuff.cfg）：
//   aim_error     = 瞄准点随机偏移半径（单位）：越大，准星离你的身体越远 → 真的会打空
//   stop_quality  = 架枪质量 0~1：0 = 边跑边打（移动中散布极大且不会停车），1 = 瞬间停稳再开枪
//   （高段位用 1，低段位明显低：这是「枪法准度」最有效的一档差距）
float g_fCfgProAimError = -1.0, g_fCfgTopAimError = -1.0;
float g_fCfgProStopQuality = -1.0, g_fCfgTopStopQuality = -1.0;
float g_fAimErrorRadius[MAXPLAYERS+1];    // 每个 bot 当前的瞄准偏移半径
float g_fStopQuality[MAXPLAYERS+1];       // 每个 bot 当前的架枪质量
float g_fAimErrOff[MAXPLAYERS+1][3];      // 当前偏移向量（水平 + 垂直）
float g_fAimErrNext[MAXPLAYERS+1];        // 下次重新抖动偏移的时刻
int g_iSeeTarget[MAXPLAYERS+1];           // 当前持续看见的目标（-1 = 没有）
float g_fFirstSeen[MAXPLAYERS+1];         // 第一次看见该目标的时刻（反应时间从这一刻算）
float g_fLastSpeed[MAXPLAYERS+1];         // 上一帧的移动速度（用于「边跑边打」的偏移放大）
// ─── 诊断日志（排查「人机太准」用；configs/bot_stuff.cfg 的 debug_log 开关）───
float g_fCfgDebugLog = -1.0;              // <0 = 未配置 → 关闭
char g_szBotName[MAXPLAYERS+1][64];       // 缓存 bot 名，日志用
float g_fNextDiagLog[MAXPLAYERS+1];       // 每个 bot 的日志节流时刻
int g_iDbgShots[MAXPLAYERS+1];            // 节流窗口内实际开火次数
int g_iDbgBlocks[MAXPLAYERS+1];           // 节流窗口内被拦下的次数
int g_iDbgMiss[MAXPLAYERS+1];             // 节流窗口内因「空枪概率」漏掉的枪数
float g_fMissHoldUntil[MAXPLAYERS+1];     // 「空枪」后强制停火到这个时刻（跳过一整发）
// 瞄准点与「玩家实际身体」的距离（单位）——判定瞄准偏移到底有没有生效的关键指标：
//   这个值很大，说明 bot 确实在瞄一个偏离你身体的位置（偏移生效）；
//   若它接近 0，说明偏移没有作用到实际瞄准上（只是改了个没用的字段）。
float g_fDbgAimOffFromBody[MAXPLAYERS+1];
float g_fDbgOnTarget[MAXPLAYERS+1];       // 最近一次 fOnTarget（1.0 = 完全对准）
float g_fDbgDist[MAXPLAYERS+1];           // 最近一次目标距离
float g_fBombPos[3];
bool g_bNadeResolved[MAXPLAYERS+1];
int g_iNadeSolveDefIndex[MAXPLAYERS+1];
ConVar g_cvGameMode;
ConVar g_cvGameType;
bool g_bIsDeathmatch;
bool g_bIsDangerZone;
ConVar g_cvRecoilScale;
ConVar g_cvMaxRounds;
ConVar g_cvOTMaxRounds;
ConVar g_cvHalftime;
ConVar g_cvCanClinch;
ConVar g_cvFreezeTime;
ConVar g_cvGravity;
ConVar g_cvMolotovDetonateTime;
ConVar g_cvMolotovMaxSlope;
Handle g_hBotMoveTo;
Handle g_hLookupBone;
Handle g_hGetBonePosition;
Handle g_hBotIsVisible;
Handle g_hBotIsHiding;
Handle g_hBotEquipBestWeapon;
Handle g_hBotSetLookAt;
Handle g_hSetCrosshairCode;
Handle g_hSwitchWeaponCall;
Handle g_hIsLineBlockedBySmoke;
Handle g_hBotBendLineOfSight;
Handle g_hBotThrowGrenade;
Handle g_hAddMoney;
Handle g_hOnAudibleEvent;
Handle g_hTryToRetreat;
Address g_pTheBots;
int g_pCurrArea[MAXPLAYERS+1];
int g_iPlayerResourceEntity = -1;
int g_iAliveCountT, g_iAliveCountCT;
int g_iAvgMoneyT, g_iAvgMoneyCT;
float g_fLastNavUpdate[MAXPLAYERS+1][3];
float g_fWeaponPickupCooldown[MAXPLAYERS+1];
float g_fNadeLineupCooldown[MAXPLAYERS+1];

enum struct NadeLineup
{
	float fPos[3];
	float fLook[3];
	int iDefIndex;
	char szReplay[128];
	float fTimestamp;
	int iTeam;
}

ArrayList g_aNades;

static const char g_szTopBotNames[][] =
{
    "sh1ro", "ZywOo", "ropz", "donk", "m0NESY"
};

static char g_szBoneNames[][] =  {
	"neck_0", 
	"pelvis", 
	"spine_0", 
	"spine_1", 
	"spine_2", 
	"spine_3", 
	"clavicle_l",
	"clavicle_r",
	"arm_upper_L", 
	"arm_lower_L", 
	"hand_L", 
	"arm_upper_R", 
	"arm_lower_R", 
	"hand_R", 
	"leg_upper_L",  
	"leg_lower_L", 
	"ankle_L",
	"leg_upper_R", 
	"leg_lower_R",
	"ankle_R"
};

enum RouteType
{
	DEFAULT_ROUTE = 0, 
	FASTEST_ROUTE, 
	SAFEST_ROUTE, 
	RETREAT_ROUTE
}

enum PriorityType
{
	PRIORITY_LOWEST = -1,
	PRIORITY_LOW, 
	PRIORITY_MEDIUM, 
	PRIORITY_HIGH, 
	PRIORITY_UNINTERRUPTABLE
}

enum LookAtSpotState
{
	NOT_LOOKING_AT_SPOT,			///< not currently looking at a point in space
	LOOK_TOWARDS_SPOT,				///< in the process of aiming at m_lookAtSpot
	LOOK_AT_SPOT,					///< looking at m_lookAtSpot
	NUM_LOOK_AT_SPOT_STATES
}

enum GrenadeTossState
{
	NOT_THROWING,				///< not yet throwing
	START_THROW,				///< lining up throw
	THROW_LINED_UP,				///< pause for a moment when on-line
	FINISH_THROW				///< throwing
}

enum TaskType
{
	SEEK_AND_DESTROY,
	PLANT_BOMB,
	FIND_TICKING_BOMB,
	DEFUSE_BOMB,
	GUARD_TICKING_BOMB,
	GUARD_BOMB_DEFUSER,
	GUARD_LOOSE_BOMB,
	GUARD_BOMB_ZONE,
	GUARD_INITIAL_ENCOUNTER,
	ESCAPE_FROM_BOMB,
	HOLD_POSITION,
	FOLLOW,
	VIP_ESCAPE,
	GUARD_VIP_ESCAPE_ZONE,
	COLLECT_HOSTAGES,
	RESCUE_HOSTAGES,
	GUARD_HOSTAGES,
	GUARD_HOSTAGE_RESCUE_ZONE,
	MOVE_TO_LAST_KNOWN_ENEMY_POSITION,
	MOVE_TO_SNIPER_SPOT,
	SNIPING,
	ESCAPE_FROM_FLAMES,
	NUM_TASKS
}

enum DispositionType
{
	ENGAGE_AND_INVESTIGATE,								///< engage enemies on sight and investigate enemy noises
	OPPORTUNITY_FIRE,									///< engage enemies on sight, but only look towards enemy noises, dont investigate
	SELF_DEFENSE,										///< only engage if fired on, or very close to enemy
	IGNORE_ENEMIES,										///< ignore all enemies - useful for ducking around corners, running away, etc
	NUM_DISPOSITIONS
}

enum GamePhase
{
	GAMEPHASE_WARMUP_ROUND,
	GAMEPHASE_PLAYING_STANDARD,	
	GAMEPHASE_PLAYING_FIRST_HALF,
	GAMEPHASE_PLAYING_SECOND_HALF,
	GAMEPHASE_HALFTIME,
	GAMEPHASE_MATCH_ENDED,    
	GAMEPHASE_MAX
}

public Plugin myinfo = 
{
	name = "BOT Improvement", 
	author = "manico", 
	description = "Improves bots and does other things.", 
	version = "1.4.4", 
	url = "http://steamcommunity.com/id/manico001"
};

public void OnPluginStart()
{
    g_cvGameMode = FindConVar("game_mode");
    g_cvGameType = FindConVar("game_type");
    g_cvRecoilScale = FindConVar("weapon_recoil_scale");
    g_cvMaxRounds = FindConVar("mp_maxrounds");
    g_cvOTMaxRounds = FindConVar("mp_overtime_maxrounds");
    g_cvHalftime = FindConVar("mp_halftime");
    g_cvCanClinch = FindConVar("mp_match_can_clinch");
    g_cvFreezeTime = FindConVar("mp_freezetime");
    g_cvGravity = FindConVar("sv_gravity");
    g_cvMolotovDetonateTime = FindConVar("molotov_throw_detonate_time");
    g_cvMolotovMaxSlope = FindConVar("weapon_molotov_maxdetonateslope");
    
    g_bIsCompetitive = (g_cvGameMode.IntValue == 1 && g_cvGameType.IntValue == 0);
    g_bIsDeathmatch = (g_cvGameType.IntValue == 1 && g_cvGameMode.IntValue == 2);
    g_bIsDangerZone = (g_cvGameType.IntValue == 6);
    
    HookEventEx("round_prestart", OnRoundPreStart);
    HookEventEx("round_start", OnRoundStart);
    HookEventEx("round_end", OnRoundEnd);
    HookEventEx("round_freeze_end", OnFreezetimeEnd);
    
    HookEventEx("player_spawn", OnPlayerSpawn);
    HookEventEx("player_death", OnPlayerDeath);
    
    HookEventEx("weapon_zoom", OnWeaponZoom);
    HookEventEx("weapon_fire", OnWeaponFire);

    HookEventEx("bomb_planted", OnBombPlanted);
    HookEventEx("bomb_defused", OnBombDefused);
    HookEventEx("bomb_beginplant", OnBombBeginPlant);
    HookEventEx("player_jump", OnPlayerJump);
    
    LoadSDK();
    LoadDetours();
    
    RegConsoleCmd("team", Command_Team);
    RegConsoleCmd("sm_validate_bots", Command_ValidateBots);
}

public Action Command_Team(int iClient, int iArgs)
{
    if (iArgs < 2)
    {
        PrintToServer("Usage: team <TeamName> <t|ct>");
        return Plugin_Handled;
    }

    char szTeam[32], szSide[8], szPath[PLATFORM_MAX_PATH];
    GetCmdArg(1, szTeam, sizeof(szTeam));
    GetCmdArg(2, szSide, sizeof(szSide));

    if (strcmp(szSide, "ct", false) != 0 && strcmp(szSide, "t", false) != 0)
    {
        PrintToServer("Invalid side: %s (use t or ct)", szSide);
        return Plugin_Handled;
    }

    BuildPath(Path_SM, szPath, sizeof(szPath), "configs/bot_rosters.txt");
    if (!FileExists(szPath))
    {
        PrintToServer("Configuration file not found: %s", szPath);
        return Plugin_Handled;
    }

    KeyValues hKv = new KeyValues("Teams");
    if (!hKv.ImportFromFile(szPath))
    {
        delete hKv;
        PrintToServer("Unable to parse configuration file: %s", szPath);
        return Plugin_Handled;
    }

    if (!hKv.JumpToKey(szTeam))
    {
        delete hKv;
        PrintToServer("Unknown team: %s", szTeam);
        return Plugin_Handled;
    }

    char szPlayers[256], szLogo[64];
    hKv.GetString("players", szPlayers, sizeof(szPlayers));
    hKv.GetString("logo", szLogo, sizeof(szLogo), "");
    delete hKv;

    ServerCommand("bot_kick %s all", szSide);

    char szPlayerNames[5][MAX_NAME_LENGTH];
    int iCount = ExplodeString(szPlayers, ",", szPlayerNames, sizeof(szPlayerNames), sizeof(szPlayerNames[]));

    for (int i = 0; i < iCount; i++)
    {
        TrimString(szPlayerNames[i]);
        if (szPlayerNames[i][0] != '\0')
        {
            ServerCommand("bot_add_%s \"%s\"", szSide, szPlayerNames[i]);
        }
    }

    if (szLogo[0] != '\0')
    {
        int iLogoSlot = strcmp(szSide, "ct", false) == 0 ? 1 : 2;
        ServerCommand("mp_teamlogo_%d %s", iLogoSlot, szLogo);
    }

    return Plugin_Handled;
}

public Action Command_ValidateBots(int iClient, int iArgs)
{
    char szPath[PLATFORM_MAX_PATH];
    BuildPath(Path_SM, szPath, sizeof(szPath), "configs/bot_rosters.txt");
    if (!FileExists(szPath))
    {
        PrintToServer("[Validate] Configuration file not found: %s", szPath);
        return Plugin_Handled;
    }

    KeyValues hKv = new KeyValues("Teams");
    if (!hKv.ImportFromFile(szPath))
    {
        delete hKv;
        PrintToServer("[Validate] Unable to parse configuration file: %s", szPath);
        return Plugin_Handled;
    }

    if (!hKv.GotoFirstSubKey())
    {
        delete hKv;
        PrintToServer("[Validate] No teams found.");
        return Plugin_Handled;
    }

    int iMissing, iTotal;
    do
    {
        char szTeamName[64], szPlayers[256];
        hKv.GetSectionName(szTeamName, sizeof(szTeamName));
        hKv.GetString("players", szPlayers, sizeof(szPlayers));

        char szPlayerNames[5][MAX_NAME_LENGTH];
        int iCount = ExplodeString(szPlayers, ",", szPlayerNames, sizeof(szPlayerNames), sizeof(szPlayerNames[]));

        for (int i = 0; i < iCount; i++)
        {
            TrimString(szPlayerNames[i]);
            if (szPlayerNames[i][0] == '\0')
                continue;

            iTotal++;
            if (!IsNameInBotDatabase(szPlayerNames[i]))
            {
                PrintToServer("[Validate] MISSING: \"%s\" (team: %s) not found in bot_info.json", szPlayerNames[i], szTeamName);
                iMissing++;
            }
        }
    }
    while (hKv.GotoNextKey());

    delete hKv;
    PrintToServer("[Validate] Done. %d/%d players checked, %d missing from bot_info.json.", iTotal, iTotal, iMissing);
    return Plugin_Handled;
}

// 从 configs/bot_stuff.cfg 读取人机强度基线（由外部程序按玩家段位写入）。
// 文件/键缺失时保留 -1，调用处退回内置弱档数值。
void LoadBotStrengthCfg()
{
    char szPath[PLATFORM_MAX_PATH];
    BuildPath(Path_SM, szPath, sizeof(szPath), "configs/bot_stuff.cfg");
    if (!FileExists(szPath))
    {
        PrintToServer("[bot_stuff] 未找到 bot_stuff.cfg，人机强度使用内置弱档兜底值");
        return;
    }

    KeyValues hKv = new KeyValues("BotStuff");
    if (!hKv.ImportFromFile(szPath))
    {
        delete hKv;
        PrintToServer("[bot_stuff] bot_stuff.cfg 解析失败，人机强度使用内置弱档兜底值");
        return;
    }

    float fValue;

    if (hKv.JumpToKey("ProBot"))
    {
        fValue = hKv.GetFloat("reaction_time_min", -1.0);
        if (fValue > 0.0)
            g_fCfgProReactionMin = fValue;

        fValue = hKv.GetFloat("reaction_time_max", -1.0);
        if (fValue > 0.0)
            g_fCfgProReactionMax = fValue;

        fValue = hKv.GetFloat("look_angle_max_accel_min", -1.0);
        if (fValue > 0.0)
            g_fCfgProAccelMin = fValue;

        fValue = hKv.GetFloat("look_angle_max_accel_max", -1.0);
        if (fValue > 0.0)
            g_fCfgProAccelMax = fValue;

        fValue = hKv.GetFloat("aggression_min", -1.0);
        if (fValue >= 0.0)
            g_fCfgProAggroMin = fValue;

        fValue = hKv.GetFloat("aggression_max", -1.0);
        if (fValue >= 0.0)
            g_fCfgProAggroMax = fValue;

        fValue = hKv.GetFloat("aim_tolerance", -1.0);
        if (fValue > 0.0)
            g_fCfgProAimTol = fValue;

        // aim_jitter 写在 ProBot 段里，但对所有 bot 生效（抖动钩子没有 bot 参数）
        fValue = hKv.GetFloat("aim_jitter", -1.0);
        if (fValue > 0.0)
            g_fCfgAimJitter = fValue;

        // 瞄准点随机偏移半径（单位）：越大越容易打空
        fValue = hKv.GetFloat("aim_error", -1.0);
        if (fValue >= 0.0)
            g_fCfgProAimError = fValue;

        // 架枪质量 0~1：低 = 边跑边打 / 不停车，高 = 瞬间停稳再开枪
        fValue = hKv.GetFloat("stop_quality", -1.0);
        if (fValue >= 0.0)
            g_fCfgProStopQuality = fValue;

        // 诊断日志开关（非 0 = 每个 bot 每秒写一条到 addons/sourcemod/logs/bot_debug.log）
        fValue = hKv.GetFloat("debug_log", -1.0);
        if (fValue >= 0.0)
            g_fCfgDebugLog = fValue;

        hKv.GoBack();
    }

    if (hKv.JumpToKey("TopBot"))
    {
        fValue = hKv.GetFloat("reaction_time", -1.0);
        if (fValue > 0.0)
            g_fCfgTopReaction = fValue;

        fValue = hKv.GetFloat("look_angle_max_accel", -1.0);
        if (fValue > 0.0)
            g_fCfgTopAccel = fValue;

        fValue = hKv.GetFloat("aggression", -1.0);
        if (fValue >= 0.0)
            g_fCfgTopAggro = fValue;

        fValue = hKv.GetFloat("aim_tolerance", -1.0);
        if (fValue > 0.0)
            g_fCfgTopAimTol = fValue;

        fValue = hKv.GetFloat("aim_error", -1.0);
        if (fValue >= 0.0)
            g_fCfgTopAimError = fValue;

        fValue = hKv.GetFloat("stop_quality", -1.0);
        if (fValue >= 0.0)
            g_fCfgTopStopQuality = fValue;
        hKv.GoBack();
    }

    g_bRestore = false;
    g_bRestoreApplied = false;
    g_sRestoreSteamID[0] = '\0';
    g_iRestoreCT = 0;
    g_iRestoreT = 0;
    g_iRestoreKills = 0;
    g_iRestoreDeaths = 0;
    g_iRestoreMoney = 10000;
    if (hKv.JumpToKey("Restore"))
    {
        g_bRestore = (hKv.GetFloat("enabled", 0.0) > 0.0);
        hKv.GetString("steamid", g_sRestoreSteamID, sizeof(g_sRestoreSteamID));
        g_iRestoreCT = RoundToNearest(hKv.GetFloat("ct_score", 0.0));
        g_iRestoreT = RoundToNearest(hKv.GetFloat("t_score", 0.0));
        g_iRestoreKills = RoundToNearest(hKv.GetFloat("kills", 0.0));
        g_iRestoreDeaths = RoundToNearest(hKv.GetFloat("deaths", 0.0));
        g_iRestoreMoney = RoundToNearest(hKv.GetFloat("money", 10000.0));
        hKv.GoBack();
    }

    delete hKv;

    PrintToServer("[bot_stuff] 强度基线已载入：ProBot 反应 %.3f~%.3f / 拉枪 %.0f~%.0f / 开火容差 %.1f / 瞄准误差 %.1f / 架枪 %.2f，TopBot 反应 %.3f / 拉枪 %.0f / 开火容差 %.1f / 瞄准误差 %.1f / 架枪 %.2f，抖动 ±%.3f",
        g_fCfgProReactionMin, g_fCfgProReactionMax, g_fCfgProAccelMin, g_fCfgProAccelMax, g_fCfgProAimTol,
        g_fCfgProAimError, g_fCfgProStopQuality,
        g_fCfgTopReaction, g_fCfgTopAccel, g_fCfgTopAimTol, g_fCfgTopAimError, g_fCfgTopStopQuality,
        g_fCfgAimJitter);
}

public void OnMapStart()
{
    LoadBotStrengthCfg();

    g_iProfileRankOffset = FindSendPropInfo("CCSPlayerResource", "m_nPersonaDataPublicLevel");
    if (g_iProfileRankOffset == -1)
    {
        LogError("Failed to find m_nPersonaDataPublicLevel offset");
    }
    
    g_iPlayerColorOffset = FindSendPropInfo("CCSPlayerResource", "m_iCompTeammateColor");
    if (g_iPlayerColorOffset == -1)
    {
        LogError("Failed to find m_iCompTeammateColor offset");
    }

    char szMap[PLATFORM_MAX_PATH];
    GetCurrentMap(szMap, sizeof(szMap));
    GetMapDisplayName(szMap, szMap, sizeof(szMap));
    ParseMapNades(szMap);

    g_bIsBombScenario = (FindEntityByClassname(-1, "func_bomb_target") != -1);
    g_bIsHostageScenario = (FindEntityByClassname(-1, "func_hostage_rescue") != -1);

    CreateTimer(1.0, Timer_CheckPlayer, _, TIMER_REPEAT | TIMER_FLAG_NO_MAPCHANGE);
    CreateTimer(0.1, Timer_MoveToBomb, _, TIMER_REPEAT | TIMER_FLAG_NO_MAPCHANGE);

    g_iRankPointsApplied = -1;
    CreateTimer(1.0, Timer_RankWatch, _, TIMER_REPEAT | TIMER_FLAG_NO_MAPCHANGE);

    g_iPlayerResourceEntity = GetPlayerResourceEntity();
    if (g_iPlayerResourceEntity != -1)
    {
        SDKHook(g_iPlayerResourceEntity, SDKHook_ThinkPost, OnThinkPost);
    }
    else
    {
        LogError("Failed to find player resource entity");
    }

    Array_Fill(g_iPlayerColor, MaxClients + 1, -1);
}

public Action Timer_CheckPlayer(Handle hTimer, any data)
{
	if (g_bIsDeathmatch || g_bIsDangerZone)
		return Plugin_Continue;

	int iHalfRound = g_cvMaxRounds.IntValue / 2;

	for (int i = 1; i <= MaxClients; i++)
	{
		if (!IsValidClient(i) || !IsFakeClient(i) || !IsPlayerAlive(i))
			continue;

		if (IsItMyChance(2.0))
			FakeClientCommand(i, "+lookatweapon;-lookatweapon");

		if (g_bDropWeapon[i])
			continue;

		bool bInBuyZone = view_as<bool>(GetEntProp(i, Prop_Send, "m_bInBuyZone"));
		if (!bInBuyZone)
			continue;

		int iAccount = GetEntProp(i, Prop_Send, "m_iAccount");
		int iTeam = GetClientTeam(i);
		int iArmor = GetEntProp(i, Prop_Data, "m_ArmorValue");
		bool bHasDefuser = view_as<bool>(GetEntProp(i, Prop_Send, "m_bHasDefuser"));
		bool bHasHelmet = view_as<bool>(GetEntProp(i, Prop_Send, "m_bHasHelmet"));
		int iPrimary = GetPlayerWeaponSlot(i, CS_SLOT_PRIMARY);

		char szCurrentWeapon[64];
		GetClientWeapon(i, szCurrentWeapon, sizeof(szCurrentWeapon));
		bool bDefaultPistol = IsDefaultPistol(szCurrentWeapon);
		
		bool bHasPrimary = IsValidEntity(iPrimary);
		int iFriendsWithPrimary = GetFriendsWithPrimary(i);

		if (g_iCurrentRound == 0 || g_iCurrentRound == iHalfRound)
		{
			int iRand = Math_GetRandomInt(1, 100);
			
			if (iRand <= 2)
				FakeClientCommand(i, "buy %s", (iTeam == CS_TEAM_CT) ? "elite" : "vest");
			else if (iRand <= 32)
				FakeClientCommand(i, "buy %s", (iTeam == CS_TEAM_CT) ? "defuser" : "p250");
			else if (iRand <= 92)
				FakeClientCommand(i, "buy vest");
			
			continue;
		}

		if (bHasPrimary || (iFriendsWithPrimary >= 1 && !bDefaultPistol))
		{
			if (iArmor < 50 || !bHasHelmet)
				FakeClientCommand(i, "buy vesthelm");

			if (iTeam == CS_TEAM_CT && !bHasDefuser)
				FakeClientCommand(i, "buy defuser");

			float fFreezeWindow = g_cvFreezeTime.FloatValue - 2.0;
			if (fFreezeWindow < 0.0)
				fFreezeWindow = 0.0;

			if (GetGameTime() - g_fRoundStart > fFreezeWindow && !g_bFreezetimeEnd)
			{
				FakeClientCommand(i, "buy smokegrenade");
				FakeClientCommand(i, "buy flashbang");
				FakeClientCommand(i, "buy flashbang");
				
				switch (Math_GetRandomInt(1, 3))
				{
					case 1: FakeClientCommand(i, "buy hegrenade");
					case 2: FakeClientCommand(i, "buy molotov");
					case 3:
					{
						FakeClientCommand(i, "buy hegrenade");
						FakeClientCommand(i, "buy molotov");
					}
				}
			}
		}
		else if (!IsTeamForcing(iTeam) && ((((iTeam == CS_TEAM_T) ? g_iAvgMoneyT : g_iAvgMoneyCT) < 3000 && iAccount > 2000 && !bHasPrimary) || iFriendsWithPrimary >= 1))
		{
			BuyEcoPistolAndGear(i, bDefaultPistol, iTeam, bHasDefuser);
		}
	}

	return Plugin_Continue;
}

void BuyEcoPistolAndGear(int iClient, bool bDefaultPistol, int iTeam, bool bHasDefuser)
{
	if (bDefaultPistol)
	{
		switch (Math_GetRandomInt(1, 5))
		{
			case 1: FakeClientCommand(iClient, "buy p250");
			case 2: FakeClientCommand(iClient, "buy tec9");
			case 3: FakeClientCommand(iClient, "buy deagle");
		}
	}
	else
	{
		switch (Math_GetRandomInt(1, 20))
		{
			case 1: FakeClientCommand(iClient, "buy vest");
			case 10: FakeClientCommand(iClient, "buy %s", (iTeam == CS_TEAM_CT && !bHasDefuser) ? "defuser" : "vest");
		}
	}
}

public Action Timer_MoveToBomb(Handle hTimer, any data)
{
	if (!g_bBombPlanted)
		return Plugin_Continue;

	int iPlantedC4 = FindEntityByClassname(-1, "planted_c4");
	if (!IsValidEntity(iPlantedC4))
		return Plugin_Continue;

	float fC4Pos[3];
	GetEntPropVector(iPlantedC4, Prop_Send, "m_vecOrigin", fC4Pos);

	bool bLastManStanding = (g_iAliveCountT == 0 && g_iAliveCountCT == 1);

	for (int i = 1; i <= MaxClients; i++)
	{
		if (!IsValidClient(i) || !IsFakeClient(i) || !IsPlayerAlive(i) || GetClientTeam(i) != CS_TEAM_CT)
			continue;

		if (!bLastManStanding && (g_bDontSwitch[i] || GetEntData(i, g_iBotNearbyEnemiesOffset) != 0))
			continue;

		float fDistanceToBomb = GetVectorDistance(g_fBotOrigin[i], fC4Pos);

		if (GetTask(i) == ESCAPE_FROM_BOMB || GetTask(i) == ESCAPE_FROM_FLAMES)
			continue;

		bool bShouldMoveToBomb = (bLastManStanding && fDistanceToBomb > 30.0) || fDistanceToBomb > 2000.0;

		if (bShouldMoveToBomb)
		{
			SwitchWeapon(i, GetPlayerWeaponSlot(i, CS_SLOT_KNIFE));
			BotMoveTo(i, fC4Pos, FASTEST_ROUTE);
		}
	}

	return Plugin_Continue;
}

public Action Timer_DropWeapons(Handle hTimer, any data)
{
    if (GetGameTime() - g_fRoundStart <= 3.0)
        return Plugin_Continue;

    if (g_bFreezetimeEnd)
        return Plugin_Stop;

    ArrayList aBotsT = new ArrayList(2);
    ArrayList aBotsCT = new ArrayList(2);

    for (int iClient = 1; iClient <= MaxClients; iClient++)
    {
        if (!IsValidClient(iClient) || !IsFakeClient(iClient) || !IsPlayerAlive(iClient) || g_bDropWeapon[iClient])
            continue;

        int iPrimaryWeapon = GetPlayerWeaponSlot(iClient, CS_SLOT_PRIMARY);
        if (!IsValidEntity(iPrimaryWeapon))
            continue;

        int iDefIndex = GetEntProp(iPrimaryWeapon, Prop_Send, "m_iItemDefinitionIndex");
        CSWeaponID eWeaponID = CS_ItemDefIndexToID(iDefIndex);
        if (eWeaponID == CSWeapon_NONE)
            continue;

        int iMoney = GetEntProp(iClient, Prop_Send, "m_iAccount");
        int iWeaponPrice = CS_GetWeaponPrice(iClient, eWeaponID);
        if (iMoney < iWeaponPrice)
            continue;

        GetEntityClassname(iPrimaryWeapon, g_szPreviousBuy[iClient], sizeof(g_szPreviousBuy[]));
        ReplaceString(g_szPreviousBuy[iClient], sizeof(g_szPreviousBuy[]), "weapon_", "");

        int iEntry[2];
        iEntry[0] = iClient;
        iEntry[1] = iMoney;

        int iTeam = GetClientTeam(iClient);
        if (iTeam == CS_TEAM_T)
            aBotsT.PushArray(iEntry);
        else if (iTeam == CS_TEAM_CT)
            aBotsCT.PushArray(iEntry);
    }

    SortADTArrayCustom(aBotsT, Sort_BotMoneyDesc);
    SortADTArrayCustom(aBotsCT, Sort_BotMoneyDesc);

    bool bNeedDropT, bNeedDropCT;
    AssignDrops(aBotsT, aBotsCT, bNeedDropT, bNeedDropCT);

    if (bNeedDropT)
        CollectCheapDroppers(aBotsT, CS_TEAM_T);

    if (bNeedDropCT)
        CollectCheapDroppers(aBotsCT, CS_TEAM_CT);

    if ((bNeedDropT && aBotsT.Length > 0) || (bNeedDropCT && aBotsCT.Length > 0))
        AssignDrops(aBotsT, aBotsCT, bNeedDropT, bNeedDropCT);

    delete aBotsT;
    delete aBotsCT;

    return Plugin_Continue;
}

void AssignDrops(ArrayList aBotsT, ArrayList aBotsCT, bool &bNeedDropT, bool &bNeedDropCT)
{
    bNeedDropT = false;
    bNeedDropCT = false;

    for (int iClient = 1; iClient <= MaxClients; iClient++)
    {
        if (!IsValidClient(iClient) || !IsPlayerAlive(iClient) || g_bHasGottenDrop[iClient])
            continue;

        if (!GetEntProp(iClient, Prop_Send, "m_bInBuyZone"))
            continue;

        int iPrimaryWeapon = GetPlayerWeaponSlot(iClient, CS_SLOT_PRIMARY);
        int iMoney = GetEntProp(iClient, Prop_Send, "m_iAccount");
        int iTeam = GetClientTeam(iClient);

        if (IsValidEntity(iPrimaryWeapon) || iMoney >= 3000)
            continue;

        ArrayList aTeamBots = (iTeam == CS_TEAM_T) ? aBotsT : aBotsCT;
        
        if (aTeamBots.Length == 0)
        {
            if (iTeam == CS_TEAM_T)
                bNeedDropT = true;
            else
                bNeedDropCT = true;

            continue;
        }

        int iEntry[2];
        aTeamBots.GetArray(0, iEntry, 2);
        int iDropBot = iEntry[0];
        aTeamBots.Erase(0);

        float fEyePos[3];
        GetClientEyePosition(iClient, fEyePos);
        BotSetLookAt(iDropBot, "Use entity", fEyePos, PRIORITY_HIGH, 3.0, false, 5.0, false);
        
        g_bDropWeapon[iDropBot] = true;
        g_bHasGottenDrop[iClient] = true;
    }
}

void CollectCheapDroppers(ArrayList aTeamBots, int iTeam)
{
    aTeamBots.Clear();

    CSWeaponID eRifle = (iTeam == CS_TEAM_T) ? CSWeapon_GALILAR : CSWeapon_FAMAS;
    CSWeaponID eSMG = (iTeam == CS_TEAM_T) ? CSWeapon_MAC10 : CSWeapon_MP9;

    for (int iClient = 1; iClient <= MaxClients; iClient++)
    {
        if (!IsValidClient(iClient) || !IsFakeClient(iClient) || !IsPlayerAlive(iClient) || g_bDropWeapon[iClient])
            continue;

        if (GetClientTeam(iClient) != iTeam)
            continue;

        int iPrimaryWeapon = GetPlayerWeaponSlot(iClient, CS_SLOT_PRIMARY);
        if (!IsValidEntity(iPrimaryWeapon))
            continue;

        int iMoney = GetEntProp(iClient, Prop_Send, "m_iAccount");

        if (iMoney >= CS_GetWeaponPrice(iClient, eRifle))
            strcopy(g_szPreviousBuy[iClient], sizeof(g_szPreviousBuy[]), (iTeam == CS_TEAM_T) ? "galilar" : "famas");
        else if (iMoney >= CS_GetWeaponPrice(iClient, eSMG))
            strcopy(g_szPreviousBuy[iClient], sizeof(g_szPreviousBuy[]), (iTeam == CS_TEAM_T) ? "mac10" : "mp9");
        else
            continue;

        g_bCheapDrop[iClient] = true;

        int iEntry[2];
        iEntry[0] = iClient;
        iEntry[1] = iMoney;
        aTeamBots.PushArray(iEntry);
    }

    SortADTArrayCustom(aTeamBots, Sort_BotMoneyDesc);
}

public void OnMapEnd()
{
	if (g_iPlayerResourceEntity != -1 && IsValidEntity(g_iPlayerResourceEntity))
		SDKUnhook(g_iPlayerResourceEntity, SDKHook_ThinkPost, OnThinkPost);

	g_iPlayerResourceEntity = -1;
}

public void OnClientPostAdminCheck(int iClient)
{
    g_iProfileRank[iClient] = Math_GetRandomInt(1, 40);

    if (!IsFakeClient(iClient))
    {
        char szColor[64];
        GetClientInfo(iClient, "cl_color", szColor, sizeof(szColor));
        g_iPlayerColor[iClient] = StringToInt(szColor);
        return;
    }

    g_bIsProBot[iClient] = IsBotInDatabase(iClient);

    // 按段位削弱的战斗参数（配置缺失时用「最弱档」兜底，保证没配置也不会变强）
    g_fAimErrorRadius[iClient] = (g_fCfgProAimError >= 0.0) ? g_fCfgProAimError : 20.0;
    g_fStopQuality[iClient] = (g_fCfgProStopQuality >= 0.0) ? g_fCfgProStopQuality : 0.15;
    g_fAimErrOff[iClient][0] = 0.0;
    g_fAimErrOff[iClient][1] = 0.0;
    g_fAimErrOff[iClient][2] = 0.0;
    g_fAimErrNext[iClient] = 0.0;
    g_iSeeTarget[iClient] = -1;
    g_fFirstSeen[iClient] = 0.0;
    g_fNextDiagLog[iClient] = 0.0;
    g_iDbgShots[iClient] = 0;
    g_iDbgBlocks[iClient] = 0;
    g_iDbgMiss[iClient] = 0;
    g_fMissHoldUntil[iClient] = 0.0;
    g_fDbgAimOffFromBody[iClient] = 0.0;
    g_fDbgOnTarget[iClient] = 0.0;
    g_fDbgDist[iClient] = 0.0;
    GetClientName(iClient, g_szBotName[iClient], sizeof(g_szBotName[]));

    if (g_bIsProBot[iClient])
    {
        GetBotCrosshairCode(iClient, g_szCrosshairCode[iClient], sizeof(g_szCrosshairCode[]));

        char szBotName[MAX_NAME_LENGTH];
        GetClientName(iClient, szBotName, sizeof(szBotName));

        if (IsTopBot(szBotName))
        {
            // 明星人机（sh1ro/ZywOo/ropz/donk/m0NESY）：基线高一段，缺配置时按弱档兜底
            g_fBaseLookAngleMaxAccel[iClient] = (g_fCfgTopAccel > 0.0) ? g_fCfgTopAccel : 1600.0;
            g_fBaseReactionTime[iClient] = (g_fCfgTopReaction > 0.0) ? g_fCfgTopReaction : 0.55;
            g_fBaseAggression[iClient] = (g_fCfgTopAggro >= 0.0) ? g_fCfgTopAggro : 0.5;
            g_fAimTolerance[iClient] = (g_fCfgTopAimTol > 0.0) ? g_fCfgTopAimTol : BOT_DEFAULT_AIM_TOLERANCE;
            if (g_fCfgTopAimError >= 0.0)
                g_fAimErrorRadius[iClient] = g_fCfgTopAimError;
            if (g_fCfgTopStopQuality >= 0.0)
                g_fStopQuality[iClient] = g_fCfgTopStopQuality;
        }
        else
        {
            float fAccelMin = (g_fCfgProAccelMin > 0.0) ? g_fCfgProAccelMin : 900.0;
            float fAccelMax = (g_fCfgProAccelMax > 0.0) ? g_fCfgProAccelMax : 1800.0;
            float fReactionMin = (g_fCfgProReactionMin > 0.0) ? g_fCfgProReactionMin : 0.62;
            float fReactionMax = (g_fCfgProReactionMax > 0.0) ? g_fCfgProReactionMax : 0.85;
            float fAggroMin = (g_fCfgProAggroMin >= 0.0) ? g_fCfgProAggroMin : 0.25;
            float fAggroMax = (g_fCfgProAggroMax >= 0.0) ? g_fCfgProAggroMax : 0.55;

            if (fAccelMax < fAccelMin)
                fAccelMax = fAccelMin;

            if (fReactionMax < fReactionMin)
                fReactionMax = fReactionMin;

            if (fAggroMax < fAggroMin)
                fAggroMax = fAggroMin;

            g_fBaseLookAngleMaxAccel[iClient] = Math_GetRandomFloat(fAccelMin, fAccelMax);
            g_fBaseReactionTime[iClient] = Math_GetRandomFloat(fReactionMin, fReactionMax);
            g_fBaseAggression[iClient] = Math_GetRandomFloat(fAggroMin, fAggroMax);
            g_fAimTolerance[iClient] = (g_fCfgProAimTol > 0.0) ? g_fCfgProAimTol : BOT_DEFAULT_AIM_TOLERANCE;
        }

        g_iRankPointsApplied = GetRankPoints();
        ApplyRankDifficulty(iClient);
    }

    g_bUseUSP[iClient] = IsItMyChance(75.0);
    g_bUseM4A1S[iClient] = IsItMyChance(50.0);
    g_bUseCZ75[iClient] = IsItMyChance(20.0);
    g_pCurrArea[iClient] = INVALID_NAV_AREA;
}

public void OnRoundPreStart(Event eEvent, const char[] szName, bool bDontBroadcast)
{
    g_iCurrentRound = GameRules_GetProp("m_totalRoundsPlayed");

    g_bForceT = false;
    g_bForceCT = false;

    int iOvertimePlaying = GameRules_GetProp("m_nOvertimePlaying");
    GamePhase eGamePhase = view_as<GamePhase>(GameRules_GetProp("m_gamePhase"));

    if (g_cvHalftime.BoolValue && eGamePhase == GAMEPHASE_PLAYING_FIRST_HALF)
    {
        int iRoundsBeforeHalftime = iOvertimePlaying ? g_cvMaxRounds.IntValue + ((2 * iOvertimePlaying - 1) * (g_cvOTMaxRounds.IntValue / 2)) : (g_cvMaxRounds.IntValue / 2);
        if (iRoundsBeforeHalftime > 0 && g_iRoundsPlayed == iRoundsBeforeHalftime - 1)
        {
            g_bHalftimeSwitch = true;
            g_bForceT = true;
            g_bForceCT = true;
        }
    }

    if (eGamePhase != GAMEPHASE_PLAYING_FIRST_HALF)
    {
        int iNumWinsToClinch = GetNumWinsToClinch();
        if (g_iCTScore == iNumWinsToClinch - 1)
            g_bForceT = true;
        if (g_iTScore == iNumWinsToClinch - 1)
            g_bForceCT = true;
    }

    if (g_cvMaxRounds.IntValue > 0)
    {
        int iLastRound = (g_cvMaxRounds.IntValue - 1) + (iOvertimePlaying * g_cvOTMaxRounds.IntValue);
        if (g_iCurrentRound == iLastRound)
        {
            g_bForceT = true;
            g_bForceCT = true;
        }
    }
}

void ApplyRestoreIfDue()
{
    if (!g_bRestore || g_bRestoreApplied)
        return;
    if (GameRules_GetProp("m_warmupPeriod") != 0)
        return;

    CS_SetTeamScore(CS_TEAM_CT, g_iRestoreCT);
    CS_SetTeamScore(CS_TEAM_T, g_iRestoreT);

    int iPM = FindEntityByClassname(-1, "cs_player_manager");
    if (iPM != -1)
    {
        for (int c = 1; c <= MaxClients; c++)
        {
            if (!IsClientInGame(c) || IsFakeClient(c))
                continue;
            char sid[64];
            if (!GetClientAuthId(c, AuthId_Steam2, sid, sizeof(sid)))
                continue;
            if (strcmp(sid, g_sRestoreSteamID) == 0)
            {
                SetEntProp(iPM, Prop_Send, "m_iKills", g_iRestoreKills, _, c);
                SetEntProp(iPM, Prop_Send, "m_iDeaths", g_iRestoreDeaths, _, c);
                break;
            }
        }
    }

    g_bRestoreApplied = true;
    PrintToServer("[bot_stuff] 进度已恢复：CT %d : T %d，击杀 %d，阵亡 %d，全员金钱 %d",
        g_iRestoreCT, g_iRestoreT, g_iRestoreKills, g_iRestoreDeaths, g_iRestoreMoney);
}

public void OnRoundStart(Event eEvent, const char[] szName, bool bDontBroadcast)
{
    ApplyRestoreIfDue();
	g_bFreezetimeEnd = false;
	g_bBombPlanted = false;
	g_fRoundStart = GetGameTime();
	g_bHalftimeSwitch = false;

	bool bIsScenario = g_bIsBombScenario || g_bIsHostageScenario;
	int iTeam = g_bIsBombScenario ? CS_TEAM_CT : CS_TEAM_T;
	int iOppositeTeam = g_bIsBombScenario ? CS_TEAM_T : CS_TEAM_CT;

	for (int i = 1; i <= MaxClients; i++)
	{
		if (!IsValidClient(i) || !IsFakeClient(i) || !IsPlayerAlive(i))
			continue;

		g_bUncrouch[i] = IsItMyChance(50.0);
		g_bDontSwitch[i] = false;
		g_bDropWeapon[i] = false;
		g_bHasGottenDrop[i] = false;
		g_bCheapDrop[i] = false;
		g_bThrowGrenade[i] = false;
		g_bNadeResolved[i] = false;

		g_iTarget[i] = -1;
		g_iPrevTarget[i] = -1;
		g_iDoingSmokeNum[i] = -1;

		g_fShootTimestamp[i] = 0.0;
		g_fThrowNadeTimestamp[i] = 0.0;
		g_fCrouchTimestamp[i] = 0.0;
		g_fSniperRetreatCooldown[i] = 0.0;

		if (bIsScenario)
		{
			int iClientTeam = GetClientTeam(i);

			if (iClientTeam == iTeam)
				SetEntData(i, g_iBotMoraleOffset, -3);
			else if (g_bHalftimeSwitch && iClientTeam == iOppositeTeam)
				SetEntData(i, g_iBotMoraleOffset, 1);
		}
	}

	g_iAvgMoneyT = GetTeamAverageMoney(CS_TEAM_T);
	g_iAvgMoneyCT = GetTeamAverageMoney(CS_TEAM_CT);

	if (g_bIsCompetitive)
		CreateTimer(0.5, Timer_DropWeapons, _, TIMER_REPEAT | TIMER_FLAG_NO_MAPCHANGE);
}

public void OnRoundEnd(Event eEvent, const char[] szName, bool bDontBroadcast)
{
    int iEnt = -1;
    
    while ((iEnt = FindEntityByClassname(iEnt, "cs_team_manager")) != -1)
    {
        int iTeamNum = GetEntProp(iEnt, Prop_Send, "m_iTeamNum");
        int iScore = GetEntProp(iEnt, Prop_Send, "m_scoreTotal");

        if (iTeamNum == CS_TEAM_CT)
            g_iCTScore = iScore;
        else if (iTeamNum == CS_TEAM_T)
            g_iTScore = iScore;
    }
    
    g_iRoundsPlayed = GameRules_GetProp("m_totalRoundsPlayed");
}

public void OnFreezetimeEnd(Event eEvent, const char[] szName, bool bDontBroadcast)
{
	g_bFreezetimeEnd = true;
	g_fFreezeTimeEnd = GetGameTime();
	UpdateAliveTeamCounts();
}

public void OnBombPlanted(Event eEvent, const char[] szName, bool bDontBroadcast)
{
	g_bBombPlanted = true;

	int iPlantedC4 = FindEntityByClassname(-1, "planted_c4");
	if (IsValidEntity(iPlantedC4))
		GetEntPropVector(iPlantedC4, Prop_Send, "m_vecOrigin", g_fBombPos);
}

public void OnBombDefused(Event eEvent, const char[] szName, bool bDontBroadcast)
{
	g_bBombPlanted = false;
}

public void OnPlayerJump(Event eEvent, const char[] szName, bool bDontBroadcast)
{
	if (g_bIsDeathmatch || g_bIsDangerZone)
		return;

	int iClient = GetClientOfUserId(eEvent.GetInt("userid"));
	if (!IsValidClient(iClient) || !IsPlayerAlive(iClient))
		return;

	for (int i = 1; i <= MaxClients; i++)
	{
		if (i == iClient || !IsValidClient(i) || !IsPlayerAlive(i) || !IsFakeClient(i) || GetClientTeam(i) == GetClientTeam(iClient))
			continue;

		BotOnAudibleEvent(i, eEvent, iClient, 1100.0, PRIORITY_LOW, false);
	}
}

public void OnBombBeginPlant(Event eEvent, const char[] szName, bool bDontBroadcast)
{
	int iPlanter = GetClientOfUserId(eEvent.GetInt("userid"));
	if (!IsValidClient(iPlanter) || !IsPlayerAlive(iPlanter))
		return;

	float fPlanterPos[3];
	GetClientAbsOrigin(iPlanter, fPlanterPos);

	for (int i = 1; i <= MaxClients; i++)
	{
		if (i == iPlanter || !IsValidClient(i) || !IsPlayerAlive(i) || !IsFakeClient(i) || GetClientTeam(i) == GetClientTeam(iPlanter))
			continue;

		BotOnAudibleEvent(i, eEvent, iPlanter, 1100.0, PRIORITY_HIGH, true, false, fPlanterPos);

		if (!g_bIsProBot[i] || !CanThrowNade(i) || g_bThrowGrenade[i])
			continue;

		if (GetTask(i) == ESCAPE_FROM_BOMB || GetTask(i) == ESCAPE_FROM_FLAMES || GetEntityMoveType(i) == MOVETYPE_LADDER)
			continue;

		float fEyePos[3];
		GetClientEyePosition(i, fEyePos);

		if (GetVectorDistance(fPlanterPos, fEyePos) > 1500.0)
			continue;

		if (IsPointVisible(fEyePos, fPlanterPos))
			continue;

		if (!IsItMyChance(30.0))
			continue;

		int iNades[] = {DEFIDX_MOLOTOV, DEFIDX_INCENDIARY, DEFIDX_HE};
		int iNade = FindNadeByDefIndex(i, iNades, sizeof(iNades));
		if (iNade != -1)
			ProcessGrenadeThrow(i, fPlanterPos, iNade);
	}
}

public void OnPlayerDeath(Event eEvent, const char[] szName, bool bDontBroadcast)
{
	UpdateAliveTeamCounts();
}

void UpdateAliveTeamCounts()
{
	g_iAliveCountT = 0;
	g_iAliveCountCT = 0;

	for (int i = 1; i <= MaxClients; i++)
	{
		if (!IsValidClient(i) || !IsPlayerAlive(i))
			continue;

		int iTeam = GetClientTeam(i);
		if (iTeam == CS_TEAM_T)
			g_iAliveCountT++;
		else if (iTeam == CS_TEAM_CT)
			g_iAliveCountCT++;
	}
}

public void OnWeaponZoom(Event eEvent, const char[] szName, bool bDontBroadcast)
{
	if (g_bIsDeathmatch || g_bIsDangerZone)
		return;

	int iClient = GetClientOfUserId(eEvent.GetInt("userid"));
	
	if (!IsValidClient(iClient) || !IsPlayerAlive(iClient) || !IsFakeClient(iClient))
		return;
	
	g_fShootTimestamp[iClient] = GetGameTime();
}

public void OnWeaponFire(Event eEvent, const char[] szName, bool bDontBroadcast)
{
	if (g_bIsDeathmatch || g_bIsDangerZone)
		return;

	int iClient = GetClientOfUserId(eEvent.GetInt("userid"));
	if (!IsValidClient(iClient) || !IsPlayerAlive(iClient) || !IsFakeClient(iClient))
		return;

	char szWeaponName[32];
	eEvent.GetString("weapon", szWeaponName, sizeof(szWeaponName));

	if (IsValidClient(g_iTarget[iClient]) && StrEqual(szWeaponName, "weapon_deagle"))
	{
		float fTargetLoc[3];
		GetClientAbsOrigin(g_iTarget[iClient], fTargetLoc);
		
		float fRangeToEnemy = GetVectorDistance(g_fBotOrigin[iClient], fTargetLoc);
		if (fRangeToEnemy > 100.0)
			SetEntDataFloat(iClient, g_iFireWeaponOffset, GetEntDataFloat(iClient, g_iFireWeaponOffset) + Math_GetRandomFloat(0.20, 0.40));
	}

	if ((StrEqual(szWeaponName, "weapon_awp") || StrEqual(szWeaponName, "weapon_ssg08")) && IsItMyChance(50.0))
		RequestFrame(BeginQuickSwitch, GetClientUserId(iClient));

	if (StrEqual(szWeaponName, "weapon_flashbang"))
		CreateTimer(1.1, Timer_AvoidSelfFlash, GetClientUserId(iClient));
}

public void OnThinkPost(int iEnt)
{
	if (g_bIsDeathmatch || g_bIsDangerZone)
		return;

	SetEntDataArray(iEnt, g_iProfileRankOffset, g_iProfileRank, MAXPLAYERS + 1);
	SetEntDataArray(iEnt, g_iPlayerColorOffset, g_iPlayerColor, MAXPLAYERS + 1);

	Address pEntAddr = GetEntityAddress(iEnt);
	for (int i = 1; i <= MaxClients; i++)
		if (IsValidClient(i) && IsFakeClient(i))
			SetCrosshairCode(pEntAddr, i, g_szCrosshairCode[i]);
}

public Action CS_OnBuyCommand(int iClient, const char[] szWeapon)
{
	if (g_bIsDeathmatch || g_bIsDangerZone)
		return Plugin_Continue;

	if (!IsValidClient(iClient) || !IsPlayerAlive(iClient) || !IsFakeClient(iClient))
		return Plugin_Continue;

	int iTeam = GetClientTeam(iClient);
	int iAccount = GetEntProp(iClient, Prop_Send, "m_iAccount");
	int iOwnAvgMoney = (iTeam == CS_TEAM_T) ? g_iAvgMoneyT : g_iAvgMoneyCT;
	bool bIsResetRound = IsResetRound();
	bool bIsEco = !bIsResetRound && !IsTeamForcing(iTeam) && iOwnAvgMoney < 3000;
	bool bIsFullSave = bIsEco && iAccount < 2000;

	if (strcmp(szWeapon, "vest") == 0 || strcmp(szWeapon, "vesthelm") == 0 || strcmp(szWeapon, "defuser") == 0)
		return bIsFullSave ? Plugin_Handled : Plugin_Continue;

	if (strcmp(szWeapon, "molotov") == 0 || strcmp(szWeapon, "incgrenade") == 0 || strcmp(szWeapon, "decoy") == 0 ||
	    strcmp(szWeapon, "flashbang") == 0 || strcmp(szWeapon, "hegrenade") == 0 || strcmp(szWeapon, "smokegrenade") == 0)
		return bIsEco ? Plugin_Handled : Plugin_Continue;

	if (strcmp(szWeapon, "p250") == 0 || strcmp(szWeapon, "tec9") == 0 || strcmp(szWeapon, "fiveseven") == 0 ||
	    strcmp(szWeapon, "deagle") == 0 || strcmp(szWeapon, "elite") == 0 || strcmp(szWeapon, "cz75a") == 0 ||
	    strcmp(szWeapon, "hkp2000") == 0 || strcmp(szWeapon, "usp_silencer") == 0 || strcmp(szWeapon, "glock") == 0 ||
	    strcmp(szWeapon, "revolver") == 0)
		return bIsFullSave ? Plugin_Handled : Plugin_Continue;

	if (bIsEco && !g_bBuyingCheapDrop[iClient])
		return Plugin_Handled;

	if (!g_bBuyingCheapDrop[iClient] && GetPlayerWeaponSlot(iClient, CS_SLOT_PRIMARY) != -1 &&
	    (strcmp(szWeapon, "galilar") == 0 || strcmp(szWeapon, "famas") == 0 || strcmp(szWeapon, "ak47") == 0 ||
	     strcmp(szWeapon, "m4a1") == 0 || strcmp(szWeapon, "ssg08") == 0 || strcmp(szWeapon, "aug") == 0 ||
	     strcmp(szWeapon, "sg556") == 0 || strcmp(szWeapon, "awp") == 0 || strcmp(szWeapon, "scar20") == 0 ||
	     strcmp(szWeapon, "g3sg1") == 0 || strcmp(szWeapon, "nova") == 0 || strcmp(szWeapon, "xm1014") == 0 ||
	     strcmp(szWeapon, "mag7") == 0 || strcmp(szWeapon, "m249") == 0 || strcmp(szWeapon, "negev") == 0 ||
	     strcmp(szWeapon, "mac10") == 0 || strcmp(szWeapon, "mp9") == 0 || strcmp(szWeapon, "mp7") == 0 ||
	     strcmp(szWeapon, "ump45") == 0 || strcmp(szWeapon, "p90") == 0 || strcmp(szWeapon, "bizon") == 0))
		return Plugin_Handled;

	int iEnemyAvgMoney = (iTeam == CS_TEAM_CT) ? g_iAvgMoneyT : g_iAvgMoneyCT;

	if ((strcmp(szWeapon, "ak47") == 0 || strcmp(szWeapon, "m4a1") == 0) && !g_bForceT && !g_bForceCT && !IsValidEntity(GetPlayerWeaponSlot(iClient, CS_SLOT_PRIMARY)) && IsItMyChance(40.0) && iEnemyAvgMoney < 2500)
	{
		if (iTeam == CS_TEAM_T && iAccount >= CS_GetWeaponPrice(iClient, CSWeapon_MAC10))
		{
			ReplaceWeapon(iClient, CS_SLOT_PRIMARY, "weapon_mac10", true);
			return Plugin_Changed;
		}
		else if (iTeam == CS_TEAM_CT && iAccount >= CS_GetWeaponPrice(iClient, CSWeapon_MP9))
		{
			ReplaceWeapon(iClient, CS_SLOT_PRIMARY, "weapon_mp9", true);
			return Plugin_Changed;
		}
	}

	if (strcmp(szWeapon, "m4a1") == 0)
	{
		if (g_bUseM4A1S[iClient] && iAccount >= CS_GetWeaponPrice(iClient, CSWeapon_M4A1_SILENCER))
		{
			ReplaceWeapon(iClient, CS_SLOT_PRIMARY, "weapon_m4a1_silencer", true);
			return Plugin_Changed;
		}

		if (IsItMyChance(5.0) && iAccount >= CS_GetWeaponPrice(iClient, CSWeapon_AUG))
		{
			ReplaceWeapon(iClient, CS_SLOT_PRIMARY, "weapon_aug", true);
			return Plugin_Changed;
		}
	}

	if (strcmp(szWeapon, "mac10") == 0 && IsItMyChance(40.0) && iAccount >= CS_GetWeaponPrice(iClient, CSWeapon_GALILAR))
	{
		ReplaceWeapon(iClient, CS_SLOT_PRIMARY, "weapon_galilar", true);
		return Plugin_Changed;
	}

	if (strcmp(szWeapon, "mp9") == 0)
	{
		if (IsItMyChance(40.0) && iAccount >= CS_GetWeaponPrice(iClient, CSWeapon_FAMAS))
		{
			ReplaceWeapon(iClient, CS_SLOT_PRIMARY, "weapon_famas", true);
			return Plugin_Changed;
		}

		if (IsItMyChance(15.0) && iAccount >= CS_GetWeaponPrice(iClient, CSWeapon_UMP45))
		{
			ReplaceWeapon(iClient, CS_SLOT_PRIMARY, "weapon_ump45", true);
			return Plugin_Changed;
		}
	}

	if ((strcmp(szWeapon, "tec9") == 0 || strcmp(szWeapon, "fiveseven") == 0) && g_bUseCZ75[iClient])
	{
		ReplaceWeapon(iClient, CS_SLOT_SECONDARY, "weapon_cz75a", true);
		return Plugin_Changed;
	}

	return Plugin_Continue;
}

public MRESReturn BotCOSandSIN(DHookReturn hReturn)
{
	if (g_bIsDeathmatch || g_bIsDangerZone)
		return MRES_Ignored;

	// 原版把 bot 瞄准抖动强制归零（=完美锁头），这里改为随机抖动以削弱
	// 幅度由外部程序按段位写入 bot_stuff.cfg（ProBot 段的 aim_jitter），钩子无 bot 参数故全局生效
	float fJitter = (g_fCfgAimJitter > 0.0) ? g_fCfgAimJitter : BOT_DEFAULT_AIM_JITTER;
	hReturn.Value = Math_GetRandomFloat(-fJitter, fJitter);
	return MRES_Supercede;
}

public MRESReturn CCSBot_GetPartPosition(DHookReturn hReturn, DHookParam hParams)
{
	if (g_bIsDeathmatch || g_bIsDangerZone)
		return MRES_Ignored;

	int iPlayer = hParams.Get(1);
	int iPart = hParams.Get(2);

	int iBone = LookupBone(iPlayer, "head_0");
	if (iBone < 0 || iPart != 2)
		return MRES_Ignored;

	float fHeadPos[3], fUnused[3];
	GetBonePosition(iPlayer, iBone, fHeadPos, fUnused);
	fHeadPos[2] += 4.0;

	hReturn.SetVector(fHeadPos);
	return MRES_Override;
}

public MRESReturn CCSBot_OnAudibleEvent(int iBot, DHookParam hParams)
{
	if (g_bIsDeathmatch || g_bIsDangerZone)
		return MRES_Ignored;

	if (hParams == null || hParams.IsNull(2))
		return MRES_Ignored;

	int iClient = hParams.Get(2);
	if (!IsValidClient(iClient) || GetClientTeam(iBot) == GetClientTeam(iClient))
		return MRES_Ignored;

	Address pActualOrigin = view_as<Address>(hParams.Get(7));
	if (pActualOrigin != Address_Null)
	{
		// Sound origin override (decoys, etc.)
		g_fOriginalNoisePos[iBot][0] = view_as<float>(LoadFromAddress(pActualOrigin, NumberType_Int32));
		g_fOriginalNoisePos[iBot][1] = view_as<float>(LoadFromAddress(pActualOrigin + view_as<Address>(4), NumberType_Int32));
		g_fOriginalNoisePos[iBot][2] = view_as<float>(LoadFromAddress(pActualOrigin + view_as<Address>(8), NumberType_Int32));
	}
	else
	{
		// Player's origin (ground level)
		GetClientAbsOrigin(iClient, g_fOriginalNoisePos[iBot]);
	}

	return MRES_Ignored;
}

public MRESReturn CCSBot_CanSeeLooseBomb(int iClient, DHookReturn hReturn)
{
	if (g_bIsDeathmatch || g_bIsDangerZone)
		return MRES_Ignored;

	if (!g_bBombPlanted && g_bIsBombScenario && g_bFreezetimeEnd && GetClientTeam(iClient) == CS_TEAM_CT)
	{
		int iLooseC4 = FindLooseBomb();
		if (iLooseC4 != -1)
		{
			if (GetTask(iClient) != GUARD_LOOSE_BOMB && GetEntData(iClient, g_iBotNearbyEnemiesOffset) == 0)
			{
				float fC4Pos[3];
				GetEntPropVector(iLooseC4, Prop_Send, "m_vecOrigin", fC4Pos);

				if (GetVectorDistance(g_fBotOrigin[iClient], fC4Pos) > 500.0)
					BotMoveTo(iClient, fC4Pos, FASTEST_ROUTE);
			}

			hReturn.Value = true;
			return MRES_Override;
		}
	}

	return MRES_Ignored;
}

public MRESReturn CCSBot_SetLookAt(int iClient, DHookParam hParams)
{
	if (g_bIsDeathmatch || g_bIsDangerZone)
		return MRES_Ignored;

	char szDesc[64];
	DHookGetParamString(hParams, 1, szDesc, sizeof(szDesc));

	if (strcmp(szDesc, "Defuse bomb") == 0 || strcmp(szDesc, "Use entity") == 0 || strcmp(szDesc, "Open door") == 0 || strcmp(szDesc, "Hostage") == 0 || strcmp(szDesc, "Avoid Flashbang") == 0)
		return MRES_Ignored;
	else if (strcmp(szDesc, "Blind") == 0 || strcmp(szDesc, "Face outward") == 0)
		return MRES_Supercede;
	else if (strcmp(szDesc, "Breakable") == 0 || strcmp(szDesc, "Plant bomb on floor") == 0)
	{
		g_bDontSwitch[iClient] = true;
		CreateTimer(5.0, Timer_EnableSwitch, GetClientUserId(iClient));
		return strcmp(szDesc, "Plant bomb on floor") == 0 ? MRES_Supercede : MRES_Ignored;
	}
	else if (strcmp(szDesc, "Last Enemy Position") == 0)
	{
		if (IsValidClient(g_iTarget[iClient]) && IsPlayerAlive(g_iTarget[iClient]) && CanThrowNade(iClient) && IsItMyChance(1.0) && GetTask(iClient) != ESCAPE_FROM_BOMB && GetTask(iClient) != ESCAPE_FROM_FLAMES && GetEntityMoveType(iClient) != MOVETYPE_LADDER)
		{
			float fPos[3];
			DHookGetParamVector(hParams, 2, fPos);

			int iNades[] = {DEFIDX_HE, DEFIDX_MOLOTOV, DEFIDX_INCENDIARY, DEFIDX_FLASH, DEFIDX_SMOKE};
			int iNade = FindNadeByDefIndex(iClient, iNades, sizeof(iNades));
			if (iNade != -1 && ProcessGrenadeThrow(iClient, fPos, iNade))
				return MRES_Supercede;
		}

		return MRES_Ignored;
	}
	else if (strcmp(szDesc, "GrenadeThrowBend") == 0)
	{
		if (g_bThrowGrenade[iClient])
			hParams.SetVector(2, g_fNadeTarget[iClient]);

		hParams.Set(4, 8.0);
		hParams.Set(6, 1.5);
		return MRES_ChangedHandled;
	}
	else if (strcmp(szDesc, "Noise") == 0)
	{
		bool bIsWalking = !!GetEntProp(iClient, Prop_Send, "m_bIsWalking");
		float fClientEyes[3], fNoisePos[3];
		GetClientEyePosition(iClient, fClientEyes);
		DHookGetParamVector(hParams, 2, fNoisePos);

		if (IsItMyChance(15.0) && IsPointVisible(fClientEyes, fNoisePos) && LineGoesThroughSmoke(fClientEyes, fNoisePos) && !bIsWalking)
			DHookSetParam(hParams, 7, true);

		if (CanThrowNade(iClient) && IsItMyChance(3.0) && GetTask(iClient) != ESCAPE_FROM_BOMB && GetTask(iClient) != ESCAPE_FROM_FLAMES && GetEntityMoveType(iClient) != MOVETYPE_LADDER)
		{
			int iNades[] = {DEFIDX_HE, DEFIDX_MOLOTOV, DEFIDX_INCENDIARY, DEFIDX_FLASH, DEFIDX_SMOKE};
			int iNade = FindNadeByDefIndex(iClient, iNades, sizeof(iNades));
			if (iNade != -1 && (ProcessGrenadeThrow(iClient, g_fOriginalNoisePos[iClient], iNade) || ProcessGrenadeThrow(iClient, fNoisePos, iNade)))
				return MRES_Supercede;
		}

		if (BotMimic_IsPlayerMimicing(iClient))
		{
			if (g_iDoingSmokeNum[iClient] != -1)
				SetNadeTimestamp(g_iDoingSmokeNum[iClient], GetGameTime());

			BotMimic_StopPlayerMimic(iClient);
		}

		if (eItems_GetWeaponSlotByWeapon(g_iActiveWeapon[iClient]) == CS_SLOT_KNIFE && GetTask(iClient) != ESCAPE_FROM_BOMB && GetTask(iClient) != ESCAPE_FROM_FLAMES)
			BotEquipBestWeapon(iClient, true);

		g_bDontSwitch[iClient] = true;
		CreateTimer(5.0, Timer_EnableSwitch, GetClientUserId(iClient));

		fNoisePos[2] += 25.0;
		DHookSetParamVector(hParams, 2, fNoisePos);
		return MRES_ChangedHandled;
	}
	else if (strcmp(szDesc, "Nearby enemy gunfire") == 0)
	{
		float fPos[3];
		DHookGetParamVector(hParams, 2, fPos);

		if (CanThrowNade(iClient) && IsItMyChance(25.0) && GetTask(iClient) != ESCAPE_FROM_BOMB && GetTask(iClient) != ESCAPE_FROM_FLAMES && GetEntityMoveType(iClient) != MOVETYPE_LADDER)
		{
			int iNades[] = {DEFIDX_HE, DEFIDX_MOLOTOV, DEFIDX_INCENDIARY, DEFIDX_FLASH, DEFIDX_SMOKE};
			int iNade = FindNadeByDefIndex(iClient, iNades, sizeof(iNades));
			if (iNade != -1 && (ProcessGrenadeThrow(iClient, g_fOriginalNoisePos[iClient], iNade) || ProcessGrenadeThrow(iClient, fPos, iNade)))
				return MRES_Supercede;
		}

		fPos[2] += 25.0;
		DHookSetParamVector(hParams, 2, fPos);
		return MRES_ChangedHandled;
	}
	else
	{
		float fPos[3];
		DHookGetParamVector(hParams, 2, fPos);
		fPos[2] += 25.0;
		DHookSetParamVector(hParams, 2, fPos);
		return MRES_ChangedHandled;
	}
}

public MRESReturn CCSBot_PickNewAimSpot(int iClient, DHookParam hParams)
{
    if (g_bIsDeathmatch || g_bIsDangerZone)
        return MRES_Ignored;

    if (!g_bIsProBot[iClient])
        return MRES_Ignored;

    SelectBestTargetPos(iClient, g_fTargetPos[iClient]);

    if (!IsValidClient(g_iTarget[iClient]) || !IsPlayerAlive(g_iTarget[iClient]) || g_fTargetPos[iClient][2] == 0.0)
        return MRES_Ignored;

    // 按段位加瞄准偏移：低段位准星会落在身体旁边的随机点 → 真的会打空
    if (g_fAimErrorRadius[iClient] > 0.0)
    {
        g_fTargetPos[iClient][0] += g_fAimErrOff[iClient][0];
        g_fTargetPos[iClient][1] += g_fAimErrOff[iClient][1];
        g_fTargetPos[iClient][2] += g_fAimErrOff[iClient][2];
    }

    SetEntDataVector(iClient, g_iBotTargetSpotOffset, g_fTargetPos[iClient]);
    return MRES_Ignored;
}

public Action OnPlayerRunCmd(int iClient, int &iButtons, int &iImpulse, float fVel[3], float fAngles[3], int &iWeapon, int &iSubtype, int &iCmdNum, int &iTickCount, int &iSeed, int iMouse[2])
{
	if (g_bIsDeathmatch || g_bIsDangerZone || g_bIsDangerZone)
		return Plugin_Continue;

	if (!IsValidClient(iClient) || !IsPlayerAlive(iClient) || !IsFakeClient(iClient))
		return Plugin_Continue;

	if (!g_bFreezetimeEnd && g_bDropWeapon[iClient] && view_as<LookAtSpotState>(GetEntData(iClient, g_iBotLookAtSpotStateOffset)) == LOOK_AT_SPOT)
	{
		if (g_bCheapDrop[iClient])
		{
			g_bBuyingCheapDrop[iClient] = true;
			FakeClientCommand(iClient, "buy %s", g_szPreviousBuy[iClient]);
			g_bBuyingCheapDrop[iClient] = false;
			RequestFrame(TossCheapDrop, GetClientUserId(iClient));
			g_bCheapDrop[iClient] = false;
		}
		else
		{
			CS_DropWeapon(iClient, GetPlayerWeaponSlot(iClient, CS_SLOT_PRIMARY), true);
			FakeClientCommand(iClient, "buy %s", g_szPreviousBuy[iClient]);
		}
		g_bDropWeapon[iClient] = false;
	}

	GetClientAbsOrigin(iClient, g_fBotOrigin[iClient]);
	g_iActiveWeapon[iClient] = GetEntPropEnt(iClient, Prop_Send, "m_hActiveWeapon");
	if (!IsValidEntity(g_iActiveWeapon[iClient]))
		return Plugin_Continue;

	if (!g_bFreezetimeEnd)
		return Plugin_Continue;

	float fNow = GetGameTime();
	int iDefIndex = GetEntProp(g_iActiveWeapon[iClient], Prop_Send, "m_iItemDefinitionIndex");

	float fPlayerVelocity[3];
	GetEntPropVector(iClient, Prop_Data, "m_vecAbsVelocity", fPlayerVelocity);
	fPlayerVelocity[2] = 0.0;
	float fSpeed = GetVectorLength(fPlayerVelocity);

	float fMoveDelta = GetVectorDistance(g_fBotOrigin[iClient], g_fLastNavUpdate[iClient]);
	if (fMoveDelta > 32.0 || g_pCurrArea[iClient] == INVALID_NAV_AREA)
	{
		g_pCurrArea[iClient] = NavMesh_GetNearestArea(g_fBotOrigin[iClient]);
		Array_Copy(g_fBotOrigin[iClient], g_fLastNavUpdate[iClient], 3);
	}

	int iPrimary = GetPlayerWeaponSlot(iClient, CS_SLOT_PRIMARY);
	if (IsValidEntity(iPrimary) && fNow >= g_fSniperRetreatCooldown[iClient])
	{
		int iPrimaryDef = GetEntProp(iPrimary, Prop_Send, "m_iItemDefinitionIndex");
		if ((iPrimaryDef == DEFIDX_AWP || iPrimaryDef == DEFIDX_SSG08) && GetEntPropFloat(iPrimary, Prop_Send, "m_flNextPrimaryAttack") > fNow)
		{
			bool bTargetAlive = IsValidClient(g_iTarget[iClient]) && IsPlayerAlive(g_iTarget[iClient]);
			if (bTargetAlive || GetEntData(iClient, g_iBotNearbyEnemiesOffset) > 1)
			{
				if (BotTryToRetreat(iClient, 400.0, 1.5))
					g_fSniperRetreatCooldown[iClient] = fNow + 3.0;
			}
		}
	}

	if ((g_iAliveCountT == 0 || g_iAliveCountCT == 0) && !g_bDontSwitch[iClient])
	{
		SwitchWeapon(iClient, GetPlayerWeaponSlot(iClient, CS_SLOT_KNIFE));
		
		if (BotMimic_IsPlayerMimicing(iClient))
            BotMimic_StopPlayerMimic(iClient);
			
		ResetNadeTimestamps();
		g_iDoingSmokeNum[iClient] = -1;
	}

	if (g_iDoingSmokeNum[iClient] == -1 && fNow >= g_fNadeLineupCooldown[iClient])
	{
		g_iDoingSmokeNum[iClient] = GetNearestGrenade(iClient);
		g_fNadeLineupCooldown[iClient] = fNow + 1.0;
	}

	if (GetDisposition(iClient) == SELF_DEFENSE)
		SetDisposition(iClient, ENGAGE_AND_INVESTIGATE);

	// 削弱调整：navmesh 区域属性(WALK/RUN)判断已简化移除，bot 不再受此逻辑影响移动

	if (g_iDoingSmokeNum[iClient] != -1 && !BotMimic_IsPlayerMimicing(iClient))
	{
		NadeLineup sNade;
		g_aNades.GetArray(g_iDoingSmokeNum[iClient], sNade);
		SetNadeTimestamp(g_iDoingSmokeNum[iClient], fNow);
		float fDisToNade = GetVectorDistance(g_fBotOrigin[iClient], sNade.fPos);
		BotMoveTo(iClient, sNade.fPos, FASTEST_ROUTE);
		if (fDisToNade < 25.0)
		{
			BotSetLookAt(iClient, "Use entity", sNade.fLook, PRIORITY_HIGH, 2.0, false, 3.0, false);
			if (view_as<LookAtSpotState>(GetEntData(iClient, g_iBotLookAtSpotStateOffset)) == LOOK_AT_SPOT && fSpeed == 0.0 && (GetEntityFlags(iClient) & FL_ONGROUND))
				BotMimic_PlayRecordFromFile(iClient, sNade.szReplay);
		}
	}

	if (g_bThrowGrenade[iClient] && eItems_GetWeaponSlotByDefIndex(iDefIndex) == CS_SLOT_GRENADE)
	{
		if (!g_bNadeResolved[iClient] && fSpeed < 5.0)
		{
			float fLookAt[3];
			if (SolveGrenadeToss(iClient, g_fNadeSolveTarget[iClient], fLookAt, g_iNadeSolveDefIndex[iClient]))
				Array_Copy(fLookAt, g_fNadeTarget[iClient], 3);

			g_bNadeResolved[iClient] = true;
		}

		BotThrowGrenade(iClient, g_fNadeTarget[iClient]);
		g_fThrowNadeTimestamp[iClient] = fNow;
	}

	if (IsSafe(iClient))
	{
		iButtons &= ~IN_SPEED;
		if(g_bIsProBot[iClient] && !g_bDontSwitch[iClient] && !BotIsHiding(iClient))
			SwitchWeapon(iClient, GetPlayerWeaponSlot(iClient, CS_SLOT_KNIFE));
	}

	if (g_bIsProBot[iClient] && !g_bBombPlanted && GetTask(iClient) != COLLECT_HOSTAGES && GetTask(iClient) != RESCUE_HOSTAGES && GetTask(iClient) != GUARD_LOOSE_BOMB && GetTask(iClient) != PLANT_BOMB && GetTask(iClient) != ESCAPE_FROM_FLAMES)
	{
		if (fNow >= g_fWeaponPickupCooldown[iClient])
		{
			ProcessWeaponPickup(iClient);
			g_fWeaponPickupCooldown[iClient] = fNow + 0.5;
		}
	}

	if (g_bIsProBot[iClient] && GetDisposition(iClient) != IGNORE_ENEMIES)
		ProcessCombat(iClient, iButtons, fVel, fAngles, iDefIndex, fSpeed, fNow);

	if (g_bIsProBot[iClient] && CanThrowNade(iClient) && !g_bThrowGrenade[iClient] && !BotMimic_IsPlayerMimicing(iClient) && GetEntityMoveType(iClient) != MOVETYPE_LADDER && GetTask(iClient) != ESCAPE_FROM_BOMB && GetTask(iClient) != ESCAPE_FROM_FLAMES)
	{
		bool bIsEnemyVisible = !!GetEntData(iClient, g_iEnemyVisibleOffset);

		if (g_bBombPlanted && !bIsEnemyVisible && GetClientTeam(iClient) == CS_TEAM_T && IsEnemyNearBomb() && IsItMyChance(0.5))
		{
			float fClientEyes[3];
			GetClientEyePosition(iClient, fClientEyes);

			if (!IsPointVisible(fClientEyes, g_fBombPos))
			{
				int iDenialNades[] = {DEFIDX_MOLOTOV, DEFIDX_INCENDIARY, DEFIDX_HE};
				int iNade = FindNadeByDefIndex(iClient, iDenialNades, sizeof(iDenialNades));
				if (iNade != -1)
					ProcessGrenadeThrow(iClient, g_fBombPos, iNade);
			}
		}
	}

	return Plugin_Changed;
}

void ProcessWeaponPickup(int iClient)
{
	float fClientEyes[3];
	GetClientEyePosition(iClient, fClientEyes);

	int iSkipAK[] = {DEFIDX_AK47, DEFIDX_AWP};
	TryPickupWeapon(iClient, "weapon_ak47", iSkipAK, sizeof(iSkipAK), CS_SLOT_PRIMARY, fClientEyes, g_fBotOrigin[iClient]);

	int iSkipM4[] = {DEFIDX_AK47, DEFIDX_AWP, DEFIDX_M4A4, DEFIDX_M4A1S};
	TryPickupWeapon(iClient, "weapon_m4a1", iSkipM4, sizeof(iSkipM4), CS_SLOT_PRIMARY, fClientEyes, g_fBotOrigin[iClient]);

	int iSkipGalilFamas[] = {DEFIDX_AK47, DEFIDX_AWP, DEFIDX_M4A4, DEFIDX_M4A1S, DEFIDX_FAMAS, DEFIDX_GALIL};
	TryPickupWeapon(iClient, "weapon_galilar", iSkipGalilFamas, sizeof(iSkipGalilFamas), CS_SLOT_PRIMARY, fClientEyes, g_fBotOrigin[iClient]);
	TryPickupWeapon(iClient, "weapon_famas", iSkipGalilFamas, sizeof(iSkipGalilFamas), CS_SLOT_PRIMARY, fClientEyes, g_fBotOrigin[iClient]);

	int iSkipSMG[] = {DEFIDX_AK47, DEFIDX_AWP, DEFIDX_M4A4, DEFIDX_M4A1S, DEFIDX_FAMAS, DEFIDX_GALIL, DEFIDX_MAC10, DEFIDX_MP9};
	TryPickupWeapon(iClient, "weapon_mac10", iSkipSMG, sizeof(iSkipSMG), CS_SLOT_PRIMARY, fClientEyes, g_fBotOrigin[iClient]);
	TryPickupWeapon(iClient, "weapon_mp9", iSkipSMG, sizeof(iSkipSMG), CS_SLOT_PRIMARY, fClientEyes, g_fBotOrigin[iClient]);

	int iSkipDeagle[] = {DEFIDX_DEAGLE};
	TryPickupWeapon(iClient, "weapon_deagle", iSkipDeagle, sizeof(iSkipDeagle), CS_SLOT_SECONDARY, fClientEyes, g_fBotOrigin[iClient]);

	int iSkipTec9[] = {DEFIDX_DEAGLE, DEFIDX_TEC9, DEFIDX_FIVESEVEN, DEFIDX_CZ75, DEFIDX_DUALIES};
	TryPickupWeapon(iClient, "weapon_tec9", iSkipTec9, sizeof(iSkipTec9), CS_SLOT_SECONDARY, fClientEyes, g_fBotOrigin[iClient]);
	TryPickupWeapon(iClient, "weapon_fiveseven", iSkipTec9, sizeof(iSkipTec9), CS_SLOT_SECONDARY, fClientEyes, g_fBotOrigin[iClient]);

	int iSkipP250[] = {DEFIDX_DEAGLE, DEFIDX_TEC9, DEFIDX_FIVESEVEN, DEFIDX_CZ75, DEFIDX_P250, DEFIDX_DUALIES};
	TryPickupWeapon(iClient, "weapon_p250", iSkipP250, sizeof(iSkipP250), CS_SLOT_SECONDARY, fClientEyes, g_fBotOrigin[iClient]);

	int iSkipUSP[] = {DEFIDX_DEAGLE, DEFIDX_TEC9, DEFIDX_FIVESEVEN, DEFIDX_CZ75, DEFIDX_P250, DEFIDX_P2000, DEFIDX_USPS, DEFIDX_DUALIES};
	TryPickupWeapon(iClient, "weapon_hkp2000", iSkipUSP, sizeof(iSkipUSP), CS_SLOT_SECONDARY, fClientEyes, g_fBotOrigin[iClient]);
}

void ProcessCombat(int iClient, int &iButtons, float fVel[3], float fAngles[3], int iDefIndex, float fSpeed, float fNow)
{
	g_iTarget[iClient] = BotGetEnemy(iClient);

	float fTargetDistance;
	int iZoomLevel;
	bool bIsEnemyVisible = !!GetEntData(iClient, g_iEnemyVisibleOffset);
	bool bIsHiding = BotIsHiding(iClient);
	bool bIsDucking = !!(GetEntityFlags(iClient) & FL_DUCKING);
	bool bIsReloading = IsPlayerReloading(iClient);
	bool bResumeZoom = !!GetEntProp(iClient, Prop_Send, "m_bResumeZoom");

	if (bResumeZoom)
		g_fShootTimestamp[iClient] = fNow;

	if (HasEntProp(g_iActiveWeapon[iClient], Prop_Send, "m_zoomLevel"))
		iZoomLevel = GetEntProp(g_iActiveWeapon[iClient], Prop_Send, "m_zoomLevel");

	if (bIsHiding && (iDefIndex == DEFIDX_AUG || iDefIndex == DEFIDX_SG556) && iZoomLevel == 0)
		iButtons |= IN_ATTACK2;
	else if (!bIsHiding && (iDefIndex == DEFIDX_AUG || iDefIndex == DEFIDX_SG556) && iZoomLevel == 1)
		iButtons |= IN_ATTACK2;

	if (bIsHiding && g_bUncrouch[iClient])
		iButtons &= ~IN_DUCK;

	if (!IsValidClient(g_iTarget[iClient]) || !IsPlayerAlive(g_iTarget[iClient]) || g_fTargetPos[iClient][2] == 0.0)
	{
		g_iPrevTarget[iClient] = g_iTarget[iClient];
		return;
	}

	if (BotMimic_IsPlayerMimicing(iClient))
	{
		if (g_iDoingSmokeNum[iClient] != -1)
			SetNadeTimestamp(g_iDoingSmokeNum[iClient], fNow);

		BotMimic_StopPlayerMimic(iClient);
	}

	if ((eItems_GetWeaponSlotByDefIndex(iDefIndex) == CS_SLOT_KNIFE || eItems_GetWeaponSlotByDefIndex(iDefIndex) == CS_SLOT_GRENADE) && GetTask(iClient) != ESCAPE_FROM_BOMB && GetTask(iClient) != ESCAPE_FROM_FLAMES)
		BotEquipBestWeapon(iClient, true);

	if (bIsEnemyVisible && GetEntityMoveType(iClient) != MOVETYPE_LADDER)
	{
		if (g_iPrevTarget[iClient] == -1)
			g_fCrouchTimestamp[iClient] = fNow + Math_GetRandomFloat(0.23, 0.25);
		fTargetDistance = GetVectorDistance(g_fBotOrigin[iClient], g_fTargetPos[iClient]);

		float fClientEyes[3], fClientAngles[3], fAimPunchAngle[3], fToAimSpot[3], fAimDir[3];
		GetClientEyePosition(iClient, fClientEyes);
		SubtractVectors(g_fTargetPos[iClient], fClientEyes, fToAimSpot);
		GetClientEyeAngles(iClient, fClientAngles);
		GetEntPropVector(iClient, Prop_Send, "m_aimPunchAngle", fAimPunchAngle);
		ScaleVector(fAimPunchAngle, g_cvRecoilScale.FloatValue);
		AddVectors(fClientAngles, fAimPunchAngle, fClientAngles);
		GetViewVector(fClientAngles, fAimDir);

		float fRangeToEnemy = NormalizeVector(fToAimSpot, fToAimSpot);
		float fOnTarget = GetVectorDotProduct(fToAimSpot, fAimDir);
		// 开火容差（单位）：数值越大，准星还没贴上目标就扣扳机 → 会偶尔空枪（按段位写入 bot_stuff.cfg）
		float fTolUnits = (g_fAimTolerance[iClient] > 0.0) ? g_fAimTolerance[iClient] : BOT_DEFAULT_AIM_TOLERANCE;
		float fAimTolerance = Cosine(ArcTangent(fTolUnits / fRangeToEnemy));

		if (g_iPrevTarget[iClient] == -1 && fOnTarget > fAimTolerance)
			g_fCrouchTimestamp[iClient] = fNow + Math_GetRandomFloat(0.23, 0.25);

		// ─── 按段位的战斗削弱（瞄准误差 / 反应时间 / 架枪质量）───
		// 瞄准偏移每 0.12~0.3 秒重抖一次，低段位偏移半径大 → 准星在身体旁边游走
		if (g_fAimErrorRadius[iClient] > 0.0 && fNow >= g_fAimErrNext[iClient])
		{
			float fErrAng = Math_GetRandomFloat(0.0, 2.0 * FLOAT_PI);
			// 高斯化：两个随机数相乘让偏移更常靠近中心、偶尔甩得很远，看起来更像人手抖
			float fErrScale = Math_GetRandomFloat(0.0, 1.0) * Math_GetRandomFloat(0.0, 1.0)
				* g_fAimErrorRadius[iClient];
			// 「边跑边打」的惩罚：移动速度越快，手里的枪越不稳（低段位架枪质量低，会一直在跑）
			float fSpeedMul = 1.0 + (g_fLastSpeed[iClient] / 250.0) * (1.0 - g_fStopQuality[iClient]);
			if (fSpeedMul > 2.5)
				fSpeedMul = 2.5;
			fErrScale *= fSpeedMul;
			g_fAimErrOff[iClient][0] = fErrScale * Cosine(fErrAng);
			g_fAimErrOff[iClient][1] = fErrScale * Sine(fErrAng);
			g_fAimErrOff[iClient][2] = Math_GetRandomFloat(-0.5, 0.5) * g_fAimErrorRadius[iClient] * fSpeedMul;
			g_fAimErrNext[iClient] = fNow + Math_GetRandomFloat(0.12, 0.3);
		}

		// 反应时间：只按「第一次看见」算一次，之后连续开火不再重复等待
		if (g_iSeeTarget[iClient] != g_iTarget[iClient] || !bIsEnemyVisible)
		{
			g_iSeeTarget[iClient] = g_iTarget[iClient];
			g_fFirstSeen[iClient] = fNow;
		}
		// 反应门槛：低段位最长要等 1 秒才允许开枪
		float fReactionGate = ClampFloatValue(g_fReactionTime[iClient], 0.10, 1.00);
		bool bStillReacting = (fNow - g_fFirstSeen[iClient] < fReactionGate);
		// 架枪质量：低段位不执行「停车再打」，一直在跑（跑动时准星被上面的 fSpeedMul 放大）
		bool bCanAutoStop = (Math_GetRandomFloat(0.0, 1.0) < g_fStopQuality[iClient]);
		// 架枪质量低到一定程度：不准边跑边打（否则低段位火力输出反而比原来更高）
		// 0.30 与 csgo_game.py 的 BOT_SPRAY_WHILE_MOVING_MIN_STOP 保持一致
		bool bSprayWhileMoving = (g_fStopQuality[iClient] >= 0.30);
		// 记录本帧速度供下一帧的偏移放大使用（减少一次速度读取）
		g_fLastSpeed[iClient] = fSpeed;
		// 诊断用：最近一次的对准度与距离（1.0 = 准星正好压在瞄准点上）
		g_fDbgOnTarget[iClient] = fOnTarget;
		g_fDbgDist[iClient] = fTargetDistance;
		// 关键诊断：瞄准点离「玩家实际身体」有多远 —— 判定偏移是否真的生效
		if (IsValidClient(g_iTarget[iClient]) && IsPlayerAlive(g_iTarget[iClient]))
		{
			float fBody[3];
			GetClientAbsOrigin(g_iTarget[iClient], fBody);
			fBody[2] += 40.0;      // 大致抬到躯干高度，便于和瞄准点比较
			g_fDbgAimOffFromBody[iClient] = GetVectorDistance(g_fTargetPos[iClient], fBody);
		}

		// ─── 「空枪」闸门（按段位削枪法的保底手段）───
		// 在「已经对准、本来该开火」时按段位掷一次骰子；命中就**强制停火 0.15~0.4 秒**。
		// 注意：必须停火一段时间才有意义 —— 每帧掷骰子的话，漏掉一帧只是 14ms，
		// 对 70fps 的连发几乎没有影响（这一点踩过坑，特此注明）。
		//   新手档 stopQ≈0.12 → 约 40% 概率停火；大师5级 stopQ=1.0 → 从不触发
		int iMissChance = RoundToNearest((1.0 - g_fStopQuality[iClient]) * 45.0);
		if (iMissChance > 45)
			iMissChance = 45;
		bool bOnTargetNow = (fOnTarget > fAimTolerance && fTargetDistance < 2000.0);
		if (iMissChance > 0 && bOnTargetNow && !bIsReloading && fNow >= g_fMissHoldUntil[iClient]
				&& Math_GetRandomInt(1, 100) <= iMissChance)
		{
			float fHold = Math_GetRandomFloat(0.15, 0.40);
			g_fMissHoldUntil[iClient] = fNow + fHold;
			iButtons &= ~IN_ATTACK;
			g_iDbgMiss[iClient]++;
			g_iDbgBlocks[iClient]++;
			if (DebugLogEnabled())
				DiagLog("%-18s 空枪：停火 %.2fs（本秒第 %d 次）",
					g_szBotName[iClient], fHold, g_iDbgMiss[iClient]);
		}
		else if (fNow < g_fMissHoldUntil[iClient])
		{
			// 停火期间：明确不给开火
			iButtons &= ~IN_ATTACK;
		}

		if (IsRifleOrHeavy(iDefIndex) || IsSprayWeapon(iDefIndex))
		{
			bool bIsSpray = IsSprayWeapon(iDefIndex);

			if (bCanAutoStop && fOnTarget > fAimTolerance && !bIsDucking && fTargetDistance < 2000.0 && !bIsSpray)
				AutoStop(iClient, fVel, fAngles);
			else if (bCanAutoStop && fTargetDistance > 2000.0 && GetEntDataFloat(iClient, g_iFireWeaponOffset) == fNow)
				AutoStop(iClient, fVel, fAngles);
			if (!bStillReacting && fNow >= g_fMissHoldUntil[iClient]
					&& fOnTarget > fAimTolerance && fTargetDistance < 2000.0)
			{
				iButtons &= ~IN_ATTACK;
				if (!bIsReloading && (fSpeed < 50.0
					|| (bIsDucking && bCanAutoStop)
					|| (bIsSpray && bSprayWhileMoving)))
				{
					iButtons |= IN_ATTACK;
					SetEntDataFloat(iClient, g_iFireWeaponOffset, fNow);
					g_iDbgShots[iClient]++;
				}
				else
				{
					g_iDbgBlocks[iClient]++;   // 对准了，但因「还在跑 / 没停稳」被拦下
				}
			}
			else
			{
				g_iDbgBlocks[iClient]++;       // 没对准 / 反应未到 / 正在空枪停火
			}
		}
		else if (iDefIndex == DEFIDX_DEAGLE)
		{
			if (bCanAutoStop && fNow - GetEntDataFloat(iClient, g_iFireWeaponOffset) < 0.15 && !bIsDucking && !bIsReloading)
				AutoStop(iClient, fVel, fAngles);
		}
		else if (iDefIndex == DEFIDX_AWP || iDefIndex == DEFIDX_SSG08)
		{
			// 狙击的「空枪」已由上面的通用闸门处理（g_fMissHoldUntil 停火），这里只负责开火
			if (!bStillReacting && fNow >= g_fMissHoldUntil[iClient]
					&& fTargetDistance < 2750.0 && !bIsReloading
					&& GetEntProp(iClient, Prop_Send, "m_bIsScoped")
					&& fNow - g_fShootTimestamp[iClient] > 0.4
					&& GetClientAimTarget(iClient, true) == g_iTarget[iClient])
			{
				iButtons |= IN_ATTACK;
				SetEntDataFloat(iClient, g_iFireWeaponOffset, fNow);
				g_iDbgShots[iClient]++;
			}
		}

		float fClientLoc[3];
		Array_Copy(g_fBotOrigin[iClient], fClientLoc, 3);
		fClientLoc[2] += HalfHumanHeight;
		if (!bStillReacting && fNow >= g_fMissHoldUntil[iClient] && fNow >= g_fCrouchTimestamp[iClient] && !GetEntProp(g_iActiveWeapon[iClient], Prop_Data, "m_bInReload") && IsPointVisible(fClientLoc, g_fTargetPos[iClient]) && fOnTarget > fAimTolerance && fTargetDistance < 2000.0 && IsRifleOrHeavy(iDefIndex))
			iButtons |= IN_DUCK;

		g_iPrevTarget[iClient] = g_iTarget[iClient];
	}
	else
	{
		g_iPrevTarget[iClient] = g_iTarget[iClient];
	}

	if (DebugLogEnabled())
		DiagFlush(iClient, fNow);
}

public void OnPlayerSpawn(Event eEvent, const char[] szName, bool bDontBroadcast)
{
    int iClient = GetClientOfUserId(eEvent.GetInt("userid"));
    if (!IsValidClient(iClient))
        return;

    SetPlayerTeammateColor(iClient);

    if (g_bRestore)
    {
        SetEntProp(iClient, Prop_Send, "m_iAccount", g_iRestoreMoney);
        ApplyRestoreIfDue();
    }

    if (!IsFakeClient(iClient))
        return;

    if (g_bIsDeathmatch || g_bIsDangerZone)
        return;

    if (g_bIsProBot[iClient])
        ApplyBotProfileTweaks(iClient);

    if (g_bUseUSP[iClient] && GetClientTeam(iClient) == CS_TEAM_CT)
    {
        char szWeapon[32];
        GetClientWeapon(iClient, szWeapon, sizeof(szWeapon));

        if (strcmp(szWeapon, "weapon_hkp2000") == 0)
            ReplaceWeapon(iClient, CS_SLOT_SECONDARY, "weapon_usp_silencer");
    }
}

public void BotMimic_OnPlayerStopsMimicing(int iClient, char[] szName, char[] szCategory, char[] szPath)
{
    g_iDoingSmokeNum[iClient] = -1;
}

public void OnClientDisconnect(int iClient)
{
	g_iProfileRank[iClient] = 0;
	g_iPlayerColor[iClient] = -1;
	g_bIsProBot[iClient] = false;
	g_bUseCZ75[iClient] = false;
	g_bUseUSP[iClient] = false;
	g_bUseM4A1S[iClient] = false;
	g_bDontSwitch[iClient] = false;
	g_bDropWeapon[iClient] = false;
	g_bHasGottenDrop[iClient] = false;
	g_bCheapDrop[iClient] = false;
	g_bThrowGrenade[iClient] = false;
	g_bUncrouch[iClient] = false;
	g_iTarget[iClient] = -1;
	g_iPrevTarget[iClient] = -1;
	g_iDoingSmokeNum[iClient] = -1;
	g_iActiveWeapon[iClient] = -1;
	g_fLookAngleMaxAccel[iClient] = 0.0;
	g_fReactionTime[iClient] = 0.0;
	g_fAggression[iClient] = 0.0;
	g_fShootTimestamp[iClient] = 0.0;
	g_fThrowNadeTimestamp[iClient] = 0.0;
	g_fCrouchTimestamp[iClient] = 0.0;
	g_fSniperRetreatCooldown[iClient] = 0.0;
	g_fWeaponPickupCooldown[iClient] = 0.0;
	g_fNadeLineupCooldown[iClient] = 0.0;
	g_pCurrArea[iClient] = INVALID_NAV_AREA;
	g_szCrosshairCode[iClient][0] = '\0';
}

void ParseMapNades(const char[] szMap)
{
	delete g_aNades;
	g_aNades = new ArrayList(sizeof(NadeLineup));

	char szPath[PLATFORM_MAX_PATH];
	BuildPath(Path_SM, szPath, sizeof(szPath), "configs/bot_nades.txt");
	
	if (!FileExists(szPath))
	{
		PrintToServer("Configuration file %s is not found.", szPath);
		return;
	}
	
	KeyValues hKv = new KeyValues("Nades");
	if (!hKv.ImportFromFile(szPath))
	{
		delete hKv;
		PrintToServer("Unable to parse Key Values file %s.", szPath);
		return;
	}
	
	if (!hKv.JumpToKey(szMap))
	{
		delete hKv;
		PrintToServer("No nades found for %s.", szMap);
		return;
	}
	
	if (!hKv.GotoFirstSubKey())
	{
		delete hKv;
		PrintToServer("Nades are not configured right for %s.", szMap);
		return;
	}
	
	do
	{
		NadeLineup sNade;
		char szTeam[4];

		hKv.GetVector("position", sNade.fPos);
		hKv.GetVector("lookat", sNade.fLook);
		sNade.iDefIndex = hKv.GetNum("nadedefindex");
		hKv.GetString("replay", sNade.szReplay, sizeof(sNade.szReplay));
		sNade.fTimestamp = hKv.GetFloat("timestamp");

		sNade.iTeam = CS_TEAM_NONE;
		hKv.GetString("team", szTeam, sizeof(szTeam));
		if (strcmp(szTeam, "CT", false) == 0)
			sNade.iTeam = CS_TEAM_CT;
		else if (strcmp(szTeam, "T", false) == 0)
			sNade.iTeam = CS_TEAM_T;

		g_aNades.PushArray(sNade);
	}
	while (hKv.GotoNextKey());
	
	delete hKv;
}

public void LoadSDK()
{
	GameData hConf = new GameData("botstuff.games");
	if (hConf == null)
		SetFailState("Failed to find botstuff.games game config.");

	g_pTheBots = SetupAddress(hConf, "TheBots");
	g_iBotTargetSpotOffset = SetupOffset(hConf, "CCSBot::m_targetSpot");
	g_iBotNearbyEnemiesOffset = SetupOffset(hConf, "CCSBot::m_nearbyEnemyCount");
	g_iFireWeaponOffset = SetupOffset(hConf, "CCSBot::m_fireWeaponTimestamp");
	g_iEnemyVisibleOffset = SetupOffset(hConf, "CCSBot::m_isEnemyVisible");
	g_iBotProfileOffset = SetupOffset(hConf, "CCSBot::m_pLocalProfile");
	g_iBotSafeTimeOffset = SetupOffset(hConf, "CCSBot::m_safeTime");
	g_iBotEnemyOffset = SetupOffset(hConf, "CCSBot::m_enemy");
	g_iBotLookAtSpotStateOffset = SetupOffset(hConf, "CCSBot::m_lookAtSpotState");
	g_iBotMoraleOffset = SetupOffset(hConf, "CCSBot::m_morale");
	g_iBotTaskOffset = SetupOffset(hConf, "CCSBot::m_task");
	g_iBotDispositionOffset = SetupOffset(hConf, "CCSBot::m_disposition");

	StartPrepSDKCall(SDKCall_Player);
	PrepSDKCall_SetFromConf(hConf, SDKConf_Signature, "CCSBot::MoveTo");
	PrepSDKCall_AddParameter(SDKType_Vector, SDKPass_Pointer);
	PrepSDKCall_AddParameter(SDKType_PlainOldData, SDKPass_Plain);
	if ((g_hBotMoveTo = EndPrepSDKCall()) == null)
		SetFailState("Failed to create SDKCall: CCSBot::MoveTo");

	StartPrepSDKCall(SDKCall_Entity);
	PrepSDKCall_SetFromConf(hConf, SDKConf_Signature, "CBaseAnimating::LookupBone");
	PrepSDKCall_AddParameter(SDKType_String, SDKPass_Pointer);
	PrepSDKCall_SetReturnInfo(SDKType_PlainOldData, SDKPass_Plain);
	if ((g_hLookupBone = EndPrepSDKCall()) == null)
		SetFailState("Failed to create SDKCall: CBaseAnimating::LookupBone");

	StartPrepSDKCall(SDKCall_Entity);
	PrepSDKCall_SetFromConf(hConf, SDKConf_Signature, "CBaseAnimating::GetBonePosition");
	PrepSDKCall_AddParameter(SDKType_PlainOldData, SDKPass_Plain);
	PrepSDKCall_AddParameter(SDKType_Vector, SDKPass_ByRef, _, VENCODE_FLAG_COPYBACK);
	PrepSDKCall_AddParameter(SDKType_QAngle, SDKPass_ByRef, _, VENCODE_FLAG_COPYBACK);
	if ((g_hGetBonePosition = EndPrepSDKCall()) == null)
		SetFailState("Failed to create SDKCall: CBaseAnimating::GetBonePosition");

	StartPrepSDKCall(SDKCall_Player);
	PrepSDKCall_SetFromConf(hConf, SDKConf_Signature, "CCSBot::IsVisible");
	PrepSDKCall_AddParameter(SDKType_Vector, SDKPass_Pointer);
	PrepSDKCall_AddParameter(SDKType_Bool, SDKPass_Plain);
	PrepSDKCall_AddParameter(SDKType_CBaseEntity, SDKPass_Pointer, VDECODE_FLAG_ALLOWNULL);
	PrepSDKCall_SetReturnInfo(SDKType_Bool, SDKPass_Plain);
	if ((g_hBotIsVisible = EndPrepSDKCall()) == null)
		SetFailState("Failed to create SDKCall: CCSBot::IsVisible");

	StartPrepSDKCall(SDKCall_Player);
	PrepSDKCall_SetFromConf(hConf, SDKConf_Signature, "CCSBot::IsAtHidingSpot");
	PrepSDKCall_SetReturnInfo(SDKType_Bool, SDKPass_Plain);
	if ((g_hBotIsHiding = EndPrepSDKCall()) == null)
		SetFailState("Failed to create SDKCall: CCSBot::IsAtHidingSpot");

	StartPrepSDKCall(SDKCall_Player);
	PrepSDKCall_SetFromConf(hConf, SDKConf_Signature, "CCSBot::EquipBestWeapon");
	PrepSDKCall_AddParameter(SDKType_Bool, SDKPass_Plain);
	if ((g_hBotEquipBestWeapon = EndPrepSDKCall()) == null)
		SetFailState("Failed to create SDKCall: CCSBot::EquipBestWeapon");

	StartPrepSDKCall(SDKCall_Player);
	PrepSDKCall_SetFromConf(hConf, SDKConf_Signature, "CCSBot::SetLookAt");
	PrepSDKCall_AddParameter(SDKType_String, SDKPass_Pointer);
	PrepSDKCall_AddParameter(SDKType_Vector, SDKPass_Plain);
	PrepSDKCall_AddParameter(SDKType_PlainOldData, SDKPass_Plain);
	PrepSDKCall_AddParameter(SDKType_Float, SDKPass_Plain);
	PrepSDKCall_AddParameter(SDKType_Bool, SDKPass_Plain);
	PrepSDKCall_AddParameter(SDKType_Float, SDKPass_Plain);
	PrepSDKCall_AddParameter(SDKType_Bool, SDKPass_Plain);
	if ((g_hBotSetLookAt = EndPrepSDKCall()) == null)
		SetFailState("Failed to create SDKCall: CCSBot::SetLookAt");

	StartPrepSDKCall(SDKCall_Raw);
	PrepSDKCall_SetFromConf(hConf, SDKConf_Signature, "SetCrosshairCode");
	PrepSDKCall_AddParameter(SDKType_PlainOldData, SDKPass_Plain);
	PrepSDKCall_AddParameter(SDKType_String, SDKPass_Pointer);
	if ((g_hSetCrosshairCode = EndPrepSDKCall()) == null)
		SetFailState("Failed to create SDKCall: SetCrosshairCode");

	StartPrepSDKCall(SDKCall_Player);
	PrepSDKCall_SetFromConf(hConf, SDKConf_Virtual, "Weapon_Switch");
	PrepSDKCall_AddParameter(SDKType_CBaseEntity, SDKPass_Pointer, VDECODE_FLAG_ALLOWNULL);
	PrepSDKCall_AddParameter(SDKType_PlainOldData, SDKPass_Plain);
	if ((g_hSwitchWeaponCall = EndPrepSDKCall()) == null)
		SetFailState("Failed to create SDKCall: Weapon_Switch");

	StartPrepSDKCall(SDKCall_Raw);
	PrepSDKCall_SetFromConf(hConf, SDKConf_Signature, "CBotManager::IsLineBlockedBySmoke");
	PrepSDKCall_AddParameter(SDKType_Vector, SDKPass_Pointer);
	PrepSDKCall_AddParameter(SDKType_Vector, SDKPass_Pointer);
	PrepSDKCall_SetReturnInfo(SDKType_Bool, SDKPass_Plain);
	if ((g_hIsLineBlockedBySmoke = EndPrepSDKCall()) == null)
		SetFailState("Failed to create SDKCall: CBotManager::IsLineBlockedBySmoke");

	StartPrepSDKCall(SDKCall_Player);
	PrepSDKCall_SetFromConf(hConf, SDKConf_Signature, "CCSBot::BendLineOfSight");
	PrepSDKCall_AddParameter(SDKType_Vector, SDKPass_Plain);
	PrepSDKCall_AddParameter(SDKType_Vector, SDKPass_Plain);
	PrepSDKCall_AddParameter(SDKType_Vector, SDKPass_ByRef, _, VENCODE_FLAG_COPYBACK);
	PrepSDKCall_AddParameter(SDKType_Float, SDKPass_Plain);
	PrepSDKCall_SetReturnInfo(SDKType_Bool, SDKPass_Plain);
	if ((g_hBotBendLineOfSight = EndPrepSDKCall()) == null)
		SetFailState("Failed to create SDKCall: CCSBot::BendLineOfSight");

	StartPrepSDKCall(SDKCall_Player);
	PrepSDKCall_SetFromConf(hConf, SDKConf_Signature, "CCSBot::ThrowGrenade");
	PrepSDKCall_AddParameter(SDKType_Vector, SDKPass_Pointer);
	if ((g_hBotThrowGrenade = EndPrepSDKCall()) == null)
		SetFailState("Failed to create SDKCall: CCSBot::ThrowGrenade");

	StartPrepSDKCall(SDKCall_Player);
	PrepSDKCall_SetFromConf(hConf, SDKConf_Signature, "CCSPlayer::AddAccount");
	PrepSDKCall_AddParameter(SDKType_PlainOldData, SDKPass_Plain);
	PrepSDKCall_AddParameter(SDKType_Bool, SDKPass_Plain);
	PrepSDKCall_AddParameter(SDKType_Bool, SDKPass_Plain);
	PrepSDKCall_AddParameter(SDKType_String, SDKPass_Pointer);
	if ((g_hAddMoney = EndPrepSDKCall()) == null)
		SetFailState("Failed to create SDKCall: CCSPlayer::AddAccount");

	StartPrepSDKCall(SDKCall_Player);
	PrepSDKCall_SetFromConf(hConf, SDKConf_Signature, "CCSBot::OnAudibleEvent");
	PrepSDKCall_AddParameter(SDKType_PlainOldData, SDKPass_Plain);
	PrepSDKCall_AddParameter(SDKType_CBasePlayer, SDKPass_Plain);
	PrepSDKCall_AddParameter(SDKType_Float, SDKPass_Plain);
	PrepSDKCall_AddParameter(SDKType_PlainOldData, SDKPass_Plain);
	PrepSDKCall_AddParameter(SDKType_Bool, SDKPass_Plain);
	PrepSDKCall_AddParameter(SDKType_Bool, SDKPass_Plain);
	PrepSDKCall_AddParameter(SDKType_Vector, SDKPass_Pointer, VDECODE_FLAG_ALLOWNULL);
	if ((g_hOnAudibleEvent = EndPrepSDKCall()) == null)
		SetFailState("Failed to create SDKCall: CCSBot::OnAudibleEvent");

	StartPrepSDKCall(SDKCall_Player);
	PrepSDKCall_SetFromConf(hConf, SDKConf_Signature, "CCSBot::TryToRetreat");
	PrepSDKCall_AddParameter(SDKType_Float, SDKPass_Plain);
	PrepSDKCall_AddParameter(SDKType_Float, SDKPass_Plain);
	PrepSDKCall_SetReturnInfo(SDKType_Bool, SDKPass_Plain);
	if ((g_hTryToRetreat = EndPrepSDKCall()) == null)
		SetFailState("Failed to create SDKCall: CCSBot::TryToRetreat");

	delete hConf;
}

public void LoadDetours()
{
	GameData hConf = new GameData("botstuff.games");
	if (hConf == null)
	{
		SetFailState("Failed to load botstuff.games gamedata.");
		return;
	}

	SetupDetour(hConf, "CCSBot::SetLookAt", Hook_Pre, CCSBot_SetLookAt);
	SetupDetour(hConf, "CCSBot::PickNewAimSpot", Hook_Post, CCSBot_PickNewAimSpot);
	SetupDetour(hConf, "BotCOS", Hook_Pre, BotCOSandSIN);
	SetupDetour(hConf, "BotSIN", Hook_Pre, BotCOSandSIN);
	SetupDetour(hConf, "CCSBot::GetPartPosition", Hook_Pre, CCSBot_GetPartPosition);
	SetupDetour(hConf, "CCSBot::OnAudibleEvent", Hook_Pre, CCSBot_OnAudibleEvent);
	SetupDetour(hConf, "CCSBot::CanSeeLooseBomb", Hook_Post, CCSBot_CanSeeLooseBomb);

	delete hConf;
}

public int LookupBone(int iEntity, const char[] szName)
{
	return SDKCall(g_hLookupBone, iEntity, szName);
}

public void GetBonePosition(int iEntity, int iBone, float fOrigin[3], float fAngles[3])
{
	SDKCall(g_hGetBonePosition, iEntity, iBone, fOrigin, fAngles);
}

public void BotMoveTo(int iClient, float fOrigin[3], RouteType eRouteType)
{
	// 按段位微调跑位：架枪质量低（低段位）→ 走 SAFEST_ROUTE，容易绕路/晚到，
	// 质量高（高段位）→ 走 FASTEST_ROUTE，直插要位。差距刻意做得比枪法小。
	if (eRouteType == FASTEST_ROUTE && g_fStopQuality[iClient] < 0.5)
		eRouteType = SAFEST_ROUTE;

	SDKCall(g_hBotMoveTo, iClient, fOrigin, eRouteType);
}

bool BotIsVisible(int iClient, float fPos[3], bool bTestFOV, int iIgnore = -1)
{
	return SDKCall(g_hBotIsVisible, iClient, fPos, bTestFOV, iIgnore);
}

public bool BotIsHiding(int iClient)
{
	return SDKCall(g_hBotIsHiding, iClient);
}

public void BotEquipBestWeapon(int iClient, bool bMustEquip)
{
	SDKCall(g_hBotEquipBestWeapon, iClient, bMustEquip);
}

public void BotSetLookAt(int iClient, const char[] szDesc, const float fPos[3], PriorityType ePri, float fDuration, bool bClearIfClose, float fAngleTolerance, bool bAttack)
{
	SDKCall(g_hBotSetLookAt, iClient, szDesc, fPos, ePri, fDuration, bClearIfClose, fAngleTolerance, bAttack);
}

public bool BotBendLineOfSight(int iClient, const float fEye[3], const float fTarget[3], float fBend[3], float fAngleLimit)
{
	return SDKCall(g_hBotBendLineOfSight, iClient, fEye, fTarget, fBend, fAngleLimit);
}

public void BotThrowGrenade(int iClient, const float fTarget[3])
{
	SDKCall(g_hBotThrowGrenade, iClient, fTarget);
}

void BotOnAudibleEvent(int iBot, Event eEvent, int iPlayer, float fRange, PriorityType ePriority, bool bIsHostile, bool bIsFootstep = false, const float fActualOrigin[3] = NULL_VECTOR)
{
	SDKCall(g_hOnAudibleEvent, iBot, eEvent, iPlayer, fRange, ePriority, bIsHostile, bIsFootstep, fActualOrigin);
}

public int BotGetEnemy(int iClient)
{
	return GetEntDataEnt2(iClient, g_iBotEnemyOffset);
}

public void SetCrosshairCode(Address pCCSPlayerResource, int iClient, const char[] szCode)
{
	SDKCall(g_hSetCrosshairCode, pCCSPlayerResource, iClient, szCode);
}

public void AddMoney(int iClient, int iAmount, bool bTrackChange, bool bItemBought, const char[] szItemName)
{
	SDKCall(g_hAddMoney, iClient, iAmount, bTrackChange, bItemBought, szItemName);
}

void SwitchWeapon(int iClient, int iWeapon)
{
	SDKCall(g_hSwitchWeaponCall, iClient, iWeapon, 0);
}

// ─── 诊断日志 ────────────────────────────────────────────────
// 只用于排查问题：configs/bot_stuff.cfg 的 debug_log 非 0 时，把每个 bot 的
// 瞄准强度/开火决策写到 addons/sourcemod/logs/bot_debug.log（按 bot 节流 1 秒一条）。
bool DebugLogEnabled()
{
	return (g_fCfgDebugLog > 0.0);
}

void DiagLog(const char[] szFormat, any ...)
{
	if (!DebugLogEnabled())
		return;

	char szPath[PLATFORM_MAX_PATH];
	BuildPath(Path_SM, szPath, sizeof(szPath), "logs/bot_debug.log");

	char szLine[512];
	VFormat(szLine, sizeof(szLine), szFormat, 2);

	char szStamp[32];
	FormatTime(szStamp, sizeof(szStamp), "%m/%d %H:%M:%S");

	File hFile = OpenFile(szPath, "a");
	if (hFile == null)
		return;
	hFile.WriteLine("[%s] %s", szStamp, szLine);
	delete hFile;
}

// 每个 bot 每 1 秒汇总一条：偏移/架枪/反应 + 实际开火与被拦次数 + 最近一次对准度
void DiagFlush(int iClient, float fNow)
{
	if (!DebugLogEnabled())
		return;
	if (fNow < g_fNextDiagLog[iClient])
		return;

	// SourcePawn 不支持在可变参数调用里直接拼接字面量，这里先合成完整格式串
	char szFmt[256];
	strcopy(szFmt, sizeof(szFmt), "%-18s aimErr=%.1f(off=%.0f,%.0f) stopQ=%.2f reactGate=%.3f");
	StrCat(szFmt, sizeof(szFmt), " | spd=%.0f onTarget=%.4f dist=%.0f 瞄准点离身体=%.0f | 开火%d 拦下%d 空枪%d | %s");

	DiagLog(szFmt,
		g_szBotName[iClient], g_fAimErrorRadius[iClient],
		g_fAimErrOff[iClient][0], g_fAimErrOff[iClient][1],
		g_fStopQuality[iClient], ClampFloatValue(g_fReactionTime[iClient], 0.10, 1.00),
		g_fLastSpeed[iClient], g_fDbgOnTarget[iClient], g_fDbgDist[iClient],
		g_fDbgAimOffFromBody[iClient],
		g_iDbgShots[iClient], g_iDbgBlocks[iClient], g_iDbgMiss[iClient],
		(g_fStopQuality[iClient] >= 0.30) ? "可边跑边打" : "跑动不开枪");

	g_iDbgShots[iClient] = 0;
	g_iDbgBlocks[iClient] = 0;
	g_iDbgMiss[iClient] = 0;
	g_fNextDiagLog[iClient] = fNow + 1.0;
}

bool BotTryToRetreat(int iClient, float fMaxRange = 400.0, float fDuration = -1.0)
{
	return SDKCall(g_hTryToRetreat, iClient, fMaxRange, fDuration);
}

bool IsDefaultPistol(const char[] szWeapon)
{
	return strcmp(szWeapon, "weapon_hkp2000") == 0 || strcmp(szWeapon, "weapon_usp_silencer") == 0 || strcmp(szWeapon, "weapon_glock") == 0;
}

public int Sort_BotMoneyDesc(int iIndex1, int iIndex2, Handle hArray, Handle hHndl)
{
    int iEntry1[2], iEntry2[2];
    GetArrayArray(hArray, iIndex1, iEntry1, sizeof(iEntry1));
    GetArrayArray(hArray, iIndex2, iEntry2, sizeof(iEntry2));

    if (iEntry1[1] > iEntry2[1]) return -1;
    if (iEntry1[1] < iEntry2[1]) return 1;
    return 0;
}

bool IsTopBot(const char[] szName)
{
    for (int i = 0; i < sizeof(g_szTopBotNames); i++)
    {
        if (strcmp(szName, g_szTopBotNames[i]) == 0)
            return true;
    }
    return false;
}

bool CanThrowNade(int iClient)
{
	return (GetGameTime() - g_fThrowNadeTimestamp[iClient] > 5.0 && IsValidEntity(GetPlayerWeaponSlot(iClient, CS_SLOT_GRENADE)));
}

int FindLooseBomb()
{
	int iEnt = -1;
	while ((iEnt = FindEntityByClassname(iEnt, "weapon_c4")) != -1)
	{
		int iOwner = GetEntPropEnt(iEnt, Prop_Send, "m_hOwnerEntity");
		if (!IsValidClient(iOwner))
			return iEnt;
	}
	return -1;
}

bool IsEnemyNearBomb()
{
	for (int i = 1; i <= MaxClients; i++)
	{
		if (!IsValidClient(i) || !IsPlayerAlive(i) || GetClientTeam(i) != CS_TEAM_CT)
			continue;

		float fPos[3];
		GetClientAbsOrigin(i, fPos);
		if (GetVectorDistance(fPos, g_fBombPos) < 500.0)
			return true;
	}
	return false;
}

int FindNadeByDefIndex(int iClient, const int[] iDefIndices, int iCount)
{
	for (int i = 0; i < iCount; i++)
	{
		int iWeapon = eItems_FindWeaponByDefIndex(iClient, iDefIndices[i]);
		if (IsValidEntity(iWeapon))
			return iWeapon;
	}
	return -1;
}

void TryPickupWeapon(int iClient, const char[] szClassname, const int[] iSkipList, int iSkipSize, int iSlot, float fClientEyes[3], float fOrigin[3])
{
	int iWeaponEnt = GetNearestEntity(iClient, szClassname);
	if (!IsValidEntity(iWeaponEnt))
		return;

	int iCurrent = GetPlayerWeaponSlot(iClient, iSlot);
	if (IsValidEntity(iCurrent))
	{
		int iCurrentDef = GetEntProp(iCurrent, Prop_Send, "m_iItemDefinitionIndex");
		for (int i = 0; i < iSkipSize; i++)
		{
			if (iCurrentDef == iSkipList[i])
				return;
		}
	}

	float fLoc[3];
	GetEntPropVector(iWeaponEnt, Prop_Send, "m_vecOrigin", fLoc);

	if (GetVectorLength(fLoc) == 0.0 || !IsPointVisible(fClientEyes, fLoc))
		return;

	if (NavMesh_GetNearestArea(fLoc, false, 50.0, false, true) == INVALID_NAV_AREA)
		return;

	BotMoveTo(iClient, fLoc, FASTEST_ROUTE);

	if (GetVectorDistance(fOrigin, fLoc) < 50.0 && IsValidEntity(iCurrent))
		CS_DropWeapon(iClient, iCurrent, false);
}

stock void SetupDetour(GameData hGameData, const char[] szConf, HookMode eMode, DHookCallback hCallback)
{
	DynamicDetour hDetour = DynamicDetour.FromConf(hGameData, szConf);
	if (!hDetour.Enable(eMode, hCallback))
		SetFailState("Failed to setup detour for %s", szConf);
	delete hDetour;
}

stock int SetupOffset(GameData hGameConfig, const char[] szName)
{
	int iOffset = hGameConfig.GetOffset(szName);
	if (iOffset == -1)
		SetFailState("Failed to get %s offset.", szName);
	return iOffset;
}

stock Address SetupAddress(GameData hGameConfig, const char[] szName)
{
	Address pAddr = hGameConfig.GetAddress(szName);
	if (!pAddr)
		SetFailState("Failed to get %s address.", szName);
	return pAddr;
}

int GetFriendsWithPrimary(int iClient)
{
	int iCount = 0;
	int iTeam = GetClientTeam(iClient);

	for (int i = 1; i <= MaxClients; i++)
	{
		if (i == iClient || !IsValidClient(i))
			continue;

		if (GetClientTeam(i) != iTeam)
			continue;

		if (IsValidEntity(GetPlayerWeaponSlot(i, CS_SLOT_PRIMARY)))
			iCount++;
	}

	return iCount;
}

public int GetNearestGrenade(int iClient)
{
	if (g_bBombPlanted)
		return -1;

	int iClosestNade = -1;
	float fOrigin[3], fDist, fClosestDist = -1.0;

	GetClientAbsOrigin(iClient, fOrigin);

	for (int i = 0; i < g_aNades.Length; i++)
	{
		NadeLineup sNade;
		g_aNades.GetArray(i, sNade);

		if ((GetGameTime() - sNade.fTimestamp) < 25.0)
			continue;

		if (GetClientTeam(iClient) != sNade.iTeam)
			continue;

		int iEntity = eItems_FindWeaponByDefIndex(iClient, sNade.iDefIndex);
		if (!IsValidEntity(iEntity))
			continue;

		fDist = GetVectorDistance(fOrigin, sNade.fPos);
		if (fDist > 250.0)
			continue;

		if (fDist < fClosestDist || fClosestDist == -1.0)
		{
			iClosestNade = i;
			fClosestDist = fDist;
		}
	}

	return iClosestNade;
}

stock int GetNearestEntity(int iClient, const char[] szClassname)
{
	int iNearestEntity = -1, iEntity = -1;
	float fClientOrigin[3], fEntityOrigin[3], fDistance, fNearestDistance = -1.0;
	
	GetClientAbsOrigin(iClient, fClientOrigin);
	
	while ((iEntity = FindEntityByClassname(iEntity, szClassname)) != -1)
	{
		GetEntPropVector(iEntity, Prop_Send, "m_vecOrigin", fEntityOrigin);
		fDistance = GetVectorDistance(fClientOrigin, fEntityOrigin);
		
		if (fDistance < fNearestDistance || fNearestDistance == -1.0)
		{
			iNearestEntity = iEntity;
			fNearestDistance = fDistance;
		}
	}
	
	return iNearestEntity;
}

stock int ReplaceWeapon(int iClient, int iSlot, const char[] szClass, bool bHandleMoney = false)
{
	if (bHandleMoney)
	{
		char szAlias[64];
		strcopy(szAlias, sizeof(szAlias), szClass);
		ReplaceString(szAlias, sizeof(szAlias), "weapon_", "");
		CSWeaponID eWeaponID = CS_AliasToWeaponID(szAlias);
		if (eWeaponID != CSWeapon_NONE)
		{
			int iPrice = CS_GetWeaponPrice(iClient, eWeaponID);
			AddMoney(iClient, -iPrice, true, true, szClass);
		}
	}

	int iWeapon = GetPlayerWeaponSlot(iClient, iSlot);
	
	if (IsValidEntity(iWeapon))
	{
		if (GetEntPropEnt(iWeapon, Prop_Send, "m_hOwnerEntity") != iClient)
			SetEntPropEnt(iWeapon, Prop_Send, "m_hOwnerEntity", iClient);
		
		CS_DropWeapon(iClient, iWeapon, false, true);
		AcceptEntityInput(iWeapon, "Kill");
	}
	
	iWeapon = GivePlayerItem(iClient, szClass);
	
	if (IsValidEntity(iWeapon))
		EquipPlayerWeapon(iClient, iWeapon);
	
	return iWeapon;
}

bool IsPlayerReloading(int iClient)
{
	if (!IsValidEntity(g_iActiveWeapon[iClient]))
		return false;

	if (GetEntProp(g_iActiveWeapon[iClient], Prop_Data, "m_bInReload"))
		return true;

	if (GetEntProp(g_iActiveWeapon[iClient], Prop_Data, "m_iClip1") == 0)
		return true;

	if (GetEntPropFloat(g_iActiveWeapon[iClient], Prop_Send, "m_flNextPrimaryAttack") > GetGameTime())
		return true;

	return false;
}

public void TossCheapDrop(int iUserId)
{
	int iClient = GetClientOfUserId(iUserId);
	if (!IsValidClient(iClient) || !IsPlayerAlive(iClient))
		return;

	int iPrimary = GetPlayerWeaponSlot(iClient, CS_SLOT_PRIMARY);
	if (IsValidEntity(iPrimary))
		CS_DropWeapon(iClient, iPrimary, true);
}

public void BeginQuickSwitch(int iUserId)
{
    int iClient = GetClientOfUserId(iUserId);
    if (!IsValidClient(iClient))
        return;

    SwitchWeapon(iClient, GetPlayerWeaponSlot(iClient, CS_SLOT_KNIFE));
    RequestFrame(FinishQuickSwitch, iUserId);
}

public void FinishQuickSwitch(int iUserId)
{
	int iClient = GetClientOfUserId(iUserId);
	
	if (!IsValidClient(iClient))
		return;
	
	SwitchWeapon(iClient, GetPlayerWeaponSlot(iClient, CS_SLOT_PRIMARY));
}

public Action Timer_AvoidSelfFlash(Handle hTimer, any iUserId)
{
	int iClient = GetClientOfUserId(iUserId);
	if (!IsValidClient(iClient) || !IsPlayerAlive(iClient))
		return Plugin_Stop;

	float fEyePos[3], fEyeAngles[3], fForward[3], fAway[3];
	GetClientEyePosition(iClient, fEyePos);
	GetClientEyeAngles(iClient, fEyeAngles);

	fEyeAngles[1] += (Math_GetRandomFloat(-1.0, 1.0) < 0.0) ? -120.0 : 120.0;
	GetAngleVectors(fEyeAngles, fForward, NULL_VECTOR, NULL_VECTOR);

	fAway[0] = fEyePos[0] + fForward[0] * 1000.0;
	fAway[1] = fEyePos[1] + fForward[1] * 1000.0;
	fAway[2] = fEyePos[2] + fForward[2] * 1000.0;

	BotSetLookAt(iClient, "Avoid Flashbang", fAway, PRIORITY_UNINTERRUPTABLE, 1.5, false, 5.0, false);
	return Plugin_Stop;
}

public Action Timer_EnableSwitch(Handle hTimer, any iUserId)
{
	int iClient = GetClientOfUserId(iUserId);
	
	if (IsValidClient(iClient))
		g_bDontSwitch[iClient] = false;
	
	return Plugin_Stop;
}

public Action Timer_DontForceThrow(Handle hTimer, any iUserId)
{
	int iClient = GetClientOfUserId(iUserId);
	
	if (IsValidClient(iClient))
	{
		g_bThrowGrenade[iClient] = false;
		BotEquipBestWeapon(iClient, true);
	}
	
	return Plugin_Stop;
}

public void DelayThrow(int iUserId)
{
    int iClient = GetClientOfUserId(iUserId);
    
    if (IsValidClient(iClient))
    {
        g_bThrowGrenade[iClient] = true;
        CreateTimer(3.0, Timer_DontForceThrow, iUserId);
    }
}

public void SelectBestTargetPos(int iClient, float fTargetPos[3])
{
	if (!IsValidClient(g_iTarget[iClient]) || !IsPlayerAlive(g_iTarget[iClient]))
		return;

	int iHeadBone = LookupBone(g_iTarget[iClient], "head_0");
	int iSpineBone = LookupBone(g_iTarget[iClient], "spine_3");
	if (iHeadBone < 0 || iSpineBone < 0)
		return;

	bool bShootSpine;
	float fHead[3], fBody[3], fBad[3];
	GetBonePosition(g_iTarget[iClient], iHeadBone, fHead, fBad);
	GetBonePosition(g_iTarget[iClient], iSpineBone, fBody, fBad);

	fHead[2] += 4.0;

	bool bHeadVisible = BotIsVisible(iClient, fHead, false, -1);
	bool bBodyVisible = bHeadVisible && BotIsVisible(iClient, fBody, false, -1);

	if (bHeadVisible)
	{
		if (bBodyVisible)
		{
			if (!IsValidEntity(g_iActiveWeapon[iClient])) 
				return;

			int iDefIndex = GetEntProp(g_iActiveWeapon[iClient], Prop_Send, "m_iItemDefinitionIndex");

			switch (iDefIndex)
			{
				case DEFIDX_AK47, DEFIDX_AUG, DEFIDX_FAMAS, DEFIDX_GALIL, DEFIDX_M249, DEFIDX_M4A4, DEFIDX_MAC10, DEFIDX_P90, DEFIDX_MP5SD, DEFIDX_UMP45, DEFIDX_XM1014, DEFIDX_BIZON, DEFIDX_MAG7, DEFIDX_NEGEV, DEFIDX_SAWEDOFF, DEFIDX_MP7, DEFIDX_MP9, DEFIDX_NOVA, DEFIDX_SG556, DEFIDX_M4A1S,
				     DEFIDX_DEAGLE, DEFIDX_DUALIES, DEFIDX_FIVESEVEN, DEFIDX_GLOCK, DEFIDX_TEC9, DEFIDX_P2000, DEFIDX_P250, DEFIDX_USPS, DEFIDX_CZ75, DEFIDX_REVOLVER:
				{
					bShootSpine = true;   // 削弱：步枪/冲锋枪/手枪一律打身体，不再锁头
				}
				case DEFIDX_AWP, DEFIDX_G3SG1, DEFIDX_SCAR20:
				{
					bShootSpine = true;
				}
			}
		}
	}
	else
	{
		// Head wasn't visible, check other bones.
		for (int b = 0; b < sizeof(g_szBoneNames); b++)
		{
			int iBone = LookupBone(g_iTarget[iClient], g_szBoneNames[b]);
			if (iBone < 0)
				continue;

			GetBonePosition(g_iTarget[iClient], iBone, fHead, fBad);

			if (BotIsVisible(iClient, fHead, false, -1))
				break;
			else
				fHead[2] = 0.0;
		}
	}

	if (bShootSpine)
		Array_Copy(fBody, fTargetPos, 3);
	else
		Array_Copy(fHead, fTargetPos, 3);
}

stock void GetViewVector(const float fVecAngle[3], float fOutPut[3])
{
    fOutPut[0] = Cosine(fVecAngle[1] * FLOAT_PI / 180.0);
    fOutPut[1] = Sine(fVecAngle[1] * FLOAT_PI / 180.0);
    fOutPut[2] = -Sine(fVecAngle[0] * FLOAT_PI / 180.0);
}

stock float AngleNormalize(float fAngle)
{
    fAngle -= RoundToFloor(fAngle / 360.0) * 360.0;

    if (fAngle > 180.0)
        fAngle -= 360.0;
    else if (fAngle < -180.0)
        fAngle += 360.0;

    return fAngle;
}

stock bool IsPointVisible(float fStart[3], float fEnd[3])
{
    TR_TraceRayFilter(fStart, fEnd, MASK_VISIBLE_AND_NPCS, RayType_EndPoint, TraceEntityFilterStuff);
    return TR_GetFraction() >= 0.9;
}

public bool TraceEntityFilterStuff(int iEntity, int iMask)
{
    return iEntity > MaxClients;
}

stock bool ProcessGrenadeThrow(int iClient, float fTarget[3], int iGrenadeEnt = -1)
{
	int iGrenadeSlot = iGrenadeEnt != -1 ? iGrenadeEnt : GetPlayerWeaponSlot(iClient, CS_SLOT_GRENADE);
	if (!IsValidEntity(iGrenadeSlot))
		return false;

	int iNadeDefIndex = GetEntProp(iGrenadeSlot, Prop_Send, "m_iItemDefinitionIndex");

	float fGroundTarget[3];
	fGroundTarget[0] = fTarget[0];
	fGroundTarget[1] = fTarget[1];
	fGroundTarget[2] = fTarget[2];

	float fHeight;
	if (NavMesh_GetGroundHeight(fTarget, fHeight))
		fGroundTarget[2] = fHeight;

	float fLookAt[3];
	if (!SolveGrenadeToss(iClient, fGroundTarget, fLookAt, iNadeDefIndex))
		return false;

	Array_Copy(fLookAt, g_fNadeTarget[iClient], 3);
	Array_Copy(fGroundTarget, g_fNadeSolveTarget[iClient], 3);
	g_iNadeSolveDefIndex[iClient] = iNadeDefIndex;
	g_bNadeResolved[iClient] = false;
	SwitchWeapon(iClient, iGrenadeSlot);
	RequestFrame(DelayThrow, GetClientUserId(iClient));
	return true;
}

bool SolveGrenadeToss(int iClient, const float fTarget[3], float fLookAt[3], int iNadeDefIndex)
{
	float fEyePos[3];
	GetClientEyePosition(iClient, fEyePos);

	float fDelta[3];
	SubtractVectors(fTarget, fEyePos, fDelta);

	float fTargetDist = GetVectorLength(fDelta);
	if (fTargetDist < 250.0)
		return false;

	float fYaw = ArcTangent2(fDelta[1], fDelta[0]) * 180.0 / FLOAT_PI;
	float fGrav = g_cvGravity.FloatValue * 0.4;
	float fThrowSpeed = 750.0 * 0.9;

	float fBestDist = 999999.0;
	float fBestPitch = 0.0;

	for (float fPitch = -75.0; fPitch <= 75.0; fPitch += 3.0)
	{
		float fLaunchPitch = -10.0 + fPitch + FloatAbs(fPitch) * 10.0 / 90.0;

		float fLandPos[3];
		SimulateGrenade(fEyePos, fYaw, fLaunchPitch, fThrowSpeed, fGrav, iNadeDefIndex, fLandPos);

		float fDist = GetVectorDistance(fLandPos, fTarget);
		if (fDist < fBestDist)
		{
			fBestDist = fDist;
			fBestPitch = fPitch;
		}
	}

	if (fBestDist > 500.0)
		return false;

	for (float fPitch = fBestPitch - 3.0; fPitch <= fBestPitch + 3.0; fPitch += 0.5)
	{
		float fLaunchPitch = -10.0 + fPitch + FloatAbs(fPitch) * 10.0 / 90.0;

		float fLandPos[3];
		SimulateGrenade(fEyePos, fYaw, fLaunchPitch, fThrowSpeed, fGrav, iNadeDefIndex, fLandPos);

		float fDist = GetVectorDistance(fLandPos, fTarget);
		if (fDist < fBestDist)
		{
			fBestDist = fDist;
			fBestPitch = fPitch;
		}
	}

	if (fBestDist > 200.0)
		return false;

	float fFinalLandPos[3];
	float fFinalLaunchPitch = -10.0 + fBestPitch + FloatAbs(fBestPitch) * 10.0 / 90.0;
	SimulateGrenade(fEyePos, fYaw, fFinalLaunchPitch, fThrowSpeed, fGrav, iNadeDefIndex, fFinalLandPos);

	fFinalLandPos[2] += 10.0;
	float fTargetRaised[3];
	fTargetRaised[0] = fTarget[0];
	fTargetRaised[1] = fTarget[1];
	fTargetRaised[2] = fTarget[2] + 10.0;

	if (!IsPointVisible(fFinalLandPos, fTargetRaised))
		return false;

	float fDir[3], fAngles[3];
	fAngles[0] = fBestPitch;
	fAngles[1] = fYaw;
	fAngles[2] = 0.0;
	GetAngleVectors(fAngles, fDir, NULL_VECTOR, NULL_VECTOR);

	fLookAt[0] = fEyePos[0] + fDir[0] * 1000.0;
	fLookAt[1] = fEyePos[1] + fDir[1] * 1000.0;
	fLookAt[2] = fEyePos[2] + fDir[2] * 1000.0;

	return true;
}

void SimulateGrenade(const float fEyePos[3], float fYaw, float fLaunchPitch, float fSpeed, float fGravity, int iNadeDefIndex, float fEndPos[3])
{
	float fAngles[3], fDir[3];
	fAngles[0] = fLaunchPitch;
	fAngles[1] = fYaw;
	fAngles[2] = 0.0;

	GetAngleVectors(fAngles, fDir, NULL_VECTOR, NULL_VECTOR);
	NormalizeVector(fDir, fDir);

	float fVel[3], fPos[3], fNext[3];
	fVel[0] = fDir[0] * fSpeed;
	fVel[1] = fDir[1] * fSpeed;
	fVel[2] = fDir[2] * fSpeed;

	// Trace 22 units forward from eye, back up 6 units
	float fSpawn[3];
	fSpawn[0] = fEyePos[0] + fDir[0] * 22.0;
	fSpawn[1] = fEyePos[1] + fDir[1] * 22.0;
	fSpawn[2] = fEyePos[2] + fDir[2] * 22.0;

	float fMins[3] = {-2.0, -2.0, -2.0};
	float fMaxs[3] = {2.0, 2.0, 2.0};

	TR_TraceHullFilter(fEyePos, fSpawn, fMins, fMaxs, MASK_SOLID, TraceEntityFilterStuff);
	float fFrac = TR_GetFraction();
	TR_GetEndPosition(fPos);

	// Only back up if we have enough room (don't push behind eyes)
	if (fFrac * 22.0 > 6.0)
	{
		fPos[0] -= fDir[0] * 6.0;
		fPos[1] -= fDir[1] * 6.0;
		fPos[2] -= fDir[2] * 6.0;
	}

	float fDt = GetTickInterval();
	int iBounces;
	float fDetonateTime = GetNadeDetonateTime(iNadeDefIndex);
	float fThinkInterval = (iNadeDefIndex == DEFIDX_MOLOTOV || iNadeDefIndex == DEFIDX_INCENDIARY) ? 0.1 : 0.2;
	float fNextThink = fThinkInterval;
	float fMolotovMaxSlopeZ = Cosine(DegToRad(g_cvMolotovMaxSlope.FloatValue));

	for (float t = 0.0; t <= 60.0; t += fDt)
	{
		float fNewVelZ = fVel[2] - fGravity * fDt;
		float fAvgVelZ = (fVel[2] + fNewVelZ) * 0.5;

		float fMove[3];
		fMove[0] = fVel[0] * fDt;
		fMove[1] = fVel[1] * fDt;
		fMove[2] = fAvgVelZ * fDt;
		fVel[2] = fNewVelZ;

		fNext[0] = fPos[0] + fMove[0];
		fNext[1] = fPos[1] + fMove[1];
		fNext[2] = fPos[2] + fMove[2];

		TR_TraceHullFilter(fPos, fNext, fMins, fMaxs, MASK_SHOT_HULL, TraceEntityFilterStuff);

		if (TR_GetFraction() != 1.0)
		{
			float fFraction = TR_GetFraction();
			TR_GetEndPosition(fNext);

			float fNormal[3];
			TR_GetPlaneNormal(INVALID_HANDLE, fNormal);
			int iHitEnt = TR_GetEntityIndex();

			// Molotov/incendiary ground detonation
			if ((iNadeDefIndex == DEFIDX_MOLOTOV || iNadeDefIndex == DEFIDX_INCENDIARY) && fNormal[2] >= fMolotovMaxSlopeZ)
			{
				if (iHitEnt == 0 || !IsValidClient(iHitEnt))
				{
					Array_Copy(fNext, fEndPos, 3);
					return;
				}
			}

			// Reflect velocity (PhysicsClipVelocity with overbounce 2.0)
			float fDot = GetVectorDotProduct(fVel, fNormal);
			fVel[0] -= 2.0 * fDot * fNormal[0];
			fVel[1] -= 2.0 * fDot * fNormal[1];
			fVel[2] -= 2.0 * fDot * fNormal[2];

			// STOP_EPSILON - zero out tiny velocity components
			for (int i = 0; i < 3; i++)
			{
				if (fVel[i] > -0.1 && fVel[i] < 0.1)
					fVel[i] = 0.0;
			}

			// Apply elasticity
			float fElasticity = 0.45;
			if (iHitEnt > 0)
			{
				if (IsValidClient(iHitEnt))
					fElasticity *= 0.3;
				else if (HasEntProp(iHitEnt, Prop_Send, "m_flElasticity"))
					fElasticity *= GetEntPropFloat(iHitEnt, Prop_Send, "m_flElasticity");
			}

			if (fElasticity > 0.9)
				fElasticity = 0.9;

			ScaleVector(fVel, fElasticity);

			// Speed dampening on floor hits at high speed
			if (fNormal[2] > 0.7)
			{
				float fSpeedSq = GetVectorDotProduct(fVel, fVel);
				if (fSpeedSq > 96000.0)
				{
					float fVelNorm[3];
					NormalizeVector(fVel, fVelNorm);
					float fDotClamp = GetVectorDotProduct(fVelNorm, fNormal);
					if (fDotClamp > 0.5)
						ScaleVector(fVel, 1.0 - fDotClamp + 0.5);
				}

				if (fSpeedSq < 400.0) // 20^2
				{
					fVel[0] = 0.0;
					fVel[1] = 0.0;
					fVel[2] = 0.0;
					Array_Copy(fNext, fEndPos, 3);
					return;
				}
			}

			// Continue for remainder of tick (traced re-push)
			float fRemaining = (1.0 - fFraction) * fDt;
			if (fRemaining > 0.0)
			{
				float fPush[3];
				fPush[0] = fNext[0] + fVel[0] * fRemaining;
				fPush[1] = fNext[1] + fVel[1] * fRemaining;
				fPush[2] = fNext[2] + fVel[2] * fRemaining;

				TR_TraceHullFilter(fNext, fPush, fMins, fMaxs, MASK_SHOT_HULL, TraceEntityFilterStuff);
				TR_GetEndPosition(fNext);
			}

			iBounces++;
			if (iBounces > 20)
			{
				Array_Copy(fNext, fEndPos, 3);
				return;
			}
		}

		Array_Copy(fNext, fPos, 3);

		// Think-based detonation
		if (t >= fNextThink)
		{
			switch (iNadeDefIndex)
			{
				case DEFIDX_HE, DEFIDX_FLASH:
				{
					if (t >= fDetonateTime)
					{
						Array_Copy(fPos, fEndPos, 3);
						return;
					}
				}
				case DEFIDX_SMOKE:
				{
					if (GetVectorDotProduct(fVel, fVel) <= 0.01) // 0.1^2
					{
						Array_Copy(fPos, fEndPos, 3);
						return;
					}
				}
				case DEFIDX_DECOY:
				{
					if (GetVectorDotProduct(fVel, fVel) < 0.04) // 0.2^2
					{
						Array_Copy(fPos, fEndPos, 3);
						return;
					}
				}
				case DEFIDX_MOLOTOV, DEFIDX_INCENDIARY:
				{
					if (t >= fDetonateTime)
					{
						Array_Copy(fPos, fEndPos, 3);
						return;
					}
				}
			}
			fNextThink = t + fThinkInterval;
		}
	}

	Array_Copy(fPos, fEndPos, 3);
}

float GetNadeDetonateTime(int iNadeDefIndex)
{
	switch (iNadeDefIndex)
	{
		case DEFIDX_HE, DEFIDX_FLASH:
			return 1.5;
		case DEFIDX_MOLOTOV, DEFIDX_INCENDIARY:
			return g_cvMolotovDetonateTime.FloatValue;
	}
	return 60.0; // smoke/decoy detonate by velocity, not time
}

stock bool LineGoesThroughSmoke(const float fFrom[3], const float fTo[3])
{	
    return SDKCall(g_hIsLineBlockedBySmoke, g_pTheBots, fFrom, fTo);
}

stock bool IsRifleOrHeavy(int iDefIndex)
{
	switch (iDefIndex)
	{
		case DEFIDX_AK47, DEFIDX_AUG, DEFIDX_FAMAS, DEFIDX_GALIL, DEFIDX_M249, DEFIDX_M4A4, DEFIDX_NEGEV, DEFIDX_SG556, DEFIDX_M4A1S:
			return true;
	}
	return false;
}

stock bool IsSprayWeapon(int iDefIndex)
{
	switch (iDefIndex)
	{
		case DEFIDX_MAC10, DEFIDX_P90, DEFIDX_MP5SD, DEFIDX_UMP45, DEFIDX_XM1014, DEFIDX_BIZON, DEFIDX_MP7, DEFIDX_MP9:
			return true;
	}
	return false;
}

int GetTeamAverageMoney(int iTeam)
{
	int iTotal, iCount;
	for (int i = 1; i <= MaxClients; i++)
	{
		if (!IsValidClient(i) || !IsPlayerAlive(i) || GetClientTeam(i) != iTeam)
			continue;

		iTotal += GetEntProp(i, Prop_Send, "m_iAccount");
		iCount++;
	}
	return iCount > 0 ? iTotal / iCount : 0;
}

stock bool IsSafe(int iClient)
{
	return IsFakeClient(iClient) && (GetGameTime() - g_fFreezeTimeEnd) < GetEntDataFloat(iClient, g_iBotSafeTimeOffset);
}

stock TaskType GetTask(int iClient)
{
    return IsFakeClient(iClient) ? view_as<TaskType>(GetEntData(iClient, g_iBotTaskOffset)) : view_as<TaskType>(-1);
}

stock DispositionType GetDisposition(int iClient)
{
    return IsFakeClient(iClient) ? view_as<DispositionType>(GetEntData(iClient, g_iBotDispositionOffset)) : view_as<DispositionType>(-1);
}

stock void SetDisposition(int iClient, DispositionType eDisposition)
{
	if(!IsFakeClient(iClient))
		return;
		
	SetEntData(iClient, g_iBotDispositionOffset, eDisposition);
}

stock void SetPlayerTeammateColor(int iClient)
{
	if (GetClientTeam(iClient) <= CS_TEAM_SPECTATOR)
		return;

	if (g_iPlayerColor[iClient] > -1)
		return;

	for (int iColor = 0; iColor < 5; iColor++)
	{
		bool bColorTaken = false;

		for (int iOther = 1; iOther <= MaxClients; iOther++)
		{
			if (!IsValidClient(iOther))
				continue;

			if (GetClientTeam(iOther) != GetClientTeam(iClient))
				continue;

			if (g_iPlayerColor[iOther] == iColor && iOther != iClient)
			{
				bColorTaken = true;
				break;
			}
		}

		if (!bColorTaken)
		{
			g_iPlayerColor[iClient] = iColor;
			return;
		}
	}

	g_iPlayerColor[iClient] = -1;
}

public void AutoStop(int iClient, float fVel[3], float fAngles[3])
{
    float fPlayerVelocity[3], fVelAngle[3];
    GetEntPropVector(iClient, Prop_Data, "m_vecAbsVelocity", fPlayerVelocity);

    float fSpeed = GetVectorLength(fPlayerVelocity);
    if (fSpeed < 1.0)
        return;

    GetVectorAngles(fPlayerVelocity, fVelAngle);
    fVelAngle[1] = fAngles[1] - fVelAngle[1];

    float fDirForward[3];
    GetAngleVectors(fVelAngle, fDirForward, NULL_VECTOR, NULL_VECTOR);

    fVel[0] = -fDirForward[0] * fSpeed;
    fVel[1] = -fDirForward[1] * fSpeed;
}

stock int GetNumWinsToClinch()
{
	int iOvertimePlaying = GameRules_GetProp("m_nOvertimePlaying");
	int iMaxRounds = g_cvMaxRounds.IntValue;
	bool bCanClinch = g_cvCanClinch.BoolValue;
	int iOvertimeMaxRounds = g_cvOTMaxRounds.IntValue;
	
	return (iMaxRounds > 0 && bCanClinch) ? (iMaxRounds / 2) + 1 + iOvertimePlaying * (iOvertimeMaxRounds / 2) : -1;
}

stock bool IsTeamForcing(int iTeam)
{
	return (iTeam == CS_TEAM_T) ? g_bForceT : g_bForceCT;
}

stock bool IsResetRound()
{
	int iMaxRounds = g_cvMaxRounds.IntValue;
	if (g_iCurrentRound == 0 || g_iCurrentRound == iMaxRounds / 2)
		return true;

	int iOTHalf = g_cvOTMaxRounds.IntValue / 2;
	if (iOTHalf > 0 && g_iCurrentRound >= iMaxRounds && (g_iCurrentRound - iMaxRounds) % iOTHalf == 0)
		return true;

	return false;
}

stock bool IsItMyChance(float fChance)
{
    return (fChance > 0.0) && (Math_GetRandomFloat(0.0, 100.0) <= fChance);
}

stock bool IsValidClient(int iClient)
{
	return (iClient > 0 && iClient <= MaxClients && IsClientConnected(iClient) && IsClientInGame(iClient) && !IsClientSourceTV(iClient));
}

void SetNadeTimestamp(int iIndex, float fTime)
{
	NadeLineup sNade;
	g_aNades.GetArray(iIndex, sNade);
	sNade.fTimestamp = fTime;
	g_aNades.SetArray(iIndex, sNade);
}

void ResetNadeTimestamps()
{
	for (int i = 0; i < g_aNades.Length; i++)
	{
		NadeLineup sNade;
		g_aNades.GetArray(i, sNade);
		sNade.fTimestamp = 0.0;
		g_aNades.SetArray(i, sNade);
	}
}

// ─────────────────────────────────────────────────────────────────────────────
// Rank-based dynamic bot difficulty
// RankMe points -> difficulty multipliers, applied to every bot's baseline.
// 现已改为 false：强度基线统一由 configs/bot_stuff.cfg 提供（外部程序按玩家段位写入），
// 避免「RankMe 分数」与「本程序段位分」两套刻度叠加。改回 true 即恢复 RankMe 倍率。
// ─────────────────────────────────────────────────────────────────────────────

bool g_bRankDifficultyEnabled = false;

public APLRes AskPluginLoad2(Handle myself, bool late, char[] error, int errMax)
{
    MarkNativeAsOptional("RankMe_GetPoints");
    return APLRes_Success;
}

// Highest RankMe score among real players (0 = unknown / not loaded yet).
int GetRankPoints()
{
    if (!g_bRankDifficultyEnabled)
        return 0;

    int iBest = 0;
    for (int i = 1; i <= MaxClients; i++)
    {
        if (!IsValidClient(i) || IsFakeClient(i))
            continue;

        int iPoints = RankMe_GetPoints(i);
        if (iPoints > iBest)
            iBest = iPoints;
    }
    return iBest;
}

// Thresholds follow configs/ranks_matchmaking.cfg
// (2200 = Gold Nova I ... 3600 = DMG ... 4500 = Global Elite, start score 3000 = MG1)
void GetRankMultipliers(int iPoints, float &fReactionMul, float &fAccelMul, float &fAggressionAdd)
{
    fReactionMul = 1.0;
    fAccelMul = 1.0;
    fAggressionAdd = 0.0;

    if (iPoints <= 0)
        return;

    if (iPoints >= 4500)        // Global Elite
    {
        fReactionMul = 0.62; fAccelMul = 1.45; fAggressionAdd = 0.20;
    }
    else if (iPoints >= 4000)   // LEM / SMFC
    {
        fReactionMul = 0.70; fAccelMul = 1.35; fAggressionAdd = 0.15;
    }
    else if (iPoints >= 3600)   // DMG / LE
    {
        fReactionMul = 0.78; fAccelMul = 1.25; fAggressionAdd = 0.10;
    }
    else if (iPoints >= 3200)   // MG2 / MGE
    {
        fReactionMul = 0.88; fAccelMul = 1.12; fAggressionAdd = 0.05;
    }
    else if (iPoints >= 2800)   // MG1 / Gold Nova IV
    {
        fReactionMul = 1.00; fAccelMul = 1.00; fAggressionAdd = 0.00;
    }
    else if (iPoints >= 2200)   // Gold Nova I-III
    {
        fReactionMul = 1.15; fAccelMul = 0.85; fAggressionAdd = -0.05;
    }
    else if (iPoints >= 1600)   // Silver Elite ~ Silver IV
    {
        fReactionMul = 1.30; fAccelMul = 0.75; fAggressionAdd = -0.10;
    }
    else                        // Silver I or below
    {
        fReactionMul = 1.45; fAccelMul = 0.65; fAggressionAdd = -0.15;
    }
}

stock float ClampFloatValue(float fValue, float fMin, float fMax)
{
    if (fValue < fMin)
        return fMin;
    if (fValue > fMax)
        return fMax;
    return fValue;
}

// Writes the currently active g_f* values into the engine BotProfile of one bot.
void ApplyBotProfileTweaks(int iClient)
{
    if (!IsValidClient(iClient) || !IsFakeClient(iClient) || !g_bIsProBot[iClient])
        return;

    if (g_iBotProfileOffset <= 0)
        return;

    Address pLocalProfile = view_as<Address>(GetEntData(iClient, g_iBotProfileOffset));
    if (pLocalProfile == Address_Null)
        return;

    //All these offsets are inside BotProfileManager::Init which has strings for every botprofile parameter
    StoreToAddress(pLocalProfile + view_as<Address>(104), view_as<int>(g_fLookAngleMaxAccel[iClient]), NumberType_Int32);
    StoreToAddress(pLocalProfile + view_as<Address>(116), view_as<int>(g_fLookAngleMaxAccel[iClient]), NumberType_Int32);
    StoreToAddress(pLocalProfile + view_as<Address>(84), view_as<int>(g_fReactionTime[iClient]), NumberType_Int32);
    StoreToAddress(pLocalProfile + view_as<Address>(4), view_as<int>(g_fAggression[iClient]), NumberType_Int32);
}

// Rebuilds one bot's live values from its baseline and the current rank score.
void ApplyRankDifficulty(int iClient)
{
    if (!g_bIsProBot[iClient])
        return;

    if (!g_bRankDifficultyEnabled)
    {
        // 基线即最终值：不做倍率缩放，也不做 0.18/800~4500 的裁剪，
        // 保证低段位的迟钝档（反应 >0.6s、拉枪 <2000）不会被裁剪拉强。
        g_fReactionTime[iClient] = g_fBaseReactionTime[iClient];
        g_fLookAngleMaxAccel[iClient] = g_fBaseLookAngleMaxAccel[iClient];
        g_fAggression[iClient] = ClampFloatValue(g_fBaseAggression[iClient], 0.05, 0.95);
        ApplyBotProfileTweaks(iClient);
        return;
    }

    float fReactionMul, fAccelMul, fAggressionAdd;
    GetRankMultipliers(g_iRankPointsApplied, fReactionMul, fAccelMul, fAggressionAdd);

    g_fReactionTime[iClient] = ClampFloatValue(g_fBaseReactionTime[iClient] * fReactionMul, 0.18, 1.30);
    g_fLookAngleMaxAccel[iClient] = ClampFloatValue(g_fBaseLookAngleMaxAccel[iClient] * fAccelMul, 800.0, 4500.0);
    g_fAggression[iClient] = ClampFloatValue(g_fBaseAggression[iClient] + fAggressionAdd, 0.05, 0.95);

    ApplyBotProfileTweaks(iClient);
}

void RefreshAllBotDifficulty()
{
    for (int i = 1; i <= MaxClients; i++)
    {
        if (!IsValidClient(i) || !IsFakeClient(i))
            continue;

        ApplyRankDifficulty(i);
    }
}

// Watches the player's score: any rank up / rank down re-applies difficulty to all bots.
public Action Timer_RankWatch(Handle hTimer, any data)
{
    if (!g_bRankDifficultyEnabled)
        return Plugin_Continue;

    int iPoints = GetRankPoints();
    if (iPoints <= 0 || iPoints == g_iRankPointsApplied)
        return Plugin_Continue;

    g_iRankPointsApplied = iPoints;
    RefreshAllBotDifficulty();

    return Plugin_Continue;
}

// Covers the case where the player's score is read from the database after the bots spawned.
public Action RankMe_OnPlayerLoaded(int iClient)
{
    if (g_bRankDifficultyEnabled)
    {
        int iPoints = GetRankPoints();
        if (iPoints > 0)
        {
            g_iRankPointsApplied = iPoints;
            RefreshAllBotDifficulty();
        }
    }
    return Plugin_Continue;
}