# -*- coding: utf-8 -*-
"""CSGO 结算系统：业务逻辑与图形界面。"""
import os
import sys
import re
import json
import time
import datetime
import random
import math
import shutil
import subprocess
import threading
import tkinter as tk
from tkinter import ttk, messagebox

from .data import weapon_id, Knife_id, glove_id, csgo_item
from .paths import (
    GAME_ROOT, DATA_DIR, SAVE_PATH, INV_PATH, BACKUP_DIR, LOG_DIR,
    SESSION_STATE_PATH, CONSOLE_LOG, CACHE_DIR, CSGO_EXE,
    BOT_STUFF_CFG_PATH, PLAYER_STEAMID,
)

LOG_POLL_INTERVAL = 1.0
# 比赛结束信号（Source 引擎标准输出）
MATCH_END_KEYWORDS = ["Going to intermission..."]
# 自动结算：比赛结束后等这么多秒再自动退出游戏
# （刚进结算画面时引擎可能不理会 quit，且留点时间看比分/结算弹窗）
MATCH_END_QUIT_DELAY = 12
# Game Over 行（含模式 + 比分），如：
# Game Over: competitive random_classic de_overpass score 9:0 after 13 min
GAME_OVER_PATTERN = re.compile(
    r'Game Over:\s*(\w+).*?score\s+(\d+):(\d+)\s+after', re.IGNORECASE
)
# 每回合结束的比分行（带日志时间戳），闪退时作为"闪退前一刻比分"，如：
# L 09/01/2026 - 21:26:34: MatchStatus: Score: 1:0 on map "de_dust2" RoundsPlayed: 1
SCORE_PATTERN = re.compile(
    r'L\s+(\d{2})/(\d{2})/(\d{4})\s*-\s*(\d{2}):(\d{2}):(\d{2}):\s*'
    r'MatchStatus: Score:\s*(\d+):(\d+)\s+on\s+map\s+".+?"\s+RoundsPlayed:\s*(-?\d+)',
    re.IGNORECASE,
)
# 闪退结算窗口（秒）：进程消失前 5 分钟内更新过比分，才视为比赛闪退提前结算
CRASH_SCORE_WINDOW = 300
# 断线/连接失败（客户端侧打印），命中后触发自动重连，不再直接结算：
# "Connection failed after 30 retries." / "Lost connection to server" 等
RECONNECT_PATTERN = re.compile(
    r'Connection failed after \d+ retries'
    r'|Lost connection to server'
    r'|Connection to server timed out'
    r'|Could not connect to',
    re.IGNORECASE,
)
# 一局内自动重连最多尝试次数，超过则按断线前比分兜底结算（防止无限重开）
RECONNECT_MAX_ATTEMPTS = 3
# 软重连（服务器还活着）时等待客户端重新进服的最长秒数
SOFT_RECONNECT_TIMEOUT = 20
# 队伍切换日志，如：
# "玩家名<2><STEAM_1:1:12345678>" switched from team <TERRORIST> to <CT>
TEAM_SWITCH_PATTERN = re.compile(
    r'<(' + re.escape(PLAYER_STEAMID) + r')>.*?switched from team <([A-Za-z_]+)> to <([A-Za-z_]+)>'
)
# 模式映射：日志模式 → 结算模式（统一交给 _normalize_mode 规范化）
MODE_MAP = {"competitive": "匹配", "casual": "休闲", "survival": "头号特训", "skirmish": "跳狙飞人",
            "gungameprogressive": "军备竞赛", "gungametrbomb": "爆破模式", "deathmatch": "死亡竞技"}
# StatTrak 击杀事件，如：
# "玩家名<2><STEAM_1:1:12345678><TERRORIST>" [-1861 1088 33] killed "Saiko<9><BOT><CT>" [-1949 1478 99] with "deagle" (headshot)
# （头号特训里队伍字段可能为空，故队伍段允许空串）
KILL_PATTERN = re.compile(
    r'"([^"]+?)<\d+><([^>]+)><([A-Za-z_]*)>".*?killed "([^"]+?)<\d+><([^>]+)><([A-Za-z_]*)>".*?with "([a-z0-9_]+)"'
)
# 头号特训：玩家进图（此时发 mp_warmup_end 开赛），如：
# "玩家名<2><STEAM_1:1:12345678><>" entered the game
DZ_ENTER_PATTERN = re.compile(
    r'"[^"]*<\d+><' + re.escape(PLAYER_STEAMID) + r'><[^>]*>" entered the game'
)
# 头号特训：有人吃鸡（玩家若没死就是玩家自己赢了）
DZ_WIN_PATTERN = re.compile(r'SFUI_Notice_Survival_Win|won the match', re.IGNORECASE)

# 日志武器内部名 → def_index（枪械 + 刀；默认刀 knife/knife_t 无皮肤库存，不映射）
LOG_WEAPON_DEF = {
    # 手枪
    "deagle": 1, "elite": 2, "fiveseven": 3, "glock": 4, "p250": 36,
    "hkp2000": 32, "tec9": 30, "cz75a": 63, "usp_silencer": 61, "revolver": 64,
    # 步枪
    "ak47": 7, "aug": 8, "awp": 9, "famas": 10, "galilar": 13,
    "m4a1": 16, "m4a1_silencer": 60, "sg556": 39, "ssg08": 40,
    # 重型
    "g3sg1": 11, "scar20": 38, "xm1014": 25, "mag7": 27, "nova": 35,
    "sawedoff": 29, "m249": 14, "negev": 28,
    # 冲锋
    "mp7": 33, "mp9": 34, "mp5sd": 23, "bizon": 26, "mac10": 17,
    "p90": 19, "ump45": 24,
    # 刀（legacy 2018 及之后全部）
    "bayonet": 500, "knife_css": 503, "knife_flip": 505, "knife_gut": 506,
    "knife_karambit": 507, "knife_m9_bayonet": 508, "knife_tactical": 509,
    "knife_falchion": 512, "knife_survival_bowie": 514, "knife_butterfly": 515,
    "knife_push": 516, "knife_cord": 517, "knife_canis": 518, "knife_ursus": 519,
    "knife_gypsy_jackknife": 520, "knife_outdoor": 521, "knife_stiletto": 522,
    "knife_widowmaker": 523, "knife_skeleton": 525,
}

ROUND_GRENADE_WEAPONS = {"hegrenade", "molotov", "incgrenade"}


def _is_knife_weapon(name):
    return isinstance(name, str) and (name.startswith("knife") or name in ("bayonet",))

# Case 类物品 def_index 集合（含 Key Case 的箱+钥匙等所有子类）
def _build_case_defs():
    defs = set()
    for sub, content in csgo_item.get("Case", {}).items():
        if not isinstance(content, dict):
            continue
        for val in content.values():
            if isinstance(val, list):
                for v in val:
                    if isinstance(v, int):
                        defs.add(v)
            elif isinstance(val, int):
                defs.add(val)
    # Coins（Collectible Pins Capsule）按普通物品参与去重（按稀有度给金币）
    for val in csgo_item.get("Case", {}).get("Coins", {}).values():
        if isinstance(val, int):
            defs.discard(val)
    return defs


CASE_DEFS = _build_case_defs()


# Coins（Collectible Pins Capsule）def 集合：去重时按稀有度给金币
def _build_coin_defs():
    defs = set()
    for val in csgo_item.get("Case", {}).get("Coins", {}).values():
        if isinstance(val, int):
            defs.add(val)
    return defs


COIN_DEFS = _build_coin_defs()


# ═══════════════════════════════════════════════
#  数值配置
# ═══════════════════════════════════════════════

# 经验系统
XP_CAP = 1500                                   # 每级经验上限（固定）
# 模式独立成长：经验公式、掉落件数公式、段位分规则均按模式独立。
# XP 倍率：经验 = 我方得分 × 15 × 模式倍率 × (连胜倍数 × 零封倍数)
# 掉落件数 = 基础件数 + 模式等级 // 每N级 + 段位加成(封顶) + 零封 + 地图加成
MODE_PROGRESS_CFG = {
    "匹配":     {"xp_mult": 1.0, "drop_base": 1, "drop_every": 5, "drop_rank_cap": 6},
    "休闲":     {"xp_mult": 0.4, "drop_base": 1, "drop_every": 5, "drop_rank_cap": 6},
    "死亡竞技": {"xp_mult": 0.4, "drop_base": 1, "drop_every": 5, "drop_rank_cap": 6},
    "回防":     {"xp_mult": 0.6, "drop_base": 1, "drop_every": 5, "drop_rank_cap": 6},
    "军备竞赛": {"xp_mult": 0.3, "drop_base": 1, "drop_every": 5, "drop_rank_cap": 6},
    "爆破模式": {"xp_mult": 0.4, "drop_base": 1, "drop_every": 5, "drop_rank_cap": 6},
    "跳狙飞人": {"xp_mult": 0.3, "drop_base": 1, "drop_every": 5, "drop_rank_cap": 6},
    "头号特训": {"xp_mult": 0.5, "drop_base": 1, "drop_every": 5, "drop_rank_cap": 6},
}

# 金币系统
LOTTERY_COST = 50                               # 一次抽奖消耗金币
RARITY_COIN = {1: 2, 2: 5, 3: 10, 4: 20, 5: 25, 6: 50}  # 枪械稀有度 → 金币（1:2 / 2:5 / 3:10 / 4:20 / 5:25 / 6:50）
KNIFE_GLOVE_COIN = 100                          # 刀/手套去重固定金币
AGENT_MUSIC_COIN = 10                           # 探员/音乐盒金币
COIN_RARITY_COIN = {1: 2, 2: 5, 3: 20, 4: 30, 5: 40, 6: 50}  # 硬币稀有度 → 金币
KNIFE_AND_GLOVE_DEFS = set(list(Knife_id.values()) + list(glove_id.values()))  # 刀+手套 def 集合
AGENT_DEFS = {val for val in csgo_item["Agent"].values() if isinstance(val, int)}  # 探员 def 集合

# 排位段位系统：6 大段位 × 每段位 1~5 级 = 30 个小段位
RANK_TIERS = ["新手", "入门熟练", "强大", "高手", "大师", "职业"]     # 大段位（由低到高）
RANK_LEVELS_PER_TIER = 5                                       # 每个大段位 1~5 级
RANK_POINTS_PER_LEVEL = 200                                    # 每个小段位（级）200 分
RANK_TOTAL_LEVELS = len(RANK_TIERS) * RANK_LEVELS_PER_TIER     # 30 个小段位
RANK_MAX_INDEX = RANK_TOTAL_LEVELS - 1                         # 最大下标 29（职业5级）
RANK_MAX_SCORE = RANK_TOTAL_LEVELS * RANK_POINTS_PER_LEVEL - 1 # 满段位分数（封顶）


def rank_index_from_score(score):
    """段位分 → 小段位下标（0 起，0 = 新手1级）。超出自动封顶。"""
    idx = int(score) // RANK_POINTS_PER_LEVEL
    return max(0, min(idx, RANK_MAX_INDEX))


def rank_name_from_score(score):
    """段位分 → (大段位名, 级, 组合名, 小段位下标)。"""
    idx = rank_index_from_score(score)
    tier = RANK_TIERS[idx // RANK_LEVELS_PER_TIER]
    level = idx % RANK_LEVELS_PER_TIER + 1
    return tier, level, f"{tier}{level}级", idx


def rank_drop_bonus(score):
    """段位掉落加成件数：新手1级=0，每升一个小段位 +1（0~29）。
    该加成在乘倍率「之前」加到掉落基础件数上。"""
    return rank_index_from_score(score)


def calc_rank_delta(won, my_score, opp_score, kills, deaths):
    """本局段位分变化（整数，向下取整；失败最低 -0）。
    胜: +(我方胜利回合 - 敌方胜利回合)
    负: -(敌方胜利回合 - 我方胜利回合) × m，其中 m = kd>1 ? 0.5 : 1+kd
    """
    kd = (kills / deaths) if deaths > 0 else float(kills)
    if won:
        return int(math.floor(my_score - opp_score))
    m = 0.5 if kd > 1 else (1 + kd)
    penalty = math.floor((opp_score - my_score) * m)
    return -max(0, int(penalty))

# 抽奖系统：大类概率（单发/十连共用）
LOTTERY_CATEGORIES = [                          # (类型, 概率)
    ("weapon", 0.45),
    ("case", 0.45),
    ("music", 0.048),
    ("agent", 0.048),
    ("knife", 0.002),
    ("glove", 0.002),
]
# 抽奖 case 内部概率分布
LOTTERY_CASE_PROBS = [                          # (case子类, 概率)
    ("Key Case", 0.50),
    ("Package", 0.25),
    ("Sticker Capsule", 0.15),
    ("Coins", 0.05),
    ("patch", 0.05),
]

# 全部可选地图（各模式地图池从这里取子集，顺序即勾选区显示顺序）
MAP_POOL = [
    # 现役竞技图组（mg_active）
    "远古遗迹", "阿努比斯", "炼狱小镇", "荒漠迷城", "核子危机",
    "死亡游乐园", "殒命大厦",
    # 后备拆弹图组（mg_reserves / mg_dust2）
    "炙热沙城2", "托斯卡纳", "列车停靠站", "死城之谜", "运河水城",
    "古堡激战", "圣杯", "博亚德堡",
    # 人质图组（mg_hostage）
    "办公大楼", "办公室", "佣兵训练营", "意大利小镇", "突袭",
    # 军备竞赛图组（mg_armsrace）
    "行李仓库", "修道院", "射击场", "月球基地", "迪兹乐园",
    # 爆破/低重力短图组（mg_demolition / mg_lowgravity）
    "银行", "湖心别墅", "安全屋", "短沙城", "短列车", "短核子",
    "圣马克", "甘蔗园",
    # 头号特训图组（Danger Zone）
    "黑狱", "西罗科",
]
# 地图转盘判定概率（转盘抽出，直接加掉落件数）：+1 50% / +2 25% / +3 14% / +4 8% / +5 3%
MAP_BONUS_PROBS = [                              # (加几件, 概率)
    (1, 0.50),
    (2, 0.25),
    (3, 0.14),
    (4, 0.08),
    (5, 0.03),
]

# 枪械皮肤掉落：先 roll 稀有度，再在该档全部皮肤里均匀抽一件
# 1消费/2工业/3军规/4受限/5保密/6隐秘；红(6)基础仅 0.5%
WEAPON_DROP_RARITY = [
    (1, 0.50),
    (2, 0.25),
    (3, 0.15),
    (4, 0.07),
    (5, 0.025),
    (6, 0.005),
]
# 红保底：连续这么多件枪械皮肤没出红，下一件必红（出红即清零）。
# 基础红率 0.5% 自然期望约 200 件，保底放 100 = 坏运气安全网（有效红率约 1.3%）
WEAPON_RARITY_PITY = 100
# 每局掉落件数（加法，随模式等级线性增长，不设硬封顶）——已迁移到 MODE_PROGRESS_CFG

# 匹配模式（下拉与建房参数会自动跟上；新增模式直接往这里加）
# game_type / game_mode 为 CSGO 官方模式参数，extra_cfg 为该模式追加的控制台指令
MATCH_MODE_CFG = {
    "匹配":   {"game_type": 0, "game_mode": 1, "extra_cfg": []},                                        # 竞技
    "休闲":   {"game_type": 0, "game_mode": 0, "extra_cfg": []},                                        # 休闲
    "死亡竞技": {"game_type": 1, "game_mode": 2, "extra_cfg": ["mp_teammates_are_enemies 1"]},           # 死斗(所有人互为敌人)；进图后被模式初始化重置，最终由cfg/gamemode_deathmatch_server.cfg覆盖为1
    "回防":   {"game_type": 0, "game_mode": 0,
               "extra_cfg": ["sv_skirmish_id 12"], "mapgroup": "mg_skirmish_retakes"},                  # 休闲底盘+skirmish_id 12（game_type 5 是在线匹配容器，离线会卡死）
    "军备竞赛": {"game_type": 1, "game_mode": 0, "extra_cfg": []},                                      # 军备
    "爆破模式": {"game_type": 1, "game_mode": 1, "extra_cfg": []},                                      # 爆破
    "跳狙飞人": {"game_type": 0, "game_mode": 0, "extra_cfg": ["sv_skirmish_id 3"],
                  "mapgroup": "mg_skirmish_flyingscoutsman"},                      # 休闲底盘+skirmish_id 3
    "头号特训": {"game_type": 6, "game_mode": 0,
               "extra_cfg": ["bot_quota 15", "mp_warmuptime 120", "mp_do_warmup_offine 1"]},   # Danger Zone：15人机，离线也开热身（cvar本身拼写就是offine，少一个l）
}
MATCH_MODES = list(MATCH_MODE_CFG.keys())
_MATCH_MODE_CN = {"匹配": "竞技", "休闲": "休闲", "死亡竞技": "死斗", "回防": "回防",
                  "军备竞赛": "军备", "爆破模式": "爆破", "跳狙飞人": "飞人", "头号特训": "特训"}
# 头号特训（Danger Zone）模式参数（game_type, game_mode）
DZ_MODE_GTGM = (6, 0)
# 头号特训：玩家阵亡/吃鸡后等这么多秒再自动退出游戏
DZ_END_QUIT_DELAY = 10


def _normalize_mode(mode):
    """把日志/手动结算传入的模式名统一成 MATCH_MODE_CFG 键，用于按模式查配置与进度。"""
    if not mode:
        return MATCH_MODES[0]
    if mode in MATCH_MODE_CFG:
        return mode
    s = str(mode).lower()
    if "competitive" in s or "竞技" in s or "匹配" in s:
        return "匹配"
    if "casual" in s or "休闲" in s:
        return "休闲"
    if "deathmatch" in s or "死斗" in s or "死亡" in s:
        return "死亡竞技"
    if "retake" in s or "回防" in s:
        return "回防"
    if "arms" in s or "军备" in s:
        return "军备竞赛"
    if "demolition" in s or "爆破" in s:
        return "爆破模式"
    if "lowgrav" in s or "跳狙" in s or "飞人" in s:
        return "跳狙飞人"
    if "survival" in s or "特训" in s or "吃鸡" in s:
        return "头号特训"
    return MATCH_MODES[0]

# ─── 开始对局 / 启动游戏 ───
# CSGO 主程序（csgo_gc 的上一级目录）
# 通过 Steam 启动游戏（CSGO Legacy appid）
STEAM_APP_ID = "4465480"
STEAM_LAUNCH_URL = f"steam://rungameid/{STEAM_APP_ID}"
# NetConsole 远程控制端口：游戏以 -netconport 启动后，
# 运行中可通过 TCP 直接执行建房命令（完美平台同款原理，无需控制台手动输入）
NETCON_PORT = 21212
# 本地服务器端口（LogWatcher 断线后软重连用 connect 127.0.0.1:27015 回到原服务器）
SERVER_PORT = 27015
# 中文地图名 → 游戏地图文件名（控制台 / 启动参数）
MAP_FILE_NAMES = {
    "远古遗迹": "de_ancient",
    "阿努比斯": "de_anubis",
    "炼狱小镇": "de_inferno",
    "荒漠迷城": "de_mirage",
    "核子危机": "de_nuke",
    "死亡游乐园": "de_overpass",
    "殒命大厦": "de_vertigo",
    "托斯卡纳": "de_tuscan",
    "炙热沙城2": "de_dust2",
    "列车停靠站": "de_train",
    "死城之谜": "de_cache",
    "办公大楼": "cs_agency",
    "办公室": "cs_office",
    "佣兵训练营": "cs_militia",
    "意大利小镇": "cs_italy",
    "突袭": "cs_assault",
    "运河水城": "de_canals",
    "古堡激战": "de_cbble",
    "圣杯": "de_chalice",
    "博亚德堡": "de_boyard",
    "行李仓库": "ar_baggage",
    "修道院": "ar_monastery",
    "射击场": "ar_shoots",
    "月球基地": "ar_lunacy",
    "迪兹乐园": "ar_dizzy",
    "银行": "de_bank",
    "湖心别墅": "de_lake",
    "安全屋": "de_safehouse",
    "短沙城": "de_shortdust",
    "短列车": "de_shorttrain",
    "短核子": "de_shortnuke",
    "圣马克": "de_stmarc",
    "甘蔗园": "de_sugarcane",
    "黑狱": "dz_blacksite",
    "西罗科": "dz_sirocco",
}

# 各模式真实地图池（对应游戏内地图组 mg_active / mg_reserves / mg_hostage / mg_demolition / mg_armsrace / mg_lowgravity）
_ACTIVE = ["远古遗迹", "阿努比斯", "炼狱小镇", "荒漠迷城", "核子危机", "死亡游乐园", "殒命大厦"]
_RESERVE_DE = ["炙热沙城2", "托斯卡纳", "列车停靠站", "死城之谜", "运河水城", "古堡激战", "圣杯", "博亚德堡"]
_HOSTAGE = ["办公大楼", "办公室", "佣兵训练营", "意大利小镇", "突袭"]
_AR = ["行李仓库", "修道院", "射击场", "月球基地", "湖心别墅", "圣马克", "安全屋"]
_SHORT_DE = ["银行", "湖心别墅", "安全屋", "短沙城", "圣马克", "甘蔗园"]
MODE_MAP_POOLS = {
    "匹配":   _ACTIVE,
    "休闲":   _ACTIVE + _RESERVE_DE + _HOSTAGE,
    "死亡竞技": _ACTIVE + _RESERVE_DE + _HOSTAGE,
    "回防":   ["炼狱小镇", "荒漠迷城", "炙热沙城2", "核子危机", "死亡游乐园", "列车停靠站", "殒命大厦", "远古遗迹"],
    "军备竞赛": _AR,
    "爆破模式": _SHORT_DE,
    "跳狙飞人": ["湖心别墅", "安全屋", "迪兹乐园", "月球基地", "射击场"],
    "头号特训": ["黑狱", "西罗科"],   # 只有这两张 dz 图有导航网格（人机能动）
}
# 人机数量（自己 + 9 个 = 5v5）与难度（0简单 1普通 2困难 3专家）
# 难度越高爆头率越高；简单=基本不瞄头，配合下方禁步枪/狙击/机枪进一步削弱
BOT_QUOTA = 9
BOT_DIFFICULTY = 0

# 人机强度随段位浮动（只作用于 ProBot，即 bot_rosters.txt 战队名单内的人机）：
#   数值写进 bot_stuff.cfg，由 bot_stuff 插件在建图时（OnMapStart）读取并写入引擎 BotProfile。
#   曲线按 30 个小段位取 7 个锚点分段线性插值：开局明显迟钝、难度增长平缓，
#   职业5级封顶也保留瞄准误差与空枪概率，不做「完美枪法」。
BOT_CURVE_ANCHORS = (0, 5, 10, 15, 20, 25, RANK_MAX_INDEX)
# 普通 ProBot：每个元组依次为 新手1 / 入门熟练1 / 强大1 / 高手1 / 大师1 / 职业1 / 职业5
BOT_PRO_REACTION_MIN = (0.90, 0.83, 0.74, 0.63, 0.52, 0.41, 0.33)
BOT_PRO_REACTION_MAX = (1.00, 0.97, 0.90, 0.80, 0.70, 0.58, 0.46)
BOT_PRO_ACCEL_MIN = (700.0, 820.0, 980.0, 1200.0, 1500.0, 1900.0, 2300.0)
BOT_PRO_ACCEL_MAX = (1100.0, 1350.0, 1700.0, 2150.0, 2700.0, 3400.0, 4100.0)
BOT_PRO_AGGRO_MIN = (0.15, 0.20, 0.26, 0.32, 0.38, 0.44, 0.50)
BOT_PRO_AGGRO_MAX = (0.35, 0.42, 0.50, 0.58, 0.66, 0.74, 0.80)
# 精准度削弱：开火容差（单位，越大越容易空枪）、瞄准抖动、瞄准偏移半径、架枪质量
BOT_PRO_AIM_TOL = (78.0, 70.0, 62.0, 54.0, 47.0, 40.0, 35.0)
BOT_PRO_JITTER = (0.62, 0.59, 0.56, 0.52, 0.49, 0.46, 0.45)
BOT_PRO_AIM_ERROR = (100.0, 92.0, 82.0, 70.0, 57.0, 44.0, 32.0)
BOT_PRO_STOP_QUALITY = (0.08, 0.13, 0.20, 0.30, 0.43, 0.57, 0.70)
# 明星人机（sh1ro / ZywOo / ropz / donk / m0NESY）：同段位小幅上浮，不做质变
BOT_TOP_REACTION_MUL = 0.92
BOT_TOP_ACCEL_MUL = 1.10
BOT_TOP_AGGRO_ADD = 0.04
BOT_TOP_AIM_TOL_SUB = 4.0
BOT_TOP_AIM_ERROR_MUL = 0.88
BOT_TOP_STOP_ADD = 0.05
# 硬边界
BOT_REACTION_FLOOR, BOT_REACTION_CEIL = 0.10, 1.20
BOT_ACCEL_FLOOR, BOT_ACCEL_CEIL = 700.0, 9000.0
BOT_AGGRO_FLOOR, BOT_AGGRO_CEIL = 0.05, 0.95
BOT_AIM_TOL_FLOOR, BOT_AIM_TOL_CEIL = 32.0, 90.0
BOT_JITTER_FLOOR, BOT_JITTER_CEIL = 0.45, 0.75
BOT_AIM_ERROR_FLOOR, BOT_AIM_ERROR_CEIL = 0.0, 160.0
BOT_STOP_QUALITY_FLOOR, BOT_STOP_QUALITY_CEIL = 0.0, 1.0
# 架枪质量低于该值的 bot 不准「边跑边打」（否则低段位火力输出反而比原版更高）
BOT_SPRAY_WHILE_MOVING_MIN_STOP = 0.30


def bot_strength_curve(values, idx):
    """7 锚点分段线性插值（0 新手1级 → 29 职业5级），保证强度单调平滑、无阶跃。"""
    for i in range(len(BOT_CURVE_ANCHORS) - 1):
        left, right = BOT_CURVE_ANCHORS[i], BOT_CURVE_ANCHORS[i + 1]
        if idx <= right:
            ratio = (idx - left) / float(right - left)
            return values[i] + (values[i + 1] - values[i]) * ratio
    return values[-1]


def bot_strength_clamp(val, lo, hi):
    return min(max(val, lo), hi)


def bot_pro_profile(rank_score):
    """按玩家段位换算普通 ProBot 的
    (反应下限, 反应上限, 拉枪下限, 拉枪上限, 侵略下限, 侵略上限)。"""
    idx = rank_index_from_score(rank_score)
    r_min = bot_strength_clamp(bot_strength_curve(BOT_PRO_REACTION_MIN, idx),
                               BOT_REACTION_FLOOR, BOT_REACTION_CEIL)
    r_max = bot_strength_clamp(bot_strength_curve(BOT_PRO_REACTION_MAX, idx),
                               BOT_REACTION_FLOOR, BOT_REACTION_CEIL)
    a_min = bot_strength_clamp(bot_strength_curve(BOT_PRO_ACCEL_MIN, idx),
                               BOT_ACCEL_FLOOR, BOT_ACCEL_CEIL)
    a_max = bot_strength_clamp(bot_strength_curve(BOT_PRO_ACCEL_MAX, idx),
                               BOT_ACCEL_FLOOR, BOT_ACCEL_CEIL)
    g_min = bot_strength_clamp(bot_strength_curve(BOT_PRO_AGGRO_MIN, idx),
                               BOT_AGGRO_FLOOR, BOT_AGGRO_CEIL)
    g_max = bot_strength_clamp(bot_strength_curve(BOT_PRO_AGGRO_MAX, idx),
                               BOT_AGGRO_FLOOR, BOT_AGGRO_CEIL)
    return (round(r_min, 3), round(max(r_min, r_max), 3),
            round(a_min, 1), round(max(a_min, a_max), 1),
            round(g_min, 2), round(max(g_min, g_max), 2))


def bot_top_bot_profile(rank_score):
    """明星人机的单项强度：在普通 ProBot 曲线上小幅上浮。"""
    idx = rank_index_from_score(rank_score)
    reaction = bot_strength_clamp(bot_strength_curve(BOT_PRO_REACTION_MIN, idx) * BOT_TOP_REACTION_MUL,
                                  BOT_REACTION_FLOOR, BOT_REACTION_CEIL)
    accel = bot_strength_clamp(bot_strength_curve(BOT_PRO_ACCEL_MAX, idx) * BOT_TOP_ACCEL_MUL,
                               BOT_ACCEL_FLOOR, BOT_ACCEL_CEIL)
    aggro = bot_strength_clamp(bot_strength_curve(BOT_PRO_AGGRO_MAX, idx) + BOT_TOP_AGGRO_ADD,
                               BOT_AGGRO_FLOOR, BOT_AGGRO_CEIL)
    return round(reaction, 3), round(accel, 1), round(aggro, 2)


def bot_pro_aim_profile(rank_score):
    """普通 ProBot 的 (开火容差单位, 瞄准抖动幅度)。"""
    idx = rank_index_from_score(rank_score)
    tol = bot_strength_curve(BOT_PRO_AIM_TOL, idx)
    jit = bot_strength_curve(BOT_PRO_JITTER, idx)
    return (round(bot_strength_clamp(tol, BOT_AIM_TOL_FLOOR, BOT_AIM_TOL_CEIL), 1),
            round(bot_strength_clamp(jit, BOT_JITTER_FLOOR, BOT_JITTER_CEIL), 3))


def bot_top_aim_profile(rank_score):
    """明星人机的开火容差：同段位比普通 ProBot 紧一点点（更准）。"""
    idx = rank_index_from_score(rank_score)
    tol = bot_strength_curve(BOT_PRO_AIM_TOL, idx) - BOT_TOP_AIM_TOL_SUB
    return round(bot_strength_clamp(tol, BOT_AIM_TOL_FLOOR, BOT_AIM_TOL_CEIL), 1)


def bot_pro_accuracy_profile(rank_score):
    """普通 ProBot 的 (瞄准偏移半径, 架枪质量)。"""
    idx = rank_index_from_score(rank_score)
    err = bot_strength_curve(BOT_PRO_AIM_ERROR, idx)
    stop = bot_strength_curve(BOT_PRO_STOP_QUALITY, idx)
    return (round(bot_strength_clamp(err, BOT_AIM_ERROR_FLOOR, BOT_AIM_ERROR_CEIL), 1),
            round(bot_strength_clamp(stop, BOT_STOP_QUALITY_FLOOR, BOT_STOP_QUALITY_CEIL), 2))


def bot_top_accuracy_profile(rank_score):
    """明星人机的 (瞄准偏移半径, 架枪质量)，同段位略准一点。"""
    idx = rank_index_from_score(rank_score)
    err = bot_strength_curve(BOT_PRO_AIM_ERROR, idx) * BOT_TOP_AIM_ERROR_MUL
    stop = bot_strength_curve(BOT_PRO_STOP_QUALITY, idx) + BOT_TOP_STOP_ADD
    return (round(bot_strength_clamp(err, BOT_AIM_ERROR_FLOOR, BOT_AIM_ERROR_CEIL), 1),
            round(bot_strength_clamp(stop, BOT_STOP_QUALITY_FLOOR, BOT_STOP_QUALITY_CEIL), 2))


def _update_bot_cfg_section(text, section, values):
    """把 bot_stuff.cfg 中某一节（ProBot / TopBot）的键值替换为 values；
    键不存在时在该节末尾补写；找不到该节则原样返回。"""
    m = re.search(r'"%s"\s*\{[^{}]*\}' % re.escape(section), text, re.S)
    if not m:
        return text
    block = m.group(0)
    for key, val in values.items():
        pattern = r'("%s"\s+")([^"]*)(")' % re.escape(key)
        if re.search(pattern, block):
            block = re.sub(pattern, lambda mm, v=val: mm.group(1) + v + mm.group(3), block)
        else:
            block = block.rstrip()[:-1].rstrip() + f'\n        "{key}"        "{val}"\n    }}'
    return text[:m.start()] + block + text[m.end():]


RESTORE_MONEY = 10000


def _upsert_cfg_section(text, section, values):
    if re.search(r'"%s"\s*\{' % re.escape(section), text):
        return _update_bot_cfg_section(text, section, values)
    body = ''.join(f'        "{k}"        "{v}"\n' for k, v in values.items())
    block = f'    "{section}"\n    {{\n{body}    }}\n'
    idx = text.rfind('}')
    return text[:idx] + block + text[idx:]


def write_restore_cfg(carry):
    path = BOT_STUFF_CFG_PATH
    if not os.path.isfile(path):
        return False
    try:
        with open(path, 'r', encoding='utf-8') as f:
            text = f.read()
    except OSError:
        return False
    total_kills = sum(int(n) for n in (carry.get("kills") or {}).values())
    values = {
        "enabled": "1",
        "steamid": PLAYER_STEAMID,
        "ct_score": str(int(carry.get("ct", 0) or 0)),
        "t_score": str(int(carry.get("t", 0) or 0)),
        "kills": str(total_kills),
        "deaths": str(int(carry.get("deaths", 0) or 0)),
        "money": str(RESTORE_MONEY),
    }
    new_text = _upsert_cfg_section(text, "Restore", values)
    if new_text != text:
        try:
            with open(path, 'w', encoding='utf-8') as f:
                f.write(new_text)
        except OSError:
            return False
    return True


def clear_restore_cfg():
    path = BOT_STUFF_CFG_PATH
    if not os.path.isfile(path):
        return
    try:
        with open(path, 'r', encoding='utf-8') as f:
            text = f.read()
    except OSError:
        return
    m = re.search(r'\s*"Restore"\s*\{[^{}]*\}', text, re.S)
    if not m:
        return
    try:
        with open(path, 'w', encoding='utf-8') as f:
            f.write(text[:m.start()] + text[m.end():])
    except OSError:
        pass


def apply_bot_strength_by_rank(rank_score):
    """建房前把当前段位对应的人机强度写入 bot_stuff.cfg（普通 ProBot 段 + 明星 TopBot 段）。
    返回 (reaction_min, reaction_max, accel_min, accel_max, aggro_min, aggro_max)；
    文件缺失/写入失败返回 None。
    """
    path = BOT_STUFF_CFG_PATH
    if not os.path.isfile(path):
        return None
    try:
        with open(path, 'r', encoding='utf-8') as f:
            text = f.read()
    except OSError:
        return None
    _r = re.search(r'\s*"Restore"\s*\{[^{}]*\}', text, re.S)
    if _r:
        text = text[:_r.start()] + text[_r.end():]
    r_min, r_max, a_min, a_max, g_min, g_max = bot_pro_profile(rank_score)
    p_tol, p_jitter = bot_pro_aim_profile(rank_score)
    p_err, p_stop = bot_pro_accuracy_profile(rank_score)
    pro_values = {
        "reaction_time_min": f"{r_min:.3f}",
        "reaction_time_max": f"{r_max:.3f}",
        "look_angle_max_accel_min": f"{a_min:.1f}",
        "look_angle_max_accel_max": f"{a_max:.1f}",
        "aggression_min": f"{g_min:.2f}",
        "aggression_max": f"{g_max:.2f}",
        "aim_tolerance": f"{p_tol:.1f}",
        # aim_jitter 写在 ProBot 段，但对所有 bot 生效（插件抖动钩子没有 bot 参数）
        "aim_jitter": f"{p_jitter:.3f}",
        # 枪法准度：瞄准点随机偏移半径 + 架枪质量（插件按这两个值削枪法）
        "aim_error": f"{p_err:.1f}",
        "stop_quality": f"{p_stop:.2f}",
        # 诊断日志开关（1 = 每个 bot 每秒写一条 bot_debug.log，排查时可临时改 1）
        "debug_log": "0",
    }
    t_reaction, t_accel, t_aggro = bot_top_bot_profile(rank_score)
    t_err, t_stop = bot_top_accuracy_profile(rank_score)
    top_values = {
        "reaction_time": f"{t_reaction:.3f}",
        "look_angle_max_accel": f"{t_accel:.1f}",
        "aggression": f"{t_aggro:.2f}",
        "aim_tolerance": f"{bot_top_aim_profile(rank_score):.1f}",
        "aim_error": f"{t_err:.1f}",
        "stop_quality": f"{t_stop:.2f}",
    }
    new_text = _update_bot_cfg_section(text, "ProBot", pro_values)
    new_text = _update_bot_cfg_section(new_text, "TopBot", top_values)
    if new_text != text:
        try:
            with open(path, 'w', encoding='utf-8') as f:
                f.write(new_text)
        except OSError:
            return None
    return (r_min, r_max, a_min, a_max, g_min, g_max)


# 掉落数量规则
TYPE1_BASE = 1                                  # 第一种基础数量
TYPE1_PER_LEVEL = 1                             # 第一种：每升1级 +1
TYPE2_BASE = 1                                  # 第二种基础数量
TYPE2_PER_10_LEVEL = 1                          # 第二种：每升10级 +1

# 第一种掉落比例
CASE_KEY_CASE_RATE = 0.70                       # 70% Key Case（箱子+钥匙）
CASE_PACKAGE_RATE = 0.30                        # 30% Package（只给包）

# 第二种掉落概率（独立判定）
TYPE2_PROBS = [                                 # (类型, 概率)
    ("agent", 0.20),
    ("music", 0.20),
    ("coins", 0.15),
    ("sticker", 0.20),
    ("patch", 0.15),
]


# ═══════════════════════════════════════════════
#  掉落池动态构建（唯一数据源 csgo_item）
# ═══════════════════════════════════════════════

def _key_cases():
    """[(箱子名, 箱def, 钥匙def)] - Key Case"""
    out = []
    for name, val in csgo_item["Case"]["Key Case"].items():
        if isinstance(val, list) and len(val) >= 2:
            out.append((name, val[0], val[1]))
    return out


def _flat_pool(category, sub):
    """返回 [(名, def)] 平铺列表"""
    out = []
    for name, val in csgo_item[category][sub].items():
        if isinstance(val, list):
            out.append((name, val[0]))
        else:
            out.append((name, val))
    return out


def _package_pool():
    return _flat_pool("Case", "Package")


def _sticker_pool():
    return _flat_pool("Case", "Sticker Capsule")


def _coins_pool():
    return _flat_pool("Case", "Coins")


def _patch_pool():
    return _flat_pool("Case", "patch")


def _music_pool():
    """[(音乐名, def_index)] - Music Kit 为单层结构"""
    out = []
    for name, val in csgo_item["Music Kit"].items():
        out.append((name, val))
    return out


def _agent_pool():
    """[(探员名, def_index)] - Agent 为单层结构"""
    out = []
    for name, val in csgo_item["Agent"].items():
        out.append((name, val))
    return out


# ═══════════════════════════════════════════════
#  save.json 读写
# ═══════════════════════════════════════════════

def default_save():
    return {
        "level": 0,
        "xp": 0,
        "coin": 0,
        "rank_score": 0,                          # 排位段位分（0 = 新手1级；每 200 分一个小段位）
        "total_rounds": 0,
        "win_streak": 0,                          # 连胜局数（失败清零；参与经验倍率：连胜N局=1+(N-1)×0.5，封顶3.0）
        # 模式独立进度：每个模式有自己的等级、经验、连胜
        "mode_progress": {m: {"level": 0, "xp": 0, "win_streak": 0} for m in MATCH_MODES},
        # 待结算掉落：每次识别到比赛结束累积到这里，点"总结算"后写入 inventory.txt
        # 元素格式: {"type": 掉落类型, "def_index": 物品def, "music_id": 音乐id(可选)}
        "pending_drops": [],
        # StatTrak 待入账击杀：{武器def_index: 击杀数}，每局结算累积，总结算时写入对应暗金物品的 80 属性
        "pending_stattrak": {},
        # 匹配地图记忆：{"map": 地图名, "bonus": 转盘加成件数}，选完图保存，结算后清除
        "map_info": None,
        # 匹配设置：当前模式 + 勾选进随机池的地图（默认全选）
        "match_mode": "匹配",
        "map_sel": {},
        "locked": [],
        "marks": {},
        "pity_weapon": 0,
        "tasks": {"daily": {"date": "", "list": []},
                  "weekly": {"week": "", "list": []}},
        "checkin": {"week": "", "layout": [], "claimed": [False] * 7,
                    "streak_weeks": 0, "last_date": ""},
        "catalog": {"seen": []},
        "stats": {"since": "", "kills_by_weapon": {}, "deaths": 0,
                  "wins": 0, "losses": 0, "draws": 0, "rounds": 0,
                  "coin_earned": 0, "coin_spent": 0, "drops": 0},
        "history": [],
    }


def load_save():
    if os.path.exists(SAVE_PATH):
        try:
            with open(SAVE_PATH, 'r', encoding='utf-8') as f:
                data = json.load(f)
            d = default_save()
            d.update({k: data[k] for k in d if k in data})
            # 兼容：旧存档没有 mode_progress 时，把全局 level/xp/win_streak 迁移到"匹配"模式
            mp = data.get("mode_progress")
            if not isinstance(mp, dict):
                d["mode_progress"] = {m: {"level": 0, "xp": 0, "win_streak": 0} for m in MATCH_MODES}
                d["mode_progress"]["匹配"] = {
                    "level": data.get("level", 0),
                    "xp": data.get("xp", 0),
                    "win_streak": data.get("win_streak", 0),
                }
            else:
                # 确保所有模式都有进度（后续新增模式时自动补 0）
                for m in MATCH_MODES:
                    if m not in d.get("mode_progress", {}):
                        d["mode_progress"][m] = {"level": 0, "xp": 0, "win_streak": 0}
            for key in ("tasks", "checkin", "catalog", "stats"):
                saved = data.get(key)
                if isinstance(saved, dict):
                    base = default_save()[key]
                    merged = dict(base)
                    merged.update(saved)
                    d[key] = merged
            return d
        except Exception:
            pass
    return default_save()


def save_data(data):
    with open(SAVE_PATH, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _day_key(now):
    return now.strftime('%Y-%m-%d')


def _week_key(now):
    monday = now - datetime.timedelta(days=now.weekday())
    return monday.strftime('%Y-%m-%d')


WEAR_TIERS = ((0.07, "崭新出厂"), (0.15, "略有磨损"), (0.38, "久经沙场"),
              (0.45, "破损不堪"), (1.01, "战痕累累"))


def wear_tier_name(wear):
    try:
        value = float(wear)
    except (TypeError, ValueError):
        return ""
    for bound, name in WEAR_TIERS:
        if value < bound:
            return name
    return "战痕累累"


def wear_text(wear, digits=4):
    try:
        value = float(wear)
    except (TypeError, ValueError):
        return str(wear)
    tier = wear_tier_name(value)
    base = f"{value:.{digits}f}"
    return f"{base} {tier}" if tier else base


CHECKIN_COIN_MIN = 50
CHECKIN_COIN_MAX = 300
CHECKIN_ITEM_DAYS = 3
CHECKIN_ITEM_BONUS = 200
HISTORY_MAX = 200


def _roll_keycase():
    name, val = random.choice(list(csgo_item["Case"]["Key Case"].items()))
    return name, val[0], val[1]


def _gen_checkin_layout():
    slots = list(range(7))
    random.shuffle(slots)
    item_days = set(slots[:CHECKIN_ITEM_DAYS])
    crate_day = slots[CHECKIN_ITEM_DAYS]
    bonus_day = random.choice(slots[:CHECKIN_ITEM_DAYS])
    layout = []
    for i in range(7):
        if i == crate_day:
            layout.append({"type": "crate"})
        elif i in item_days:
            layout.append({"type": "item",
                           "bonus": CHECKIN_ITEM_BONUS if i == bonus_day else 0})
        else:
            layout.append({"type": "coin",
                           "amount": random.randint(CHECKIN_COIN_MIN, CHECKIN_COIN_MAX)})
    return layout


def ensure_checkin(data, now=None):
    now = now or datetime.datetime.now()
    ci = data.setdefault("checkin", dict(default_save()["checkin"]))
    ci.setdefault("claimed", [False] * 7)
    if len(ci["claimed"]) != 7:
        ci["claimed"] = [False] * 7
    ci.setdefault("streak_weeks", 0)
    ci.setdefault("last_date", "")
    wk = _week_key(now)
    if ci.get("week") != wk or not ci.get("layout"):
        ci["week"] = wk
        ci["layout"] = _gen_checkin_layout()
        ci["claimed"] = [False] * 7
    return ci


def claim_checkin(data, idx=None, now=None):
    now = now or datetime.datetime.now()
    ci = ensure_checkin(data, now)
    today_idx = now.weekday()
    if idx is None:
        idx = today_idx
    if idx != today_idx:
        return None, "只能签到今天这一天"
    if ci["claimed"][idx]:
        return None, "今天已经签到过了"
    today_s = _day_key(now)
    last = ci.get("last_date", "")
    if last == today_s:
        return None, "今天已经签到过了"
    if last:
        try:
            last_dt = datetime.datetime.strptime(last, '%Y-%m-%d')
            gap = (now.date() - last_dt.date()).days
        except ValueError:
            gap = 1
        if gap > 1:
            ci["streak_weeks"] = 0
    mult = 1 + int(ci.get("streak_weeks", 0))
    slot = ci["layout"][idx]
    pending = data.setdefault("pending_drops", [])
    coin_gain = 0
    entries = []
    if slot["type"] == "coin":
        coin_gain = slot["amount"] * mult
    elif slot["type"] == "item":
        for _ in range(mult):
            item, label, cat = _lottery_roll()
            if cat == "case" and item.get("kind") == "case":
                pending.append({"kind": "plain", "def_index": item["case_def"],
                                "unack": UNACK_PERIODIC})
                pending.append({"kind": "plain", "def_index": item["key_def"],
                                "unack": UNACK_PERIODIC})
                entries.append(f"📦 {item.get('name', '武器箱')}（箱+钥匙）")
            else:
                item["unack"] = UNACK_PERIODIC
                pending.append(item)
                entries.append(_pretty_label(label))
        if slot.get("bonus"):
            coin_gain += slot["bonus"] * mult
    else:
        name, case_def, key_def = _roll_keycase()
        for _ in range(mult):
            pending.append({"kind": "plain", "def_index": case_def,
                            "unack": UNACK_PERIODIC})
            pending.append({"kind": "plain", "def_index": key_def,
                            "unack": UNACK_PERIODIC})
            entries.append(f"📦 {name}（箱+钥匙）")
    data["coin"] = data.get("coin", 0) + coin_gain
    ci["claimed"][idx] = True
    ci["last_date"] = today_s
    completed = False
    if all(ci["claimed"]):
        ci["streak_weeks"] = int(ci.get("streak_weeks", 0)) + 1
        completed = True
    return {"mult": mult, "coin": coin_gain, "entries": entries,
            "streak_weeks": ci["streak_weeks"], "completed": completed}, "ok"


def _random_weapon():
    weapon = random.choice(list(csgo_item["Weapon"].keys()))
    return weapon, weapon_id[weapon]


def _daily_pool():
    weapon, wdef = _random_weapon()
    return [
        {"type": "kill", "weapon_def": None, "target": 25,
         "desc": "使用任意武器击杀 25 名 Bot", "reward": {"coin": 100}},
        {"type": "kill", "weapon_def": wdef, "target": 10,
         "desc": f"使用 {weapon} 击杀 10 名 Bot", "reward": {"coin": 150}},
        {"type": "match", "result": "win", "target": 1,
         "desc": "赢得 1 局对局", "reward": {"coin": 200}},
        {"type": "match", "result": "any", "target": 2,
         "desc": "完成 2 局对局", "reward": {"coin": 80}},
    ]


def _weekly_pool():
    weapon, wdef = _random_weapon()
    return [
        {"type": "kill", "weapon_def": None, "target": 150,
         "desc": "使用任意武器击杀 150 名 Bot", "reward": {"coin": 600}},
        {"type": "kill", "weapon_def": wdef, "target": 60,
         "desc": f"使用 {weapon} 击杀 60 名 Bot", "reward": {"coin": 800}},
        {"type": "match", "result": "win", "target": 5,
         "desc": "赢得 5 局对局", "reward": {"crate": True}},
        {"type": "match", "result": "any", "target": 10,
         "desc": "完成 10 局对局", "reward": {"coin": 500}},
    ]


def _instantiate_task(tpl):
    t = dict(tpl)
    t["progress"] = 0
    t["claimed"] = False
    return t


def ensure_tasks(data, now=None):
    now = now or datetime.datetime.now()
    tk = data.setdefault("tasks", dict(default_save()["tasks"]))
    daily = tk.setdefault("daily", {"date": "", "list": []})
    if daily.get("date") != _day_key(now):
        daily["date"] = _day_key(now)
        daily["list"] = [_instantiate_task(t) for t in random.sample(_daily_pool(), 3)]
    weekly = tk.setdefault("weekly", {"week": "", "list": []})
    if weekly.get("week") != _week_key(now):
        weekly["week"] = _week_key(now)
        weekly["list"] = [_instantiate_task(t) for t in random.sample(_weekly_pool(), 3)]
    return tk


def progress_tasks(data, kills_by_weapon, won, now=None):
    tk = ensure_tasks(data, now)
    kbw = kills_by_weapon or {}
    total = sum(kbw.values()) if kbw else 0
    for group in (tk["daily"]["list"], tk["weekly"]["list"]):
        for t in group:
            if t.get("claimed"):
                continue
            if t["type"] == "kill":
                wdef = t.get("weapon_def")
                inc = total if wdef is None else int(kbw.get(wdef, 0))
            else:
                result = t.get("result")
                inc = 1 if (result == "any" or (result == "win" and won)) else 0
            if inc:
                t["progress"] = min(t["target"], int(t.get("progress", 0)) + inc)


def claim_task(data, group, index, now=None):
    tk = ensure_tasks(data, now)
    t = tk[group]["list"][index]
    if t.get("claimed"):
        return None, "该奖励已领取"
    if int(t.get("progress", 0)) < t["target"]:
        return None, "任务尚未完成"
    t["claimed"] = True
    reward = t["reward"]
    coin_gain = 0
    entries = []
    pending = data.setdefault("pending_drops", [])
    if reward.get("coin"):
        coin_gain = int(reward["coin"])
    if reward.get("item"):
        item, label, _cat = _lottery_roll()
        item["unack"] = UNACK_PERIODIC
        pending.append(item)
        entries.append(_pretty_label(label))
    if reward.get("crate"):
        name, case_def, key_def = _roll_keycase()
        pending.append({"kind": "plain", "def_index": case_def,
                        "unack": UNACK_PERIODIC})
        pending.append({"kind": "plain", "def_index": key_def,
                        "unack": UNACK_PERIODIC})
        entries.append(f"📦 {name}（箱+钥匙）")
    data["coin"] = data.get("coin", 0) + coin_gain
    return {"coin": coin_gain, "entries": entries}, "ok"


def _cat_owned_keys():
    keys = set()
    try:
        lines = _read_inventory_lines()
    except OSError:
        return keys
    starts = [i for i, l in enumerate(lines) if re.match(r'^\t"\d+"\s*$', l)]
    for s0 in starts:
        s, e = get_block_range(lines, s0)
        dstr = _field(lines, s, e, "def_index")
        paint = _attr(lines, s, e, "6")
        if dstr is None or paint is None:
            continue
        try:
            keys.add(f"{int(dstr)}:{int(float(paint))}")
        except ValueError:
            continue
    return keys


def sync_catalog(data):
    cat = data.setdefault("catalog", {"seen": []})
    seen = set(cat.get("seen", []))
    seen |= _cat_owned_keys()
    cat["seen"] = sorted(seen)
    return cat


def catalog_groups():
    groups = []
    owned = _cat_owned_keys()
    for weapon, skins in csgo_item["Weapon"].items():
        def_index = weapon_id[weapon]
        rows = []
        for skin, val in skins.items():
            paint = val[0] if isinstance(val, tuple) else val
            rarity = val[1] if isinstance(val, tuple) else 1
            key = f"{def_index}:{paint}"
            rows.append({"key": key, "skin": skin, "rarity": rarity,
                         "owned": key in owned})
        groups.append((weapon, def_index, rows))
    return groups, owned


def _default_stats():
    return dict(default_save()["stats"])


def add_stats_settlement(data, kills_by_weapon, deaths, won, skip_rank,
                         drop_count, coin_earned):
    st = data.setdefault("stats", _default_stats())
    if not st.get("since"):
        st["since"] = _day_key(datetime.datetime.now())
    kbw = kills_by_weapon or {}
    skw = st.setdefault("kills_by_weapon", {})
    for wdef, n in kbw.items():
        key = str(int(wdef))
        skw[key] = int(skw.get(key, 0)) + int(n)
    st["deaths"] = int(st.get("deaths", 0)) + int(deaths)
    if skip_rank:
        pass
    elif won is True:
        st["wins"] = int(st.get("wins", 0)) + 1
    elif won is False:
        st["losses"] = int(st.get("losses", 0)) + 1
    else:
        st["draws"] = int(st.get("draws", 0)) + 1
    st["rounds"] = int(st.get("rounds", 0)) + 1
    st["coin_earned"] = int(st.get("coin_earned", 0)) + int(coin_earned)
    st["drops"] = int(st.get("drops", 0)) + int(drop_count)


def add_stats_spent(data, amount):
    st = data.setdefault("stats", _default_stats())
    st["coin_spent"] = int(st.get("coin_spent", 0)) + int(amount)


def append_history(data, record):
    history = data.setdefault("history", [])
    history.append(record)
    if len(history) > HISTORY_MAX:
        del history[:len(history) - HISTORY_MAX]


def on_match_settled(data, ctx):
    kills_by_weapon = ctx.get("kills_by_weapon") or {}
    won = ctx.get("won")
    progress_tasks(data, kills_by_weapon, won)
    add_stats_settlement(
        data, kills_by_weapon, ctx.get("deaths", 0), won,
        ctx.get("skip_rank", False), ctx.get("drop_count", 0),
        ctx.get("coin_earned", 0))
    record = {
        "time": datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        "mode": ctx.get("mode", ""),
        "map": ctx.get("map", ""),
        "my_score": ctx.get("my_score", 0),
        "opp_score": ctx.get("opp_score", 0),
        "kills": ctx.get("total_kills", 0),
        "deaths": ctx.get("deaths", 0),
        "kills_by_weapon": {str(int(k)): int(v) for k, v in kills_by_weapon.items()},
        "won": won,
        "skip_rank": ctx.get("skip_rank", False),
        "rank_delta": ctx.get("rank_delta", 0),
        "rank_name": ctx.get("rank_name", ""),
        "old_rank_name": ctx.get("old_rank_name", ""),
        "xp_gain": ctx.get("xp_gain", 0),
        "old_level": ctx.get("old_level", 0),
        "new_level": ctx.get("new_level", 0),
        "coin_gain": ctx.get("coin_earned", 0),
        "drop_count": ctx.get("drop_count", 0),
        "drops": ctx.get("drop_labels", []),
        "sessions": ctx.get("sessions", 0),
    }
    append_history(data, record)


def _num_attr(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def block_signature(lines, s, e):
    dstr = _field(lines, s, e, 'def_index')
    try:
        def_index = int(dstr) if dstr is not None else None
    except ValueError:
        def_index = None
    a6 = _attr(lines, s, e, '6')
    if a6 is not None:
        p6 = _num_attr(a6)
        p7 = _num_attr(_attr(lines, s, e, '7'))
        p8 = _num_attr(_attr(lines, s, e, '8'))
        return "|".join([
            "w", str(def_index),
            str(int(p6)) if p6 is not None else "",
            str(int(p7)) if p7 is not None else "",
            f"{p8:.6f}" if p8 is not None else "",
        ])
    a166 = _attr(lines, s, e, '166')
    if a166 is not None:
        v = _num_attr(a166)
        return f"m|{int(v) if v is not None else a166}"
    return f"p|{def_index}"


def locked_set():
    return set(load_save().get("locked", []))


def is_block_locked(lines, s, e, locked=None):
    locked = locked if locked is not None else locked_set()
    sig = block_signature(lines, s, e)
    return bool(sig) and sig in locked


def signature_for_inv_id(inv_id):
    target = str(inv_id)
    lines = _read_inventory_lines()
    starts = [i for i, l in enumerate(lines) if re.match(r'^\t"\d+"\s*$', l)]
    for s0 in starts:
        s, e = get_block_range(lines, s0)
        if _field(lines, s, e, 'inventory') == target:
            return block_signature(lines, s, e)
    return None


def set_locked(sig, value):
    if not sig:
        return bool(value)
    data = load_save()
    locked = data.setdefault("locked", [])
    if value:
        if sig not in locked:
            locked.append(sig)
    elif sig in locked:
        locked.remove(sig)
    save_data(data)
    return bool(value)


def toggle_locked(sig):
    if not sig:
        return False
    data = load_save()
    locked = data.setdefault("locked", [])
    if sig in locked:
        locked.remove(sig)
        value = False
    else:
        locked.append(sig)
        value = True
    save_data(data)
    return value


MARK_META = {
    "ACE": ("🏅 回合 ACE", "ACE"),
    "KNIFE_WIN": ("🗡 刀杀决胜", "刀"),
    "NADE_WIN": ("💣 手雷决胜", "雷"),
    "SHUTOUT": ("🧹 零封对手", "零封"),
    "FIRST6": ("🌟 首个隐秘", "首金"),
}
MARK_SIGNIFICANCE = ("FIRST6", "ACE", "KNIFE_WIN", "NADE_WIN", "SHUTOUT")
MARK_DATE_FMT = "%Y-%m-%d"


def marks_set(data=None):
    data = data if data is not None else load_save()
    allmarks = data.get("marks")
    return set(allmarks.keys()) if isinstance(allmarks, dict) else set()


def protected_set(data=None):
    data = data if data is not None else load_save()
    locked = data.get("locked")
    s = set(locked) if isinstance(locked, list) else set()
    return s | marks_set(data)


def marks_for_block(lines, s, e, data=None):
    data = data if data is not None else load_save()
    allmarks = data.get("marks")
    if not isinstance(allmarks, dict):
        return []
    sig = block_signature(lines, s, e)
    records = allmarks.get(sig)
    return records if isinstance(records, list) else []


def commit_pending_marks(pending, data):
    coded = {i: list(it.get("marks") or [])
             for i, it in enumerate(pending) if it.get("marks")}
    if not coded:
        return {}
    lines = _read_inventory_lines()
    starts = [i for i, l in enumerate(lines)
              if re.match(r'^\t"\d+"\s*$', l)]
    new_starts = starts[-len(pending):]
    marks_map = data.get("marks")
    if not isinstance(marks_map, dict):
        marks_map = {}
        data["marks"] = marks_map
    today = datetime.datetime.now().strftime(MARK_DATE_FMT)
    applied = {}
    for idx, codes in coded.items():
        if idx >= len(new_starts):
            continue
        bs, be = get_block_range(lines, new_starts[idx])
        sig = block_signature(lines, bs, be)
        if not sig:
            continue
        existing = marks_map.get(sig)
        if not isinstance(existing, list):
            existing = []
            marks_map[sig] = existing
        recs = []
        for code in codes:
            if code not in MARK_META:
                continue
            if any(isinstance(r, dict) and r.get("code") == code for r in existing):
                continue
            rec = {"code": code, "text": MARK_META[code][0], "date": today}
            existing.append(rec)
            recs.append(rec)
        if recs:
            applied[sig] = recs
    return applied


def get_marks_collection():
    data = load_save()
    allmarks = data.get("marks")
    if not isinstance(allmarks, dict) or not allmarks:
        return []
    lines = _read_inventory_lines()
    collection = []
    for i, l in enumerate(lines):
        if not re.match(r'^\t"\d+"\s*$', l):
            continue
        s, e = get_block_range(lines, i)
        sig = block_signature(lines, s, e)
        records = allmarks.get(sig)
        if not isinstance(records, list) or not records:
            continue
        def_index = _field(lines, s, e, 'def_index')
        a6v = _attr(lines, s, e, '6')
        try:
            rarity = int(_field(lines, s, e, 'rarity'))
        except (TypeError, ValueError):
            rarity = 1
        try:
            if a6v is not None:
                item = {"kind": "weapon", "def_index": int(def_index),
                        "skin_id": int(float(a6v)), "rarity": rarity}
            elif int(def_index) == 1314:
                item = {"kind": "music", "music_id": int(float(_attr(lines, s, e, '166')))}
            else:
                kind = "agent" if int(def_index) > 200 and a6v is None and \
                    _field(lines, s, e, 'rarity') == '6' else "plain"
                item = {"kind": kind, "def_index": int(def_index)}
            name = resolve_item_name(item)
        except Exception:
            name = f"def={def_index}"
        ordered = []
        for code in MARK_SIGNIFICANCE:
            for r in records:
                if isinstance(r, dict) and r.get("code") == code and r not in ordered:
                    ordered.append(r)
        for r in records:
            if r not in ordered:
                ordered.append(r)
        collection.append({"name": name, "rarity": rarity,
                           "records": ordered})
    return collection


# ═══════════════════════════════════════════════
#  运行日志（排查问题用）
# ═══════════════════════════════════════════════
# 每次启动写一份 logs\run_YYYYmmdd_HHMMSS.log，逐行落盘（flush），
# 闪退/异常时也能看到最后发生了什么。logs\latest.log 始终指向本次运行。
RUN_LOG_PATH = None          # 由 init_run_log() 赋值


def _ts():
    return datetime.datetime.now().strftime('%H:%M:%S.%f')[:-3]


def log_line(tag, msg):
    """写一行运行日志（同时打印到 stdout，打包后 console 窗口能看到）。"""
    line = f"[{_ts()}] [{tag}] {msg}"
    try:
        print(line, flush=True)
    except Exception:
        pass
    path = RUN_LOG_PATH
    if not path:
        return
    try:
        with open(path, 'a', encoding='utf-8') as f:
            f.write(line + '\n')
    except Exception:
        pass


def self_check_log_parsing():
    """启动自检：用当前 console.log 反推「能不能正常识别击杀/比分/队伍」。

    只看最近一段（避免大文件拖慢启动），结果写进运行日志。
    这样以后出问题，第一眼就能从日志判断是「识别不到」还是「识别到了但没结算」。
    """
    try:
        if not os.path.isfile(CONSOLE_LOG):
            log("自检：未找到 console.log（还没打过游戏？）")
            return
        with open(CONSOLE_LOG, 'r', encoding='utf-8', errors='ignore') as f:
            lines = f.readlines()
        tail = lines[-20000:]
        kills, deaths, scores, teams, seensid = 0, 0, 0, 0, 0
        weapons = {}
        for line in tail:
            if PLAYER_STEAMID in line:
                seensid += 1
            m = KILL_PATTERN.search(line)
            if m:
                if m.group(2) == PLAYER_STEAMID and m.group(5) == "BOT":
                    wdef = LOG_WEAPON_DEF.get(m.group(7))
                    if wdef is not None:
                        kills += 1
                        weapons[m.group(7)] = weapons.get(m.group(7), 0) + 1
                if m.group(5) == PLAYER_STEAMID:
                    deaths += 1
                continue
            if SCORE_PATTERN.search(line):
                scores += 1
                continue
            if TEAM_SWITCH_PATTERN.search(line):
                teams += 1
        log(f"自检（最近 {len(tail)} 行）：玩家 SteamID 命中 {seensid} 行，"
            f"可识别击杀 {kills}，玩家阵亡 {deaths}，比分行 {scores}，队伍切换 {teams}")
        if weapons:
            log("自检：击杀武器分布 " + "、".join(
                f"{w}×{n}" for w, n in sorted(weapons.items(), key=lambda x: -x[1])))
        if seensid == 0:
            log("自检警告：console.log 里找不到 steamid.txt 中的 SteamID —— "
                "击杀/阵亡将无法统计，请核对 steamid.txt 与游戏内实际 ID")
        elif kills == 0 and scores == 0:
            log("自检警告：能看到 SteamID 但没有识别到击杀/比分 —— "
                "可能是这段日志里还没打完一局，或日志格式有变化")
        else:
            log("自检通过：击杀/比分解析正常")
    except Exception as e:
        log(f"自检异常（不影响使用）: {e}")


class _Log:
    """按标签写日志的小包装，如 run.log.watch('...')。"""
    def __init__(self, tag):
        self.tag = tag

    def __call__(self, msg):
        log_line(self.tag, msg)


log = _Log('APP')
log_watch = _Log('WATCH')
log_settle = _Log('SETTLE')


def init_run_log():
    """开始一次运行的日志：写文件头 + 刷新 logs\\latest.log，并记录关键环境信息。"""
    global RUN_LOG_PATH
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
    except Exception:
        return None
    name = 'run_' + datetime.datetime.now().strftime('%Y%m%d_%H%M%S') + '.log'
    RUN_LOG_PATH = os.path.join(LOG_DIR, name)
    try:
        with open(RUN_LOG_PATH, 'w', encoding='utf-8') as f:
            f.write(f"=== CSGO 结算系统 运行日志 ===\n")
            f.write(f"启动时间: {datetime.datetime.now():%Y-%m-%d %H:%M:%S}\n")
            f.write(f"程序目录: {GAME_ROOT}\n")
            f.write(f"数据目录: {DATA_DIR}\n")
            f.write(f"日志文件: {CONSOLE_LOG}\n")
            f.write(f"玩家 SteamID: {PLAYER_STEAMID}\n")
            f.write(f"frozen(打包运行): {bool(getattr(sys, 'frozen', False))}\n")
            f.write("=" * 60 + "\n")
    except Exception:
        return None
    # latest.log 指向本次运行
    try:
        with open(os.path.join(LOG_DIR, 'latest.log'), 'w', encoding='utf-8') as f:
            f.write(RUN_LOG_PATH + '\n')
    except Exception:
        pass
    log(f"运行日志: {RUN_LOG_PATH}")
    # 顺带记录人机强度配置，便于核对插件实际读到什么
    try:
        if os.path.isfile(BOT_STUFF_CFG_PATH):
            with open(BOT_STUFF_CFG_PATH, encoding='utf-8') as f:
                log("bot_stuff.cfg 当前内容:\n" + f.read().rstrip())
        else:
            log(f"未找到 bot_stuff.cfg: {BOT_STUFF_CFG_PATH}")
    except Exception as e:
        log(f"读取 bot_stuff.cfg 失败: {e}")
    self_check_log_parsing()
    return RUN_LOG_PATH


# ─── 对局进度快照（防闪退丢进度） ───
def load_session_state():
    """读取上次未结算的对局进度（没有或没内容则 None）。

    快照里进度可能存放在两处，任一非空就算有内容：
      · 顶层 ct/t/kills/deaths —— 日志监测线程当前这一段的统计
      · session_carry         —— 已折叠进 carry 的历史部分（断线/闪退累计）
    早期版本只看顶层，导致「进度全在 session_carry 里」时被误判成空，
    重启后恢复出 0 击杀、整段进度丢失 —— 这里必须两处都看。
    """
    try:
        with open(SESSION_STATE_PATH, 'r', encoding='utf-8') as f:
            d = json.load(f)
    except Exception:
        return None
    if not isinstance(d, dict):
        return None
    cur = _norm_carry_dict(d)
    prev = _norm_carry_dict(d.get('session_carry'))
    has_progress = bool(
        cur['kills'] or cur['ct'] or cur['t'] or cur['deaths']
        or prev['kills'] or prev['ct'] or prev['t'] or prev['deaths'])
    return d if has_progress else None


def save_session_state(state):
    """原子落盘对局进度快照。"""
    try:
        tmp = SESSION_STATE_PATH + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
        os.replace(tmp, SESSION_STATE_PATH)
    except Exception as e:
        log_watch(f"写对局进度快照失败: {e}")


def clear_session_state():
    """本局已结算（或干净退出）时清掉快照。"""
    try:
        if os.path.exists(SESSION_STATE_PATH):
            os.remove(SESSION_STATE_PATH)
            log_watch("对局进度快照已清除（本局已结算）")
    except Exception:
        pass


# ─── 中断续算（carry）的落盘 ───
# 快照文件有两种内容，分别由日志监测线程与界面层维护，互不覆盖：
#   顶层 ct/t/kills/deaths/my_team  ← 监测线程当前这一段的统计（_flush_state 写）
#   session_carry                   ← 已经折叠进 carry 的历史部分（界面层写）
# 闪退/断线后如果程序被关掉，下次启动要把两者都读回来，否则那部分进度就丢了。
CARRY_KEYS = ("ct", "t", "kills", "deaths", "sessions", "my_team")


def _norm_carry_dict(carry):
    """把任意来源的 carry 规整成固定结构。"""
    base = {"ct": 0, "t": 0, "kills": {}, "deaths": 0, "sessions": 0, "my_team": None}
    if isinstance(carry, dict):
        for k in ("ct", "t", "deaths", "sessions"):
            try:
                base[k] = int(carry.get(k, 0) or 0)
            except (TypeError, ValueError):
                base[k] = 0
        base["my_team"] = carry.get("my_team")
        k = carry.get("kills")
        if isinstance(k, dict):
            out = {}
            for w, n in k.items():
                try:
                    out[int(w)] = int(n)
                except (TypeError, ValueError):
                    pass
            base["kills"] = out
    return base


def save_app_carry(carry):
    """把界面层的 carry 写进快照文件（保留监测线程写的字段）。"""
    if not carry or not isinstance(carry, dict):
        return
    try:
        data = {}
        if os.path.exists(SESSION_STATE_PATH):
            try:
                with open(SESSION_STATE_PATH, 'r', encoding='utf-8') as f:
                    data = json.load(f) or {}
            except Exception:
                data = {}
        data["session_carry"] = _norm_carry_dict(carry)
        tmp = SESSION_STATE_PATH + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, SESSION_STATE_PATH)
        c = data["session_carry"]
        log(f"carry 已落盘: CT {c['ct']}:{c['t']}，击杀 {sum(c['kills'].values())}，"
            f"阵亡 {c['deaths']}，续算 {c['sessions']} 次")
    except Exception as e:
        log(f"carry 落盘失败: {e}")


# ═══════════════════════════════════════════════
#  inventory.txt 操作
# ═══════════════════════════════════════════════

def _get_max_id(content):
    matches = re.findall(r'"(\d+)"\s*{', content)
    return max(int(m) for m in matches) if matches else 0


def _append_to_inventory(new_blocks):
    with open(INV_PATH, 'r', encoding='utf-8') as f:
        content = f.read()
    content = content.rstrip()
    if content.endswith('}'):
        content = content[:-1].rstrip() + '\n'
        content += new_blocks
        content += '}'
    else:
        content += '\n' + new_blocks
    with open(INV_PATH, 'w', encoding='utf-8') as f:
        f.write(content)


def _ensure_inventory():
    """inventory.txt 不存在时创建空模板（分享给他人即开即用）。"""
    if not os.path.exists(INV_PATH):
        with open(INV_PATH, 'w', encoding='utf-8') as f:
            f.write('"items"\n{\n}\n')


# ═══ 游戏内「新物品」提示 ══════════════════════════════════════════
# 来自插件 csgo_gc 的实现：物品的 inventory 字段除了槽位号，还有一个「未确认」标记位
# （1<<30）。带上这个位，游戏客户端就把该物品当成刚获得还没确认的新物品：
# 进游戏时弹「新物品」窗口，主菜单也会显示「N 件新物品！」，确认后客户端回报位置，
# 插件再把 inventory 写回真实槽位号。字段的低位表示获取方式，只影响提示里的副标题。
UNACK_MASK = 0x40000000
UNACK_DROPPED = 1     # 您发现了：
UNACK_CRAFTED = 2     # 您收到了：
UNACK_TRADED = 3      # 您收到了：
UNACK_PURCHASED = 4   # 您购买了：
UNACK_CRATE = 5       # 您从武器箱中发现了：
UNACK_GIFTED = 6      # 您收到了一份礼物：
UNACK_PERIODIC = 16   # 您获得了：
UNACK_LEVELUP = 20    # 您升级获得了：


def _inv_value(iid, unack):
    """inventory 字段要写的值：unack 为 0 写真实槽位号，否则带上「新物品」标记位。"""
    return f"{UNACK_MASK | int(unack)}" if unack else f"{iid}"


def _is_unack(value):
    """该 inventory 值是不是「新物品」标记（游戏还没确认、插件还没写回真实槽位）。"""
    try:
        return bool(int(value) & UNACK_MASK)
    except (TypeError, ValueError):
        return False


# ═══════════════════════════════════════════════
#  （已移除：Bot 皮肤库存预写功能。人机武器皮肤由插件直接随机指定，
#   不再向玩家库存写入 origin=9 的预写物品。）
# ═══════════════════════════════════════════════


def _read_inventory_lines():
    _ensure_inventory()
    with open(INV_PATH, 'r', encoding='utf-8') as f:
        return f.readlines()


def _strip_default_equips(lines):
    """删除顶层 default_equips 块（独立于 items 之外），返回处理后的行列表。
    default_equips 是游戏退出时生成的装备配置，不属于物品库存，需在排序前移除。"""
    # 定位所有顶层键（缩进为0的键行）
    top_keys = []
    for i, line in enumerate(lines):
        if line.strip() and not line.startswith((' ', '\t')):
            top_keys.append(i)

    # 找出 default_equips 键，删除其整个块
    remove_ranges = []
    for i in top_keys:
        if '"default_equips"' in lines[i]:
            s = i
            # 从键行下一行开始计数大括号，找到配对的顶层 }
            brace = 0
            for j in range(i + 1, len(lines)):
                brace += lines[j].count('{') - lines[j].count('}')
                if brace == 0:
                    remove_ranges.append((s, j))
                    break

    if not remove_ranges:
        return lines

    # 从后往前删除
    remove_ranges.sort(reverse=True)
    for s, e in remove_ranges:
        del lines[s:e + 1]
    return lines


def fix_missing_equipped_state():
    """给所有缺 equipped_state 块的物品补上空的 equipped_state {}。
    游戏关闭/运行时可能删掉这个块，导致物品格式异常。返回修复数量。"""
    path = INV_PATH
    try:
        with open(path, 'r', encoding='utf-8') as f:
            lines = f.readlines()
    except OSError:
        return 0

    eq_block = [
        '\t\t"equipped_state"\n',
        '\t\t{\n',
        '\t\t}\n',
    ]

    # 顶层物品块必须是「单 tab 缩进」的数字键行（\t"1"）。绝不能 strip 后匹配，
    # 否则 attributes 内的属性键（\t\t\t"6"/"80"/"81"/"166"...）会被误当物品块，
    # 在错误位置反复插入 equipped_state，写乱整个 inventory.txt。
    item_starts = [i for i, l in enumerate(lines)
                   if re.match(r'^\t"\d+"\s*$', l)]
    # 安全阀：解析不到任何物品块（文件损坏/为空）时不写盘，避免把坏文件继续写坏
    if not item_starts:
        return 0

    fixed = 0
    while True:
        missing = [s for s in item_starts
                   if not any('"equipped_state"' in ln for ln in lines[s:get_block_range(lines, s)[1] + 1])]
        if not missing:
            break
        s, e = get_block_range(lines, missing[0])
        lines = lines[:e] + eq_block + lines[e:]
        fixed += 1
        # 插入后重算物品块位置（行号偏移了 +3）
        item_starts = [i for i, l in enumerate(lines)
                       if re.match(r'^\t"\d+"\s*$', l)]

    if fixed:
        try:
            with open(path, 'w', encoding='utf-8') as f:
                f.writelines(lines)
        except OSError:
            return 0
    return fixed


def _inv_block_sort_key(lines, s, e):
    """计算物品块的排序键：(-稀有度, 分组键, 磨损值)。
    - 稀有度降序（r6 最前）
    - 分组键：武器=(def_index, 皮肤attr6)；音乐盒=("music", attr166)；
      贴纸=("sticker", attr113)；其他=("plain", def_index)，用于相同物品排在一起
    - 磨损：武器用 attr8 升序（磨损低在前），其余为 0"""
    def _int(key):
        try:
            return int(_field(lines, s, e, key))
        except (TypeError, ValueError):
            return None
    rarity = _int('rarity') or 1
    def_index = _int('def_index') or 0
    a6 = _attr(lines, s, e, '6')
    a8 = _attr(lines, s, e, '8')
    a166 = _attr(lines, s, e, '166')
    a113 = _attr(lines, s, e, '113')
    if a6 is not None and a8 is not None:
        try:
            wear = float(a8)
        except (TypeError, ValueError):
            wear = 0.0
        return (-rarity, ("weapon", def_index, a6), wear)
    if a166 is not None:
        return (-rarity, ("music", a166), 0.0)
    if a113 is not None:
        return (-rarity, ("sticker", a113), 0.0)
    return (-rarity, ("plain", def_index), 0.0)


def reindex_inventory():
    """重新编号：先修复 equipped_state、删除 default_equips，再按稀有度降序
    （稀有度高在前，相同物品按磨损低在前）排序物品块，最后把所有物品重编为
    连续的 1,2,3...，并同步更新每件物品的 inventory 字段。返回物品总数。"""
    path = INV_PATH

    # 排序前先修复缺的 equipped_state，并删除 default_equips 独立块
    fix_missing_equipped_state()
    with open(path, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    lines = _strip_default_equips(lines)

    # 找到所有物品块起始行（顶层 "数字" 键，缩进一个 tab）
    item_starts = []
    for i, line in enumerate(lines):
        if re.match(r'^\t"\d+"\s*$', line):
            item_starts.append(i)

    # 收集每个块的：当前 ID、块内容、inventory 字段所在行
    block_info = []
    for start in item_starts:
        s, e = get_block_range(lines, start)
        m = re.match(r'^\t"(\d+)"\s*$', lines[s])
        cur_id = int(m.group(1)) if m else 0
        inv_line_idx = None
        for j in range(s + 1, e + 1):
            if '"inventory"' in lines[j]:
                inv_line_idx = j
                break
        # 把 inventory 行号转换为块内偏移，方便排序后操作
        inv_offset = inv_line_idx - s if inv_line_idx is not None else None
        block_info.append((cur_id, lines[s:e + 1], inv_offset,
                           _inv_block_sort_key(lines, s, e)))

    # 按排序键排序：稀有度高在前，相同物品按磨损低在前，同键保持原顺序
    block_info.sort(key=lambda x: x[3])

    # 从后往前，用临时占位符替换，避免编号冲突
    for i in range(len(block_info) - 1, -1, -1):
        _, block_lines, inv_offset, _ = block_info[i]
        new_id = i + 1
        placeholder = f"__TMP_{new_id}__"
        block_lines[0] = f'\t"{placeholder}"\n'
        if inv_offset is not None:
            line = block_lines[inv_offset]
            m = re.search(r'"(\d+)"', line)
            # 带「新物品」标记的物品保留原值不动：等玩家进游戏确认后，
            # 插件才会把 inventory 写回真实槽位号，重编号不能把它冲掉。
            if m and not _is_unack(m.group(1)):
                block_lines[inv_offset] = line[:m.start()] + f'"{placeholder}"' + line[m.end():]

    # 将占位符替换为最终编号
    for i, (_, block_lines, inv_offset, _) in enumerate(block_info):
        new_id = i + 1
        placeholder = f"__TMP_{new_id}__"
        block_lines[0] = block_lines[0].replace(f'"{placeholder}"', f'"{new_id}"', 1)
        if inv_offset is not None:
            block_lines[inv_offset] = block_lines[inv_offset].replace(
                f'"{placeholder}"', f'"{new_id}"', 1)

    # 重建文件：保留 header，写入排序后的块，保留 footer
    header_end = item_starts[0] if item_starts else len(lines)
    last_block_old_end = get_block_range(lines, item_starts[-1])[1] if item_starts else len(lines) - 1

    new_lines = lines[:header_end]
    for _, block_lines, _, _ in block_info:
        new_lines.extend(block_lines)
    new_lines.extend(lines[last_block_old_end + 1:])

    with open(path, 'w', encoding='utf-8') as f:
        f.writelines(new_lines)
    return len(block_info)


def check_inventory_sort():
    """检测 inventory.txt 排序是否正常。返回 (ok, message)。

    检查项：
    1. 物品键 ID 是否从 1 开始连续递增（1,2,3...）
    2. 物理顺序是否与 ID 升序一致（无大数夹杂）
    3. 每个物品块内的 inventory 字段是否与键 ID 一致
    4. 是否有重复 ID
    """
    lines = _read_inventory_lines()

    item_starts = []
    for i, line in enumerate(lines):
        if re.match(r'^\t"\d+"\s*$', line):
            item_starts.append(i)

    if not item_starts:
        return False, "没有找到任何物品块"

    def block_range(start_idx):
        i = start_idx + 1
        while i < len(lines) and '{' not in lines[i]:
            i += 1
        brace = 0
        while i < len(lines):
            brace += lines[i].count('{') - lines[i].count('}')
            i += 1
            if brace == 0:
                break
        return i - 1

    errors = []
    keys_in_order = []
    unack_count = 0
    for start in item_starts:
        m = re.match(r'^\t"(\d+)"\s*$', lines[start])
        key_id = int(m.group(1))
        e = block_range(start)

        inv_id = None
        for j in range(start + 1, e + 1):
            im = re.search(r'"inventory"\s+"(\d+)"', lines[j])
            if im:
                inv_id = int(im.group(1))
                break

        keys_in_order.append(key_id)
        if inv_id is not None and inv_id != key_id:
            # 带「新物品」标记的物品：inventory 不是槽位号而是 (1<<30)|类型，属正常
            if _is_unack(inv_id):
                unack_count += 1
            else:
                errors.append(f"第{start + 1}行: 键={key_id} 但 inventory={inv_id} 不一致")
        elif inv_id is None:
            errors.append(f"第{start + 1}行: 键={key_id} 缺少 inventory 字段")

    # 物理顺序与升序对比（大数夹杂）
    if keys_in_order != sorted(keys_in_order):
        errors.append("物理顺序与 ID 顺序不一致（存在大数夹杂）")

    # 连续性
    if keys_in_order != list(range(1, len(keys_in_order) + 1)):
        counter = {}
        for k in keys_in_order:
            counter[k] = counter.get(k, 0) + 1
        dups = {k: v for k, v in counter.items() if v > 1}
        missing = [i for i in range(1, max(keys_in_order) + 1) if i not in counter]
        if dups:
            errors.append(f"重复 ID: {list(dups.items())[:10]}")
        if missing:
            errors.append(f"缺失 ID: {missing[:20]}")
        errors.append("ID 不是从 1 开始连续递增")

    total = len(keys_in_order)
    pending_tip = f"，另有 {unack_count} 件带「新物品」标记（进游戏会弹提示）" if unack_count else ""
    if errors:
        msg = (f"检测异常（物品 {total} 个，发现问题 {len(errors)} 项）：\n"
               + "\n".join(errors[:10]))
        if len(errors) > 10:
            msg += f"\n...共 {len(errors)} 项"
        return False, msg

    return True, (f"✅ 排序正常：物品 {total} 个，ID 连续 1~{total}，"
                  f"无大数夹杂，inventory 字段全部一致{pending_tip}")


def get_inventory_info():
    """读取 inventory 信息：物品总数、最大编号。返回 (count, max_id)。
    刷新前自动修复缺的 equipped_state。"""
    fix_missing_equipped_state()
    lines = _read_inventory_lines()
    count = 0
    max_id = 0
    for line in lines:
        m = re.match(r'^\t"(\d+)"\s*$', line)
        if m:
            count += 1
            iid = int(m.group(1))
            if iid > max_id:
                max_id = iid
    return count, max_id


def add_plain_item(def_index):
    """添加一个普通物品（箱子/包/胶囊/钥匙，rarity=1）"""
    with open(INV_PATH, 'r', encoding='utf-8') as f:
        content = f.read()
    new_id = _get_max_id(content) + 1
    block = (
        f'\t"{new_id}"\n'
        '\t{\n'
        f'\t\t"inventory"\t\t"{new_id}"\n'
        f'\t\t"def_index"\t\t"{def_index}"\n'
        '\t\t"level"\t\t"1"\n'
        '\t\t"quality"\t\t"4"\n'
        '\t\t"flags"\t\t"0"\n'
        '\t\t"origin"\t\t"8"\n'
        '\t\t"in_use"\t\t"0"\n'
        '\t\t"rarity"\t\t"1"\n'
        '\t\t"equipped_state"\n'
        '\t\t{\n'
        '\t\t}\n'
        '\t}\n'
    )
    _append_to_inventory(block)
    return new_id


def add_music_item(music_id):
    """添加一个音乐盒（def_index=1314 容器，rarity=6，attr166=音乐id）"""
    with open(INV_PATH, 'r', encoding='utf-8') as f:
        content = f.read()
    new_id = _get_max_id(content) + 1
    block = (
        f'\t"{new_id}"\n'
        '\t{\n'
        f'\t\t"inventory"\t\t"{new_id}"\n'
        '\t\t"def_index"\t\t"1314"\n'
        '\t\t"level"\t\t"1"\n'
        '\t\t"quality"\t\t"4"\n'
        '\t\t"flags"\t\t"0"\n'
        '\t\t"origin"\t\t"8"\n'
        '\t\t"in_use"\t\t"0"\n'
        '\t\t"rarity"\t\t"6"\n'
        '\t\t"equipped_state"\n'
        '\t\t{\n'
        '\t\t}\n'
        '\t\t"attributes"\n'
        '\t\t{\n'
        f'\t\t\t"166"\t\t"{music_id}"\n'
        '\t\t}\n'
        '\t}\n'
    )
    _append_to_inventory(block)
    return new_id


def add_agent_item(def_index):
    """添加一个探员（def_index + rarity=6，无 attributes）"""
    with open(INV_PATH, 'r', encoding='utf-8') as f:
        content = f.read()
    new_id = _get_max_id(content) + 1
    block = (
        f'\t"{new_id}"\n'
        '\t{\n'
        f'\t\t"inventory"\t\t"{new_id}"\n'
        f'\t\t"def_index"\t\t"{def_index}"\n'
        '\t\t"level"\t\t"1"\n'
        '\t\t"quality"\t\t"4"\n'
        '\t\t"flags"\t\t"0"\n'
        '\t\t"origin"\t\t"8"\n'
        '\t\t"in_use"\t\t"0"\n'
        '\t\t"rarity"\t\t"6"\n'
        '\t\t"equipped_state"\n'
        '\t\t{\n'
        '\t\t}\n'
        '\t}\n'
    )
    _append_to_inventory(block)
    return new_id


# ═══════════════════════════════════════════════
#  经验 / 升级系统
# ═══════════════════════════════════════════════

def grant_xp(data, gain, mode=None):
    """增加经验，超过 XP_CAP 则升级（溢出经验继承，不清空）。
    mode: 指定模式时写入该模式独立进度；为 None 时兼容旧全局字段。
    返回 (升级次数, 新经验, 新等级, 当前等级)。"""
    if mode is not None:
        prog = data.setdefault("mode_progress", {}).setdefault(mode, {"level": 0, "xp": 0})
        old_level = prog["level"]
        prog["xp"] += gain
        levels = 0
        while prog["xp"] >= XP_CAP:
            prog["xp"] -= XP_CAP
            prog["level"] += 1
            levels += 1
        return levels, prog["xp"], prog["level"], old_level
    old_level = data["level"]
    data["xp"] += gain
    levels = 0
    while data["xp"] >= XP_CAP:
        data["xp"] -= XP_CAP
        data["level"] += 1
        levels += 1
    return levels, data["xp"], data["level"], old_level


# ═══════════════════════════════════════════════
#  掉落系统
# ═══════════════════════════════════════════════

def drop_type1(count):
    """第一种：70% Key Case（箱+钥匙） / 30% Package（只给包）。
    返回 (展示文本列表, 掉落数据列表)。不写文件。"""
    texts = []
    items = []
    for _ in range(count):
        if random.random() < CASE_KEY_CASE_RATE:
            name, case_def, key_def = random.choice(_key_cases())
            items.append({"kind": "plain", "def_index": case_def})
            items.append({"kind": "plain", "def_index": key_def})
            texts.append(("Key Case", f"{name} 箱子 + 钥匙"))
        else:
            name, pack_def = random.choice(_package_pool())
            items.append({"kind": "plain", "def_index": pack_def})
            texts.append(("Package", f"{name} 纪念品包"))
    return texts, items


def drop_type2(count):
    """第二种：agent/music/coins/sticker/patch 五种，每个独立概率判定。
    返回 (展示文本列表, 掉落数据列表)。不写文件。"""
    labels = {
        "agent": "探员", "music": "音乐盒", "coins": "Coins",
        "sticker": "贴纸胶囊", "patch": "补丁",
    }
    texts = []
    items = []
    for _ in range(count):
        # 独立概率判定（每次重新随机）
        roll = random.random()
        cum = 0.0
        chosen = None
        for t, p in TYPE2_PROBS:
            cum += p
            if roll < cum:
                chosen = t
                break
        if chosen is None:
            chosen = TYPE2_PROBS[-1][0]

        if chosen == "agent":
            name, def_index = random.choice(_agent_pool())
            items.append({"kind": "agent", "def_index": def_index})
        elif chosen == "music":
            name, music_id = random.choice(_music_pool())
            items.append({"kind": "music", "music_id": music_id})
        elif chosen == "coins":
            name, def_index = random.choice(_coins_pool())
            items.append({"kind": "plain", "def_index": def_index})
        elif chosen == "sticker":
            name, def_index = random.choice(_sticker_pool())
            items.append({"kind": "plain", "def_index": def_index})
        else:  # patch
            name, def_index = random.choice(_patch_pool())
            items.append({"kind": "plain", "def_index": def_index})
        texts.append((chosen, f"{labels[chosen]} | {name}"))
    return texts, items


def write_drop_items(items, default_unack=UNACK_DROPPED):
    """将掉落数据列表批量写入 inventory.txt。
    items: [{"kind": "plain"/"music"/"agent", "def_index": X, "music_id": Y,
             "unack": 获取方式类型（可选，缺省用 default_unack）}]
    写进去的物品都会带上「新物品」标记，进游戏时客户端会弹出「新物品」提示。
    default_unack=0 时不加标记（写成普通槽位号）。
    返回写入的物品块起始 id。"""
    with open(INV_PATH, 'r', encoding='utf-8') as f:
        content = f.read()
    next_id = _get_max_id(content) + 1
    blocks = []
    for item in items:
        kind = item.get("kind")
        iid = next_id
        next_id += 1
        inv_value = _inv_value(iid, item.get("unack", default_unack))
        if kind == "music":
            blocks.append(
                f'\t"{iid}"\n'
                '\t{\n'
                f'\t\t"inventory"\t\t"{inv_value}"\n'
                '\t\t"def_index"\t\t"1314"\n'
                '\t\t"level"\t\t"1"\n'
                '\t\t"quality"\t\t"4"\n'
                '\t\t"flags"\t\t"0"\n'
                '\t\t"origin"\t\t"8"\n'
                '\t\t"in_use"\t\t"0"\n'
                '\t\t"rarity"\t\t"6"\n'
                '\t\t"equipped_state"\n'
                '\t\t{\n'
                '\t\t}\n'
                '\t\t"attributes"\n'
                '\t\t{\n'
                f'\t\t\t"166"\t\t"{item["music_id"]}"\n'
                '\t\t}\n'
                '\t}\n'
            )
        elif kind == "weapon":
            # 武器/刀/手套：def_index + attributes 6(皮肤)/7(模板)/8(磨损) + rarity
            # 暗金(StatTrak)：quality=9 且附加 80(击杀数)/81(总击杀)
            wear_str = f"{item['wear']:.6f}"
            is_st = bool(item.get("stattrak"))
            quality = "9" if is_st else "4"
            st_lines = ('\t\t\t"80"\t\t"0"\n'
                        '\t\t\t"81"\t\t"0"\n') if is_st else ''
            blocks.append(
                f'\t"{iid}"\n'
                '\t{\n'
                f'\t\t"inventory"\t\t"{inv_value}"\n'
                f'\t\t"def_index"\t\t"{item["def_index"]}"\n'
                '\t\t"level"\t\t"1"\n'
                f'\t\t"quality"\t\t"{quality}"\n'
                '\t\t"flags"\t\t"0"\n'
                '\t\t"origin"\t\t"8"\n'
                '\t\t"in_use"\t\t"0"\n'
                f'\t\t"rarity"\t\t"{item["rarity"]}"\n'
                '\t\t"equipped_state"\n'
                '\t\t{\n'
                '\t\t}\n'
                '\t\t"attributes"\n'
                '\t\t{\n'
                f'\t\t\t"6"\t\t"{item["skin_id"]}"\n'
                f'\t\t\t"7"\t\t"{item["pattern"]}"\n'
                f'\t\t\t"8"\t\t"{wear_str}"\n'
                f'{st_lines}'
                '\t\t}\n'
                '\t}\n'
            )
        elif kind == "agent":
            blocks.append(
                f'\t"{iid}"\n'
                '\t{\n'
                f'\t\t"inventory"\t\t"{inv_value}"\n'
                f'\t\t"def_index"\t\t"{item["def_index"]}"\n'
                '\t\t"level"\t\t"1"\n'
                '\t\t"quality"\t\t"4"\n'
                '\t\t"flags"\t\t"0"\n'
                '\t\t"origin"\t\t"8"\n'
                '\t\t"in_use"\t\t"0"\n'
                '\t\t"rarity"\t\t"6"\n'
                '\t\t"equipped_state"\n'
                '\t\t{\n'
                '\t\t}\n'
                '\t}\n'
            )
        else:  # plain（箱子/包/胶囊/徽章/补丁/钥匙）
            blocks.append(
                f'\t"{iid}"\n'
                '\t{\n'
                f'\t\t"inventory"\t\t"{inv_value}"\n'
                f'\t\t"def_index"\t\t"{item["def_index"]}"\n'
                '\t\t"level"\t\t"1"\n'
                '\t\t"quality"\t\t"4"\n'
                '\t\t"flags"\t\t"0"\n'
                '\t\t"origin"\t\t"8"\n'
                '\t\t"in_use"\t\t"0"\n'
                '\t\t"rarity"\t\t"1"\n'
                '\t\t"equipped_state"\n'
                '\t\t{\n'
                '\t\t}\n'
                '\t}\n'
            )
    if blocks:
        _append_to_inventory(''.join(blocks))
    return len(blocks)


def _norm_stattrak_counts(counts):
    """把 StatTrak 击杀计数规整成 {int(def_index): int(击杀数)}。
    save.json 读回来的字典键是字符串（如 "7"），这里统一转成 int，
    避免与 inventory 里解析出的 int def_index 对不上而查不到。"""
    norm = {}
    if not isinstance(counts, dict):
        return norm
    for w, n in counts.items():
        try:
            wd, nn = int(w), int(n)
        except (TypeError, ValueError):
            continue
        if nn:
            norm[wd] = norm.get(wd, 0) + nn
    return norm


def _ensure_stattrak_attrs(lines):
    starts = [i for i, l in enumerate(lines) if re.match(r'^\t"\d+"\s*$', l)]
    inserts = []
    for s0 in starts:
        s, e = get_block_range(lines, s0)
        if _field(lines, s, e, "quality") != "9":
            continue
        a_line = next((j for j in range(s, e + 1) if '"attributes"' in lines[j]), None)
        if a_line is None:
            continue
        b_open = next((j for j in range(a_line + 1, e + 1) if '{' in lines[j]), None)
        if b_open is None:
            continue
        b_close = None
        brace = 0
        for j in range(b_open, e + 1):
            brace += lines[j].count('{') - lines[j].count('}')
            if brace == 0:
                b_close = j
                break
        if b_close is None:
            continue
        block_text = ''.join(lines[b_open:b_close + 1])
        if re.search(r'"80"\s+"[\d.]+"', block_text):
            continue
        inserts.append(b_close)
    for b_close in reversed(inserts):
        lines[b_close:b_close] = ['\t\t\t"80"\t\t"0"\n', '\t\t\t"81"\t\t"0"\n']
    return lines, bool(inserts)


def apply_stattrak_kills(counts, dry_run=False):
    """把按武器统计的击杀 bot 数写入 inventory.txt 中对应武器的暗金物品。
    只处理 quality=9（暗金）且带 StatTrak 计数属性(80)的物品，按 def_index 匹配；
    普通（非暗金）武器自动忽略。attribute 80 = StatTrak 击杀数（游戏内显示的就是它），
    81 = 击杀计分类型（常量，不参与累加，保持原值不动）。
    dry_run=True 时不写盘，只报告「会匹配到哪些物品」——用于自检与日志。
    返回 (更新的物品数, 有计数但库存无对应暗金的武器列表[(武器名, def_index)])。"""
    counts = _norm_stattrak_counts(counts)
    if not counts:
        return 0, []
    _ensure_inventory()
    with open(INV_PATH, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    lines, _repaired = _ensure_stattrak_attrs(lines)
    updated = 0
    matched_defs = set()
    i = 0
    while i < len(lines):
        if not re.match(r'^\t"\d+"\s*$', lines[i]):
            i += 1
            continue
        s, e = get_block_range(lines, i)
        # 只处理暗金（quality=9）且带 StatTrak 计数属性(80)的物品
        if _field(lines, s, e, "quality") != "9" or _attr(lines, s, e, "80") is None:
            i = e + 1
            continue
        dstr = _field(lines, s, e, "def_index")
        try:
            wdef = int(dstr) if dstr else -1
        except ValueError:
            wdef = -1
        add = counts.get(wdef)
        if not add:
            i = e + 1
            continue
        # 只累加 80（击杀数）。库存里该属性有两种写法："0"（本程序写入）和
        # "0.000000"（游戏/GC 端读档回写时会统一成 6 位小数），写回时保持原格式。
        changed = False
        for k in range(s, e + 1):
            m = re.match(r'^(\s*)"80"\s+"([\d.]+)"\s*$', lines[k])
            if m:
                new = float(m.group(2)) + add
                val = f'{new:.6f}' if '.' in m.group(2) else str(int(new))
                lines[k] = f'{m.group(1)}"80"\t\t"{val}"\n'
                changed = True
        if changed:
            updated += 1
            matched_defs.add(wdef)
            wname, _ = _weapon_name_by_def(wdef)
            log_settle(f"暗金计数写入: 物品#{_field(lines, s, e, 'inventory')} "
                       f"{wname or ('def ' + str(wdef))} +{add}")
        i = e + 1
    if updated and not dry_run:
        with open(INV_PATH, 'w', encoding='utf-8', newline='') as f:
            f.writelines(lines)
    missing = []
    for wdef, n in sorted(counts.items()):
        if wdef not in matched_defs:
            wname, _ = _weapon_name_by_def(wdef)
            missing.append((wname or f"def_index {wdef}", wdef))
    log_settle(f"暗金计数结算: 待写 {len(counts)} 种武器，命中 {updated} 件暗金物品"
               + (f"，未匹配到暗金（已忽略）: {[m[0] for m in missing]}" if missing else "")
               + ("（dry_run，未写盘）" if dry_run else ""))
    return updated, missing


def finalize_settlement():
    """总结算：先排序重编号 inventory.txt，再写入所有待结算掉落与暗金击杀计数，清空 pending。
    完成后将结算记录追加保存到 save.txt。
    返回 (物品总数, 新增物品数)。"""
    # 1. 排序重编号（整理现有库存）
    reindex_inventory()
    clear_restore_cfg()
    # 2. 读取待结算掉落
    data = load_save()
    pending = data.get("pending_drops", [])
    # 2.1 写入累计的 StatTrak 人机击杀计数（按武器匹配对应暗金）
    pending_kills = data.get("pending_stattrak")
    if isinstance(pending_kills, dict) and pending_kills:
        n_upd, missing = apply_stattrak_kills(pending_kills)
        if missing:
            print(f"[StatTrak] 击杀计数未匹配到暗金库存（已忽略）: "
                  + ", ".join(f"{wname}(def {wdef})" for wname, wdef in missing))
    data["pending_stattrak"] = {}
    # 3. 批量写入
    added = write_drop_items(pending) if pending else 0
    # 3.1 按签名把本局高光印记挂到新增物品（写 marks，需在清空 pending 前、重编号前）
    commit_pending_marks(pending, data)
    # 4. 清空待结算
    data["pending_drops"] = []
    save_data(data)
    # 5. 再重编号一次，确保编号连续
    total = reindex_inventory()
    return total, added


# 每局结算固定掉落 1 件的大类概率（倍率只作用于经验，不影响掉落件数）
ROUND_DROP_PROBS = [
    ("case", 0.80),     # 箱子 80%，内部按单发十连概率（LOTTERY_CASE_PROBS）选子类
    ("weapon", 0.10),   # 随机一把枪（随机皮肤/磨损/模板）
    ("music", 0.05),    # 随机音乐盒
    ("agent", 0.05),    # 随机探员
]


def drop_round_reward():
    """每局结算固定掉落 1 件：case 80% / weapon 10% / music 5% / agent 5%。
    case 内部按单发十连概率（_roll_case_sub）选子类（Key Case 含钥匙）。
    返回 (展示文本列表, 掉落数据列表, 展示条目列表)。不写文件。
    展示条目 = [{"text": 展示文本, "rarity": 稀有度或 None}]，供结算明细按稀有度上色。"""
    roll = random.random()
    cum = 0.0
    cat = "case"
    for c, p in ROUND_DROP_PROBS:
        cum += p
        if roll < cum:
            cat = c
            break
    item, label = _roll_shop_item(cat)
    if cat == "case" and item.get("kind") == "case":
        # Key Case：拆成箱 + 钥匙两件
        cname = item.get("name", "箱子")
        return [label], [
            {"kind": "plain", "def_index": item["case_def"]},
            {"kind": "plain", "def_index": item["key_def"]},
        ], [
            {"text": f"📦 {cname}（武器箱）", "rarity": None},
            {"text": f"🔑 {cname} 钥匙", "rarity": None},
        ]
    rarity = item.get("rarity")
    if rarity is None:
        rarity = _label_rarity(label)
    return [label], [item], [{"text": _pretty_label(label), "rarity": rarity}]


def _count_owned_rarity6():
    lines = _read_inventory_lines()
    n = 0
    for i, l in enumerate(lines):
        if re.match(r'^\t"\d+"\s*$', l):
            s, e = get_block_range(lines, i)
            if (_attr(lines, s, e, '6') is not None
                    and _field(lines, s, e, 'rarity') == '6'):
                n += 1
    return n


def _attach_mark(item, code):
    codes = item.get("marks")
    if not isinstance(codes, list):
        codes = []
        item["marks"] = codes
    if code not in codes:
        codes.append(code)


def assign_match_marks(data, pending_index_before, round_events, perfect, won):
    pending = data.get("pending_drops")
    if not isinstance(pending, list):
        return []
    new_slice = pending[pending_index_before:]
    weapon_refs = [it for it in new_slice
                   if isinstance(it, dict) and it.get("kind") == "weapon"]
    if not weapon_refs:
        return []

    codes, seen = [], set()
    if isinstance(round_events, list):
        for ev in round_events:
            c = ev.get("code") if isinstance(ev, dict) else None
            if c in MARK_META and c not in seen:
                codes.append(c)
                seen.add(c)
    if perfect and won and "SHUTOUT" not in seen:
        codes.append("SHUTOUT")
        seen.add("SHUTOUT")

    first6_item = None
    r6 = [it for it in weapon_refs if int(it.get("rarity", 0) or 0) >= 6]
    if r6:
        prior_owned = _count_owned_rarity6()
        prior_pending = sum(
            1 for it in pending[:pending_index_before]
            if isinstance(it, dict) and it.get("kind") == "weapon"
            and int(it.get("rarity", 0) or 0) >= 6)
        if prior_owned + prior_pending == 0:
            first6_item = r6[0]

    weapon_refs.sort(key=lambda it: int(it.get("rarity", 0) or 0), reverse=True)
    available = list(weapon_refs)
    notes = []
    if first6_item is not None:
        _attach_mark(first6_item, "FIRST6")
        if first6_item in available:
            available.remove(first6_item)
        notes.append(MARK_META["FIRST6"][0])

    queue = [c for c in MARK_SIGNIFICANCE if c in codes and c != "FIRST6"]
    queue += [c for c in codes if c != "FIRST6" and c not in MARK_SIGNIFICANCE]
    for c in queue:
        target = available.pop(0) if available else weapon_refs[0]
        _attach_mark(target, c)
        notes.append(MARK_META[c][0])
    return notes


def do_settlement(mode, my_score, opp_score, map_bonus=0, kills_by_weapon=None, deaths=0,
                  interrupted=None, skip_rank=False, apply_stattrak=False,
                  round_events=None):
    """按比分结算：
    interrupted: 断线/闪退续算信息（{"sessions": 续算次数, "ct"/"t"/"deaths"/"kills": 断线前统计}），
                 仅用于结算明细展示，不参与数值计算（数值已由调用方合并进 my_score/kills 等）。
    skip_rank: True 表示拿不到玩家队伍（无法判断胜负），此时跳过段位分，
               但击杀金币/经验/掉落/暗金计数照发，避免整局白打。
    apply_stattrak: True 表示本局结算时直接把暗金(StatTrak)击杀写进 inventory.txt
                （不再等到「总结算」，避免攒着没写进去看起来像没计数）。
    零封倍数：零封(对方0分)=2，否则=1。
    地图加成：转盘 +1~+5 件，胜利时生效，失败/平局不享受（视为 0）。
    连胜倍数：连胜 N 局(含本局) = 1 + (N-1)×0.5，封顶 3.0；失败清零无加成。
    经验 = 我方得分 × 15 × (连胜倍数 × 零封倍数)。
    掉落：件数 = 1 + 每5级+1 + 段位加成(封顶6) + 零封1 + 胜利地图加成(+1~+5)，
        随等级线性增长不封顶，基础保底 1 件；枪械皮肤按 WEAPON_DROP_RARITY
        稀有度曲线出，连续 100 件没出红则下一件保底红。
    升级掉落：每升 1 级额外给 1 件。
    金币 = 本局击杀 bot 数 × 2。
    段位分：胜 +(我方胜利回合 - 敌方胜利回合)；
            负 -(敌方胜利回合 - 我方胜利回合) × m，m = kd>1 ? 0.5 : 1+kd。
    掉落先累积到 pending（不写文件），再加经验/升级/金币/段位分。
    返回本局结算汇总。"""
    data = load_save()

    mode = _normalize_mode(mode)
    prog = data["mode_progress"].setdefault(mode, {"level": 0, "xp": 0, "win_streak": 0})
    cfg = MODE_PROGRESS_CFG.get(mode, MODE_PROGRESS_CFG[MATCH_MODES[0]])

    won = my_score > opp_score
    perfect = (opp_score == 0 and my_score > 0)   # 零封
    perfect_mult = 2 if perfect else 1             # 零封倍数：零封2 / 不零封1
    map_bonus_eff = map_bonus if won else 0        # 失败/平局不享受地图加成

    # 连胜判定：胜+1，败清零，平局不变
    #   skip_rank（拿不到队伍）时不动连胜：算不出胜负就不能改连胜与连胜倍率，
    #   否则会把「不知道输赢」当成赢，虚增后续几局的经验。
    win_streak = prog.get("win_streak", 0)
    if not skip_rank:
        if my_score > opp_score:
            win_streak += 1
        elif my_score < opp_score:
            win_streak = 0
    prog["win_streak"] = win_streak
    # 连胜倍数：连胜 N 局(含本局) = 1 + (N-1)×0.5，封顶 3.0
    streak_mult = min(1 + max(win_streak - 1, 0) * 0.5, 3.0)

    # 1. 掉落（加法叠加，随模式等级线性增长不封顶，基础保底 1 件）：
    #    基础 = 基础件数 + 每 cfg.drop_every 级 +1 + 段位加成(封顶)；
    #    零封 +1；胜利时直接 +地图转盘加成(1~5)。
    cur_level = prog["level"]
    cur_rank_score = data.get("rank_score", 0)
    rank_bonus = min(rank_drop_bonus(cur_rank_score), cfg["drop_rank_cap"])
    drop_count = cfg["drop_base"] + cur_level // cfg["drop_every"] + rank_bonus
    if perfect:
        drop_count += 1
    if won and map_bonus_eff > 0:
        drop_count += int(map_bonus_eff)
    drop_count = max(1, drop_count)
    drop_texts, drop_items, drop_entries = [], [], []
    for _ in range(drop_count):
        texts, items, entries = drop_round_reward()
        drop_texts.extend(texts)
        drop_items.extend(items)
        drop_entries.extend(entries)

    # 2. 累积掉落数据到 pending（先不写文件）
    data.setdefault("pending_drops", [])
    pending_index_before = len(data["pending_drops"])
    data["pending_drops"].extend(drop_items)

    # 3. 经验 = 得分 × 15 × 模式倍率 × (连胜倍数 × 零封倍数)
    gain = round((15 * my_score) * cfg["xp_mult"] * (streak_mult * perfect_mult))
    levels, new_xp, new_level, old_level = grant_xp(data, gain, mode=mode)

    # 3.1 升级奖励：金币 = 50×新等级；物品 = 每升 1 级给 1 件（走每局掉落池，累积到待结算）
    level_coin = 0
    level_drop_count = 0
    if levels > 0:
        level_coin = 50 * new_level
        data["coin"] += level_coin
        level_drop_count = levels
        for _ in range(level_drop_count):
            _t, _it, _en = drop_round_reward()
            data["pending_drops"].extend(_it)
            drop_entries.extend([dict(e, src="升级奖励") for e in _en])

    mark_notes = assign_match_marks(data, pending_index_before,
                                    round_events, perfect, won)

    # 4. 金币 = 本局击杀 bot 数 × 2
    total_kills = sum(kills_by_weapon.values()) if kills_by_weapon else 0
    kill_coin = 2 * total_kills
    data["coin"] += kill_coin

    # 5. 段位分：胜 +(我方回合-敌方回合)；负 -(敌方回合-我方回合)×m
    #    skip_rank（拿不到队伍）时跳过：算不出胜负就不动段位分，避免误加误扣。
    old_rank_score = cur_rank_score
    if skip_rank:
        rank_delta = 0
        new_rank_score = old_rank_score
    else:
        rank_delta = calc_rank_delta(won, my_score, opp_score, total_kills, deaths)
        new_rank_score = max(0, min(old_rank_score + rank_delta, RANK_MAX_SCORE))
    data["rank_score"] = new_rank_score

    data["total_rounds"] += 1
    # 累积本局击杀 bot 数（StatTrak 人机计数，按武器 def_index 分组，总结算时写入对应暗金计数器）
    if kills_by_weapon:
        pending = _norm_stattrak_counts(data.get("pending_stattrak"))
        for wdef, n in kills_by_weapon.items():
            wd = int(wdef)
            pending[wd] = pending.get(wd, 0) + int(n)
        data["pending_stattrak"] = pending
        log_settle("暗金(StatTrak)击杀入账: "
                   + "、".join(f"def {w}:+{n}" for w, n in sorted(kills_by_weapon.items()))
                   + f" → pending_stattrak 累计 {data['pending_stattrak']}")
    else:
        log_settle("本局击杀为 0，未累积暗金击杀计数")
    _map_info = data.get("map_info")
    on_match_settled(data, {
        "mode": mode,
        "map": (_map_info.get("map", "") if isinstance(_map_info, dict) else ""),
        "my_score": my_score, "opp_score": opp_score,
        "total_kills": total_kills, "deaths": deaths,
        "kills_by_weapon": kills_by_weapon,
        "won": None if skip_rank else won,
        "skip_rank": skip_rank,
        "rank_delta": rank_delta,
        "rank_name": rank_name_from_score(new_rank_score)[2],
        "old_rank_name": rank_name_from_score(old_rank_score)[2],
        "xp_gain": gain, "old_level": old_level, "new_level": new_level,
        "coin_earned": kill_coin + level_coin,
        "drop_count": len(drop_entries),
        "drop_labels": [e.get("text", "") for e in drop_entries],
        "sessions": int(interrupted.get("sessions", 0)) if isinstance(interrupted, dict) else 0,
    })
    save_data(data)

    # 立即把暗金计数写进库存（默认行为）：以前要等「总结算」才写，
    # 一旦没点总结算（或程序退出）计数就永远停在 pending，看起来像 StatTrak 坏了。
    # 安全前提：游戏必须已经退出——插件在游戏退出时会把内存库存整体写回 inventory.txt，
    # 游戏运行期间写入会被覆盖丢失（与手动总结算前的 _confirm_game_closed 同一个原因）。
    stat_note = ""
    if apply_stattrak and kills_by_weapon:
        running = _csgo_process_running()
        if running is None:
            stat_note = "游戏进程状态未知，暗金计数先留在待结算（下次总结算写入）"
            log_settle(stat_note)
        elif running:
            stat_note = "游戏仍在运行，暗金计数先留在待结算（避免被游戏覆盖，下次总结算写入）"
            log_settle(stat_note)
        else:
            try:
                cum_pending = _norm_stattrak_counts(data.get("pending_stattrak"))
                if not cum_pending:
                    cum_pending = _norm_stattrak_counts(kills_by_weapon)
                n_upd, missing = apply_stattrak_kills(cum_pending)
                stat_note = (f"暗金计数已写入 {n_upd} 件暗金物品"
                             + (f"；{len(missing)} 种武器库存里没有对应暗金，本次不计"
                                f"（{('、'.join(m[0] for m in missing))}）" if missing else ""))
                data = load_save()
                data["pending_stattrak"] = {}
                save_data(data)
                log_settle("本局直接写入暗金计数完成: " + stat_note)
            except Exception as e:
                stat_note = f"暗金计数写入失败: {e}"
                log_settle(stat_note)
    log_settle(f"结算写盘: 模式 {mode}，比分 {my_score}:{opp_score}（won={won} skip_rank={skip_rank}），"
               f"击杀 {total_kills}（金币 +{kill_coin}），阵亡 {deaths}，经验 +{gain}，"
               f"等级 {old_level}→{new_level}，段位分 {old_rank_score}→{new_rank_score}"
               f"（{rank_delta:+d}），金币余额 {data['coin']}，"
               f"待结算掉落 {len(data['pending_drops'])}")

    return {
        "levels": levels,
        "gain": gain,
        "won": won,
        "perfect": perfect,
        "map_bonus": map_bonus,
        "win_streak": win_streak,
        "streak_mult": streak_mult,
        "mult": streak_mult * perfect_mult,   # 本局经验总倍数（连胜 × 零封）
        "my_score": my_score,
        "opp_score": opp_score,
        "old_level": old_level,
        "new_level": new_level,
        "xp": new_xp,
        "mode": mode,
        "coin": data["coin"],
        "drop_count": len(drop_items),
        "drop_texts": drop_texts,
        "pending_count": len(data["pending_drops"]),
        "kills_by_weapon": dict(kills_by_weapon) if kills_by_weapon else {},
        "kill_coin": kill_coin,
        "total_kills": total_kills,
        "level_coin": level_coin,
        "level_drop_count": level_drop_count,
        "deaths": deaths,
        "kd": (total_kills / deaths) if deaths > 0 else float(total_kills),
        "rank_score": new_rank_score,
        "old_rank_score": old_rank_score,
        "rank_delta": rank_delta,
        "skip_rank": bool(skip_rank),
        "rank_bonus": rank_bonus,
        "rank_name": rank_name_from_score(new_rank_score)[2],
        "old_rank_name": rank_name_from_score(old_rank_score)[2],
        "mode": mode,
        "drop_entries": drop_entries,
        "interrupted": interrupted,
        "stattrak_note": stat_note,
        "mark_notes": mark_notes,
    }


# ═══════════════════════════════════════════════
#  抽奖系统
# ═══════════════════════════════════════════════

def _roll_category():
    """按大类概率随机抽一个类型。返回类型名。"""
    roll = random.random()
    cum = 0.0
    for cat, p in LOTTERY_CATEGORIES:
        cum += p
        if roll < cum:
            return cat
    return LOTTERY_CATEGORIES[-1][0]


def _roll_case_sub():
    """case 内部按概率随机选一个子类。返回子类名。"""
    roll = random.random()
    cum = 0.0
    for sub, p in LOTTERY_CASE_PROBS:
        cum += p
        if roll < cum:
            return sub
    return LOTTERY_CASE_PROBS[-1][0]


def _maybe_stattrak(item, label):
    """枪/刀 10% 概率变为暗金(StatTrak)：写入时 quality=9 + attributes 80/81。"""
    if random.random() < 0.1:
        item["stattrak"] = True
        label = f"{label}（暗金）"
    return item, label


def _roll_knife_glove(kind):
    """随机生成一把刀(kind='knife')或一副手套(kind='glove')。
    随机选型号 → 随机选皮肤 → 随机磨损/模板，rarity=6。
    抽奖与 5 级汰换共用。返回 (掉落数据dict, 展示文本)。"""
    if kind == "knife":
        name = random.choice(list(csgo_item["Knife"].keys()))
        skin, skin_id = random.choice(list(csgo_item["Knife"][name].items()))
        def_index = Knife_id[name]
    else:
        name = random.choice(list(csgo_item["Glove"].keys()))
        skin, skin_id = random.choice(list(csgo_item["Glove"][name].items()))
        def_index = glove_id[name]
    wear = round(random.uniform(0, 1), 6)    # 磨损 0~1 保留6位
    pattern = random.randint(0, 999)         # 模板 0~999
    item = {"kind": "weapon", "def_index": def_index,
            "skin_id": skin_id, "pattern": pattern,
            "wear": wear, "rarity": 6}
    label = f"{kind} | {name} | {skin} (rarity 6)"
    return item, label


_SKIN_POOL_CACHE = None
_PITY_CACHE = None


def _skin_pool_by_rarity():
    global _SKIN_POOL_CACHE
    if _SKIN_POOL_CACHE is None:
        pool = {}
        for w, skins in csgo_item["Weapon"].items():
            for skin, (skin_id, rarity) in skins.items():
                key = 6 if rarity >= 6 else rarity
                pool.setdefault(key, []).append((w, skin, skin_id))
        _SKIN_POOL_CACHE = pool
    return _SKIN_POOL_CACHE


def _weighted_rarity(weights):
    roll = random.random()
    cum = 0.0
    for value, p in weights:
        cum += p
        if roll < cum:
            return value
    return weights[-1][0]


def _get_pity():
    global _PITY_CACHE
    if _PITY_CACHE is None:
        d = load_save()
        _PITY_CACHE = max(0, int(d.get("pity_weapon", 0) or 0))
    return _PITY_CACHE


def _set_pity(value):
    global _PITY_CACHE
    _PITY_CACHE = max(0, int(value))
    d = load_save()
    d["pity_weapon"] = _PITY_CACHE
    save_data(d)


def _roll_weapon_with_pity():
    pool = _skin_pool_by_rarity()
    pity_n = _get_pity()
    forced = pity_n >= WEAPON_RARITY_PITY
    rarity = 6 if forced else _weighted_rarity(WEAPON_DROP_RARITY)
    if rarity not in pool:
        rarity = max(pool)
    weapon, skin, skin_id = random.choice(pool[rarity])
    is_red = rarity >= 6
    _set_pity(0 if is_red else pity_n + 1)
    wear = round(random.uniform(0, 1), 6)
    pattern = random.randint(0, 999)
    item = {"kind": "weapon", "def_index": weapon_id[weapon],
            "skin_id": skin_id, "pattern": pattern,
            "wear": wear, "rarity": rarity}
    label = f"weapon | {weapon} | {skin} (rarity {rarity})"
    item, label = _maybe_stattrak(item, label)
    if forced and is_red:
        label += " [保底红]"
    return item, label


def _roll_shop_item(cat):
    """按指定分类随机生成一件物品的掉落数据。
    返回 (掉落数据dict, 展示文本)。cat: weapon/knife/glove/music/agent/case"""
    if cat == "weapon":
        item, label = _roll_weapon_with_pity()
    elif cat in ("knife", "glove"):
        item, label = _roll_knife_glove(cat)
        if cat == "knife":   # 刀 10% 暗金；手套无暗金
            item, label = _maybe_stattrak(item, label)
    elif cat == "music":
        name, music_id = random.choice(list(csgo_item["Music Kit"].items()))
        item = {"kind": "music", "music_id": music_id}
        label = f"music | {name}"
    elif cat == "agent":
        name, def_index = random.choice(list(csgo_item["Agent"].items()))
        item = {"kind": "agent", "def_index": def_index}
        label = f"agent | {name}"
    else:  # case
        sub = _roll_case_sub()
        if sub == "Key Case":
            name, val = random.choice(list(csgo_item["Case"]["Key Case"].items()))
            case_def, key_def = val
            item = {"kind": "case", "case_def": case_def, "key_def": key_def,
                    "name": name}
            label = f"case | {name} (箱+钥匙)"
        else:
            name, def_index = random.choice(list(csgo_item["Case"][sub].items()))
            item = {"kind": "plain", "def_index": def_index}
            label = f"case[{sub}] | {name}"
    return item, label


def _lottery_roll():
    """抽一次奖：按概率生成一件物品的掉落数据。
    返回 (掉落数据dict, 展示文本, 类型名)。"""
    cat = _roll_category()
    item, label = _roll_shop_item(cat)
    return item, label, cat


def do_lottery_multi(n):
    """花费金币连续抽 n 次奖，掉落数据累积到 pending_drops（等总结算写入）。
    返回 (成功?, 信息, 掉落展示列表)。"""
    data = load_save()
    total_cost = LOTTERY_COST * n
    if data["coin"] < total_cost:
        return False, f"金币不足！需要 {total_cost}，当前 {data['coin']}", []

    data.setdefault("pending_drops", [])
    labels = []
    for _ in range(n):
        item, label, cat = _lottery_roll()
        labels.append(label)
        if cat == "case" and item["kind"] == "case":
            # key case: 箱子 + 钥匙
            data["pending_drops"].append({"kind": "plain", "def_index": item["case_def"],
                                          "unack": UNACK_CRATE})
            data["pending_drops"].append({"kind": "plain", "def_index": item["key_def"],
                                          "unack": UNACK_CRATE})
        else:
            item["unack"] = UNACK_CRATE      # 「您从武器箱中发现了：」
            data["pending_drops"].append(item)

    data["coin"] -= total_cost
    add_stats_spent(data, total_cost)
    save_data(data)

    pending = len(data["pending_drops"])
    return True, f"花费 {total_cost} 金币连抽 {n} 次，剩余金币 {data['coin']}（待结算 {pending} 件）", labels


def do_lottery():
    """花费金币抽一次奖。返回 (成功?, 信息)。"""
    ok, msg, _ = do_lottery_multi(1)
    return ok, msg


# ─── 商店（分类抽奖购买） ───
# 每类一个按钮：花费金币，从该类随机抽一件（枪/刀/手套随机武器+随机皮肤+随机磨损+随机模板）
SHOP_PRICES = {                             # 分类 → 单次价格（金币）
    "Weapon": 100,                          # 随机一把枪 + 随机皮肤/磨损/模板
    "Knife": 10000,                         # 随机一把刀 + 随机皮肤/磨损/模板
    "Glove": 10000,                         # 随机一个手套 + 随机皮肤/磨损/模板
    "Agent": 500,                           # 随机一个探员
    "Music Kit": 500,                       # 随机一个音乐盒
    "Case": 50,                             # 随机一个箱子（Key Case 含钥匙）
}
SHOP_DESC = {
    "Weapon": "随机一把枪 + 随机皮肤/磨损/模板",
    "Knife": "随机一把刀 + 随机皮肤/磨损/模板",
    "Glove": "随机一个手套 + 随机皮肤/磨损/模板",
    "Agent": "随机获得一名探员",
    "Music Kit": "随机获得一个音乐盒",
    "Case": "随机一个箱子（Key Case 含钥匙）",
}
SHOP_CAT_KEY = {                            # UI 分类名 → 掉落系统分类名
    "Weapon": "weapon", "Knife": "knife", "Glove": "glove",
    "Agent": "agent", "Music Kit": "music", "Case": "case",
}
SHOP_CAT_CN = {                             # UI 分类名 → 中文名（日志/弹窗展示）
    "Weapon": "枪械", "Knife": "刀", "Glove": "手套",
    "Agent": "探员", "Music Kit": "音乐盒", "Case": "箱子",
}

# 刀 / 手套 中文名（商店按钮展示用）
KNIFE_CN = {
    "Bayonet": "刺刀", "Classic Knife": "经典匕首", "Flip Knife": "折叠刀",
    "Gut Knife": "弯刃匕首", "Karambit": "爪刀", "M9 Bayonet": "M9 刺刀",
    "Huntsman Knife": "猎杀者匕首", "Falchion Knife": "弯刀", "Bowie Knife": "鲍伊猎刀",
    "Butterfly Knife": "蝴蝶刀", "Shadow Daggers": "暗影双匕", "Paracord Knife": "伞绳刀",
    "Survival Knife": "求生匕首", "Ursus Knife": "乌苏斯刀", "Navaja Knife": "纳瓦贾刀",
    "Nomad Knife": "游牧匕首", "Stiletto Knife": "剑刃刀", "Talon Knife": "利爪刀",
    "Skeleton Knife": "骷髅匕首",
}
GLOVE_CN = {
    "Broken Fang Gloves": "狂牙手套", "Bloodhound Gloves": "猎犬手套",
    "Sport Gloves": "运动手套", "Driver Gloves": "驾驶手套", "Hand Wraps": "裹手",
    "Moto Gloves": "摩托手套", "Specialist Gloves": "专家手套", "Hydra Gloves": "九头蛇手套",
}


def _shop_buy(cat):
    """商店抽奖购买：扣金币 + 按分类随机生成一件掉落 + 累积到 pending_drops（等总结算写入）。
    返回 (掉落数据dict, 展示文本)。"""
    key = SHOP_CAT_KEY[cat]
    item, label = _roll_shop_item(key)
    label = _translate_knife_label(label)   # 刀/手套名翻译成中文展示（译名统一走 _translate_knife_label）
    data = load_save()
    price = SHOP_PRICES[cat]
    data.setdefault("pending_drops", [])
    if item.get("kind") == "case":
        data["pending_drops"].append({"kind": "plain", "def_index": item["case_def"],
                                      "unack": UNACK_PURCHASED})
        data["pending_drops"].append({"kind": "plain", "def_index": item["key_def"],
                                      "unack": UNACK_PURCHASED})
    else:
        item["unack"] = UNACK_PURCHASED      # 「您购买了：」
        data["pending_drops"].append(item)
    data["coin"] -= price
    add_stats_spent(data, price)
    save_data(data)
    return item, label


# ═══════════════════════════════════════════════
#  inventory 解析辅助（去重用）
# ═══════════════════════════════════════════════

def get_block_range(lines, start_idx):
    i = start_idx + 1
    while i < len(lines) and '{' not in lines[i]:
        i += 1
    brace_count = 0
    while i < len(lines):
        brace_count += lines[i].count('{') - lines[i].count('}')
        i += 1
        if brace_count == 0:
            break
    return start_idx, i - 1


def _field(lines, start, end, key):
    for j in range(start, end + 1):
        m = re.search(r'"' + key + r'"\s+"([^"]+)"', lines[j])
        if m:
            return m.group(1)
    return None


def _attr(lines, start, end, key):
    in_attrs = False
    for j in range(start, end + 1):
        line = lines[j]
        if '"attributes"' in line:
            in_attrs = True
            continue
        if in_attrs:
            if '}' in line and '{' not in line:
                break
            m = re.search(r'"' + key + r'"\s+"([\d.]+)"', line)
            if m:
                return m.group(1)
    return None


def _has_attrs_block(lines, start, end):
    """物品块内是否存在 attributes 块"""
    return any('"attributes"' in lines[j] for j in range(start, end + 1))


# ═══════════════════════════════════════════════
#  去重系统 + 金币结算
# ═══════════════════════════════════════════════

def run_dedup():
    """去重：按 attributes 内容分四种规则。
    规则1：完全无 attributes 且不在 Case → 按 def_index 去重（普通 +10 金币；硬币按稀有度 1:2/2:5/3:20/4:30/5:40/6:50）
    规则2：有 6,7,8 → 武器去重（def+attr6 相同才算同一把，留 attr8 磨损最低；按稀有度给金币）
    规则3：有 166 → 音乐盒去重（按 attr166；每删 +10 金币）
    规则4：有其他 attributes → 不去重"""
    # 先修复缺的 equipped_state，避免去重后物品格式异常
    fix_missing_equipped_state()
    lines = _read_inventory_lines()

    item_starts = []
    for i, line in enumerate(lines):
        if re.match(r'^\t"\d+"\s*$', line):
            item_starts.append(i)

    blocks = []
    for start in item_starts:
        s, e = get_block_range(lines, start)
        blocks.append({
            'start': s, 'end': e,
            'inv_id': _field(lines, s, e, 'inventory'),
            'def_index': _field(lines, s, e, 'def_index'),
            'rarity': _field(lines, s, e, 'rarity'),
            'attr6': _attr(lines, s, e, '6'),
            'attr7': _attr(lines, s, e, '7'),
            'attr8': _attr(lines, s, e, '8'),
            'attr166': _attr(lines, s, e, '166'),
            'has_attrs': _has_attrs_block(lines, s, e),
            'has_678': (_attr(lines, s, e, '6') is not None
                        and _attr(lines, s, e, '7') is not None
                        and _attr(lines, s, e, '8') is not None),
            'has_166': _attr(lines, s, e, '166') is not None,
        })
    locked = protected_set()
    blocks = [b for b in blocks
              if not is_block_locked(lines, b['start'], b['end'], locked)]

    # 按 attributes 内容判定类型（四种规则）
    def _def(b):
        try:
            return int(b['def_index'])
        except (TypeError, ValueError):
            return None

    # 规则3：有 166 → 音乐盒
    music_blocks = [b for b in blocks if b['has_166']]
    # 规则2：有 6,7,8 → 武器
    weapon_blocks = [b for b in blocks if b['has_678']]
    # 规则1：完全无 attributes 且 不在 Case → 无attr去重
    no_attr_blocks = [b for b in blocks
                      if not b['has_attrs'] and (_def(b) not in CASE_DEFS)]
    # 规则4：有其他 attributes（含6,7,8/166之外的，或无678组合）→ 不去重（跳过）
    # 注意：music/weapon 已在上面选出，剩下的 has_attrs 但非上述 → 规则4 跳过

    remove_ranges = []
    details = []
    coin_gain = 0
    kept = 0

    # 规则1：无 attributes 且不在 Case → 按 def_index 去重（普通 +10 金币；硬币按稀有度）
    no_attr_groups = {}
    for b in no_attr_blocks:
        no_attr_groups.setdefault(b['def_index'], []).append(b)
    for key, items in no_attr_groups.items():
        if len(items) == 1:
            kept += 1
            continue
        for i, item in enumerate(items):
            if i == 0:
                kept += 1
            else:
                if key in COIN_DEFS:                # 硬币按稀有度给金币
                    try:
                        r = int(item['rarity'])
                    except (TypeError, ValueError):
                        r = 1
                    gain = COIN_RARITY_COIN.get(r, 2)
                else:
                    gain = AGENT_MUSIC_COIN         # 普通无属性物品 +10
                coin_gain += gain
                details.append(f"删除无属性物品: id={item['inv_id']}, def={item['def_index']}, rarity={item['rarity']}, +{gain}金币")
                remove_ranges.append((item['start'], item['end']))

    # Music 去重（按 attr166 音乐id）
    music_groups = {}
    for b in music_blocks:
        music_groups.setdefault(b.get('attr166'), []).append(b)
    for key, items in music_groups.items():
        if len(items) == 1:
            kept += 1
            continue
        for i, item in enumerate(items):
            if i == 0:
                kept += 1
            else:
                coin_gain += AGENT_MUSIC_COIN
                details.append(f"删除音乐盒: id={item['inv_id']}, music={item.get('attr166')}, +{AGENT_MUSIC_COIN}金币")
                remove_ranges.append((item['start'], item['end']))

    # 枪械/刀/手套去重（def_index 相同 且 attr6 皮肤相同才算同一把，留 attr8 磨损最低）
    weapon_groups = {}
    for b in weapon_blocks:
        if b['attr6'] is None:
            continue
        key = (b['def_index'], b['attr6'])
        weapon_groups.setdefault(key, []).append(b)
    for (def_index, skin), items in weapon_groups.items():
        valid = [b for b in items if b['attr8'] is not None]
        if not valid:
            kept += len(items)
            continue
        min_wear = min(float(b['attr8']) for b in valid)
        best = [b for b in valid if float(b['attr8']) == min_wear][0]
        for item in items:
            if item is best:
                kept += 1
            else:
                if def_index in KNIFE_AND_GLOVE_DEFS:
                    gain = KNIFE_GLOVE_COIN      # 刀/手套固定 100 金币
                else:
                    try:
                        r = int(item['rarity'])
                    except (TypeError, ValueError):
                        r = 1
                    gain = RARITY_COIN.get(r, 2) # 枪械按稀有度给金币
                coin_gain += gain
                details.append(
                    f"删除枪械: id={item['inv_id']}, def={def_index}, skin={skin}, "
                    f"wear={item['attr8']}, rarity={item['rarity']}, +{gain}金币"
                )
                remove_ranges.append((item['start'], item['end']))

    remove_ranges.sort(key=lambda x: x[0], reverse=True)
    removed_count = len(remove_ranges)
    for s, e in remove_ranges:
        del lines[s:e + 1]

    with open(INV_PATH, 'w', encoding='utf-8') as f:
        f.writelines(lines)

    return kept, removed_count, coin_gain, details


def apply_dedup_coin():
    """执行去重并把金币结算存入 save.json。返回汇总信息。"""
    kept, removed, coin_gain, details = run_dedup()
    data = load_save()
    data["coin"] += coin_gain
    save_data(data)
    return kept, removed, coin_gain, data["coin"], details


# ═══════════════════════════════════════════════
#  汰换系统（Trade Up Contract）
# ═══════════════════════════════════════════════

# 稀有度 → 汰换所需物品数（CSGO 规则：1~4 级 10 件 / 5 级 5 件 / 6 级刀·手套 3 件）
TRADE_UP_NEEDED = {1: 10, 2: 10, 3: 10, 4: 10, 5: 5, 6: 3}

# 稀有度名称与代表色（用于按钮/窗口配色）
RARITY_INFO = {
    1: ("消费级", "#b0c3d9"),
    2: ("工业级", "#5e98d9"),
    3: ("军规级", "#4b69ff"),
    4: ("受限级", "#8847ff"),
    5: ("保密级", "#d32ce6"),
    6: ("隐秘级", "#eb4b4b"),
}


def _label_rarity(label):
    """从抽奖/掉落的原始 label 里取稀有度（枪/刀/手套带 "(rarity N)"，其余返回 None）。"""
    m = re.search(r'\(rarity\s*(\d+)\)', label or '')
    return int(m.group(1)) if m else None


def _rarity_color(rarity):
    """稀有度 → 展示底色；未知稀有度给中性底色。"""
    if isinstance(rarity, int) and rarity in RARITY_INFO:
        return RARITY_INFO[rarity][1]
    return "#3a3a5c"


def _rarity_name(rarity):
    """稀有度 → 中文名；未知给「普通」。"""
    if isinstance(rarity, int) and rarity in RARITY_INFO:
        return RARITY_INFO[rarity][0]
    return "普通"


def _pretty_label(label):
    """把原始 label 精简成展示文本：
    "weapon | AK-47 | 红线 (rarity 4)" → "🔫 AK-47 | 红线"
    "case[武器箱] | 名称" → "📦 名称" """
    s = (label or "").strip()
    if "|" in s:
        head, rest = s.split("|", 1)
        head = head.strip().lower()
        icon = {"weapon": "🔫", "knife": "🔪", "glove": "🧤",
                "music": "🎵", "agent": "🕵"}.get(head)
        if icon is None and head.startswith("case"):
            icon = "📦"
        s = rest.strip()
        if icon:
            s = f"{icon} {s}"
    s = re.sub(r'\s*\(rarity\s*\d+\)', '', s)
    # 刀/手套型号英文名 → 中文，统一在这里出口翻译：
    # 抽奖/商店/汰换的「中奖格 + 陪跑格」全部经过本函数渲染，一处生效
    return _translate_knife_label(s.strip())


def drop_display(item):
    """掉落数据结构 → (展示文字, 稀有度)，供结果窗口/结算明细统一使用：
    {"kind": "weapon", "def_index": 7, "skin_id": 282, "rarity": 4} → ("🔫 AK-47 | 红线", 4)
    刀/手套在掉落数据里 kind 也是 "weapon"，图标按 def_index 反查武器类别区分。"""
    item = item or {}
    if item.get("case_def") is not None:      # Key Case：箱 + 钥匙（存库时会拆成两件）
        return f"📦 {item.get('name', '箱子')}（武器箱）+ 🔑 钥匙", None
    name = re.sub(r'\s*\(r\d+\)', '', resolve_item_name(item))
    icon = {"weapon": "🔫", "knife": "🔪", "glove": "🧤",
            "music": "🎵", "agent": "🕵"}.get(item.get("kind"), "📦")
    if item.get("kind") == "weapon" and item.get("def_index") is not None:
        _wname, cat = _weapon_name_by_def(item["def_index"])
        icon = {"Weapon": "🔫", "Knife": "🔪", "Glove": "🧤"}.get(cat, icon)
    return f"{icon} {name}", item.get("rarity")


def _translate_knife_label(label):
    """把 label 里的英文刀/手套名换成中文（找不到就原样返回）。"""
    for en, cn in KNIFE_CN.items():
        label = label.replace(en, cn)
    for en, cn in GLOVE_CN.items():
        label = label.replace(en, cn)
    return label


# ─── 动画「陪跑格」的候选池：只抽这次操作真的可能出到的东西 ───
def _lottery_filler_label():
    """抽奖陪跑：用抽奖同一套概率池真抽一件（枪/箱/音乐盒/探员/刀/手套）。"""
    return _lottery_roll()[1]


def _shop_filler_label(cat):
    """商店陪跑：只按本次购买分类抽取——买刀只出现刀，买手套只出现手套。"""
    key = SHOP_CAT_KEY.get(cat, cat)
    _item, label = _roll_shop_item(key)
    if key in ("knife", "glove"):
        label = _translate_knife_label(label)
    return label


def _tradeup_filler_label(result_item):
    """汰换陪跑：只抽本次汰换真的可能出的结果。
    1~4 级汰换 = 同武器、同目标稀有度的其他皮肤；5 级汰换 = 刀/手套（50% / 50%）。
    取不到候选时返回 ""，由调用方兜底。"""
    item = result_item or {}
    did = item.get("def_index")
    rar = item.get("rarity")
    wname, category = _weapon_name_by_def(did)
    if wname is None:
        return ""
    if category in ("Knife", "Glove"):
        kind = "knife" if random.random() < 0.5 else "glove"   # 5 级汰换真实规则
        return _roll_knife_glove(kind)[1]
    skins = _weapon_skins_by_rarity(did, rar)
    if not skins:
        return ""
    skin_name, _skin_id = random.choice(skins)
    return f"weapon | {wname} | {skin_name} (rarity {rar})"


def _weapon_name_by_def(def_index):
    """反查 def_index → (武器名, 类别)。类别: Weapon(枪) / Knife(刀) / Glove(手套)。"""
    for cat, table in (("Weapon", weapon_id), ("Knife", Knife_id), ("Glove", glove_id)):
        for n, v in table.items():
            if v == def_index:
                return n, cat
    return None, None


def _weapon_skins_by_rarity(def_index, target_rarity):
    """根据 def_index 与目标稀有度，返回该武器符合条件的皮肤列表 [(皮肤名, paint_id)]。
    枪: 按皮肤 rarity 筛选；刀/手套(全部为6级): 所有皮肤均可用于汰换。"""
    wname, category = _weapon_name_by_def(def_index)
    if wname is None:
        return []
    skins = csgo_item.get(category, {}).get(wname, {})
    result = []
    for sn, val in skins.items():
        if isinstance(val, tuple):
            pid, r = val
            if r == target_rarity:
                result.append((sn, pid))
        else:
            result.append((sn, val))  # 刀/手套皮肤为单个 paint_id
    return result


def get_tradeup_items(rarity):
    """读取 inventory，返回该稀有度下所有武器类物品（枪/刀/手套，含 6/7/8 属性）。
    每项: {inv_id, def_index, rarity, skin_id, pattern, wear, start, end, name}"""
    lines = _read_inventory_lines()
    item_starts = [i for i, line in enumerate(lines)
                   if re.match(r'^\t"\d+"\s*$', line)]
    items = []
    locked = protected_set()
    for start in item_starts:
        s, e = get_block_range(lines, start)
        if is_block_locked(lines, s, e, locked):
            continue
        if _attr(lines, s, e, '6') is None or _attr(lines, s, e, '7') is None or _attr(lines, s, e, '8') is None:
            continue
        try:
            r = int(_field(lines, s, e, 'rarity'))
        except (TypeError, ValueError):
            continue
        if r != rarity:
            continue
        try:
            def_index = int(_field(lines, s, e, 'def_index'))
            a6v = _attr(lines, s, e, '6')
            skin_id = int(float(a6v)) if a6v is not None else None
        except (TypeError, ValueError):
            continue
        inv_id = _field(lines, s, e, 'inventory')
        pattern = _attr(lines, s, e, '7')
        wear = _attr(lines, s, e, '8')
        name = resolve_item_name({"kind": "weapon", "def_index": def_index,
                                  "skin_id": skin_id, "rarity": rarity})
        items.append({
            "inv_id": inv_id, "def_index": def_index, "rarity": rarity,
            "skin_id": skin_id, "pattern": pattern, "wear": wear,
            "start": s, "end": e, "name": name,
        })
    return items


def perform_tradeup(rarity, selected_inv_ids):
    """执行汰换：
    1. 按选中物品的 def_index 数量占比随机选一个类别（如 4 AWP/3 AK/2 沙鹰/1 USP → 40%/30%/20%/10%）
    2. 在该类别下随机选一个 rarity+1 的皮肤（rarity=6 时结果仍为 6：刀/手套）
    3. 随机磨损(0~1)、随机模板(0~999)
    4. 销毁选中物品，写入结果武器，重排序编号
    返回 (结果物品dict, 明细文本列表)。"""
    fix_missing_equipped_state()
    lines = _read_inventory_lines()
    item_starts = [i for i, line in enumerate(lines)
                   if re.match(r'^\t"\d+"\s*$', line)]

    selected = []
    for start in item_starts:
        s, e = get_block_range(lines, start)
        inv_id = _field(lines, s, e, 'inventory')
        if inv_id in selected_inv_ids:
            selected.append((s, e, inv_id, _field(lines, s, e, 'def_index')))

    if len(selected) != len(selected_inv_ids):
        raise ValueError("部分选中物品未找到，请刷新后重试")

    # 1. def_index 数量占比 → 随机选类别
    def_counts = {}
    for _, _, _, did in selected:
        def_counts[did] = def_counts.get(did, 0) + 1
    total = len(selected)
    roll = random.random()
    cum = 0.0
    picked_def = None
    for did, cnt in def_counts.items():
        cum += cnt / total
        if roll < cum:
            picked_def = did
            break
    if picked_def is None:
        picked_def = list(def_counts)[-1]
    picked_def = int(picked_def)

    # 2. 目标稀有度（6 级汰换结果仍为 6 级：刀/手套）
    target = rarity + 1 if rarity < 6 else 6
    if rarity == 5:
        # 5级汰换 → 6级结果：50% 随机刀 / 50% 随机手套（共用抽奖模板）
        kind = "knife" if random.random() < 0.5 else "glove"
        result_item, _ = _roll_knife_glove(kind)
    else:
        skins = _weapon_skins_by_rarity(picked_def, target)
        if not skins:
            raise ValueError(f"def_index={picked_def} 没有稀有度 {target} 的皮肤，无法汰换")
        skin_name, skin_id = random.choice(skins)
        wear = round(random.uniform(0, 1), 6)
        pattern = random.randint(0, 999)
        result_item = {"kind": "weapon", "def_index": picked_def,
                       "skin_id": skin_id, "pattern": pattern,
                       "wear": wear, "rarity": target}

    # 4. 销毁选中物品（从后往前删，避免行号错位）
    selected.sort(key=lambda x: x[0], reverse=True)
    for s, e, _, _ in selected:
        del lines[s:e + 1]
    with open(INV_PATH, 'w', encoding='utf-8') as f:
        f.writelines(lines)

    # 写入结果武器并重排序（汰换产物 → 游戏里提示「您收到了：」）
    write_drop_items([result_item], UNACK_CRAFTED)
    reindex_inventory()

    result_name = resolve_item_name(result_item)
    details = []
    for _, _, inv_id, did in sorted(selected, key=lambda x: x[2]):
        details.append(f"销毁: id={inv_id}, def={did}")
    details.append(f"获得: {result_name}  模板{pattern}  磨损{wear:.6f}  (r{target})")
    return result_item, details


def remove_stickers():
    """去除贴纸：移除库存中所有带贴纸属性（attributes 中的 113）的贴纸物品，
    不同贴纸通过 113 的数值区分（如 "113" "4800"）。
    带 6/7/8 磨损属性的武器即使贴了贴纸也不删除。
    每件按 rarity 用 RARITY_COIN 结算金币（1:2 / 2:5 / 3:10 / 4:20 / 5:25 / 6:50）。
    返回 (删除数, 金币, 明细列表)。"""
    lines = _read_inventory_lines()
    item_starts = [i for i, line in enumerate(lines)
                   if re.match(r'^\t"\d+"\s*$', line)]

    remove_ranges = []
    details = []
    coin_gain = 0
    for start in item_starts:
        s, e = get_block_range(lines, start)
        sid = _attr(lines, s, e, '113')
        if sid is None:
            continue
        # 带 6/7/8（武器磨损/序号属性）说明是武器本体，不是独立贴纸，跳过
        if _attr(lines, s, e, '6') is not None:
            continue
        try:
            r = int(_field(lines, s, e, 'rarity'))
        except (TypeError, ValueError):
            r = 1
        gain = RARITY_COIN.get(r, 2)
        coin_gain += gain
        inv_id = _field(lines, s, e, 'inventory')
        details.append(f"去除贴纸: id={inv_id}, 贴纸113={sid}, rarity={r}, +{gain}金币")
        remove_ranges.append((s, e))

    remove_ranges.sort(key=lambda x: x[0], reverse=True)
    for s, e in remove_ranges:
        del lines[s:e + 1]

    with open(INV_PATH, 'w', encoding='utf-8') as f:
        f.writelines(lines)

    return len(remove_ranges), coin_gain, details


def apply_remove_stickers():
    """执行去除贴纸并把金币结算存入 save.json。返回汇总信息。"""
    removed, coin_gain, details = remove_stickers()
    data = load_save()
    data["coin"] += coin_gain
    save_data(data)
    return removed, coin_gain, data["coin"], details


# ═══════════════════════════════════════════════
#  出售系统（商店出售）
# ═══════════════════════════════════════════════

SELL_CAT_CN = {"weapon": "武器", "music": "音乐盒", "agent": "探员",
               "case": "箱子", "sticker": "贴纸", "medal": "胸章"}


def _sell_price(lines, s, e):
    """判断物品所属出售分类及单价。返回 (cat, gain)，不可出售返回 (None, 0)。
    价格规则与去重/去贴纸一致：枪械按稀有度 RARITY_COIN，刀/手套 100，
    音乐盒/探员 10，贴纸按稀有度 RARITY_COIN，箱子统一 1 金币。"""
    if (_attr(lines, s, e, '6') is not None
            and _attr(lines, s, e, '7') is not None
            and _attr(lines, s, e, '8') is not None):
        try:
            def_index = int(_field(lines, s, e, 'def_index'))
        except (TypeError, ValueError):
            def_index = None
        try:
            r = int(_field(lines, s, e, 'rarity'))
        except (TypeError, ValueError):
            r = 1
        gain = (KNIFE_GLOVE_COIN if def_index in KNIFE_AND_GLOVE_DEFS
                else RARITY_COIN.get(r, 2))
        return "weapon", gain
    if _attr(lines, s, e, '166') is not None:
        return "music", AGENT_MUSIC_COIN
    if _attr(lines, s, e, '113') is not None:
        try:
            r = int(_field(lines, s, e, 'rarity'))
        except (TypeError, ValueError):
            r = 1
        return "sticker", RARITY_COIN.get(r, 2)
    if _has_attrs_block(lines, s, e):
        return None, 0
    try:
        def_index = int(_field(lines, s, e, 'def_index'))
    except (TypeError, ValueError):
        def_index = None
    if def_index in AGENT_DEFS:
        return "agent", AGENT_MUSIC_COIN
    if def_index in CASE_DEFS:
        return "case", 1
    # 无 attributes 且不在已知分类 → 胸章/勋章（按稀有度给金币）
    if def_index is not None:
        try:
            r = int(_field(lines, s, e, 'rarity'))
        except (TypeError, ValueError):
            r = 1
        return "medal", RARITY_COIN.get(r, 2)
    return None, 0


def _sell_item_label(lines, s, e, cat):
    """出售明细里的物品描述（短标签）。"""
    if cat == "weapon":
        return (f"def={_field(lines, s, e, 'def_index')}, "
                f"skin={_attr(lines, s, e, '6')}, "
                f"wear={_attr(lines, s, e, '8')}")
    if cat == "music":
        return f"music={_attr(lines, s, e, '166')}"
    if cat == "sticker":
        return f"sticker={_attr(lines, s, e, '113')}"
    return f"def={_field(lines, s, e, 'def_index')}"


def get_sell_items(cat):
    """读取 inventory，返回指定出售分类下的所有物品。
    每项: {inv_id, gain, start, end, label, group}。
    label 用于多选窗口展示；group 为武器名（如 AK-47），用于分组显示，其他分类为 None。"""
    lines = _read_inventory_lines()
    item_starts = [i for i, line in enumerate(lines)
                   if re.match(r'^\t"\d+"\s*$', line)]
    items = []
    locked = protected_set()
    for start in item_starts:
        s, e = get_block_range(lines, start)
        c, gain = _sell_price(lines, s, e)
        if c != cat:
            continue
        is_locked = is_block_locked(lines, s, e, locked)
        lock_prefix = "🔒 " if is_locked else ""
        inv_id = _field(lines, s, e, 'inventory')
        if cat == "weapon":
            try:
                def_index = int(_field(lines, s, e, 'def_index'))
                a6v = _attr(lines, s, e, '6')
                skin_id = int(float(a6v)) if a6v is not None else None
                try:
                    r = int(_field(lines, s, e, 'rarity'))
                except (TypeError, ValueError):
                    r = 1
                name = resolve_item_name({"kind": "weapon", "def_index": def_index,
                                          "skin_id": skin_id, "rarity": r})
                group = name.split(" | ")[0]
                wear = _attr(lines, s, e, '8')
                pattern = _attr(lines, s, e, '7')
                try:
                    wear_txt = wear_text(wear) if wear else "?"
                except (TypeError, ValueError):
                    wear_txt = str(wear)
                try:
                    pattern_txt = str(int(float(pattern))) if pattern else "?"
                except (TypeError, ValueError):
                    pattern_txt = str(pattern)
                label = (f"#{inv_id}  {name}   磨损{wear_txt}"
                         f"  模板{pattern_txt}   +{gain}金币")
            except Exception:
                group = "其他"
                label = f"#{inv_id}  未知武器  +{gain}金币"
        elif cat == "music":
            try:
                mid = _attr(lines, s, e, '166')
                name = resolve_item_name({"kind": "music",
                                          "music_id": int(float(mid)) if mid else mid})
            except Exception:
                name = "未知音乐盒"
            group = None
            label = f"#{inv_id}  {name}   +{gain}金币"
        elif cat == "sticker":
            group = None
            label = f"#{inv_id}  贴纸(113={_attr(lines, s, e, '113')})   +{gain}金币"
        elif cat == "medal":
            group = None
            label = f"#{inv_id}  胸章/勋章(def={_field(lines, s, e, 'def_index')})   +{gain}金币"
        else:
            try:
                def_index = int(_field(lines, s, e, 'def_index'))
                kind = "agent" if c == "agent" else "plain"
                name = resolve_item_name({"kind": kind, "def_index": def_index})
            except Exception:
                name = f"def={_field(lines, s, e, 'def_index')}"
            group = None
            label = f"#{inv_id}  {name}   +{gain}金币"
        items.append({"inv_id": inv_id, "gain": gain, "start": s, "end": e,
                      "label": lock_prefix + label, "group": group,
                      "locked": is_locked})
    return items


def sell_stats():
    """统计每个出售分类的物品数量与预计金币。返回 {cat: [数量, 金币]}。"""
    lines = _read_inventory_lines()
    item_starts = [i for i, line in enumerate(lines)
                   if re.match(r'^\t"\d+"\s*$', line)]
    stats = {c: [0, 0] for c in SELL_CAT_CN}
    for start in item_starts:
        s, e = get_block_range(lines, start)
        cat, gain = _sell_price(lines, s, e)
        if cat:
            stats[cat][0] += 1
            stats[cat][1] += gain
    return stats


def sell_category(cat, selected_inv_ids=None):
    """出售指定分类的物品。selected_inv_ids 为 None 时出售该分类全部；
    否则只删除选中的 inv_id。返回 (分类, 删除数, 金币, 明细)。"""
    lines = _read_inventory_lines()
    item_starts = [i for i, line in enumerate(lines)
                   if re.match(r'^\t"\d+"\s*$', line)]
    remove_ranges = []
    details = []
    coin_gain = 0
    locked = protected_set()
    for start in item_starts:
        s, e = get_block_range(lines, start)
        inv_id = _field(lines, s, e, 'inventory')
        if selected_inv_ids is not None and inv_id not in selected_inv_ids:
            continue
        if is_block_locked(lines, s, e, locked):
            continue
        c, gain = _sell_price(lines, s, e)
        if c != cat:
            continue
        coin_gain += gain
        label = _sell_item_label(lines, s, e, cat)
        details.append(f"出售{SELL_CAT_CN[cat]}: id={inv_id}, {label}, +{gain}金币")
        remove_ranges.append((s, e))

    if selected_inv_ids is not None and len(remove_ranges) != len(selected_inv_ids):
        raise ValueError("部分选中物品未找到，请刷新后重试")

    remove_ranges.sort(key=lambda x: x[0], reverse=True)
    for s, e in remove_ranges:
        del lines[s:e + 1]

    with open(INV_PATH, 'w', encoding='utf-8') as f:
        f.writelines(lines)
    return cat, len(remove_ranges), coin_gain, details


def apply_sell_category(cat, selected_inv_ids=None):
    """执行出售并把金币存入 save.json。返回 (分类, 删除数, 金币, 当前金币, 明细)。"""
    cat, removed, coin_gain, details = sell_category(cat, selected_inv_ids)
    data = load_save()
    data["coin"] += coin_gain
    save_data(data)
    return cat, removed, coin_gain, data["coin"], details


# ═══════════════════════════════════════════════
#  磨损重生成（商店功能）
# ═══════════════════════════════════════════════

def get_regen_items():
    """读取 inventory，返回所有可重生磨损的武器（枪/刀/手套）。
    每项: {inv_id, rarity, cost, label, start, end}。"""
    lines = _read_inventory_lines()
    item_starts = [i for i, line in enumerate(lines)
                   if re.match(r'^\t"\d+"\s*$', line)]
    items = []
    locked = protected_set()
    for start in item_starts:
        s, e = get_block_range(lines, start)
        if is_block_locked(lines, s, e, locked):
            continue
        # 只处理有 6/7/8 三个属性的武器
        if not (_attr(lines, s, e, '6') is not None
                and _attr(lines, s, e, '7') is not None
                and _attr(lines, s, e, '8') is not None):
            continue
        try:
            def_index = int(_field(lines, s, e, 'def_index'))
        except (TypeError, ValueError):
            continue
        try:
            skin_id = int(float(_attr(lines, s, e, '6')))
        except (TypeError, ValueError):
            skin_id = None
        try:
            r = int(_field(lines, s, e, 'rarity'))
        except (TypeError, ValueError):
            r = 1
        inv_id = _field(lines, s, e, 'inventory')
        name = resolve_item_name({"kind": "weapon", "def_index": def_index,
                                  "skin_id": skin_id, "rarity": r})
        wear = _attr(lines, s, e, '8')
        try:
            wear_txt = wear_text(wear) if wear else "?"
        except (TypeError, ValueError):
            wear_txt = str(wear)
        cost = r * 100
        label = f"#{inv_id}  {name}   磨损{wear_txt}  [重roll {cost}金币]"
        items.append({"inv_id": inv_id, "rarity": r, "cost": cost,
                      "label": label, "start": s, "end": e})
    return items


def apply_regen_wear(inv_id):
    """对指定库存物品重新生成磨损值（随机 0~1，保留 6 位）。
    价格 = 稀有度 × 100 金币。返回 (新磨损, 花费, 剩余金币)。"""
    lines = _read_inventory_lines()
    item_starts = [i for i, line in enumerate(lines)
                   if re.match(r'^\t"\d+"\s*$', line)]
    target = None
    for start in item_starts:
        s, e = get_block_range(lines, start)
        if _field(lines, s, e, 'inventory') == str(inv_id):
            target = (s, e)
            break
    if target is None:
        raise ValueError(f"找不到物品 #{inv_id}")
    s, e = target
    try:
        r = int(_field(lines, s, e, 'rarity'))
    except (TypeError, ValueError):
        r = 1
    cost = r * 100
    data = load_save()
    if data["coin"] < cost:
        raise ValueError(f"金币不足！需要 {cost}，当前 {data['coin']}")
    new_wear = round(random.uniform(0, 1), 6)
    # 替换 attributes 块中 "8" 属性的值（保留原缩进/格式）
    replaced = False
    for j in range(s, e + 1):
        m = re.match(r'^(\s*)"8"\s+"[\d.]+"\s*$', lines[j])
        if m:
            lines[j] = f'{m.group(1)}"8"\t\t"{new_wear}"\n'
            replaced = True
            break
    if not replaced:
        raise ValueError(f"物品 #{inv_id} 缺少磨损属性")
    with open(INV_PATH, 'w', encoding='utf-8') as f:
        f.writelines(lines)
    data["coin"] -= cost
    save_data(data)
    return new_wear, cost, data["coin"]


# ═══════════════════════════════════════════════
#  暗金转换器（商店功能）
# ═══════════════════════════════════════════════

def _is_convertible_weapon(def_index):
    """def_index 是否属于可暗金化的枪/刀（排除手套）。"""
    return def_index in set(LOG_WEAPON_DEF.values())


def get_convert_items():
    """读取 inventory，返回所有可转换暗金状态的枪/刀。
    每项: {inv_id, rarity, cost, is_st, label, start, end}。
    价格 = 稀有度 × 10 金币。"""
    lines = _read_inventory_lines()
    item_starts = [i for i, line in enumerate(lines)
                   if re.match(r'^\t"\d+"\s*$', line)]
    items = []
    locked = protected_set()
    for start in item_starts:
        s, e = get_block_range(lines, start)
        if is_block_locked(lines, s, e, locked):
            continue
        # 只处理有 6/7/8 三个属性的武器
        if not (_attr(lines, s, e, '6') is not None
                and _attr(lines, s, e, '7') is not None
                and _attr(lines, s, e, '8') is not None):
            continue
        try:
            def_index = int(_field(lines, s, e, 'def_index'))
        except (TypeError, ValueError):
            continue
        if not _is_convertible_weapon(def_index):
            continue
        try:
            skin_id = int(float(_attr(lines, s, e, '6')))
        except (TypeError, ValueError):
            skin_id = None
        try:
            r = int(_field(lines, s, e, 'rarity'))
        except (TypeError, ValueError):
            r = 1
        inv_id = _field(lines, s, e, 'inventory')
        name = resolve_item_name({"kind": "weapon", "def_index": def_index,
                                  "skin_id": skin_id, "rarity": r})
        is_st = (_field(lines, s, e, 'quality') == "9"
                 and _attr(lines, s, e, '80') is not None)
        cost = r * 10
        st_txt = "暗金 → 转普通" if is_st else "普通 → 转暗金"
        label = f"#{inv_id}  {name}  {st_txt}  [{cost}金币]"
        items.append({"inv_id": inv_id, "rarity": r, "cost": cost,
                      "is_st": is_st, "label": label, "start": s, "end": e})
    return items


def apply_convert(inv_id):
    """对指定枪/刀在 普通↔暗金 之间转换（价格 = 稀有度×10 金币）。
    普通→暗金：quality 4→9，attributes 增加 80(击杀数)/81(总击杀)；
    暗金→普通：quality 9→4，移除 80/81。
    返回 (状态文本, 花费, 剩余金币)。"""
    lines = _read_inventory_lines()
    item_starts = [i for i, line in enumerate(lines)
                   if re.match(r'^\t"\d+"\s*$', line)]
    target = None
    for start in item_starts:
        s, e = get_block_range(lines, start)
        if _field(lines, s, e, 'inventory') == str(inv_id):
            target = (s, e)
            break
    if target is None:
        raise ValueError(f"找不到物品 #{inv_id}")
    s, e = target
    try:
        r = int(_field(lines, s, e, 'rarity'))
    except (TypeError, ValueError):
        r = 1
    cost = r * 10
    data = load_save()
    if data["coin"] < cost:
        raise ValueError(f"金币不足！需要 {cost}，当前 {data['coin']}")
    # 1. 先改 quality（行号不变化）
    quality = _field(lines, s, e, 'quality')
    if quality == "9":
        new_state = "普通"
        for j in range(s, e + 1):
            m = re.match(r'^(\s*)"quality"\s+"9"\s*$', lines[j])
            if m:
                lines[j] = f'{m.group(1)}"quality"\t\t"4"\n'
                break
        # 2. 暗金→普通：移除 attributes 内的 80/81 行
        for j in range(s, e + 1):
            m = re.match(r'^(\s*)"(80|81)"\s+"[\d.]+"\s*$', lines[j])
            if m:
                lines[j] = None
        lines = [l for l in lines if l is not None]
    else:
        new_state = "暗金"
        for j in range(s, e + 1):
            m = re.match(r'^(\s*)"quality"\s+"\d+"\s*$', lines[j])
            if m:
                lines[j] = f'{m.group(1)}"quality"\t\t"9"\n'
                break
        # 2. 普通→暗金：在 "8" 属性行后插入 80/81（含 8 行重写，行号偏移发生在 attributes 内，无影响）
        inserted = False
        for j in range(s, e + 1):
            m = re.match(r'^(\s*)"8"\s+"([\d.]+)"\s*$', lines[j])
            if m:
                indent = m.group(1)
                lines[j] = (f'{indent}"8"\t\t"{m.group(2)}"\n'
                            f'{indent}"80"\t\t"0"\n'
                            f'{indent}"81"\t\t"0"\n')
                inserted = True
                break
        if not inserted:
            raise ValueError(f"物品 #{inv_id} 缺少磨损属性")
    with open(INV_PATH, 'w', encoding='utf-8') as f:
        f.writelines(lines)
    data["coin"] -= cost
    save_data(data)
    return new_state, cost, data["coin"]


# ═══════════════════════════════════════════════
#  删除缓存系统（贴图错误修复）
# ═══════════════════════════════════════════════

def clear_cache():
    """清除 econ/weapons/cached 缓存目录，修复贴图错误。"""
    if not os.path.exists(CACHE_DIR):
        return "缓存目录不存在"
    count = 0
    for fname in os.listdir(CACHE_DIR):
        fpath = os.path.join(CACHE_DIR, fname)
        try:
            if os.path.isfile(fpath):
                os.remove(fpath)
                count += 1
            elif os.path.isdir(fpath):
                shutil.rmtree(fpath)
                count += 1
        except Exception:
            pass
    return f"已清除 {count} 个缓存文件"


# ═══════════════════════════════════════════════
#  def_index / id → 物品名称反查
# ═══════════════════════════════════════════════

def _resolve_plain_name(did):
    """反查普通物品（Case 类）def_index 的名称。"""
    for sub, content in csgo_item.get("Case", {}).items():
        if not isinstance(content, dict):
            continue
        for name, val in content.items():
            if isinstance(val, list):
                # Key Case: [箱def, 钥匙def]
                if val[0] == did:
                    return f"{name} [箱]"
                if len(val) > 1 and val[1] == did:
                    return f"{name} [钥匙]"
            elif val == did:
                return f"{name} ({sub})"
    return f"物品 def={did}"


def resolve_item_name(item):
    """把掉落数据解析为可读物品名。"""
    kind = item.get("kind")
    try:
        if kind == "weapon":
            did = item["def_index"]
            skin = item["skin_id"]
            # 确定武器名（weapon_id / Knife_id / glove_id）
            wname = None
            category = None
            for cat, table in (("Weapon", weapon_id), ("Knife", Knife_id),
                               ("Glove", glove_id)):
                for n, v in table.items():
                    if v == did:
                        wname, category = n, cat
                        break
                if wname:
                    break
            if wname is None:
                wname, category = f"def{did}", "Weapon"
            # 反查皮肤名
            sname = str(skin)
            skins = csgo_item.get(category, {}).get(wname, {})
            for sn, val in skins.items():
                val0 = val[0] if isinstance(val, tuple) else val
                if val0 == skin:
                    sname = sn
                    break
            # 刀/手套型号统一转中文（仓库/结算/汰换明细/出售列表共用同一套译名）
            tier = wear_tier_name(item.get("wear"))
            name_str = f"{wname} | {sname} (r{item.get('rarity')})"
            if tier:
                name_str += f" [{tier}]"
            return _translate_knife_label(name_str)
        elif kind == "music":
            mid = item["music_id"]
            mname = next((n for n, v in csgo_item["Music Kit"].items()
                          if v == mid), f"id{mid}")
            return f"音乐盒 | {mname}"
        elif kind == "agent":
            did = item["def_index"]
            aname = next((n for n, v in csgo_item["Agent"].items()
                          if v == did), f"def{did}")
            return f"探员 | {aname}"
        else:  # plain（箱/包/胶囊/徽章/补丁/钥匙）
            return _resolve_plain_name(item["def_index"])
    except Exception:
        return f"未知(def={item.get('def_index')})"


# ═══════════════════════════════════════════════
#  游戏日志自动监测（配合 -condebug）
# ═══════════════════════════════════════════════

def _csgo_process_running():
    """检测 csgo.exe 是否在运行。检测失败返回 None（未知状态，调用方应跳过本轮）。"""
    try:
        out = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq csgo.exe", "/NH"],
            capture_output=True, text=True, timeout=5).stdout
        return "csgo.exe" in out
    except Exception:
        return None


def _csgo_process_pids():
    """返回当前 csgo.exe 的 PID 集合（拿不到返回空集合）。"""
    pids = set()
    try:
        out = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq csgo.exe", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, timeout=5).stdout
        for line in out.splitlines():
            parts = [p.strip().strip('"') for p in line.split('","')]
            if len(parts) >= 2 and parts[0].lower() == "csgo.exe":
                try:
                    pids.add(int(parts[1]))
                except ValueError:
                    pass
    except Exception:
        pass
    return pids


def clear_console_log():
    """清空游戏日志文件。返回信息。"""
    try:
        with open(CONSOLE_LOG, 'w', encoding='utf-8') as f:
            f.write('')
        return "日志已清空"
    except OSError:
        return "日志清空失败（文件可能被占用）"


class LogWatcher(threading.Thread):
    """后台线程：实时监测 console.log 新增内容。
    追踪玩家队伍切换，检测比赛结束(Game Over)并解析比分，自动判断输赢后回调。
    另检测游戏进程消失（闪退）：比赛进行中 csgo.exe 突然退出时，
    按闪退前一刻的比分（最近一条 MatchStatus 比分行）提前结算。
    还检测断线/进服失败：回调 on_disconnect 交给界面层自动重连（比分/击杀续算不丢）。
    carry: 断线续算信息 {"ct","t","kills","deaths","sessions"}，
           表示断线/闪退前已经打出的比分与击杀（重开新服务器后累计进本局结算）。"""

    def __init__(self, log_path, on_match_end, on_crash=None, on_disconnect=None,
                 carry=None, poll_interval=LOG_POLL_INTERVAL):
        super().__init__(daemon=True)
        self.log_path = log_path
        self.on_match_end = on_match_end
        self.on_crash = on_crash   # 闪退提前结算回调（可选）
        self.on_disconnect = on_disconnect  # 断线/进服失败回调（可选，用于自动重连）
        self.carry = self._norm_carry(carry)  # 断线前的比分/击杀/死亡（续算）
        self.poll_interval = poll_interval
        self.dz_mode = False      # 头号特训：无回合比分，阵亡=输、吃鸡=赢
        self.on_dz_enter = None   # 头号特训：玩家进图回调（用于发 mp_warmup_end 开赛）
        self.mode_hint = None     # 当前模式中文名（飞人/回防走休闲底盘，Game Over 行都是 casual，靠它区分）
        self._offset = 0          # 已读行数偏移
        self._stop = False
        self.player_team = None   # 当前玩家队伍: "CT" / "TERRORIST"
        self.bot_kills_by_weapon = {}  # 本局玩家击杀 bot 数，按武器 def_index 分组（StatTrak 人机计数）
        self.player_deaths = 0    # 本局玩家阵亡次数（用于结算 KD / 段位分）
        self.last_score = None    # 最近一次比分 (ct, t)
        self.rounds_played = 0    # 最近一次比分对应的已打回合数
        self.last_score_time = 0.0  # 最近一次比分的实际发生时间（epoch 秒）
        self._game_running = None # 上次检测的游戏进程状态（None=未知）
        self._crash_triggered = False  # 闪退结算是否已触发（防重复）
        self._disconnect_triggered = False  # 断线重连是否已触发（防重复）
        self.round_events = []   # 本局回合级高光 [{"code","round"}]
        self._round_weapons = []  # 当前回合内玩家击杀 bot 的原始武器名
        self._round_kills = 0     # 当前回合内玩家击杀 bot 数
        self._round_last = (0, 0)  # 上一回合比分（用于判定本回合谁赢）
        self._round_played_last = 0  # 上一回合 RoundsPlayed
        self._dz_entered = False  # 头号特训：是否已检测到玩家进图
        self._dz_ended = False    # 头号特训：结局是否已触发（防重复）
        self._arms_race_won = False  # 军备竞赛：玩家是否用金刀(knifegg)击杀赢得本局
        self._dm_kills = {}          # 死亡竞赛：所有参与者击杀数（key=steamid或bot名），用于判最高分
        self._init_offset()

    @staticmethod
    def _norm_carry(carry):
        """规整 carry 结构，避免缺字段。"""
        c = {"ct": 0, "t": 0, "kills": {}, "deaths": 0, "sessions": 0, "my_team": None}
        if isinstance(carry, dict):
            c["ct"] = int(carry.get("ct", 0) or 0)
            c["t"] = int(carry.get("t", 0) or 0)
            k = carry.get("kills")
            c["kills"] = {int(w): int(n) for w, n in k.items()} if isinstance(k, dict) else {}
            c["deaths"] = int(carry.get("deaths", 0) or 0)
            c["sessions"] = int(carry.get("sessions", 0) or 0)
            c["my_team"] = carry.get("my_team")
        return c

    def carry_info(self):
        """有续算内容时返回 carry 副本，否则 None（供结算明细展示）。"""
        return dict(self.carry) if self.carry.get("sessions") else None

    def snapshot_stats(self):
        """本次会话已统计到的比分/击杀/死亡（不含 carry，界面层负责与 carry 累加）。"""
        ct, t = self.last_score if self.last_score else (0, 0)
        return {"ct": ct, "t": t,
                "kills": dict(self.bot_kills_by_weapon),
                "deaths": self.player_deaths,
                "my_team": self.player_team}

    def _add_round_event(self, code, no):
        if not any(e.get("code") == code and e.get("round") == no
                   for e in self.round_events):
            self.round_events.append({"code": code, "round": no})
            log_watch(f"回合高光: {MARK_META[code][0]}（第 {no} 回合）")

    def _eval_round(self, ct, t, rounds_played):
        if rounds_played <= self._round_played_last:
            return
        ct_won = ct - self._round_last[0] > 0
        t_won = t - self._round_last[1] > 0
        player_won = ((self.player_team == "CT" and ct_won)
                      or (self.player_team == "TERRORIST" and t_won))
        if self._round_kills >= 5:
            self._add_round_event("ACE", rounds_played)
        if player_won:
            if any(_is_knife_weapon(w) for w in self._round_weapons):
                self._add_round_event("KNIFE_WIN", rounds_played)
            elif any(w in ROUND_GRENADE_WEAPONS for w in self._round_weapons):
                self._add_round_event("NADE_WIN", rounds_played)
        self._round_last = (ct, t)
        self._round_played_last = rounds_played
        self._round_weapons = []
        self._round_kills = 0

    def _merged_stats(self):
        """断线前的 carry + 本次已统计：本局最终比分/击杀/死亡。"""
        cc, tc = self.carry.get("ct", 0), self.carry.get("t", 0)
        kills = dict(self.carry.get("kills") or {})
        for wdef, n in self.bot_kills_by_weapon.items():
            kills[wdef] = kills.get(wdef, 0) + n
        deaths = self.player_deaths + int(self.carry.get("deaths", 0) or 0)
        return {"carry_ct": cc, "carry_t": tc, "kills": kills, "deaths": deaths,
                "carry": self.carry_info()}

    @staticmethod
    def _is_join_failure(line):
        """是否为"进服重试失败"（此时可能一次都没进过服，也必须重连）。"""
        return "retries" in line.lower()

    def _init_offset(self):
        """初始化时处理历史内容（追踪队伍），但只从最近一局开始结算。"""
        try:
            with open(self.log_path, 'r', encoding='utf-8', errors='ignore') as f:
                lines = f.readlines()
        except OSError:
            return
        self._offset = len(lines)
        # 回溯处理历史中的队伍切换和最近一场 Game Over，恢复玩家当前队伍
        # 只记录最后一次有效切换
        for line in lines:
            m = TEAM_SWITCH_PATTERN.search(line)
            if m:
                self.player_team = m.group(3)
        # 注意：不结算历史比赛，只定位队伍

    def stop(self):
        self._stop = True

    def reset_offset(self):
        """清除日志后重置偏移和队伍状态。"""
        self._offset = 0
        self.player_team = None

    def reset_match(self):
        """新对局开始（建房/清日志）时重置比分与击杀状态，防止上一场残留误触发闪退结算。
        注意：不影响 carry（断线续算的比分/击杀/死亡要保持到本局结算）。"""
        self.last_score = None
        self.rounds_played = 0
        self.last_score_time = 0.0
        self.bot_kills_by_weapon = {}
        self.player_deaths = 0
        self.player_team = None
        self._game_running = None
        self._crash_triggered = False
        self._disconnect_triggered = False
        self.round_events = []
        self._round_weapons = []
        self._round_kills = 0
        self._round_last = (0, 0)
        self._round_played_last = 0
        self._dz_entered = False  # 头号特训：是否已检测到玩家进图
        self._dz_ended = False    # 头号特训：结局是否已触发（防重复）
        self._arms_race_won = False  # 军备竞赛：玩家是否用金刀(knifegg)击杀赢得本局
        self._dm_kills = {}       # 死亡竞赛：清空上局所有参与者击杀数
        self._stop = False

    def run(self):
        while not self._stop:
            try:
                self._check_new_lines()
            except OSError:
                # 日志文件可能暂时被占用或不存在，跳过本轮
                pass
            if not self._stop:
                self._check_game_crash()
            time.sleep(self.poll_interval)

    def _check_new_lines(self):
        try:
            with open(self.log_path, 'r', encoding='utf-8', errors='ignore') as f:
                lines = f.readlines()
        except OSError:
            return
        if len(lines) < self._offset:
            self._offset = 0      # 日志被重开的游戏进程重写（行数变少）：从头读
        if len(lines) <= self._offset:
            return
        start = self._offset
        dirty = False
        # 逐行处理，并只在「真的处理过」之后推进 _offset。
        # 早期版本是「先把 _offset 推到文件末尾、再遍历」，于是任何提前 return
        # （断线、闪退、比赛结束）都会把这一批剩下的行永久跳过 ——
        # 表现就是「断线/闪退后那一段的击杀与比分凭空消失」「击杀数偏少」。
        for i in range(len(lines) - start):
            line = lines[start + i]
            if self._stop:
                self._offset = start + i      # 未处理的行留给下一次
                break
            # 断线/进服失败：回调界面层自动重连（比分与击杀续算，不再直接结算）
            if self.on_disconnect is not None and not self._disconnect_triggered \
                    and RECONNECT_PATTERN.search(line):
                # 未开局（既没有比分也没判过队伍）时，只有"进服重试失败"才需要救
                if (self._is_join_failure(line) or self.last_score is not None
                        or self.player_team is not None):
                    self._disconnect_triggered = True
                    self._flush_state()      # 先落盘，再回调，确保此刻进度不丢
                    self.on_disconnect(self.snapshot_stats())
                    self._stop = True
                    # 跳过断线行本身：否则新监测线程会重复命中同一行、反复触发重连
                    self._offset = start + i + 1
                    break
            self._offset = start + i + 1      # 这一行已处理
            # ─── 头号特训：进图 / 结局检测（无回合比分，阵亡=输、吃鸡=赢） ───
            if self.dz_mode:
                if not self._dz_entered and DZ_ENTER_PATTERN.search(line):
                    self._dz_entered = True
                    log_watch("头号特训：玩家已进图，通知开赛（mp_warmup_end）")
                    if self.on_dz_enter is not None:
                        self.on_dz_enter()
                    continue
                if not self._dz_ended:
                    if DZ_WIN_PATTERN.search(line):
                        self._dz_ended = True
                        self._flush_state()
                        log_watch("头号特训：检测到吃鸡（Survival_Win），判胜")
                        self.on_match_end({
                            "mode": "头号特训", "win": True,
                            "ct": 0, "t": 1, "my_team": "TERRORIST",
                            "kills_by_weapon": dict(self.bot_kills_by_weapon),
                            "deaths": self.player_deaths,
                            "carry": self.carry_info(),
                            "round_events": list(self.round_events),
                        })
                        self._stop = True
                        break
            # 追踪玩家队伍切换
            m = TEAM_SWITCH_PATTERN.search(line)
            if m:
                self.player_team = m.group(3)
                continue
            # 统计玩家击杀 bot（StatTrak 人机计数）：攻击者是玩家、被杀者是 BOT，按武器 def_index 分组
            m = KILL_PATTERN.search(line)
            if m:
                # 死亡竞赛：统计所有参与者击杀数（用于判最高分）
                killer_id = m.group(2) if m.group(2) != "BOT" else m.group(1)
                self._dm_kills[killer_id] = self._dm_kills.get(killer_id, 0) + 1
                # 军备竞赛胜利：玩家用金刀(knifegg)击杀即获胜
                if m.group(2) == PLAYER_STEAMID and m.group(7) == "knifegg":
                    self._arms_race_won = True
                    log_watch("军备竞赛：玩家用金刀击杀，标记本局获胜")
                # 玩家击杀 bot（StatTrak 人机计数）：攻击者是玩家、被杀者是 BOT
                if m.group(2) == PLAYER_STEAMID and m.group(5) == "BOT":
                    raw_weapon = m.group(7)
                    self._round_weapons.append(raw_weapon)
                    self._round_kills += 1
                    wdef = LOG_WEAPON_DEF.get(raw_weapon)
                    if wdef is not None:
                        self.bot_kills_by_weapon[wdef] = self.bot_kills_by_weapon.get(wdef, 0) + 1
                        dirty = True
                        log_watch(f"击杀 +1 [{m.group(7)} → def {wdef}] "
                                  f"本局累计 {sum(self.bot_kills_by_weapon.values())} 杀")
                    else:
                        log_watch(f"击杀武器未识别，已跳过计数: weapon={m.group(7)!r} "
                                  f"（该枪的暗金计数不会增加）")
                # 玩家阵亡：被杀者是玩家本人（用于 KD / 段位分结算）
                if m.group(5) == PLAYER_STEAMID:
                    self.player_deaths += 1
                    dirty = True
                    log_watch(f"玩家阵亡 +1（本局累计 {self.player_deaths}）")
                    # 头号特训：阵亡即出局，本局结束（判负）
                    if self.dz_mode and not self._dz_ended:
                        self._dz_ended = True
                        self._flush_state()
                        log_watch("头号特训：玩家阵亡，本局结束（判负）")
                        self.on_match_end({
                            "mode": "头号特训", "win": False,
                            "ct": 1, "t": 0, "my_team": "TERRORIST",
                            "kills_by_weapon": dict(self.bot_kills_by_weapon),
                            "deaths": self.player_deaths,
                            "carry": self.carry_info(),
                            "round_events": list(self.round_events),
                        })
                        self._stop = True
                        break
                continue
            # 解析每回合结束的比分行（带时间戳），记录"闪退前一刻比分"
            m = SCORE_PATTERN.search(line)
            if m:
                try:
                    dt = datetime.datetime(
                        int(m.group(3)), int(m.group(1)), int(m.group(2)),
                        int(m.group(4)), int(m.group(5)), int(m.group(6)))
                    ts = dt.timestamp()
                except (ValueError, OverflowError):
                    ts = time.time()  # 时间戳异常时保守用当前时间
                self.last_score = (int(m.group(7)), int(m.group(8)))
                self.rounds_played = int(m.group(9))
                self.last_score_time = ts
                self._eval_round(self.last_score[0], self.last_score[1],
                                 self.rounds_played)
                dirty = True
                log_watch(f"比分更新 CT {m.group(7)} : T {m.group(8)}，RoundsPlayed {m.group(9)}")
                continue
            # 检测比赛结束 Game Over 行，解析模式 + 比分
            m = GAME_OVER_PATTERN.search(line)
            if m:
                mode_log = m.group(1).lower()
                ct_score, t_score = int(m.group(2)), int(m.group(3))
                mode = MODE_MAP.get(mode_log, "匹配")
                if self.mode_hint and (mode_log == "skirmish" or mode_log not in MODE_MAP
                                       or self.mode_hint in ("回防", "跳狙飞人")):
                    mode = self.mode_hint
                # 续算：把断线/闪退前已经打出的比分、击杀、死亡累计进本局
                mg = self._merged_stats()
                self._flush_state()      # 结算前先落盘，结算途中异常退出也不丢
                ct_total = ct_score + mg["carry_ct"]
                t_total = t_score + mg["carry_t"]
                # 判断玩家所在队伍及胜负
                win = None
                if mode == "军备竞赛":
                    # 军备竞赛无团队比分（Game Over 恒为 0:0），靠金刀击杀判定胜负。
                    # 用玩家本局击杀数作为我方得分，让经验/段位分计算有意义：
                    # 胜利=金刀击杀者先到终点，失败=其他人先到终点。
                    win = self._arms_race_won
                    player_kills = sum(mg["kills"].values())
                    if self.player_team == "CT":
                        ct_total = player_kills if win else 0
                        t_total = 0 if win else 1
                    elif self.player_team == "TERRORIST":
                        t_total = player_kills if win else 0
                        ct_total = 0 if win else 1
                    else:
                        ct_total = player_kills if win else 0
                        t_total = 0 if win else 1
                    log_watch(f"军备竞赛：金刀击杀={self._arms_race_won}，"
                              f"击杀数={player_kills}，判定{'胜' if win else '负'}")
                elif mode == "死亡竞技":
                    # 死亡竞赛无团队比分（Game Over 恒为 0:0），个人击杀数最高者获胜。
                    # 用玩家本局击杀数作为我方得分：胜=最高分，败=低于某人。
                    # 伪比分必须放进玩家实际所在阵营（FFA 下玩家随机分到 CT/T），
                    # 否则结算按队伍取分时会把自己的击杀当成对方分数而误判负。
                    player_kills = self._dm_kills.get(PLAYER_STEAMID, 0)
                    max_other = max((v for k, v in self._dm_kills.items() if k != PLAYER_STEAMID), default=0)
                    win = player_kills >= max_other and player_kills > 0
                    if self.player_team == "TERRORIST":
                        t_total = player_kills if win else 0
                        ct_total = 0 if win else 1
                    else:
                        ct_total = player_kills if win else 0
                        t_total = 0 if win else 1
                    log_watch(f"死亡竞赛：玩家击杀={player_kills}，最高他人={max_other}，"
                              f"队伍={self.player_team}，判定{'胜' if win else '负'}")
                elif self.player_team in ("CT", "TERRORIST"):
                    my_score = ct_total if self.player_team == "CT" else t_total
                    opp_score = t_total if self.player_team == "CT" else ct_total
                    win = my_score > opp_score
                # 回调传递结果
                self.on_match_end({
                    "mode": mode,
                    "win": win,
                    "ct": ct_total,
                    "t": t_total,
                    "my_team": self.player_team,
                    "kills_by_weapon": mg["kills"],
                    "deaths": mg["deaths"],
                    "carry": mg["carry"],
                    "round_events": list(self.round_events),
                })
                # 触发后暂停，避免同一场重复结算
                self._stop = True
                break

        # 有变化就把「本局进度」落盘：闪退/程序被强杀也能恢复比分与击杀
        if dirty:
            self._flush_state()

    def _flush_state(self):
        """把本局已统计的比分/击杀/死亡写成快照文件（供闪退后恢复）。"""
        ct, t = self.last_score if self.last_score else (0, 0)
        payload = {
            "ct": int(ct), "t": int(t),
            "kills": {int(w): int(n) for w, n in self.bot_kills_by_weapon.items()},
            "deaths": int(self.player_deaths),
            "my_team": self.player_team,
            "rounds_played": int(self.rounds_played),
            "saved_at": datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        }
        save_session_state(payload)
        log_watch(f"进度已落盘: CT {ct}:T {t}，击杀 {sum(payload['kills'].values())}，"
                  f"阵亡 {payload['deaths']}，队伍 {self.player_team or '未知'}")

    def _check_game_crash(self):
        """检测游戏闪退：csgo.exe 进程从运行变为消失，且比赛进行过、
        比分新鲜（5 分钟内更新过），则按闪退前一刻比分提前结算。"""
        if self._crash_triggered or self.on_crash is None:
            return
        running = _csgo_process_running()
        if running is None:
            return  # 检测失败，跳过本轮
        was = self._game_running
        self._game_running = running
        if was is True and running is False:
            log_watch(f"检测到游戏进程消失（比分 {self.last_score}，"
                      f"RoundsPlayed {self.rounds_played}）")
            # 进程消失：仅当比赛已开打（至少打完1回合）且比分是最近 5 分钟内更新的才结算
            if (self.last_score is not None and self.rounds_played >= 1
                    and time.time() - self.last_score_time <= CRASH_SCORE_WINDOW):
                self._crash_triggered = True
                ct, t = self.last_score
                log_watch(f"判定为闪退，按最后一刻比分结算 CT {ct}:T {t}，"
                          f"击杀 {sum(self.bot_kills_by_weapon.values())}")
                # 只回报"本次会话"的统计；断线前部分由界面层用 carry 累加，避免重复计算
                self.on_crash({
                    "ct": ct,
                    "t": t,
                    "my_team": self.player_team,
                    "kills_by_weapon": dict(self.bot_kills_by_weapon),
                    "deaths": self.player_deaths,
                })
                # 触发后暂停，等待结算完成重启监测
                self._stop = True
            else:
                log_watch("进程消失但不足以判定闪退（无比分 / 回合数不足 / 比分过旧），忽略")


# ═══════════════════════════════════════════════
#  Tkinter 主界面
# ═══════════════════════════════════════════════

class CSGOGameApp:
    def __init__(self):
        init_run_log()               # 开一份本次运行的日志（logs\run_*.log）
        _ensure_inventory()          # 确保 inventory.txt 存在（分享即开即用）
        self.data = load_save()      # 加载到内存（不自动写盘，进度仅在手动保存时落盘）
        log("存档载入: " + json.dumps(self.data, ensure_ascii=False))

        self.root = tk.Tk()
        self.root.title("CSGO 结算系统")
        self.root.geometry("1120x880")
        self.root.configure(bg="#1a1a2e")
        self.root.minsize(1040, 820)
        self.root.resizable(False, False)

        self.style = ttk.Style()
        self.style.theme_use('clam')
        self.style.configure('TButton', font=('Microsoft YaHei', 11))
        self.style.configure('TLabel', font=('Microsoft YaHei', 11),
                             background="#1a1a2e", foreground="white")

        self._build_ui()
        self._center_window()

        # 启动游戏日志自动监测
        self._settling = False
        self._fin_state = "idle"
        self._fin_n = 0
        self._fin_manual = False
        self._fin_busy = False
        mi = load_save().get("map_info")
        if mi and mi.get("map") in MAP_POOL and isinstance(mi.get("bonus"), int):
            self.current_map = mi["map"]
            self.map_bonus = mi["bonus"]
        else:
            self.current_map = None
            self.map_bonus = 0
        # ─── 断线重连 / 续算状态 ───
        self._carry = None            # 断线前已打出的比分/击杀/死亡（续算进本局）
        self.recover_attempts = 0     # 本局自动重连已尝试次数
        self._recovering = False      # 正在自动重连（防重入）
        self._session_active = False  # 有一局正在打（断线才需要救）
        self.last_map_file = None     # 最近一次建房的地图文件（断线后重开同一张）
        self.last_map_name = None
        self.last_mode_cfg = None     # 最近一次建房的模式 (game_type, game_mode, extra_cfg)
        self._dz_active = False       # 当前对局是否为头号特训（无比分，阵亡/吃鸡即结束）
        self.watcher = LogWatcher(CONSOLE_LOG, self.on_auto_match_end,
                                  on_crash=self.on_auto_crash,
                                  on_disconnect=self.on_auto_disconnect)
        self.watcher.start()

        # ─── 上次运行残留的对局进度（闪退/被强杀导致没能结算） ───
        self._recover_orphan_session()

    def _recover_orphan_session(self):
        """启动时检查上次是否留下未结算的对局进度；有就装进 carry，
        这样本局结算会自动把它累加进去，不会白打。

        快照里有两部分，都要算进来：
          · session_carry —— 之前已经折叠过的历史部分（断线/闪退累计）
          · 顶层 ct/t/kills/deaths —— 日志监测线程统计的那一段
        """
        st = load_session_state()
        if not st:
            return
        rounds = int(st.get("rounds_played", 0) or 0)
        prev = _norm_carry_dict(st.get("session_carry"))
        cur = _norm_carry_dict(st)
        kills = dict(prev["kills"])
        for w, n in cur["kills"].items():
            kills[w] = kills.get(w, 0) + n
        total = sum(kills.values())
        ct = prev["ct"] + cur["ct"]
        t = prev["t"] + cur["t"]
        deaths = prev["deaths"] + cur["deaths"]
        if rounds <= 0 and total <= 0 and not ct and not t:
            clear_session_state()
            return
        self._carry = {
            "ct": ct, "t": t, "kills": kills, "deaths": deaths,
            # 续算次数：沿用快照里记的，别在这里再加一次（否则每恢复一次就 +1）
            "sessions": max(1, prev["sessions"] + max(0, cur["sessions"])),
            "my_team": cur.get("my_team") or prev.get("my_team"),
        }
        save_app_carry(self._carry)     # 重写一份规整后的
        # 残留多久了？太旧就提醒一下 —— 否则几周前的残留会悄悄混进这一局的结算
        age_note = ""
        try:
            fmt = "%Y-%m-%d %H:%M:%S"
            saved = datetime.datetime.strptime(str(st.get("saved_at", "")), fmt)
            hours = (datetime.datetime.now() - saved).total_seconds() / 3600.0
            if hours >= 24:
                age_note = f"（注意：这是 {hours / 24:.0f} 天前的残留，如不想计入请删 session_state.json）"
        except (ValueError, TypeError):
            pass
        self.log_separator()
        self.log(f"♻️ 发现上次运行未结算的对局进度（保存于 {st.get('saved_at', '未知时间')}）："
                 f"CT {ct} : T {t}，击杀 {total}，阵亡 {deaths}，"
                 f"队伍 {self._carry['my_team'] or '未知'} {age_note}", "prize")
        self.log("   已并入本局结算，不会丢失。若不想计入，请手动删除 session_state.json", "cyan")
        log(f"恢复残留对局进度: {self._carry}{age_note}")

    def _center_window(self):
        self.root.update_idletasks()
        w = self.root.winfo_width()
        h = self.root.winfo_height()
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        self.root.geometry(f"+{(sw - w) // 2}+{(sh - h) // 2}")

    def _build_ui(self):
        main = tk.Frame(self.root, bg="#1a1a2e")
        main.pack(fill="both", expand=True, padx=20, pady=15)

        # 标题
        tk.Label(main, text="CSGO 结算系统",
                 font=("Microsoft YaHei", 20, "bold"),
                 fg="#FFD700", bg="#1a1a2e").pack(pady=(0, 12))

        self.wipe_btn = tk.Button(main, text="🗑️ 删除存档",
                                  font=("Microsoft YaHei", 9, "bold"),
                                  bg="#c0392b", fg="white", bd=0, padx=10, pady=4,
                                  cursor="hand2", activebackground="#e74c3c",
                                  command=self.on_wipe_save)
        self.wipe_btn.place(relx=1.0, rely=0.0, anchor="ne")

        # 玩家状态栏
        status = tk.Frame(main, bg="#0f3460", height=42)
        status.pack(fill="x", pady=(0, 12))
        status.pack_propagate(False)
        self.level_label = tk.Label(status, text="", font=("Microsoft YaHei", 12, "bold"),
                                    fg="#2ecc71", bg="#0f3460")
        self.level_label.pack(side="left", padx=20)
        self.xp_label = tk.Label(status, text="", font=("Microsoft YaHei", 12, "bold"),
                                 fg="#FFD93D", bg="#0f3460")
        self.xp_label.pack(side="left", padx=20)
        self.coin_label = tk.Label(status, text="", font=("Microsoft YaHei", 12, "bold"),
                                   fg="#FFD700", bg="#0f3460")
        self.coin_label.pack(side="left", padx=20)
        self.rank_label = tk.Label(status, text="", font=("Microsoft YaHei", 12, "bold"),
                                   fg="#e17055", bg="#0f3460")
        self.rank_label.pack(side="left", padx=20)
        self.streak_label = tk.Label(status, text="", font=("Microsoft YaHei", 12, "bold"),
                                     fg="#FF6B6B", bg="#0f3460")
        self.streak_label.pack(side="left", padx=20)
        self._refresh_status()

        # 内容区
        content = tk.Frame(main, bg="#1a1a2e")
        content.pack(fill="both", expand=True)

        def section_title(parent, text):
            bar = tk.Frame(parent, bg="#16213e")
            bar.pack(fill="x", padx=10, pady=(10, 3))
            tk.Label(bar, text=text, font=("Microsoft YaHei", 9, "bold"),
                     fg="#8fa3d6", bg="#16213e").pack(side="left")
            tk.Frame(bar, bg="#2a3358", height=1).pack(
                side="left", fill="x", expand=True, padx=(8, 0))
            return bar

        # ─── 左侧：对局区 ───
        left = tk.Frame(content, bg="#16213e", bd=1, relief="flat", width=340)
        left.pack(side="left", fill="y", padx=(0, 12))
        left.pack_propagate(False)

        tk.Label(left, text="对局", font=("Microsoft YaHei", 13, "bold"),
                 fg="#FFD700", bg="#16213e").pack(pady=(8, 0))

        # ① 匹配开局
        section_title(left, "① 匹配开局")
        mode_row = tk.Frame(left, bg="#16213e")
        mode_row.pack(fill="x", padx=10)
        tk.Label(mode_row, text="🎮 模式", font=("Microsoft YaHei", 10, "bold"),
                 fg="#FFD700", bg="#16213e").pack(side="left")
        cur_mode = self.data.get("match_mode") or MATCH_MODES[0]
        if cur_mode not in MATCH_MODES:
            cur_mode = MATCH_MODES[0]
        self.match_mode_var = tk.StringVar(value=cur_mode)
        self.match_mode_menu = tk.OptionMenu(mode_row, self.match_mode_var,
                                             *MATCH_MODES,
                                             command=self._on_match_mode_change)
        self.match_mode_menu.config(bg="#0f3460", fg="#FFD700",
                                    activebackground="#1c4e80", activeforeground="#FFD700",
                                    bd=0, highlightthickness=0,
                                    font=("Microsoft YaHei", 10, "bold"),
                                    padx=10, pady=2, cursor="hand2")
        self.match_mode_menu["menu"].config(bg="#0f3460", fg="#e0e0e0",
                                            activebackground="#1c4e80",
                                            activeforeground="#FFD700", bd=0)
        self.match_mode_menu.pack(side="left", padx=10)

        tk.Label(left, text="地图池（✔加入随机）",
                 font=("Microsoft YaHei", 9), fg="#aaa", bg="#16213e").pack(
            anchor="w", padx=10, pady=(6, 2))
        self.map_grid = tk.Frame(left, bg="#0f3460", bd=0, highlightthickness=1,
                                 highlightbackground="#1c4e80")
        self.map_grid.pack(fill="x", padx=8)
        self.map_sel_vars = {}
        self._rebuild_map_grid()

        self.match_btn = tk.Button(left, text="⚔ 匹 配",
                                   font=("Microsoft YaHei", 14, "bold"),
                                   bg="#e74c3c", fg="white", bd=0, padx=15, pady=8,
                                   cursor="hand2", command=self.on_matchmaking)
        self.match_btn.pack(fill="x", padx=8, pady=(8, 3))
        self.steam_btn = tk.Button(left, text="🚀 启动游戏（不开服）",
                                   font=("Microsoft YaHei", 10),
                                   bg="#3498db", fg="white", bd=0, padx=14, pady=4,
                                   cursor="hand2", command=self.launch_steam_game)
        self.steam_btn.pack(fill="x", padx=8, pady=(0, 2))

        # 待结算池
        section_title(left, "待结算池")
        pending_container = tk.Frame(left, bg="#16213e")
        pending_container.pack(fill="both", expand=True, padx=10, pady=(0, 4))
        pending_scroll = tk.Scrollbar(pending_container, orient="vertical")
        pending_scroll.pack(side="right", fill="y")
        self.pending_text = tk.Text(pending_container, font=("Microsoft YaHei", 9),
                                    bg="#0f3460", fg="#e0e0e0", bd=0, wrap="char",
                                    state="disabled", padx=8, pady=6,
                                    yscrollcommand=pending_scroll.set)
        self.pending_text.pack(side="left", fill="both", expand=True)
        pending_scroll.config(command=self.pending_text.yview)
        self.pending_text.tag_configure("title", foreground="#FFD700",
                                        font=("Microsoft YaHei", 10, "bold"))
        self.pending_text.tag_configure("count", foreground="#2ecc71",
                                        font=("Microsoft YaHei", 10, "bold"))
        self.pending_text.tag_configure("item", foreground="#e0e0e0",
                                        font=("Microsoft YaHei", 9))
        self.pending_text.tag_configure("empty", foreground="#888",
                                        font=("Microsoft YaHei", 9))

        # ② 手动结算（兜底）
        section_title(left, "② 手动结算（自动识别失败时用）")
        ms_row = tk.Frame(left, bg="#16213e")
        ms_row.pack(fill="x", padx=10)
        self.mode_var = tk.StringVar(value="匹配")
        mode_menu = tk.OptionMenu(ms_row, self.mode_var, *MATCH_MODES)
        mode_menu.config(bg="#0f3460", fg="#FFD700", font=("Microsoft YaHei", 9),
                         activebackground="#16213e", activeforeground="#FFD700",
                         highlightthickness=0, bd=0, cursor="hand2")
        mode_menu["menu"].config(bg="#0f3460", fg="#e0e0e0", font=("Microsoft YaHei", 9),
                                 activebackground="#FFD700", activeforeground="#0f3460")
        mode_menu.pack(side="left", padx=(0, 8))
        self.win_var = tk.StringVar(value="赢")
        for w in ["赢", "输"]:
            tk.Radiobutton(ms_row, text=w, variable=self.win_var, value=w,
                           font=("Microsoft YaHei", 9), fg="white",
                           bg="#16213e", selectcolor="#16213e",
                           activebackground="#16213e", activeforeground="white"
                           ).pack(side="left", padx=6)
        self.settle_btn = tk.Button(left, text="🎯 结算本局",
                                    font=("Microsoft YaHei", 11, "bold"),
                                    bg="#2ecc71", fg="white", bd=0, padx=20, pady=5,
                                    cursor="hand2", command=self.on_settle)
        self.settle_btn.pack(fill="x", padx=10, pady=(4, 10))

        # ─── 右侧：功能区（按类别分组） ───
        right = tk.Frame(content, bg="#16213e", bd=1, relief="flat", width=220)
        right.pack(side="right", fill="y", padx=(12, 0))
        right.pack_propagate(False)

        tk.Label(right, text="功能", font=("Microsoft YaHei", 13, "bold"),
                 fg="#FFD700", bg="#16213e").pack(pady=(8, 0))

        def func_btn(text, bg, cmd):
            b = tk.Button(right, text=text, font=("Microsoft YaHei", 10, "bold"),
                          bg=bg, fg="white", bd=0, pady=6,
                          cursor="hand2", command=cmd,
                          activebackground=bg)
            b.pack(fill="x", padx=15, pady=3)
            return b

        section_title(right, "库存")
        self.refresh_btn = func_btn("🔄 刷新库存", "#16a085", self.on_refresh)
        self.tradeup_btn = func_btn("🔁 汰换合同", "#8e44ad", self.on_tradeup)
        self.marks_btn = func_btn("🏅 对局印记", "#b8860b", self.on_marks)

        section_title(right, "存档")
        save_row = tk.Frame(right, bg="#16213e")
        save_row.pack(fill="x", padx=15, pady=3)
        self.save_btn = tk.Button(save_row, text="💾 保存",
                                  font=("Microsoft YaHei", 10, "bold"),
                                  bg="#d68910", fg="white", bd=0, padx=8, pady=6,
                                  cursor="hand2", command=self.on_save_manual)
        self.save_btn.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.load_btn = tk.Button(save_row, text="📂 读取",
                                  font=("Microsoft YaHei", 10, "bold"),
                                  bg="#138d75", fg="white", bd=0, padx=8, pady=6,
                                  cursor="hand2", command=self.on_load_manual)
        self.load_btn.pack(side="left", fill="x", expand=True, padx=(4, 0))

        section_title(right, "每日活动")
        self.tasks_btn = func_btn("📋 任务", "#2471a3", self.on_tasks)
        self.checkin_btn = func_btn("📅 签到", "#1e8449", self.on_checkin)

        section_title(right, "数据记录")
        self.catalog_btn = func_btn("📖 图鉴", "#117a8b", self.on_catalog)
        self.stats_btn = func_btn("📊 统计", "#ca6f1e", self.on_stats)
        self.history_btn = func_btn("🗂️ 战绩", "#922b21", self.on_history)

        section_title(right, "系统")
        self.clear_log_btn = func_btn("📄 清除对局日志", "#34495e", self.on_clear_log)

        self.shop_btn = tk.Button(right, text="🛒 商 店",
                                  font=("Microsoft YaHei", 12, "bold"),
                                  bg="#f39c12", fg="white", bd=0, padx=15, pady=9,
                                  cursor="hand2", command=self.on_shop,
                                  activebackground="#f39c12")
        self.shop_btn.pack(fill="x", padx=15, pady=(12, 12))

        # ─── 中间：日志区 ───
        center = tk.Frame(content, bg="#1a1a2e")
        center.pack(side="left", fill="both", expand=True)

        tk.Label(center, text="运行日志", font=("Microsoft YaHei", 12, "bold"),
                 fg="#aaa", bg="#1a1a2e").pack(anchor="w", pady=(0, 6))

        log_container = tk.Frame(center, bg="#16213e", bd=1, relief="flat")
        log_container.pack(fill="both", expand=True)

        log_scroll = tk.Scrollbar(log_container, orient="vertical")
        log_scroll.pack(side="right", fill="y")
        hscroll = tk.Scrollbar(log_container, orient="horizontal")
        hscroll.pack(side="bottom", fill="x")

        self.log_text = tk.Text(log_container, font=("Consolas", 9),
                                bg="#16213e", fg="#00ff88", bd=0, wrap="none",
                                state="disabled", padx=8, pady=8,
                                yscrollcommand=log_scroll.set,
                                xscrollcommand=hscroll.set)
        self.log_text.pack(side="left", fill="both", expand=True)
        log_scroll.config(command=self.log_text.yview)
        hscroll.config(command=self.log_text.xview)
        self._init_log_tags()

        # ─── 日志下方：自动总结算状态栏（全宽，点按可手动触发） ───
        self.finalize_btn = tk.Button(
            center, text="💠 自动总结算 · 待结算池为空",
            font=("Microsoft YaHei", 12, "bold"),
            bg="#5d3a8f", fg="white", bd=0, pady=9,
            cursor="hand2", command=self.on_finalize,
            activebackground="#5d3a8f")
        self.finalize_btn.pack(fill="x", pady=(10, 0))

        self._start_auto_finalize_watcher()

    def _init_log_tags(self):
        self.log_text.tag_configure("prize", foreground="#FFD700",
                                    font=("Microsoft YaHei", 10, "bold"))
        self.log_text.tag_configure("separator", foreground="#666")
        self.log_text.tag_configure("red", foreground="#ff4757")
        self.log_text.tag_configure("cyan", foreground="#00d2ff")
        self.log_text.tag_configure("green", foreground="#2ecc71")

    def _refresh_status(self):
        self.data = load_save()
        cur_mode = self.data.get("match_mode") or MATCH_MODES[0]
        prog = self.data.get("mode_progress", {}).get(cur_mode, {"level": 0, "xp": 0, "win_streak": 0})
        mode_short = _MATCH_MODE_CN.get(cur_mode, cur_mode)
        self.level_label.config(text=f"[{mode_short}] 等级: {prog['level']}")
        self.xp_label.config(text=f"经验: {prog['xp']}/{XP_CAP}")
        self.coin_label.config(text=f"金币: {self.data['coin']}")
        rank_score = self.data.get("rank_score", 0)
        rank_name = rank_name_from_score(rank_score)[2]
        if rank_score >= RANK_MAX_SCORE:
            rank_text = f"段位: {rank_name} ({rank_score}分)"
        else:
            nxt = (rank_index_from_score(rank_score) + 1) * RANK_POINTS_PER_LEVEL
            rank_text = f"段位: {rank_name} ({rank_score}/{nxt}分)"
        self.rank_label.config(text=rank_text)
        ws = prog.get("win_streak", 0)
        if ws > 0:
            self.streak_label.config(text=f"🔥连胜: {ws} 局")
        else:
            self.streak_label.config(text="连胜: 0")
        self._refresh_pending()

    def _group_pending(self, pending):
        """按 (kind, key) 分组待结算掉落。返回 [(name, count), ...]。"""
        groups = {}
        for item in pending:
            kind = item.get("kind")
            if kind == "weapon":
                key = ("weapon", item["def_index"], item["skin_id"])
            elif kind == "music":
                key = ("music", item["music_id"])
            elif kind == "agent":
                key = ("agent", item["def_index"])
            else:  # plain
                key = ("plain", item["def_index"])
            name = resolve_item_name(item)
            groups.setdefault(key, [name, 0])
            groups[key][1] += 1
        return list(groups.values())

    def _refresh_pending(self):
        """刷新 pending 池子显示：相同物品合并显示数量。"""
        if not hasattr(self, 'pending_text'):
            return
        data = load_save()
        pending = data.get("pending_drops", [])
        self.pending_text.config(state="normal")
        self.pending_text.delete("1.0", "end")
        if not pending:
            self.pending_text.insert("end", "（暂无待结算物品）\n", "empty")
        else:
            groups = self._group_pending(pending)
            self.pending_text.insert(
                "end", f"共 {len(pending)} 件 · {len(groups)} 类\n\n", "title")
            for label, count in groups:
                self.pending_text.insert("end", f"  ×{count:<3} ", "count")
                self.pending_text.insert("end", f"{label}\n", "item")
        self.pending_text.config(state="disabled")

    def log(self, msg, tag=None):
        self.log_text.config(state="normal")
        if tag:
            self.log_text.insert("end", f"> {msg}\n", tag)
        else:
            self.log_text.insert("end", f"> {msg}\n")
        self.log_text.see("end")
        self.log_text.config(state="disabled")

    def log_separator(self):
        self.log_text.config(state="normal")
        self.log_text.insert("end", "─" * 40 + "\n", "separator")
        self.log_text.see("end")
        self.log_text.config(state="disabled")

    # ─── 刷新（自动排序重编号 + 读取） ───
    def on_refresh(self, auto=False):
        def task():
            try:
                reindex_inventory()          # 先排序重编号
                count, max_id = get_inventory_info()
                self.root.after(0, lambda: self._refresh_done(count, max_id, auto))
            except Exception as e:
                self.root.after(0, lambda e=e: self._error("刷新失败", str(e)))
        threading.Thread(target=task, daemon=True).start()

    def _refresh_done(self, count, max_id, auto=False):
        self._refresh_status()
        cache_msg = clear_cache()
        ok, check_msg = check_inventory_sort()
        cur_mode = self.data.get("match_mode") or MATCH_MODES[0]
        prog = self.data.get("mode_progress", {}).get(cur_mode, {"level": 0, "xp": 0})
        self.log(f"已刷新：物品 {count} 个（最大编号 {max_id}），已排序重编号，等级 {prog['level']}，"
                 f"经验 {prog['xp']}/{XP_CAP}，金币 {self.data['coin']}", "cyan")
        self.log(f"排序检测：{check_msg}", "green" if ok else "red")
        self.log(f"缓存处理：{cache_msg}", "cyan")
        if not auto:
            messagebox.showinfo("刷新完成",
                                f"物品: {count} 个（最大编号 {max_id}）\n"
                                f"已自动排序重编号\n"
                                f"等级: {prog['level']}，经验: {prog['xp']}/{XP_CAP}\n"
                                f"金币: {self.data['coin']}\n"
                                f"排序检测: {check_msg}\n{cache_msg}")
    def _refresh_shop_pending(self):
        """商店抽奖页若还开着，刷新它的「待结算 N 件」提示。"""
        fn = getattr(self, "_shop_pending_refresh", None)
        if not callable(fn):
            return
        try:
            fn()
        except tk.TclError:
            self._shop_pending_refresh = None

    def on_finalize(self, parent=None):
        """手动点按：正常流程全自动，这里只做兜底。
        游戏在运行 → 提示退出后自动写；游戏已关 → 下一次轮询立即执行。"""
        data = load_save()
        pending = data.get("pending_drops", [])
        st_pending = data.get("pending_stattrak") or {}
        if not pending and not st_pending:
            messagebox.showinfo("自动总结算", "当前没有待结算的掉落/暗金击杀，先打一局吧。",
                                parent=parent)
            return
        running = _csgo_process_running()
        if running is True:
            messagebox.showinfo(
                "自动总结算",
                f"当前 {len(pending)} 件掉落待结算。\n\n"
                "游戏退出后会自动写入库存，无需手动操作，请直接退出游戏。",
                parent=parent)
            return
        if running is None:
            if not messagebox.askyesno(
                    "自动总结算",
                    "无法确认 CSGO 是否正在运行。\n\n"
                    "若游戏仍在运行，写入的改动会在游戏退出时被覆盖。\n"
                    "仍要立即结算吗？", parent=parent):
                return
        self._fin_manual = True
        self._fin_state = "fire"
        self._fin_n = len(pending)

    def _tick_finalize(self):
        """主线程每秒轮询一次检测线程的结论，该写库存时直接在主线程写入
        （写盘实测为毫秒级，不卡界面；也避免跨线程调度 Tk 失败）。"""
        try:
            if not getattr(self, "_fin_busy", False):
                st = self._fin_state
                if st == "fire":
                    self._fin_busy = True
                    manual = bool(self._fin_manual)
                    self._set_finalize_status("working", self._fin_n)
                    self.root.update_idletasks()
                    try:
                        self._do_finalize_write(manual)
                    finally:
                        self._fin_busy = False
                        self._fin_state = "idle"
                        self._fin_manual = False
                elif st == "wait":
                    self._set_finalize_status("waiting", self._fin_n)
                elif st == "idle":
                    self._set_finalize_status("idle")
        except Exception as e:
            self._fin_busy = False
            log(f"自动总结算执行失败，下轮自动重试: {e}")
            self._set_finalize_status("error")
        self.root.after(1000, self._tick_finalize)

    def _do_finalize_write(self, manual):
        data = load_save()
        pending = data.get("pending_drops", [])
        st_pending = data.get("pending_stattrak") or {}
        if not pending and not st_pending:
            return
        items = [drop_display(it) for it in pending]
        total, added = finalize_settlement()
        count, max_id = get_inventory_info()
        cache_msg = clear_cache()
        self.log_separator()
        src = "手动总结算" if manual else "🤖 自动总结算"
        self.log(f"{src}完成：新增 {added} 件掉落，inventory 共 {count} 件（编号 1~{total}），已刷新", "green")
        if added:
            self.log(f"其中 {added} 件已标记为「新物品」：下次进游戏客户端会弹出新物品提示", "prize")
        self.log(f"缓存处理：{cache_msg}", "cyan")
        self._refresh_status()
        self._refresh_shop_pending()
        self._set_finalize_status("done", added)
        if manual:
            rows = [("库存总数", f"{count} 件", f"编号 1~{total}")]
            if added:
                rows.append(("进游戏", f"{added} 件「新物品」提示", "确认后转为普通物品"))
            self._reveal(items, title="总结算完成", btn_text="✓ 知道了", auto_close=20000,
                         headline=f"新增 {added} 件掉落",
                         rows=rows,
                         note=cache_msg)

    def _set_finalize_status(self, state, n=0):
        """更新日志下方自动总结算状态栏。state: idle/waiting/working/done/error"""
        btn = getattr(self, "finalize_btn", None)
        if btn is None:
            return
        try:
            if state == "idle":
                btn.config(text="💠 自动总结算 · 待结算池为空", bg="#5d3a8f", fg="white")
            elif state == "waiting":
                btn.config(text=f"⏳ {n} 件待结算 · 游戏退出后自动写入", bg="#c98a15", fg="white")
            elif state == "working":
                btn.config(text="⏳ 正在自动写入库存…", bg="#c98a15", fg="white")
            elif state == "done":
                btn.config(text=f"✅ 自动结算完成（+{n} 件）", bg="#27ae60", fg="white")
            elif state == "error":
                btn.config(text="⚠️ 结算失败，将自动重试", bg="#c0392b", fg="white")
        except tk.TclError:
            pass

    def _start_auto_finalize_watcher(self):
        """启动两部分：
        · 检测线程：每 2 秒看 pending 与 csgo.exe 状态，把结论写进普通变量
          （游戏运行=等待；连续 2 轮确认已关闭约 4 秒宽限=执行，
           保证插件退出时的库存写盘已完成）；
        · 主线程轮询：每秒读取结论并执行写入。"""
        def loop():
            closed_rounds = 0
            while True:
                time.sleep(2)
                try:
                    if getattr(self, "_fin_busy", False):
                        continue
                    data = load_save()
                    pending = data.get("pending_drops", [])
                    st_pending = data.get("pending_stattrak") or {}
                    if not pending and not st_pending:
                        closed_rounds = 0
                        if not getattr(self, "_fin_manual", False):
                            self._fin_state = "idle"
                        continue
                    if getattr(self, "_fin_manual", False):
                        self._fin_state = "fire"
                        self._fin_n = len(pending)
                        continue
                    running = _csgo_process_running()
                    if running is None:
                        continue
                    self._fin_n = len(pending)
                    if running:
                        closed_rounds = 0
                        self._fin_state = "wait"
                    else:
                        closed_rounds += 1
                        if closed_rounds >= 2:
                            closed_rounds = 0
                            self._fin_state = "fire"
                except Exception as e:
                    log(f"自动总结算检测异常: {e}")

        threading.Thread(target=loop, daemon=True).start()
        self.root.after(1000, self._tick_finalize)

    def on_save_manual(self):
        try:
            os.makedirs(BACKUP_DIR, exist_ok=True)
            shutil.copyfile(SAVE_PATH, os.path.join(BACKUP_DIR, 'save.json'))
            shutil.copyfile(INV_PATH, os.path.join(BACKUP_DIR, 'inventory.txt'))
            self.log("💾 已保存存档到 sava 文件夹", "green")
            messagebox.showinfo("保存", "已将 save.json 和 inventory.txt 复制到 sava 文件夹。")
        except Exception as e:
            self._error("保存失败", str(e))

    def on_load_manual(self):
        b_save = os.path.join(BACKUP_DIR, 'save.json')
        b_inv = os.path.join(BACKUP_DIR, 'inventory.txt')
        if not (os.path.exists(b_save) and os.path.exists(b_inv)):
            messagebox.showinfo("读取", "sava 文件夹中缺少存档文件，请先保存。")
            return
        if not self._confirm_game_closed("读取存档"):
            return
        try:
            shutil.copyfile(b_save, SAVE_PATH)
            shutil.copyfile(b_inv, INV_PATH)
            self.data = load_save()
            self._refresh_status()
            self.on_refresh(auto=True)
            self.log("📂 已从 sava 文件夹读取存档", "green")
            messagebox.showinfo("读取", "已将 sava 中的 save.json 和 inventory.txt 恢复。")
        except Exception as e:
            self._error("读取失败", str(e))

    def on_wipe_save(self):
        if not messagebox.askyesno(
                "删除存档",
                "将删除全部存档并清零：\n\n"
                "• 等级 / 经验 / 金币 / 段位 / 连胜\n"
                "• 任务 / 签到 / 图鉴 / 统计 / 战绩\n"
                "• 锁定 / 收藏 / 全部库存物品\n\n"
                "此操作不可恢复，确定继续？"):
            return
        if not messagebox.askyesno(
                "再次确认",
                "真的要全部清零吗？\n\n库存物品会一并清空，且无法找回。\n"
                "（sava 文件夹中的手动备份不会被删除）"):
            return
        if not self._confirm_game_closed("删除存档"):
            return
        try:
            save_data(default_save())
            with open(INV_PATH, 'w', encoding='utf-8') as f:
                f.write('"items"\n{\n}\n')
            self.data = load_save()
            self.current_map = None
            self.map_bonus = 0
            self.match_mode_var.set(MATCH_MODES[0])
            self._rebuild_map_grid()
            self._refresh_status()
            self._refresh_shop_pending()
            self.log("🗑️ 存档已全部清零", "red")
            messagebox.showinfo("删除存档", "全部数据已清零，一切从零开始。")
        except Exception as e:
            self._error("删除失败", str(e))

    # ─── 结算 ───
    def _mode_pool(self):
        return MODE_MAP_POOLS.get(self.match_mode_var.get(), MAP_POOL)

    def _rebuild_map_grid(self):
        for w in self.map_grid.winfo_children():
            w.destroy()
        saved = self.data.get("map_sel")
        if not isinstance(saved, dict):
            saved = {}
        selected = saved.get(self.match_mode_var.get())
        self.map_sel_vars = {}
        for i, name in enumerate(self._mode_pool()):
            v = tk.BooleanVar(value=(name in selected) if selected is not None else True)
            self.map_sel_vars[name] = v
            cb = tk.Checkbutton(self.map_grid, text=name, variable=v,
                                font=("Microsoft YaHei", 9), bg="#0f3460", fg="#e0e0e0",
                                selectcolor="#16213e", activebackground="#0f3460",
                                activeforeground="#FFD700", bd=0, anchor="w",
                                highlightthickness=0, cursor="hand2",
                                command=self._save_map_sel)
            cb.grid(row=i // 3, column=i % 3, sticky="w", padx=(8, 2), pady=0)

    def _on_match_mode_change(self, value):
        data = load_save()
        data["match_mode"] = value
        save_data(data)
        self.data = data
        self._rebuild_map_grid()

    def _save_map_sel(self):
        mode = self.match_mode_var.get()
        sel = [name for name in self._mode_pool() if self.map_sel_vars[name].get()]
        data = load_save()
        if not isinstance(data.get("map_sel"), dict):
            data["map_sel"] = {}
        data["map_sel"][mode] = sel
        save_data(data)
        self.data = data

    def on_matchmaking(self):
        mode = self.match_mode_var.get()
        pool = self._mode_pool()
        sel = [name for name in pool if self.map_sel_vars.get(name) and self.map_sel_vars[name].get()]
        if not sel:
            messagebox.showinfo("匹配", "请至少勾选一张地图加入随机池。")
            return
        data = load_save()
        data["match_mode"] = mode
        if not isinstance(data.get("map_sel"), dict):
            data["map_sel"] = {}
        data["map_sel"][mode] = sel
        save_data(data)
        self.data = data

        map_colors = ("#e74c3c", "#e67e22", "#27ae60", "#2980b9", "#8e44ad",
                      "#16a085", "#d35400", "#c0392b", "#3498db", "#9b59b6",
                      "#2ecc71", "#e17055", "#a0522d")
        mode_cfg = MATCH_MODE_CFG.get(mode) or MATCH_MODE_CFG[MATCH_MODES[0]]
        gt, gm = mode_cfg["game_type"], mode_cfg["game_mode"]
        xcfg = list(mode_cfg["extra_cfg"])
        xmg = mode_cfg.get("mapgroup")
        bonus_labels = [v for v, _ in MAP_BONUS_PROBS]
        bonus_weights = [p for _, p in MAP_BONUS_PROBS]
        bonus_colors = ("#7f8c8d", "#3498db", "#9b59b6", "#e67e22", "#f1c40f")

        dlg = self._make_dialog()
        dlg.title(f"{mode} - 命运转盘")
        dlg.configure(bg="#1a1a2e")
        dlg.geometry("1020x620")
        dlg.resizable(False, False)
        dlg.transient(self.root)

        tk.Label(dlg, text=f"⚔ {mode}", font=("Microsoft YaHei", 16, "bold"),
                 fg="#FFD700", bg="#1a1a2e").pack(pady=(12, 2))
        tk.Label(dlg, text="先转倍率，再从勾选池随机地图，结果确定后自动进入服务器",
                 font=("Microsoft YaHei", 10), fg="#ccc", bg="#1a1a2e"
                 ).pack(pady=(0, 2))

        body = tk.Frame(dlg, bg="#1a1a2e")
        body.pack(padx=18, pady=4)

        class _Wheel:
            def __init__(self, parent, items, weights, colors, center, size=360):
                self.items = items
                self.colors = colors
                self.center_text = center
                self.size = size
                self.cx = self.cy = size / 2
                self.r = size / 2 - 24
                n = len(items)
                self.label_fs = 12 if n <= 4 else (10 if n <= 7 else 8)
                total = sum(weights)
                norm = [w / total for w in weights]
                self.start, self.end, self.mid = [], [], []
                acc = 0.0
                for w in norm:
                    self.start.append(acc * 360)
                    acc += w
                    self.end.append(acc * 360)
                for i in range(len(items)):
                    self.mid.append((self.start[i] + self.end[i]) / 2)
                self.canvas = tk.Canvas(parent, width=size, height=size,
                                        bg="#1a1a2e", highlightthickness=0)
                self.canvas.pack()
                self.rot = 0.0
                self.spinning = False
                self.result = None
                self._cb = None
                self.draw()

            def draw(self):
                cv = self.canvas
                cv.delete("all")
                cv.create_oval(self.cx - self.r - 8, self.cy - self.r - 8,
                               self.cx + self.r + 8, self.cy + self.r + 8,
                               fill="#0f3460", outline="#FFD700", width=3)
                for i, label in enumerate(self.items):
                    a0 = math.radians(self.rot + self.start[i])
                    a1 = math.radians(self.rot + self.end[i])
                    span = self.end[i] - self.start[i]
                    steps = max(6, int(span / 6))
                    pts = [self.cx, self.cy]
                    for k in range(steps + 1):
                        a = a0 + (a1 - a0) * k / steps
                        pts += [self.cx + self.r * math.cos(a),
                                self.cy + self.r * math.sin(a)]
                    cv.create_polygon(pts, fill=self.colors[i % len(self.colors)],
                                      outline="#1a1a2e", width=2)
                    am = math.radians(self.rot + self.mid[i])
                    tx = self.cx + self.r * 0.63 * math.cos(am)
                    ty = self.cy + self.r * 0.63 * math.sin(am)
                    fs = self.label_fs if span >= 16 else max(7, self.label_fs - 1)
                    fg = "#1a1a2e" if self.colors[i % len(self.colors)] == "#f1c40f" else "white"
                    cv.create_text(tx, ty, text=label, fill=fg,
                                   font=("Microsoft YaHei", fs, "bold"))
                cv.create_polygon(self.cx - 13, self.cy - self.r - 20,
                                  self.cx + 13, self.cy - self.r - 20,
                                  self.cx, self.cy - self.r + 8,
                                  fill="#FFD700", outline="#b8860b", width=1)
                cv.create_oval(self.cx - 26, self.cy - 26,
                               self.cx + 26, self.cy + 26,
                               fill="#16213e", outline="#FFD700", width=2)
                cv.create_text(self.cx, self.cy, text=self.center_text, fill="#FFD700",
                               font=("Microsoft YaHei", 10, "bold"))

            def _pick(self):
                r = random.random()
                acc = 0.0
                for i in range(len(self.items)):
                    acc += (self.end[i] - self.start[i]) / 360
                    if r < acc:
                        return i
                return len(self.items) - 1

            def spin(self, cb):
                if self.spinning:
                    return
                self.spinning = True
                self.result = None
                self._cb = cb
                target = self._pick()
                span = self.end[target] - self.start[target]
                jitter = random.uniform(-span * 0.3, span * 0.3)
                final = -90 + jitter - self.mid[target]
                start = self.rot % 360
                delta = (final - start) % 360 + 360 * 5
                duration = random.uniform(3.6, 4.3)
                t0 = time.time()

                def tick():
                    if not self.canvas.winfo_exists():
                        self.spinning = False
                        return
                    t = min(1.0, (time.time() - t0) / duration)
                    p = 1 - (1 - t) ** 3
                    self.rot = start + delta * p
                    self.draw()
                    if t < 1.0:
                        self.canvas.after(16, tick)
                    else:
                        self.rot = start + delta
                        self.draw()
                        self.result = target
                        self.spinning = False
                        if self._cb:
                            self._cb(target)

                tick()

        left = tk.Frame(body, bg="#1a1a2e")
        left.pack(side="left", padx=(0, 14))
        tk.Label(left, text="🗺 地图", font=("Microsoft YaHei", 12, "bold"),
                 fg="#FFD700", bg="#1a1a2e").pack(anchor="w")
        sel_colors = [map_colors[MAP_POOL.index(name) % len(map_colors)] for name in sel]
        wheel_map = _Wheel(left, sel, [1] * len(sel), sel_colors, "MAP")
        map_res = tk.Label(left, text="等待倍率…", font=("Microsoft YaHei", 12, "bold"),
                           fg="#bdc3c7", bg="#1a1a2e")
        map_res.pack(pady=(8, 0))

        right = tk.Frame(body, bg="#1a1a2e")
        right.pack(side="left")
        tk.Label(right, text="⭐ 倍率", font=("Microsoft YaHei", 12, "bold"),
                 fg="#FFD700", bg="#1a1a2e").pack(anchor="w")
        wheel_bonus = _Wheel(right, [f"+{v}" for v in bonus_labels],
                             bonus_weights, bonus_colors, "RATE")
        bonus_res = tk.Label(right, text="待转动", font=("Microsoft YaHei", 12, "bold"),
                             fg="#bdc3c7", bg="#1a1a2e")
        bonus_res.pack(pady=(8, 0))
        legend = "    ".join(f"+{v}:{int(p * 100)}%"
                             for v, p in MAP_BONUS_PROBS)
        tk.Label(right, text=legend, font=("Microsoft YaHei", 8),
                 fg="#888", bg="#1a1a2e").pack(pady=(4, 0))

        status_lbl = tk.Label(dlg, text="准备中…", font=("Microsoft YaHei", 13, "bold"),
                              fg="white", bg="#e67e22", padx=30, pady=8)
        status_lbl.pack(fill="x", padx=40, pady=(8, 4))
        cancel_btn = tk.Button(dlg, text="取消", font=("Microsoft YaHei", 10),
                               bg="#34495e", fg="white", bd=0, padx=28, pady=6,
                               cursor="hand2")
        cancel_btn.pack(pady=2)

        state = {"closed": False}

        def enter_server():
            if state["closed"]:
                return
            map_name = state["map"]
            bonus = state["bonus"]
            state["closed"] = True
            dlg.destroy()
            self._apply_map_choice(map_name, bonus)
            self.launch_bot_server(map_name, mode=(gt, gm), extra_cfg=xcfg, mapgroup=xmg)

        def on_map(idx):
            if state["closed"]:
                return
            map_name = sel[idx]
            state["map"] = map_name
            map_res.config(text=f"🗺 {map_name}", fg="#2ecc71")
            status_lbl.config(text="✓ 地图确定，正在进入服务器…", bg="#2ecc71")
            dlg.after(750, enter_server)

        def on_bonus(idx):
            if state["closed"]:
                return
            bonus = bonus_labels[idx]
            state["bonus"] = bonus
            bonus_res.config(text=f"⭐ 加成 +{bonus}", fg=bonus_colors[idx])
            map_res.config(text="随机中…", fg="#f1c40f")
            status_lbl.config(text="⏳ 正在从勾选池随机地图…", bg="#8e44ad")
            wheel_map.spin(on_map)

        def begin():
            if state["closed"]:
                return
            bonus_res.config(text="转动中…", fg="#f1c40f")
            status_lbl.config(text="⏳ 倍率转盘转动中…", bg="#e67e22")
            wheel_bonus.spin(on_bonus)

        def cancel():
            state["closed"] = True
            dlg.destroy()

        cancel_btn.config(command=cancel)
        dlg.wmap = wheel_map
        dlg.wbonus = wheel_bonus
        dlg.after(550, begin)
        dlg.grab_set()

    def _apply_map_choice(self, map_name, bonus):
        self.current_map = map_name
        self.map_bonus = bonus

        data = load_save()
        data["map_info"] = {"map": map_name, "bonus": bonus}
        save_data(data)

        if bonus > 0:
            self.log(f"🗺 地图：{map_name}（加成 +{bonus}）", "prize")
        else:
            self.log(f"🗺 地图：{map_name}（无加成）", "cyan")

    def launch_steam_game(self):
        """通过 Steam 启动游戏（steam://rungameid）。"""
        try:
            os.startfile(STEAM_LAUNCH_URL)
            self.log(f"🚀 已通过 Steam 启动 CSGO（{STEAM_APP_ID}）...", "green")
        except Exception as e:
            self.log(f"❌ 通过 Steam 启动失败：{e}", "red")

    def launch_bot_server(self, map_name, mode=None, extra_cfg=None, mapgroup=None):
        """选择地图后自动启动本地 CSGO 服务器（人机）。
        mode=(game_type, game_mode)，默认竞技(0,1)；extra_cfg 为该模式追加的控制台指令；
        mapgroup 为建图时指定的地图组（仅决定投票换图组，战争游戏子模式靠 sv_skirmish_id 区分）。"""
        map_file = MAP_FILE_NAMES.get(map_name)
        if not map_file:
            self.log(f"❌ 未找到地图 {map_name} 对应的游戏文件", "red")
            return
        if not os.path.exists(CSGO_EXE):
            self.log(f"❌ 未找到游戏程序：{CSGO_EXE}", "red")
            messagebox.showerror("自动建房", f"未找到游戏程序：\n{CSGO_EXE}")
            return
        if mode is None:
            mode = (0, 1)
        self.last_mode_cfg = (mode, list(extra_cfg or []), mapgroup)
        self.last_mode_name = self.mode_var.get()
        self._dz_active = (tuple(mode) == DZ_MODE_GTGM)
        watcher = getattr(self, 'watcher', None)
        if watcher:
            watcher.dz_mode = self._dz_active
            watcher.on_dz_enter = self._on_dz_enter if self._dz_active else None
            watcher.mode_hint = self.mode_var.get()
        # 记住本局地图：断线/闪退后自动重开同一张图续算
        self.last_map_name, self.last_map_file = map_name, map_file
        self._session_active = True
        self.recover_attempts = 0
        self._carry = None
        self._sync_bot_strength()
        threading.Thread(target=self._launch_bot_server,
                         args=(map_file, mode, list(extra_cfg or []), mapgroup,
                               self.last_mode_name),
                         daemon=True).start()

    def _sync_bot_strength(self):
        """建房前按当前段位刷新 ProBot 人机强度（写入 bot_stuff.cfg）。"""
        rank_score = self.data.get("rank_score", 0)
        rname = rank_name_from_score(rank_score)[2]
        res = apply_bot_strength_by_rank(rank_score)
        if res is None:
            self.log("⚠ 未找到 bot_stuff.cfg，人机强度保持原样", "red")
            return
        r_min, r_max, a_min, a_max, g_min, g_max = res
        p_tol, p_jitter = bot_pro_aim_profile(rank_score)
        p_err, p_stop = bot_pro_accuracy_profile(rank_score)
        self.log(f"🤖 人机强度已同步（当前段位 {rname}）："
                 f"反应 {r_min:.3f}~{r_max:.3f}s，拉枪 {a_min:.0f}~{a_max:.0f}，"
                 f"侵略 {g_min:.2f}~{g_max:.2f}，开火容差 {p_tol:.1f}，抖动 ±{p_jitter:.3f}，"
                 f"瞄准误差 ±{p_err:.1f}，架枪 {p_stop:.2f}", "green")

    def _launch_bot_server(self, map_file, mode=(0, 1), extra_cfg=None, mapgroup=None,
                           mode_name=None):
        """直接启动游戏并建房 + 加人机（带 +map 参数直接建房，第二种模式）。"""
        gt, gm = mode
        mode_cn = _MATCH_MODE_CN.get(mode_name) or _MATCH_MODE_CN.get(
            next((n for n, c in MATCH_MODE_CFG.items()
                  if c["game_type"] == gt and c["game_mode"] == gm), "匹配"), "竞技")
        try:
            self._session_active = True
            if not self.last_map_file:
                self.last_map_file = map_file
            # 游戏已在运行：通过 NetConsole 远程建房（无需控制台手动输入）
            if self._is_csgo_running():
                if self._host_via_netcon(map_file, mode=mode, extra_cfg=extra_cfg,
                                         mapgroup=mapgroup):
                    watcher = getattr(self, 'watcher', None)
                    if watcher:
                        watcher.reset_match()
                    self.root.after(0, lambda: self.log(
                        f"🎮 游戏运行中已建房 {map_file}（{mode_cn} + {BOT_QUOTA} 人机）", "green"))
                else:
                    self.root.after(0, self._prompt_netcon_restart)
                return
            args = [CSGO_EXE,
                    "-insecure",                        # 禁用 VAC：本地服务器直接读本地库存（否则刀会被替换成默认刀）
                    "-condebug",                        # 保证输出 console.log 供结算读取
                    "-netconport", str(NETCON_PORT)]    # 开启远程控制：运行中也能建房（完美平台同款）
            # + 参数严格按顺序执行：必须先设 game_type/game_mode 等所有 cvar，最后才 +map，
            # 否则地图以默认模式加载，头号特训的 survival 逻辑不会初始化（玩家只能观战）。
            cvar_cmds = [
                ("game_type", str(gt)),
                ("game_mode", str(gm)),
                ("sv_lan", "1"),                       # 局域网模式：读本地库存（刀）
                ("mp_limitteams", "0"),                # 放宽阵营人数限制
                ("mp_autoteambalance", "0"),           # 关闭自动平衡
                ("bot_quota", str(BOT_QUOTA)),         # 人机总数
                ("bot_difficulty", str(BOT_DIFFICULTY)),  # 人机难度（0简单）
                ("mp_drop_knife_enable", "1"),         # 允许丢刀（默认关闭）
                ("mp_warmuptime", "20"),              # 热身 20 秒
            ]
            for cmd in (extra_cfg or []):
                parts = cmd.split(None, 1)
                cvar_cmds.append((parts[0], parts[1] if len(parts) > 1 else ""))
            if not any(n == "sv_skirmish_id" for n, _ in cvar_cmds):
                cvar_cmds.append(("sv_skirmish_id", "0"))   # 防上一局战争游戏残留：休闲/竞技等必须显式清零
            for name, val in cvar_cmds:
                args += ["+" + name] + ([val] if val else [])
            args += ["+map", map_file] + ([mapgroup] if mapgroup else [])  # 建图放最后；战争游戏子模式由 sv_skirmish_id 触发，mapgroup 只决定投票换图组
            # 不再预写 bot 皮肤库存（人机武器皮肤随机，由插件直接指定，附身按原皮渲染）
            proc = subprocess.Popen(args, cwd=os.path.dirname(CSGO_EXE))
            self._launched_csgo_pid = proc.pid     # 记录本程序启动的游戏进程，供关服校验
            log(f"已启动 csgo.exe（PID {proc.pid}），地图 {map_file}，模式 {mode_cn}")
            watcher = getattr(self, 'watcher', None)
            if watcher:
                watcher.reset_match()
            self.root.after(0, lambda: self.log(
                f"🎮 已启动 CSGO 并建房 {map_file}（{mode_cn} + {BOT_QUOTA} 人机）", "green"))
        except Exception as e:
            err = str(e)
            self.root.after(0, lambda: self.log(f"❌ 自动建房失败：{err}", "red"))

    @staticmethod
    def _is_csgo_running():
        """通过任务列表检测 csgo.exe 是否已在运行。"""
        try:
            out = subprocess.run(
                ["tasklist", "/FI", "IMAGENAME eq csgo.exe", "/NH"],
                capture_output=True, text=True, timeout=5).stdout
            return "csgo.exe" in out
        except Exception:
            return False

    def _confirm_game_closed(self, action="总结算", parent=None):
        """写 inventory.txt 前的把关：确认 csgo.exe 没在运行。
        插件在游戏退出时会把内存中的库存写回 inventory.txt，
        游戏运行期间写入的改动会被整体覆盖丢失，所以必须先退出游戏。
        parent：调用方所在子窗口（商店等），保证提示框显示在它上面。
        返回 True = 可以继续写入；False = 已取消（调用方直接 return）。"""
        running = _csgo_process_running()
        if running is None:
            # 进程检测失败（未知状态）：交给用户自己确认
            return messagebox.askyesno(
                action,
                "无法确认 CSGO 是否正在运行（进程检测失败）。\n\n"
                "如果游戏还在运行，本次写入的改动会在游戏退出时被覆盖丢失。\n"
                "建议先手动确认游戏已经关闭。\n\n"
                "仍要继续吗？",
                parent=parent)
        if running:
            messagebox.showwarning(
                action,
                "检测到 CSGO 正在运行，已暂停本次操作。\n\n"
                "插件会在游戏退出时把内存中的库存写回 inventory.txt，"
                "游戏运行期间写入的改动会被覆盖丢失。\n\n"
                "请先退出游戏（回到桌面），再重新操作。",
                parent=parent)
            self.log(f"⏸️ {action}已暂停：检测到 CSGO 正在运行，请先退出游戏再操作", "orange")
            return False
        return True

    @staticmethod
    def _host_via_netcon(map_file, mode=(0, 1), extra_cfg=None, mapgroup=None):
        """通过 NetConsole 端口向运行中的游戏发送建房命令（完美平台同款）。
        游戏需以 -netconport 启动（「开始对局」按钮自带该参数）。
        返回是否发送成功。"""
        import socket
        gt, gm = mode
        cmds = [
            "disconnect",
            f"game_type {gt}",
            f"game_mode {gm}",
            "sv_lan 1",
            "mp_limitteams 0",
            "mp_autoteambalance 0",
            f"bot_quota {BOT_QUOTA}",
            f"bot_difficulty {BOT_DIFFICULTY}",
            "mp_drop_knife_enable 1",
            "mp_warmuptime 20",
        ]
        for c in (extra_cfg or []):
            cmds.append(c)
        if not any(c.split(None, 1)[0] == "sv_skirmish_id" for c in (extra_cfg or [])):
            cmds.append("sv_skirmish_id 0")
        cmds.append(f"map {map_file}" + (f" {mapgroup}" if mapgroup else ""))   # 换图放最后；战争游戏子模式由 sv_skirmish_id 触发
        try:
            sock = socket.create_connection(("127.0.0.1", NETCON_PORT), timeout=3)
            sock.settimeout(1)
            try:
                for cmd in cmds:
                    sock.sendall((cmd + "\n").encode("utf-8"))
                try:
                    while sock.recv(4096):
                        pass
                except socket.timeout:
                    pass
            finally:
                sock.close()
            return True
        except Exception:
            return False

    def _prompt_netcon_restart(self):
        """游戏在运行但未开启远程控制端口（如通过 Steam 直启）时的提示。"""
        self.log("⚠️ 游戏运行中但未开启远程控制端口，无法远程建房", "red")
        messagebox.showinfo(
            "开始对局",
            "检测到游戏已在运行，但它没有开启远程控制端口，无法远程建房。\n\n"
            "两种解决方式（任选其一）：\n\n"
            "① 在 Steam 启动项里补上远程端口（推荐，一次设置永久生效）：\n"
            "   库→CSGO→右键→属性→设置启动选项，改为：\n"
            "   -condebug -netconport 21212\n"
            "   保存后重新启动游戏，之后运行中随时点「开始对局」即可进服务器。\n\n"
            "② 退出游戏，点「🎮 开始对局」按钮启动游戏（自动带远程端口）。")

    def on_settle(self):
        # 手动结算：弹窗输入我方/对方得分
        mode = self.mode_var.get()
        dlg = self._make_dialog()
        dlg.title("手动结算")
        dlg.configure(bg="#1a1a2e")
        dlg.resizable(False, False)
        dlg.transient(self.root)
        dlg.grab_set()

        tk.Label(dlg, text=f"{mode} - 输入比分", font=("Microsoft YaHei", 13, "bold"),
                 fg="#FFD700", bg="#1a1a2e").pack(pady=(15, 10))

        if self.current_map is not None:
            bonus_text = f"（加成 +{self.map_bonus}）" if self.map_bonus > 0 else "（无加成）"
            tk.Label(dlg, text=f"🗺 当前地图：{self.current_map}{bonus_text}",
                     font=("Microsoft YaHei", 10), fg="#2ecc71", bg="#1a1a2e").pack(pady=(0, 6))

        frame = tk.Frame(dlg, bg="#1a1a2e")
        frame.pack(pady=5)
        tk.Label(frame, text="我方得分:", font=("Microsoft YaHei", 11),
                 fg="#ccc", bg="#1a1a2e").grid(row=0, column=0, padx=8, pady=4)
        my_var = tk.StringVar(value="9")
        tk.Spinbox(frame, from_=0, to=30, width=6, textvariable=my_var,
                   font=("Microsoft YaHei", 11), bg="#0f3460", fg="white").grid(
                   row=0, column=1, padx=8, pady=4)
        tk.Label(frame, text="对方得分:", font=("Microsoft YaHei", 11),
                 fg="#ccc", bg="#1a1a2e").grid(row=1, column=0, padx=8, pady=4)
        opp_var = tk.StringVar(value="0")
        tk.Spinbox(frame, from_=0, to=30, width=6, textvariable=opp_var,
                   font=("Microsoft YaHei", 11), bg="#0f3460", fg="white").grid(
                   row=1, column=1, padx=8, pady=4)

        def confirm():
            try:
                my_score = max(0, int(my_var.get()))
                opp_score = max(0, int(opp_var.get()))
            except ValueError:
                messagebox.showerror("错误", "请输入有效数字")
                return
            dlg.destroy()
            self.settle_btn.config(state="disabled", text="⏳ 结算中...")
            def task():
                try:
                    watcher = getattr(self, 'watcher', None)
                    kbd = dict(watcher.bot_kills_by_weapon) if watcher else {}
                    dths = watcher.player_deaths if watcher else 0
                    carry = self._carry
                    if isinstance(carry, dict):
                        for wdef, n in (carry.get("kills") or {}).items():
                            kbd[int(wdef)] = kbd.get(int(wdef), 0) + int(n)
                        dths += int(carry.get("deaths", 0) or 0)
                    r = do_settlement(mode, my_score, opp_score, self.map_bonus, kbd,
                                      deaths=dths,
                                      interrupted=(carry if isinstance(carry, dict) else None),
                                      apply_stattrak=True,
                                      round_events=(getattr(watcher, "round_events", None)
                                                    if watcher else None))
                    self.root.after(0, lambda: self._settle_done(r))
                except Exception as e:
                    self.root.after(0, lambda e=e: self._error("结算失败", str(e)))
            threading.Thread(target=task, daemon=True).start()

        tk.Button(dlg, text="✓ 确认结算", font=("Microsoft YaHei", 11, "bold"),
                  bg="#2ecc71", fg="white", bd=0, padx=20, pady=6,
                  cursor="hand2", command=confirm).pack(pady=(10, 15))

    def _settle_done(self, r, auto=False):
        self.settle_btn.config(state="normal", text="🎯 结算本局")
        # 本局已结算：清空断线续算与重连计数，等待下一局
        self._carry = None
        self.recover_attempts = 0
        self._session_active = False
        self._recovering = False
        clear_session_state()          # 进度已入账，快照可以清了
        log_settle("结算完成，carry/重连计数已清空，对局进度快照已清除")
        if isinstance(r, dict):
            r["map_name"] = self.current_map   # 明细窗口展示用（下面会把 current_map 清空）
        self.log_separator()
        # 经验 = 得分 × 15 × (连胜倍数 × 零封倍数)；掉落 = (1+等级) × (零封 × 地图)
        sm = r["streak_mult"]
        perfect_mult = 2 if r["perfect"] else 1
        mult_parts = []
        if r["won"] and r["map_bonus"] > 0:
            mult_parts.append(f"地图+{r['map_bonus']}")
        if r["perfect"]:
            mult_parts.append("零封双倍")
        if sm > 1:
            mult_parts.append(f"连胜x{sm:g}")
        base = 15 * r["my_score"]
        bonus = f"（{base} × {sm:g} × {perfect_mult} = {r['gain']}）" if (sm * perfect_mult) > 1 else ""
        self.log(f"结算完成：你方 {r['my_score']} : 对方 {r['opp_score']}，"
                 f"经验 +{r['gain']}{bonus}", "cyan")
        if not r["won"]:
            self.log("⚠️ 本局未获胜，不享受地图加倍（倍率 1）", "red")
        elif r["perfect"]:
            self.log("🏆 零封对手！", "prize")
        self.log(f"经验 = 15×{r['my_score']}×(连胜x{sm:g} × 零封x{perfect_mult})"
                 f"{' × '.join(mult_parts) if mult_parts else ''}", "cyan")
        if r["levels"] > 0:
            self.log(f"🎉 升级！{r['old_level']} → {r['new_level']}，升级 {r['levels']} 次", "prize")
            if r.get("level_coin"):
                self.log(f"💰 升级奖励：+{r['level_coin']} 金币", "prize")
            if r.get("level_drop_count"):
                self.log(f"🎁 升级奖励物品：{r['level_drop_count']} 件（= 新等级{r['new_level']}件，已累积，待结算）", "prize")
        mode_disp = _MATCH_MODE_CN.get(r.get("mode", ""), r.get("mode", ""))
        self.log(f"当前经验 {r['xp']}/{XP_CAP}，[{mode_disp}] 等级 {r['new_level']}")
        rk_delta = r.get("rank_delta", 0)
        rk_name = r.get("rank_name")
        if rk_name is not None:
            sign = "+" if rk_delta >= 0 else ""
            self.log(f"🏅 段位分 {sign}{rk_delta}（KD {r.get('kd', 0):.2f}，本局段位加成 +{r.get('rank_bonus', 0)} 件）"
                     f" → {rk_name} {r.get('rank_score', 0)}分", "prize")
            if r.get("old_rank_name") != rk_name:
                self.log(f"🎖 段位变化：{r.get('old_rank_name')} → {rk_name}", "prize")
        if r["win_streak"] > 0:
            self.log(f"🔥 当前连胜 {r['win_streak']} 局（经验倍数 x{sm:g}）", "cyan")
        map_eff = r["map_bonus"] if r["won"] else 0
        self.log(f"掉落：本局 {r['drop_count']} 件（= 1+等级{r['old_level']}//5+段位加成{r.get('rank_bonus', 0)}"
                 f"+零封1+地图+{map_eff}，箱子80% / 枪械10% / 音乐盒5% / 探员5%）")
        for msg in r['drop_texts']:
            self.log(f"  🎁 {msg}", "prize")
        self.log(f"⏳ 掉落已累积（待结算 {r['pending_count']} 件），退出游戏后点击【总结算】写入", "cyan")
        if r.get("total_kills"):
            self.log(f"🔪 本局击杀 {r['total_kills']} 个 bot × 2 = +{r['kill_coin']} 金币", "prize")
        if r.get("kills_by_weapon"):
            parts = []
            for d, n in sorted(r["kills_by_weapon"].items()):
                wname, _ = _weapon_name_by_def(d)
                parts.append(f"{wname or ('def '+str(d))}×{n}")
            self.log(f"🔫 击杀明细：{'、'.join(parts)}（暗金 StatTrak 计数已累计，总结算时写入）", "prize")
        if r.get("mark_notes"):
            self.log("🏅 本局印记已烙在掉落的枪械上：" + "、".join(r["mark_notes"]), "prize")
        self._refresh_status()
        self.log(f"✅ 结算完成（无需确认，继续下一局即可）", "prize")
        if self.map_bonus > 0 or self.current_map is not None:
            self.log("🗺 本局地图加成已结算，已重置（下一局请重新匹配）", "cyan")
            data = load_save()
            data["map_info"] = None
            save_data(data)
        self.map_bonus = 0
        self.current_map = None

        quit_delay = DZ_END_QUIT_DELAY if self._dz_active else MATCH_END_QUIT_DELAY

        def _next_round():
            if not auto:
                return
            ts = getattr(self, "_match_end_ts", 0)
            delay_ms = max(200, int((quit_delay - (time.time() - ts)) * 1000))
            self.root.after(delay_ms, lambda: self._quit_server(callback=None))

        # 先弹结算明细窗口（收入拆解 + 掉落按稀有度上色），关闭后再进入下一局流程
        auto_close = None
        if auto:
            # 自动结算：距比赛结束满 quit_delay 秒时弹窗自动关闭并退出游戏
            ts = getattr(self, "_match_end_ts", 0)
            auto_close = max(1, quit_delay - (time.time() - ts))
        self._show_settle_detail(r, on_close=_next_round, auto_close=auto_close)

    # ─── 结算明细弹窗（纯文字 + 稀有度底色，不依赖图片） ───
    def _show_settle_detail(self, r, on_close=None, auto_close=None):
        """结算明细：胜负/比分/收入拆解 + 掉落清单按稀有度色块展示。
        关闭窗口后执行 on_close（继续下一局流程）。
        auto_close = 秒数：按钮上倒计时，归零自动关窗（自动结算用；
        手动结算不传，仍走原来的 90 秒兜底）。"""
        dlg = self._make_dialog()
        dlg.title("本局结算明细")
        dlg.configure(bg="#1a1a2e")
        dlg.transient(self.root)
        dlg.resizable(False, False)

        state = {"done": False, "restore": None}

        def close():
            if state["done"]:
                return
            state["done"] = True
            try:
                dlg.destroy()
            except tk.TclError:
                pass
            restore = state.get("restore")
            if callable(restore):
                restore()
            if on_close:
                on_close()

        dlg.protocol("WM_DELETE_WINDOW", close)

        my_s, opp_s = r.get("my_score", 0), r.get("opp_score", 0)
        won = bool(r.get("won"))
        if my_s == opp_s:
            res_txt, res_fg = "🤝 平局", "#f1c40f"
        elif won:
            res_txt, res_fg = "🏆 胜利", "#2ecc71"
        else:
            res_txt, res_fg = "💀 失败", "#ff4757"

        head = tk.Frame(dlg, bg="#1a1a2e")
        head.pack(fill="x", padx=18, pady=(14, 2))
        tk.Label(head, text=res_txt, font=("Microsoft YaHei", 16, "bold"),
                 fg=res_fg, bg="#1a1a2e").pack(side="left")
        tk.Label(head, text=f"   你方 {my_s} : {opp_s} 对方",
                 font=("Microsoft YaHei", 14, "bold"), fg="white",
                 bg="#1a1a2e").pack(side="left")

        sub = [r.get("mode", "")]
        if r.get("map_name"):
            sub.append(f"地图 {r['map_name']}")
        if won and r.get("map_bonus", 0) > 0:
            sub.append(f"地图加成 +{r['map_bonus']}")
        carry = r.get("interrupted")
        if isinstance(carry, dict) and carry.get("sessions"):
            sub.append(f"含续算 {carry.get('sessions')} 次")
        tk.Label(dlg, text=" · ".join([s for s in sub if s]),
                 font=("Microsoft YaHei", 10), fg="#00d2ff",
                 bg="#1a1a2e").pack(anchor="w", padx=18)

        if isinstance(carry, dict) and carry.get("sessions"):
            tk.Label(dlg, text=(f"⚠️ 本局中断过 {carry.get('sessions')} 次，已把中断前的 "
                                f"CT {carry.get('ct', 0)} : T {carry.get('t', 0)}、"
                                f"击杀 {sum((carry.get('kills') or {}).values())}、"
                                f"阵亡 {carry.get('deaths', 0)} 累计进来"),
                     font=("Microsoft YaHei", 9), fg="#f39c12", bg="#1a1a2e",
                     wraplength=560, justify="left").pack(anchor="w", padx=18, pady=(2, 0))

        # ─── 收入/进度拆解 ───
        rk_delta = r.get("rank_delta", 0)
        coin_txt = f"+{r.get('kill_coin', 0)} 击杀奖励"
        if r.get("level_coin"):
            coin_txt += f" + {r['level_coin']} 升级奖励"
        lv_txt = f"{r.get('old_level')} → {r.get('new_level')}" if r.get("levels") \
            else f"{r.get('new_level')}"
        rows = [
            ("经验", f"+{r.get('gain', 0)}", f"当前 {r.get('xp', 0)}/{XP_CAP}"
             + (f"，经验倍数 ×{r.get('mult', 1):g}" if r.get("mult", 1) != 1 else "")),
            ("等级", lv_txt, f"升级 {r.get('levels')} 次" if r.get("levels") else "未升级"),
            ("金币", coin_txt, f"现有 {r.get('coin', 0)}"),
            ("段位分", f"{'+' if rk_delta >= 0 else ''}{rk_delta}",
             f"{r.get('old_rank_name', '')} → {r.get('rank_name', '')} {r.get('rank_score', 0)}分"),
            ("本局 KD", f"{r.get('kd', 0):.2f}",
             f"击杀 {r.get('total_kills', 0)} / 阵亡 {r.get('deaths', 0)}"),
            ("连胜", f"{r.get('win_streak', 0)} 局", f"连胜加成 ×{r.get('streak_mult', 1):g}"),
            ("掉落", f"{len(r.get('drop_entries') or [])} 件",
             f"待结算库存 {r.get('pending_count', 0)} 件"),
        ]
        grid = tk.Frame(dlg, bg="#16213e")
        grid.pack(fill="x", padx=18, pady=8)
        for i, (k, v, note) in enumerate(rows):
            tk.Label(grid, text=k, font=("Microsoft YaHei", 10),
                     fg="#8899aa", bg="#16213e").grid(row=i, column=0, sticky="w",
                                                      padx=(10, 8), pady=1)
            tk.Label(grid, text=v, font=("Microsoft YaHei", 11, "bold"),
                     fg="#FFD700", bg="#16213e").grid(row=i, column=1, sticky="w",
                                                      padx=(0, 12), pady=1)
            tk.Label(grid, text=note, font=("Microsoft YaHei", 9),
                     fg="#9aa5b1", bg="#16213e").grid(row=i, column=2, sticky="w",
                                                      padx=(0, 12), pady=1)

        # ─── 掉落清单（底色 = 稀有度） ───
        entries = list(r.get("drop_entries") or [])
        tk.Label(dlg, text=f"🎁 掉落清单 {len(entries)} 件（底色对应稀有度）",
                 font=("Microsoft YaHei", 11, "bold"), fg="#FFD700",
                 bg="#1a1a2e").pack(anchor="w", padx=18, pady=(4, 2))
        if entries:
            box = tk.Text(dlg, height=min(10, max(2, len(entries))), width=56,
                          bg="#0f3460", fg="white", bd=0, relief="flat",
                          font=("Microsoft YaHei", 10), wrap="word",
                          cursor="arrow", padx=6, pady=4)
            box.pack(fill="both", expand=True, padx=18, pady=(0, 6))
            for n in range(1, 7):
                box.tag_configure(f"rar{n}", background=RARITY_INFO[n][1],
                                  foreground="#101018",
                                  font=("Microsoft YaHei", 10, "bold"))
            box.tag_configure("rar0", background="#3a3a5c", foreground="#e6e6e6")
            for e in entries:
                rar = e.get("rarity")
                tag = f"rar{rar}" if isinstance(rar, int) and rar in RARITY_INFO else "rar0"
                src = f"（{e['src']}）" if e.get("src") else ""
                box.insert("end", f" {e.get('text', '')}{src}　[{_rarity_name(rar)}]\n", tag)
            box.config(state="disabled")
        else:
            tk.Label(dlg, text="（本局无掉落）", font=("Microsoft YaHei", 10),
                     fg="#7f8c8d", bg="#1a1a2e").pack(anchor="w", padx=18)

        continue_btn = tk.Button(dlg, text="✓ 继续", font=("Microsoft YaHei", 11, "bold"),
                                 bg="#2ecc71", fg="white", bd=0, padx=26, pady=6,
                                 cursor="hand2", activebackground="#27ae60",
                                 command=close)
        continue_btn.pack(pady=(8, 14))

        # 置顶 + 接管 grab：若商店等页面正开着，明细窗口也要显示在它上面
        state["restore"] = self._popup_raise(dlg)
        if auto_close is None:
            dlg.after(90000, close)   # 兜底：90 秒不操作自动继续，避免挡住下一局
        else:
            # 自动结算：按钮上倒计时，归零自动关窗（之后满 12 秒立刻退出游戏）
            left = {"n": max(1, int(auto_close))}

            def _tick():
                if state["done"]:
                    return
                if left["n"] <= 0:
                    close()
                    return
                try:
                    continue_btn.config(text=f"✓ 继续（{left['n']} 秒后自动退出游戏）")
                except tk.TclError:
                    return
                left["n"] -= 1
                dlg.after(1000, _tick)

            _tick()


    def _error(self, title, msg):
        self.settle_btn.config(state="normal", text="🎯 结算本局")
        self.log(f"❌ {msg}", "red")
        messagebox.showerror(title, msg)

    def on_tasks(self):
        def reward_text(t):
            r = t["reward"]
            parts = []
            if r.get("coin"):
                parts.append(f"{r['coin']} 金币")
            if r.get("item"):
                parts.append("随机物品")
            if r.get("crate"):
                parts.append("武器箱(含钥匙)")
            return "奖励：" + ("、".join(parts) if parts else "—")

        data = load_save()
        ensure_tasks(data)
        save_data(data)

        dlg = self._make_dialog()
        dlg.title("每日任务 / 周常任务")
        dlg.configure(bg="#1a1a2e")
        dlg.geometry("700x620")
        dlg.transient(self.root)
        dlg.grab_set()
        self._popup_raise(dlg)

        tk.Label(dlg, text="📋 每日任务 / 周常任务",
                 font=("Microsoft YaHei", 15, "bold"), fg="#FFD700",
                 bg="#1a1a2e").pack(pady=(14, 2))
        wrap = tk.Frame(dlg, bg="#1a1a2e")
        wrap.pack(fill="both", expand=True)
        canvas = tk.Canvas(wrap, bg="#1a1a2e", highlightthickness=0)
        scroll = tk.Scrollbar(wrap, orient="vertical", command=canvas.yview)
        body = tk.Frame(canvas, bg="#1a1a2e")
        body.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        cw = canvas.create_window((0, 0), window=body, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(cw, width=e.width))
        canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        canvas.bind("<MouseWheel>", lambda ev: self._wheel_scroll(canvas, ev))

        def build():
            for w in body.winfo_children():
                w.destroy()
            dd = load_save()
            dd_tk = ensure_tasks(dd)
            save_data(dd)

            def claim(group, ix):
                d2 = load_save()
                res, msg = claim_task(d2, group, ix)
                if res is None:
                    messagebox.showinfo("任务", msg)
                    return
                save_data(d2)
                self.data = d2
                self._refresh_status()
                self._refresh_shop_pending()
                if res["coin"]:
                    self.log(f"💰 任务奖励 +{res['coin']} 金币", "prize")
                for e in res["entries"]:
                    self.log(f"🎁 任务奖励 {e}（待总结算写入）", "prize")
                build()

            def section(title, group):
                tk.Label(body, text=title, font=("Microsoft YaHei", 12, "bold"),
                         fg="#2ecc71", bg="#1a1a2e", anchor="w").pack(
                         fill="x", padx=14, pady=(10, 2))
                for i, t in enumerate(dd_tk[group]["list"]):
                    card = tk.Frame(body, bg="#16213e")
                    card.pack(fill="x", padx=14, pady=3)
                    info = tk.Frame(card, bg="#16213e")
                    info.pack(side="left", fill="x", expand=True, padx=10, pady=8)
                    tk.Label(info, text=t["desc"], font=("Microsoft YaHei", 10, "bold"),
                             fg="#ecf0f1", bg="#16213e", anchor="w").pack(fill="x")
                    tk.Label(info, text=reward_text(t), font=("Microsoft YaHei", 9),
                             fg="#f1c40f", bg="#16213e", anchor="w").pack(fill="x")
                    bar = ttk.Progressbar(info, length=320, maximum=t["target"],
                                          value=t["progress"])
                    bar.pack(fill="x", pady=(4, 0))
                    tk.Label(info, text=f"{t['progress']} / {t['target']}",
                             font=("Microsoft YaHei", 8), fg="#95a5a6",
                             bg="#16213e", anchor="w").pack(fill="x")
                    ready = int(t["progress"]) >= t["target"] and not t["claimed"]
                    btn_text = "已领取" if t["claimed"] else ("领取奖励" if int(t["progress"]) >= t["target"] else "进行中")
                    tk.Button(card, text=btn_text, font=("Microsoft YaHei", 10, "bold"),
                              bg="#2ecc71" if ready else "#34495e", fg="white", bd=0,
                              padx=12, pady=8, state="normal" if ready else "disabled",
                              cursor="hand2",
                              command=lambda g=group, ix=i: claim(g, ix)).pack(
                              side="right", padx=10)

            section(f"📅 每日任务（{dd_tk['daily']['date']}）", "daily")
            section("📆 周常任务（本周）", "weekly")

        build()

    def on_checkin(self):
        weekday_cn = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

        def slot_text(slot):
            typ = slot["type"]
            if typ == "coin":
                return f"💰 {slot['amount']} 金币"
            if typ == "item":
                base = "🎁 随机物品 ×1"
                if slot.get("bonus"):
                    base += f"\n💸 加码 +{slot['bonus']} 金币"
                return base
            return "📦 武器箱(含钥匙)"

        data = load_save()
        ensure_checkin(data)
        save_data(data)

        dlg = self._make_dialog()
        dlg.title("每周签到")
        dlg.configure(bg="#1a1a2e")
        dlg.geometry("860x560")
        dlg.transient(self.root)
        dlg.grab_set()
        self._popup_raise(dlg)

        tk.Label(dlg, text="📅 每周签到", font=("Microsoft YaHei", 16, "bold"),
                 fg="#FFD700", bg="#1a1a2e").pack(pady=(14, 2))
        head = tk.Label(dlg, text="", font=("Microsoft YaHei", 10, "bold"),
                        fg="#2ecc71", bg="#1a1a2e")
        head.pack(pady=(0, 2))
        grid = tk.Frame(dlg, bg="#1a1a2e")
        grid.pack(fill="x", padx=18, pady=10)
        tip = tk.Label(dlg, text="", font=("Microsoft YaHei", 9),
                       fg="#bdc3c7", bg="#1a1a2e", justify="left")
        tip.pack(fill="x", padx=18)

        def do_claim():
            d2 = load_save()
            res, msg = claim_checkin(d2)
            if res is None:
                messagebox.showinfo("签到", msg)
                return
            save_data(d2)
            self.data = d2
            self._refresh_status()
            self._refresh_shop_pending()
            self.log(f"📅 签到成功（本周倍率 ×{res['mult']}）", "prize")
            if res["coin"]:
                self.log(f"💰 签到奖励 +{res['coin']} 金币", "prize")
            for e in res["entries"]:
                self.log(f"🎁 签到奖励 {e}（待总结算写入）", "prize")
            if res["completed"]:
                self.log(f"🏆 本周 7 天全部签到，连签累计 {res['streak_weeks']} 周，"
                         f"下周倍率 ×{1 + res['streak_weeks']}", "prize")
            build()

        def build():
            for w in grid.winfo_children():
                w.destroy()
            dd = load_save()
            ci = ensure_checkin(dd)
            save_data(dd)
            today_idx = datetime.datetime.now().weekday()
            mult = 1 + int(ci.get("streak_weeks", 0))
            monday = datetime.datetime.strptime(ci["week"], '%Y-%m-%d')
            sunday = monday + datetime.timedelta(days=6)
            head.config(text=(f"{monday:%m月%d日} ~ {sunday:%m月%d日}    "
                              f"已连签 {ci.get('streak_weeks', 0)} 周    本周奖励倍率 ×{mult}"))
            tip.config(text="规则：一周 7 天（周一~周日），中间断签一天连签清零；只能签当天，不能补签。\n"
                            "倍率对金币与物品同样生效：×N 时金币 ×N、物品一次给 N 件。")
            for i, slot in enumerate(ci["layout"]):
                claimed = ci["claimed"][i]
                card = tk.Frame(grid, bg="#16213e", bd=0)
                card.grid(row=0, column=i, padx=5, pady=4, sticky="n")
                tk.Label(card, text=weekday_cn[i], font=("Microsoft YaHei", 10, "bold"),
                         fg="#f1c40f", bg="#16213e").pack(padx=8, pady=(8, 2))
                tk.Label(card, text=slot_text(slot), font=("Microsoft YaHei", 9),
                         fg="#ecf0f1", bg="#16213e", justify="left").pack(padx=8, pady=2)
                if claimed:
                    tk.Label(card, text="✓ 已签到", font=("Microsoft YaHei", 10, "bold"),
                             fg="#2ecc71", bg="#16213e").pack(pady=10)
                elif i < today_idx:
                    tk.Label(card, text="— 已错过", font=("Microsoft YaHei", 10),
                             fg="#7f8c8d", bg="#16213e").pack(pady=10)
                elif i == today_idx:
                    tk.Button(card, text="今日签到", font=("Microsoft YaHei", 10, "bold"),
                              bg="#2ecc71", fg="white", bd=0, padx=10, pady=6,
                              cursor="hand2", command=do_claim).pack(pady=6)
                else:
                    tk.Label(card, text="未解锁", font=("Microsoft YaHei", 10),
                             fg="#7f8c8d", bg="#16213e").pack(pady=10)

        build()

    def on_catalog(self):
        rarity_hex = {1: "#b0c3d9", 2: "#5e98d9", 3: "#4b69ff",
                      4: "#8847ff", 5: "#d32ce6", 6: "#eb4b4b"}
        data = load_save()
        sync_catalog(data)
        save_data(data)

        dlg = self._make_dialog()
        dlg.title("收藏图鉴")
        dlg.configure(bg="#1a1a2e")
        dlg.geometry("780x640")
        dlg.transient(self.root)
        dlg.grab_set()
        self._popup_raise(dlg)

        tk.Label(dlg, text="📖 收藏图鉴", font=("Microsoft YaHei", 16, "bold"),
                 fg="#FFD700", bg="#1a1a2e").pack(pady=(14, 2))
        summary = tk.Label(dlg, text="", font=("Microsoft YaHei", 11, "bold"),
                           fg="#2ecc71", bg="#1a1a2e")
        summary.pack(pady=(0, 4))
        wrap = tk.Frame(dlg, bg="#1a1a2e")
        wrap.pack(fill="both", expand=True)
        canvas = tk.Canvas(wrap, bg="#1a1a2e", highlightthickness=0)
        scroll = tk.Scrollbar(wrap, orient="vertical", command=canvas.yview)
        body = tk.Frame(canvas, bg="#1a1a2e")
        body.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        cw = canvas.create_window((0, 0), window=body, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(cw, width=e.width))
        canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        canvas.bind("<MouseWheel>", lambda ev: self._wheel_scroll(canvas, ev))

        seen = set(load_save()["catalog"].get("seen", []))
        groups, owned = catalog_groups()
        total = sum(len(rows) for _, _, rows in groups)
        n_owned = sum(1 for _, _, rows in groups for r in rows if r["owned"])
        n_seen = sum(1 for _, _, rows in groups for r in rows if r["key"] in seen)
        summary.config(text=f"当前拥有 {n_owned} / 曾获得 {n_seen} / 全部 {total}    "
                            f"图鉴完成度 {n_seen * 100 // max(total, 1)}%")
        for weapon, def_index, rows in groups:
            n = sum(1 for r in rows if r["key"] in seen)
            bar = tk.Frame(body, bg="#16213e")
            bar.pack(fill="x", padx=14, pady=(8, 2))
            tk.Label(bar, text=f"{weapon}", font=("Microsoft YaHei", 11, "bold"),
                     fg="#ecf0f1", bg="#16213e").pack(side="left", padx=10, pady=5)
            tk.Label(bar, text=f"{n}/{len(rows)}", font=("Microsoft YaHei", 10, "bold"),
                     fg="#f1c40f", bg="#16213e").pack(side="right", padx=10)
            line = tk.Frame(body, bg="#1a1a2e")
            line.pack(fill="x", padx=20)
            for r in rows:
                mark = "✅" if r["owned"] else ("📖" if r["key"] in seen else "❔")
                color = rarity_hex.get(r["rarity"], "#95a5a6")
                cell = tk.Frame(line, bg="#1a1a2e")
                cell.pack(side="left", padx=(0, 10), pady=3)
                tk.Label(cell, text="■", fg=color, bg="#1a1a2e",
                         font=("Microsoft YaHei", 9)).pack(side="left")
                tk.Label(cell, text=f"{mark} {r['skin']}", font=("Microsoft YaHei", 8),
                         fg="#ecf0f1" if r["key"] in seen else "#7f8c8d",
                         bg="#1a1a2e").pack(side="left")

    def on_stats(self):
        data = load_save()
        st = data.get("stats", {})
        rounds = int(st.get("rounds", 0))
        wins = int(st.get("wins", 0))
        losses = int(st.get("losses", 0))
        draws = int(st.get("draws", 0))
        kills = sum(int(v) for v in st.get("kills_by_weapon", {}).values())
        deaths = int(st.get("deaths", 0))
        winrate = wins * 100 / rounds if rounds else 0
        kd = kills / deaths if deaths else float(kills)
        net = int(st.get("coin_earned", 0)) - int(st.get("coin_spent", 0))

        dlg = self._make_dialog()
        dlg.title("数据统计")
        dlg.configure(bg="#1a1a2e")
        dlg.geometry("720x620")
        dlg.transient(self.root)
        dlg.grab_set()
        self._popup_raise(dlg)

        tk.Label(dlg, text="📊 数据统计", font=("Microsoft YaHei", 16, "bold"),
                 fg="#FFD700", bg="#1a1a2e").pack(pady=(14, 4))
        top = tk.Frame(dlg, bg="#16213e")
        top.pack(fill="x", padx=16, pady=6)
        rows = [
            ("统计起始", st.get("since", "—")),
            ("对局数", rounds),
            ("胜 / 负 / 平", f"{wins} / {losses} / {draws}"),
            ("胜率", f"{winrate:.1f}%"),
            ("总击杀 / 总阵亡", f"{kills} / {deaths}"),
            ("总 K/D", f"{kd:.2f}"),
            ("掉落物品", int(st.get("drops", 0))),
            ("金币获得 / 花费", f"{int(st.get('coin_earned', 0))} / {int(st.get('coin_spent', 0))}"),
            ("金币净收支", f"{net:+d}"),
        ]
        for i, (k, v) in enumerate(rows):
            tk.Label(top, text=str(k), font=("Microsoft YaHei", 10),
                     fg="#bdc3c7", bg="#16213e", anchor="w").grid(
                     row=i, column=0, sticky="w", padx=(14, 30), pady=3)
            tk.Label(top, text=str(v), font=("Microsoft YaHei", 10, "bold"),
                     fg="#f1c40f", bg="#16213e", anchor="w").grid(
                     row=i, column=1, sticky="w", padx=14, pady=3)

        tk.Label(dlg, text="各武器击杀", font=("Microsoft YaHei", 12, "bold"),
                 fg="#2ecc71", bg="#1a1a2e", anchor="w").pack(
                 fill="x", padx=16, pady=(8, 2))
        wbox = tk.Frame(dlg, bg="#16213e")
        wbox.pack(fill="both", expand=True, padx=16, pady=(0, 12))
        weapon_items = sorted(((int(w), int(n)) for w, n in
                               st.get("kills_by_weapon", {}).items()),
                              key=lambda x: x[1], reverse=True)
        if not weapon_items:
            tk.Label(wbox, text="暂无击杀记录", font=("Microsoft YaHei", 10),
                     fg="#7f8c8d", bg="#16213e").pack(pady=20)
        else:
            for wdef, n in weapon_items[:14]:
                wname, _ = _weapon_name_by_def(wdef)
                row = tk.Frame(wbox, bg="#16213e")
                row.pack(fill="x", padx=12, pady=2)
                tk.Label(row, text=wname or f"def {wdef}", font=("Microsoft YaHei", 9),
                         fg="#ecf0f1", bg="#16213e", width=18, anchor="w").pack(side="left")
                tk.Label(row, text=str(n), font=("Microsoft YaHei", 9, "bold"),
                         fg="#f1c40f", bg="#16213e", width=6, anchor="e").pack(side="left")
                pct = n * 100 / kills if kills else 0
                tk.Label(row, text=f"{pct:.1f}%", font=("Microsoft YaHei", 9),
                         fg="#95a5a6", bg="#16213e", width=6, anchor="e").pack(side="left")

    def on_marks(self):
        collection = get_marks_collection()

        dlg = self._make_dialog()
        dlg.title("印记收藏")
        dlg.configure(bg="#1a1a2e")
        dlg.geometry("760x640")
        dlg.transient(self.root)
        dlg.grab_set()
        self._popup_raise(dlg)

        tk.Label(dlg, text="🏅 印记收藏", font=("Microsoft YaHei", 16, "bold"),
                 fg="#FFD700", bg="#1a1a2e").pack(pady=(14, 2))
        tk.Label(dlg, text=f"共 {len(collection)} 件印记物品 · 带印记的物品不可出售 / 汰换 / 重铸 / 转换",
                 font=("Microsoft YaHei", 9), fg="#aaa", bg="#1a1a2e").pack(pady=(0, 8))

        box = tk.Frame(dlg, bg="#16213e")
        box.pack(fill="both", expand=True, padx=16, pady=(0, 10))
        canvas = tk.Canvas(box, bg="#16213e", highlightthickness=0, bd=0)
        vsb = tk.Scrollbar(box, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg="#16213e")
        inner.bind("<Configure>", lambda e: canvas.configure(
            scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        if not collection:
            tk.Label(inner, text="还没有印记物品\n\n打出以下高光即可给本局掉落的枪烙印：\n"
                     "🏅 单回合 5 杀（ACE）\n🗡 决胜回合用刀击杀\n💣 决胜回合用手雷击杀\n"
                     "🧹 零封对手（对方 0 回合）\n🌟 获得人生第一件隐秘级物品",
                     font=("Microsoft YaHei", 10), fg="#95a5a6", bg="#16213e",
                     justify="left").pack(padx=30, pady=30)
        else:
            for entry in collection:
                card = tk.Frame(inner, bg="#0f3460")
                card.pack(fill="x", padx=10, pady=5)
                tk.Label(card, text=entry["name"], font=("Microsoft YaHei", 11, "bold"),
                         fg=_rarity_color(entry["rarity"]), bg="#0f3460",
                         anchor="w").pack(fill="x", padx=12, pady=(8, 2))
                chips = tk.Frame(card, bg="#0f3460")
                chips.pack(fill="x", padx=12, pady=(0, 8))
                for r in entry["records"]:
                    date = r.get("date", "")
                    txt = f" {r.get('text', r.get('code',''))} {date} "
                    tk.Label(chips, text=txt, font=("Microsoft YaHei", 9, "bold"),
                             fg="#1a1a2e", bg="#f1c40f").pack(side="left", padx=(0, 6))

        tk.Button(dlg, text="关闭", font=("Microsoft YaHei", 10),
                  bg="#34495e", fg="white", bd=0, padx=18, pady=6,
                  cursor="hand2", command=dlg.destroy).pack(pady=(0, 12))

    def on_history(self):
        data = load_save()
        records = list(data.get("history", []))

        dlg = self._make_dialog()
        dlg.title("战绩历史")
        dlg.configure(bg="#1a1a2e")
        dlg.geometry("860x620")
        dlg.transient(self.root)
        dlg.grab_set()
        self._popup_raise(dlg)

        tk.Label(dlg, text="🗂 战绩历史", font=("Microsoft YaHei", 16, "bold"),
                 fg="#FFD700", bg="#1a1a2e").pack(pady=(14, 4))
        split = tk.Frame(dlg, bg="#1a1a2e")
        split.pack(fill="both", expand=True, padx=14, pady=(0, 12))

        lb = tk.Listbox(split, bg="#16213e", fg="#ecf0f1", selectbackground="#0f3460",
                        selectforeground="#ffffff", font=("Microsoft YaHei", 9),
                        highlightthickness=0, bd=0, activestyle="none")
        lscroll = tk.Scrollbar(split, orient="vertical", command=lb.yview)
        lb.configure(yscrollcommand=lscroll.set)
        lscroll.pack(side="left", fill="y")
        lb.pack(side="left", fill="both", expand=False)

        detail = tk.Frame(split, bg="#16213e")
        detail.pack(side="left", fill="both", expand=True, padx=(10, 0))

        indexed = list(enumerate(reversed(records)))

        def line_text(rec):
            if rec.get("won") is True:
                res = "胜"
            elif rec.get("won") is False:
                res = "负"
            else:
                res = "—"
            return (f"{rec.get('time','')}  [{res}]  {rec.get('mode','')}  "
                    f"{rec.get('my_score',0)}:{rec.get('opp_score',0)}  "
                    f"K{rec.get('kills',0)}/D{rec.get('deaths',0)}")

        for _i, rec in indexed:
            lb.insert("end", line_text(rec))
        if indexed:
            lb.selection_set(0)
            lb.config(width=52)
        else:
            lb.config(width=52)

        def show(_evt=None):
            sel = lb.curselection()
            if not sel:
                return
            _pos, rec = indexed[sel[0]]
            for w in detail.winfo_children():
                w.destroy()
            if rec.get("won") is True:
                res, color = "胜利", "#2ecc71"
            elif rec.get("won") is False:
                res, color = "失败", "#e74c3c"
            else:
                res, color = "结果未知", "#95a5a6"
            tk.Label(detail, text=f"{res}  {rec.get('mode','')}",
                     font=("Microsoft YaHei", 13, "bold"), fg=color,
                     bg="#16213e", anchor="w").pack(fill="x", padx=12, pady=(10, 2))
            tk.Label(detail, text=rec.get("time", ""), font=("Microsoft YaHei", 9),
                     fg="#95a5a6", bg="#16213e", anchor="w").pack(
                     fill="x", padx=12)
            info = [
                ("地图", rec.get("map", "—")),
                ("比分", f"{rec.get('my_score',0)} : {rec.get('opp_score',0)}"),
                ("击杀 / 阵亡", f"{rec.get('kills',0)} / {rec.get('deaths',0)}"),
                ("段位变化", f"{rec.get('old_rank_name','')} → {rec.get('rank_name','')}（{rec.get('rank_delta',0):+d}）"),
                ("等级 / 经验", f"{rec.get('old_level',0)} → {rec.get('new_level',0)}（+{rec.get('xp_gain',0)}）"),
                ("金币", f"+{rec.get('coin_gain',0)}"),
                ("续算次数", rec.get("sessions", 0)),
            ]
            for k, v in info:
                r = tk.Frame(detail, bg="#16213e")
                r.pack(fill="x", padx=12, pady=1)
                tk.Label(r, text=str(k), font=("Microsoft YaHei", 9), width=10,
                         fg="#bdc3c7", bg="#16213e", anchor="w").pack(side="left")
                tk.Label(r, text=str(v), font=("Microsoft YaHei", 9, "bold"),
                         fg="#ecf0f1", bg="#16213e", anchor="w").pack(side="left")
            kbw = rec.get("kills_by_weapon", {})
            if kbw:
                tk.Label(detail, text="击杀明细", font=("Microsoft YaHei", 9, "bold"),
                         fg="#2ecc71", bg="#16213e", anchor="w").pack(
                         fill="x", padx=12, pady=(6, 0))
                parts = []
                for w, n in sorted(kbw.items(), key=lambda x: x[1], reverse=True):
                    wname, _ = _weapon_name_by_def(int(w))
                    parts.append(f"{wname or ('def '+str(w))}×{n}")
                tk.Label(detail, text="、".join(parts), font=("Microsoft YaHei", 9),
                         fg="#ecf0f1", bg="#16213e", anchor="w", wraplength=380,
                         justify="left").pack(fill="x", padx=12)
            drops = rec.get("drops", [])
            if drops:
                tk.Label(detail, text=f"掉落（{rec.get('drop_count',0)} 件）",
                         font=("Microsoft YaHei", 9, "bold"), fg="#2ecc71",
                         bg="#16213e", anchor="w").pack(fill="x", padx=12, pady=(6, 0))
                tk.Label(detail, text="\n".join(str(d) for d in drops),
                         font=("Microsoft YaHei", 9), fg="#f1c40f", bg="#16213e",
                         anchor="w", justify="left", wraplength=380).pack(
                         fill="x", padx=12)

        lb.bind("<<ListboxSelect>>", show)
        show()

    # ─── 游戏日志自动监测结算 ───
    def _on_dz_enter(self):
        """头号特训：玩家进图后补人机，热身自然结束（不提前发 mp_warmup_end）。
        gamemode_survival.cfg 在建图时会把 bot_quota 重置为 0，
        所以人机数量必须在地图加载完成后（玩家进图时）重新设置。
        不能用 jointeam/dz_jointeam（多余且会闪退），模式正确初始化后玩家
        在热身结束时会自动进入部署选点界面。"""
        def _kickoff():
            ok1 = self._netcon_send(["bot_quota 15", "bot_quota_mode fill"])
            ok = ok1
            msg = ("🏁 已进图：人机已补齐（15），热身中，等待热身结束选择落点…" if ok
                   else "⚠️ 进图已检测，但补人机指令发送失败")
            self.root.after(0, lambda: self.log(msg, "green" if ok else "orange"))
        threading.Thread(target=_kickoff, daemon=True).start()

    def on_auto_match_end(self, result):
        """LogWatcher 线程回调：检测到比赛结束(比分已解析)，切回主线程全自动结算。"""
        self._ui(self._do_auto_settle, result)

    def on_auto_crash(self, result):
        """LogWatcher 线程回调：检测到游戏进程消失（闪退）→ 先自动重开续算，
        多次重开失败才按闪退前比分兜底结算。"""
        self._ui(self._handle_interruption, "游戏闪退", result)

    def on_auto_disconnect(self, stats):
        """LogWatcher 线程回调：检测到断线/进服失败 → 自动重连（不再直接结算）。"""
        self._ui(self._handle_interruption, "断线/进服失败", stats)

    def _ui(self, fn, *args):
        for _ in range(6):
            try:
                self.root.after(0, lambda: fn(*args))
                return True
            except RuntimeError:
                time.sleep(0.05)
        return False

    # ─── 断线/闪退 自动重连（比分与击杀续算） ───
    @staticmethod
    def _merge_carry(carry, stats):
        """把一次中断前已统计的比分/击杀/死亡累加进 carry（不含重复的历史部分）。"""
        base = {"ct": 0, "t": 0, "kills": {}, "deaths": 0, "sessions": 0, "my_team": None}
        if isinstance(carry, dict):
            for k in ("ct", "t", "deaths", "sessions", "my_team"):
                if carry.get(k) is not None:
                    base[k] = carry[k]
            if isinstance(carry.get("kills"), dict):
                base["kills"] = {int(w): int(n) for w, n in carry["kills"].items()}
        if isinstance(stats, dict):
            base["ct"] += int(stats.get("ct", 0) or 0)
            base["t"] += int(stats.get("t", 0) or 0)
            base["deaths"] += int(stats.get("deaths", 0) or 0)
            if stats.get("my_team"):
                base["my_team"] = stats["my_team"]
            k = stats.get("kills")
            if k is None:
                k = stats.get("kills_by_weapon")
            if isinstance(k, dict):
                for w, n in k.items():
                    base["kills"][int(w)] = base["kills"].get(int(w), 0) + int(n)
        base["sessions"] += 1
        return base

    def _handle_interruption(self, kind, stats):
        """统一处理断线/闪退：累计中断前统计 → 软重连 → 重开同图续算 → 兜底结算。"""
        if self._settling or self._recovering:
            return
        if not self._session_active:
            self.log(f"ℹ️ 检测到{kind}，但当前没有进行中的对局，已忽略", "orange")
            log(f"中断事件[{kind}]：_session_active=False，已忽略。stats={stats}")
            self._restart_watcher(carry=self._carry)
            return
        carry = self._merge_carry(self._carry, stats)
        self._carry = carry
        save_app_carry(carry)          # 落盘：程序若在结算前被关掉，这部分进度也不丢
        log(f"中断事件[{kind}]：累计 carry = {carry}")
        self.log_separator()
        self.log(f"⚠️ 检测到{kind}：中断前 CT {carry['ct']} : T {carry['t']}，"
                 f"击杀 {sum(carry['kills'].values())}，阵亡 {carry['deaths']}，"
                 f"队伍 {carry.get('my_team') or '未知'}", "prize")
        if self.recover_attempts >= RECONNECT_MAX_ATTEMPTS:
            self.log(f"❌ 本局已自动重连 {self.recover_attempts} 次仍未打完，"
                     f"按中断前比分兜底结算", "red")
            self._do_fallback_settle(carry)
            return
        self.recover_attempts += 1
        self._recovering = True
        if self._is_csgo_running():
            self.log("🔌 游戏进程仍在运行，尝试把客户端重新连回本地服务器"
                     "（服务器没关的话比分保持连续）...", "cyan")
            threading.Thread(target=self._recover_soft, args=(carry,), daemon=True).start()
        else:
            self.log("♻️ 游戏进程已退出，准备重开同一张地图继续对局...", "orange")
            threading.Thread(target=self._recover_restart, args=(carry,), daemon=True).start()

    @staticmethod
    def _netcon_send(cmds, timeout=3):
        """向 NetConsole 端口发送若干控制台命令，返回是否发送成功。"""
        try:
            import socket
            sock = socket.create_connection(("127.0.0.1", NETCON_PORT), timeout=timeout)
            sock.settimeout(1)
            try:
                for cmd in cmds:
                    sock.sendall((cmd + "\n").encode("utf-8"))
                try:
                    while sock.recv(4096):
                        pass
                except socket.timeout:
                    pass
            finally:
                sock.close()
            return True
        except Exception:
            return False

    def _soft_reconnect(self, timeout=SOFT_RECONNECT_TIMEOUT):
        """客户端重连回仍在运行的本地服务器（connect 127.0.0.1:27015）。
        以日志中新出现的、带玩家 SteamID 的行判定成功。阻塞函数：必须在子线程调用。"""
        if not self._is_csgo_running():
            return False
        try:
            pos = os.path.getsize(CONSOLE_LOG)
        except OSError:
            pos = 0
        if not self._netcon_send(["retry", f"connect 127.0.0.1:{SERVER_PORT}"]):
            return False
        deadline = time.time() + max(5, timeout)
        while time.time() < deadline:
            time.sleep(1)
            try:
                size = os.path.getsize(CONSOLE_LOG)
            except OSError:
                continue
            if size < pos:
                pos = 0          # 日志被重写：从头看
            if size <= pos:
                continue
            try:
                with open(CONSOLE_LOG, 'rb') as f:
                    f.seek(pos)
                    chunk = f.read().decode('utf-8', errors='ignore')
            except OSError:
                continue
            pos = size
            if PLAYER_STEAMID in chunk and ("connected" in chunk
                                            or "switched from team" in chunk
                                            or "killed" in chunk):
                return True
        return False

    def _recover_soft(self, carry):
        """子线程：软重连 → 回主线程判定结果。"""
        ok = self._soft_reconnect()
        self._ui(self._recover_soft_done, carry, ok)

    def _recover_soft_done(self, carry, ok):
        if not self._session_active:
            self._recovering = False
            self._restart_watcher(carry=self._carry)
            return
        if ok:
            self.log("✅ 已重新连回原服务器（比分保持连续，断线前的击杀/阵亡继续累计）", "green")
            # 是同一个服务器：比分不能累加，但击杀/阵亡要带上（新监测器从零开始统计）
            self._carry = {"ct": 0, "t": 0,
                           "kills": dict(carry.get("kills") or {}),
                           "deaths": int(carry.get("deaths", 0) or 0),
                           "sessions": int(carry.get("sessions", 1) or 1),
                           "my_team": carry.get("my_team")}
            self._restart_watcher(carry=self._carry)
            self._recovering = False
            self.log("（继续打完这一局，结束后按累计比分/击杀自动结算）", "separator")
            return
        self.log("⚠️ 原服务器已不可用，改为重开同一张地图继续（中断前比分/击杀计入本局）", "orange")
        threading.Thread(target=self._recover_restart, args=(carry,), daemon=True).start()

    def _recover_restart(self, carry):
        """子线程：关闭旧进程 → 重开同一张地图 → 断线前统计累计进本局。"""
        map_file = self.last_map_file
        if not map_file:
            self._ui(self._recover_failed, carry, "缺少地图信息")
            return
        # 1. 旧进程还在就先关掉，确保开出的是新的一局
        if self._is_csgo_running():
            self._ui(self.log, "⏻ 关闭旧进程...", "orange")
            self._netcon_send(["quit"])
            for _ in range(20):
                if not self._is_csgo_running():
                    break
                time.sleep(1)
            if self._is_csgo_running():
                try:
                    subprocess.run(["taskkill", "/F", "/IM", "csgo.exe"],
                                   capture_output=True, timeout=5)
                except Exception:
                    pass
                for _ in range(10):
                    if not self._is_csgo_running():
                        break
                    time.sleep(1)
        # 2. 把中断前比分/击杀/阵亡写进 cfg，开局由插件灌回引擎；carry 只保留击杀/阵亡（比分引擎已续上）
        if write_restore_cfg(carry):
            cont_carry = {
                "ct": 0,
                "t": 0,
                "kills": dict(carry.get("kills") or {}),
                "deaths": int(carry.get("deaths", 0) or 0),
                "sessions": int(carry.get("sessions", 1) or 1),
                "my_team": carry.get("my_team"),
            }
            msg = (f"♻️ 重开 {self.last_map_name or map_file}：进入后比分恢复 "
                   f"CT {carry['ct']} : T {carry['t']}，击杀 {sum(carry['kills'].values())}、"
                   f"阵亡 {carry['deaths']}，全员金钱 {RESTORE_MONEY}，打完再结算")
        else:
            cont_carry = carry
            msg = (f"♻️ 重开 {self.last_map_name or map_file}：中断前 CT {carry['ct']} : T {carry['t']}、"
                   f"击杀 {sum(carry['kills'].values())}、阵亡 {carry['deaths']} 已计入本局，打完再结算")
        self._carry = cont_carry
        if not self._ui(self._restart_watcher, cont_carry):
            log("自动重开中止：无法切回主线程")
            self._recovering = False
            return
        self._ui(self.log, msg, "cyan")
        time.sleep(1.5)
        # 启动放子线程（与手动建房一致，避免等待进程时卡住界面）
        mcfg = self.last_mode_cfg or ((0, 1), [], None)
        threading.Thread(target=self._launch_recover_restart,
                         args=(map_file, mcfg[0], mcfg[1], mcfg[2],
                               getattr(self, "last_mode_name", None)),
                         daemon=True).start()

    def _launch_recover_restart(self, map_file, mode=(0, 1), extra_cfg=None,
                                mapgroup=None, mode_name=None):
        """子线程：重开游戏建房，完成后回主线程收尾。"""
        try:
            self._launch_bot_server(map_file, mode=mode, extra_cfg=extra_cfg,
                                    mapgroup=mapgroup, mode_name=mode_name)
        finally:
            self._ui(self._recover_done)

    def _recover_done(self):
        """自动重开的收尾（主线程）：解除重连中标记；若进程起不来则兜底结算。"""
        self._recovering = False
        if not self._is_csgo_running():
            self.root.after(5000, self._recover_check_alive)

    def _recover_check_alive(self):
        """重开 5 秒后复查：进程若仍不存在，说明重开失败，按中断前比分兜底结算。"""
        if self._is_csgo_running() or not self._session_active:
            return
        self._recover_failed(self._carry, "重开游戏失败")

    def _recover_failed(self, carry, why):
        """自动重连/重开都失败：按中断前比分兜底结算（不让已打出的战绩白费）。"""
        self._recovering = False
        self.log(f"❌ 自动重连失败（{why}），按中断前比分兜底结算", "red")
        self._do_fallback_settle(carry)

    def _do_fallback_settle(self, carry):
        """用中断前的比分/击杀兜底结算（携带断线续算信息）。"""
        if self._settling:
            return
        carry = carry or {}
        team = carry.get("my_team")
        if not team and getattr(self, 'watcher', None):
            team = self.watcher.player_team
        self._session_active = False
        self._do_auto_settle({
            "ct": int(carry.get("ct", 0) or 0),
            "t": int(carry.get("t", 0) or 0),
            "my_team": team,
            "kills_by_weapon": dict(carry.get("kills") or {}),
            "deaths": int(carry.get("deaths", 0) or 0),
            "carry": carry if carry.get("sessions") else None,
        }, crash=True)

    def _do_auto_settle(self, result, crash=False):
        """全自动结算：根据日志解析的比分计算经验与掉落。
        crash=True 表示游戏闪退（进程消失），按闪退前一刻比分提前结算。"""
        if getattr(self, '_settling', False):
            return
        self._settling = True
        # 记录比赛结束时刻，用于「结束 12 秒后再退出游戏」的延迟计算
        self._match_end_ts = time.time()

        mode = result.get("mode", "匹配")
        ct, t = result["ct"], result["t"]
        my_team = result["my_team"]

        team_cn = "CT" if my_team == "CT" else "T"
        carry = result.get("carry")
        carry_note = ""
        if isinstance(carry, dict) and carry.get("sessions"):
            carry_note = (f"（含中断前 {carry.get('sessions')} 次续算："
                          f"比分 +{carry.get('ct', 0)}:{carry.get('t', 0)}，"
                          f"击杀 +{sum((carry.get('kills') or {}).values())}，"
                          f"阵亡 +{carry.get('deaths', 0)}）")
        self.log_separator()
        if crash:
            self.log(f"⚠️ 按最后一刻比分结算："
                     f"CT {ct} : T {t}，你所在队伍 {team_cn}{carry_note}", "prize")
        else:
            self.log(f"检测到比赛结束：比分 CT {ct} : T {t}，你所在队伍 {team_cn}，"
                     f"模式 {mode}", "cyan")
        if my_team not in ("CT", "TERRORIST"):
            # 以前这里直接 return：闪退/换边后拿不到队伍 → 整局白打、击杀数显示 0。
            # 现在改成「能确定的先给」：击杀、阵亡、经验、金币、暗金计数照发，
            # 只跳过依赖胜负的段位分与地图倍率。
            self._settle_unknown_team(result, crash)
            return

        if my_team == "CT":
            my_score, opp_score = ct, t
        else:
            my_score, opp_score = t, ct

        won = my_score > opp_score
        perfect = opp_score == 0 and my_score > 0
        # 预览（与 do_settlement 内部计算保持一致）：经验 = 15×得分×模式倍率×(连胜倍数×零封倍数)
        preview = load_save()
        mode_n = _normalize_mode(mode)
        prog = preview.get("mode_progress", {}).get(mode_n, {"level": 0, "win_streak": 0})
        cur_level = prog.get("level", 0)
        ws = prog.get("win_streak", 0)
        new_ws = ws + 1 if won else (0 if my_score < opp_score else ws)
        sm = min(1 + max(new_ws - 1, 0) * 0.5, 3.0)
        perfect_mult = 2 if perfect else 1
        cfg = MODE_PROGRESS_CFG.get(mode_n, MODE_PROGRESS_CFG[MATCH_MODES[0]])
        gain = round((15 * my_score) * cfg["xp_mult"] * (sm * perfect_mult))
        mult_parts = []
        if won and self.map_bonus > 0:
            mult_parts.append(f"+{self.map_bonus}(地图)")
        if perfect:
            mult_parts.append("×2(零封)")
        if sm > 1:
            mult_parts.append(f"×{sm:g}(连胜)")
        self.log(f"你方得分 {my_score}，对方 {opp_score}，经验 = 15×{my_score}"
                 f"×({('×'.join(mult_parts) if mult_parts else '1')}) = {gain}", "cyan")
        if not won:
            self.log("⚠️ 本局未获胜，不享受地图加成（+0）", "red")

        def task():
            try:
                r = do_settlement(mode, my_score, opp_score, self.map_bonus,
                                  kills_by_weapon=result.get("kills_by_weapon", {}),
                                  deaths=result.get("deaths", 0),
                                  interrupted=result.get("carry"),
                                  apply_stattrak=True,
                                  round_events=result.get("round_events"))
                self.root.after(0, lambda: self._auto_settle_done(r, mode, crash))
            except Exception as e:
                self.root.after(0, lambda e=e: self._auto_settle_error(str(e)))

        threading.Thread(target=task, daemon=True).start()

    def _settle_unknown_team(self, result, crash=False):
        """拿不到玩家队伍时的兜底结算：不再整局丢弃。
        击杀/阵亡/经验/金币/暗金(StatTrak)计数照常发放；只跳过段位分与地图倍率
        （这两项依赖胜负，判断不了就不给，避免算错）。"""
        mode = result.get("mode", "匹配")
        ct, t = result.get("ct", 0), result.get("t", 0)
        kills = result.get("kills_by_weapon") or {}
        deaths = int(result.get("deaths", 0) or 0)
        total_kills = sum(kills.values())
        self.log("⚠️ 无法判断你所在队伍（闪退/换边后日志里没有阵营记录），"
                 "本次按「不看胜负」兜底结算：", "red")
        self.log(f"   发放 击杀 {total_kills} 对应的金币与暗金计数、阵亡 {deaths}、经验与掉落；"
                 f"跳过段位分与地图倍率（需要知道胜负）", "cyan")
        self.log(f"   本局比分 CT {ct} : T {t}（你方是哪一边未知）", "cyan")
        # 比分原样传入（界面按真实比分显示），但 skip_rank=True 保证：
        # 不结算段位分、不改连胜、不享受地图倍率、不按零封翻倍 —— 算不出胜负的都不算。
        my_score, opp_score = ct, t

        def task():
            try:
                r = do_settlement(mode, my_score, opp_score, 1,
                                  kills_by_weapon=kills, deaths=deaths,
                                  interrupted=result.get("carry"),
                                  skip_rank=True, apply_stattrak=True,
                                  round_events=result.get("round_events"))
                r["team_unknown"] = True
                self.root.after(0, lambda: self._auto_settle_done(r, mode, crash))
            except Exception as e:
                self.root.after(0, lambda e=e: self._auto_settle_error(str(e)))

        threading.Thread(target=task, daemon=True).start()

    def _auto_settle_error(self, msg):
        self._settling = False
        self._error("自动结算失败", msg)
        self.log("（已恢复监测，等待下一局）", "separator")
        self._restart_watcher()

    def _auto_settle_done(self, r, mode, crash=False):
        self._settling = False
        self._settle_done(r, auto=True)
        if crash:
            self.log("（本局按中断前比分兜底结算，断线续算部分已计入）", "separator")
        else:
            self.log("（本局由游戏日志自动检测比分结算）", "separator")
        if isinstance(r, dict) and r.get("stattrak_note"):
            self.log(f"🔫 {r['stattrak_note']}", "prize")
        # 打完自动关闭服务器；结算后重启监测，等待下次建房后的比赛
        self._restart_watcher()

    def _restart_watcher(self, carry=None):
        """重启日志监测。carry = 断线续算内容（断线前的比分/击杀/死亡，带进本局结算）。"""
        if getattr(self, 'watcher', None):
            self.watcher.stop()
        if carry is None:
            carry = self._carry
        self.watcher = LogWatcher(CONSOLE_LOG, self.on_auto_match_end,
                                  on_crash=self.on_auto_crash,
                                  on_disconnect=self.on_auto_disconnect,
                                  carry=carry)
        self.watcher.dz_mode = self._dz_active
        self.watcher.on_dz_enter = self._on_dz_enter if self._dz_active else None
        self.watcher.mode_hint = self.mode_var.get()
        self.watcher.start()

    def _quit_server(self, callback=None):
        """打完自动关闭服务器：优先 NetConsole 发送 quit 优雅退出，
        失败则直接结束 csgo.exe 进程。全部关闭完成后调用 callback
        （用于在主线程弹地图匹配窗口）。

        安全校验：只有当 csgo.exe 确实是**本程序启动的那一个**时才关，
        否则宁可不关也不误杀（避免把玩家自己开的游戏当成结算后的服务器关掉）。"""
        if not self._is_csgo_running():
            self.log("⏻ 服务器已不在运行，无需关闭", "green")
            if callback:
                self.root.after(100, callback)
            return
        launched = getattr(self, '_launched_csgo_pid', None)
        if launched is not None:
            running = _csgo_process_pids()
            if running and launched not in running:
                log(f"跳过自动关服：运行中的 csgo.exe PID {sorted(running)} "
                    f"不是本程序启动的 {launched}")
                self.log(f"ℹ️ 检测到运行中的 csgo.exe 不是本程序启动的那一个"
                         f"（PID {sorted(running)} vs {launched}），已跳过自动关服，"
                         f"避免误杀你的游戏", "orange")
                if callback:
                    self.root.after(100, callback)
                return
        try:
            import socket
            sock = socket.create_connection(("127.0.0.1", NETCON_PORT), timeout=3)
            try:
                sock.sendall(b"quit\n")
            finally:
                sock.close()
            self.log("⏻ 已发送 quit，正在关闭服务器...", "green")
            # 等游戏进程完全退出后再弹地图（最多等 30 秒）
            def _wait_quit():
                for _ in range(30):
                    if not self._is_csgo_running():
                        break
                    time.sleep(1)
                if callback:
                    self.root.after(0, callback)
            threading.Thread(target=_wait_quit, daemon=True).start()
        except Exception:
            self.log("⏻ 远程关闭失败，直接结束 csgo.exe 进程", "orange")
            try:
                subprocess.run(["taskkill", "/F", "/IM", "csgo.exe"],
                               capture_output=True, timeout=5)
                self.log("⏻ 服务器已关闭", "green")
            except Exception as e:
                self.log(f"❌ 关闭服务器失败：{e}", "red")
            if callback:
                self.root.after(100, callback)

    # ─── 抽奖 ───
    def on_lottery(self):
        def task():
            ok, msg, labels = do_lottery_multi(1)
            self.root.after(0, lambda: self._lottery_done(ok, msg, labels, "单发", animate=True))
        threading.Thread(target=task, daemon=True).start()

    def on_lottery_ten(self):
        def task():
            ok, msg, labels = do_lottery_multi(10)
            self.root.after(0, lambda: self._lottery_done(ok, msg, labels, "十连", animate=True))
        threading.Thread(target=task, daemon=True).start()

    def _lottery_done(self, ok, msg, labels, mode, animate=False):
        if ok:
            self.log(msg, "prize")
            for label in labels:
                self.log(f"  {mode}: {label}", "prize")
        else:
            self.log(msg, "red")
            messagebox.showwarning("抽奖", msg, parent=self._grab_owner())
        self._refresh_status()
        self._refresh_shop_pending()
        if ok and animate and labels:
            # 陪跑池 = 抽奖自身的概率池（真可能出现的东西）
            self._show_lottery_animation(labels, mode, pool=_lottery_filler_label)

    # ─── 开箱/抽奖动画（纯文字 + 稀有度底色，不依赖图片） ───
    def _show_lottery_animation(self, labels, mode="单发", pool=None):
        """抽奖/商店：单发走横向滚动定格，多件直接铺稀有度色块。
        pool = 本次「真实可能产出」的 label 生成函数（陪跑格只从该池里抽）。"""
        items = [(_pretty_label(lbl), _label_rarity(lbl)) for lbl in labels]
        self._reveal(items, title=("开箱动画" if len(items) == 1 else f"{mode}结果"),
                     spin=(len(items) == 1), pool=pool)

    def _grab_owner(self):
        """当前持有 grab 的窗口（没有则 None）。"""
        try:
            w = self.root.grab_current()
        except tk.TclError:
            return None
        try:
            if w is not None and w.winfo_exists():
                return w
        except tk.TclError:
            pass
        return None

    def _make_dialog(self):
        dlg = tk.Toplevel(self.root)
        dlg.withdraw()
        size = {"w": 0, "h": 0}
        _orig_geometry = dlg.geometry

        def _geometry(g=None):
            if g is not None:
                mm = re.match(r'(\d+)x(\d+)', g)
                if mm:
                    size["w"] = int(mm.group(1))
                    size["h"] = int(mm.group(2))
            return _orig_geometry(g)

        dlg.geometry = _geometry

        def show():
            try:
                if not dlg.winfo_exists():
                    return
                dlg.update_idletasks()
                if size["w"] > 1:
                    w = size["w"]
                    h = size["h"]
                else:
                    w = dlg.winfo_reqwidth()
                    h = dlg.winfo_reqheight()
                sw = dlg.winfo_screenwidth()
                sh = dlg.winfo_screenheight()
                x = max(0, (sw - w) // 2)
                y = max(0, (sh - h) // 2)
                _orig_geometry(f"+{x}+{y}")
                dlg.deiconify()
            except tk.TclError:
                pass

        dlg.after_idle(show)
        return dlg

    def _popup_raise(self, dlg):
        """把弹窗提到最上层：顶置 + 抢焦点 + 接管原有 grab，返回「还原函数」。

        商店/汰换等页面自己拿着 grab 时，新弹窗会被压在它们下面、按钮也点不动，
        所以这里先释放原窗口的 grab 并接管，弹窗关闭后再把 grab 还给原窗口。"""
        prev = self._grab_owner()
        if prev is not None and prev is not dlg:
            try:
                prev.grab_release()
            except tk.TclError:
                pass
        else:
            prev = None
        try:
            dlg.lift()
            dlg.focus_force()
            dlg.attributes("-topmost", True)
            dlg.grab_set()
        except tk.TclError:
            pass

        def restore():
            try:
                if dlg.winfo_exists():
                    dlg.grab_release()
                    dlg.attributes("-topmost", False)
            except tk.TclError:
                pass
            if prev is not None:
                try:
                    if prev.winfo_exists():
                        prev.lift()
                        prev.grab_set()
                except tk.TclError:
                    pass

        return restore

    def _reveal(self, items=None, title="获得物品", spin=False, rows=None, lines=None,
                headline=None, note=None, btn_text="✓ 收下", auto_close=15000, pool=None):
        """统一「获得/结果」窗口（仿游戏「新物品」卡片，纯文字 + 稀有度配色，不依赖图片）。
        items    [(展示文字, 稀有度)]   1 件 + spin=True 时横向滚动定格，多件铺「新物品」卡片
        rows     [(名称, 值, 备注)]     数值拆解行
        lines    [纯文本]              明细行（如出售清单/汰换明细）
        headline 顶部大字（如 +1250 金币）
        note     底部小字提示
        pool     滚动动画陪跑格的候选池（返回原始 label 的函数），
                 不传则按抽奖池兜底；商店/汰换请传各自真实的池
        """
        dlg = self._make_dialog()
        dlg.title(title)
        dlg.configure(bg="#1a1a2e")
        dlg.transient(self.root)
        dlg.resizable(False, False)
        state = {"done": False, "restore": None}

        def fit():
            """按内容尺寸重新居中：动画结束后卡片变高，按钮也不会被挤到窗口外。"""
            try:
                if not dlg.winfo_exists():
                    return
                dlg.update_idletasks()
                w, h = dlg.winfo_reqwidth(), dlg.winfo_reqheight()
                sw, sh = dlg.winfo_screenwidth(), dlg.winfo_screenheight()
                dlg.geometry(f"+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 2)}")
            except tk.TclError:
                pass

        def close():
            if state["done"]:
                return
            state["done"] = True
            try:
                dlg.destroy()
            except tk.TclError:
                pass
            restore = state.get("restore")
            if callable(restore):
                restore()

        dlg.protocol("WM_DELETE_WINDOW", close)

        tk.Label(dlg, text=title, font=("Microsoft YaHei", 14, "bold"),
                 fg="#FFD700", bg="#1a1a2e").pack(pady=(14, 4))
        holder = tk.Frame(dlg, bg="#1a1a2e")
        holder.pack(fill="x")

        btn = tk.Button(dlg, text=btn_text, font=("Microsoft YaHei", 11, "bold"),
                        bg="#2ecc71", fg="white", bd=0, padx=26, pady=6,
                        cursor="hand2", activebackground="#27ae60", command=close)

        def roll_finished():
            try:
                btn.config(state="normal", text=btn_text)
            except tk.TclError:
                return
            dlg.after(20, fit)      # 定格卡片插入后重新居中，保证按钮留在窗口内

        items = list(items or [])
        if len(items) == 1 and spin:
            btn.config(state="disabled", text="🎰 开箱中...")
            self._draw_item_roll(holder, items[0], pool=pool,
                                 alive=lambda: not state["done"],
                                 on_finish=roll_finished)
        elif items:
            self._draw_item_grid(holder, items)

        if headline or rows or lines or note:
            self._draw_result_rows(dlg, headline, rows, lines, note)
        btn.pack(pady=(6, 14))

        fit()
        # 置顶 + 接管 grab：从商店等自己带 grab 的页面弹出时也能显示在最上面
        state["restore"] = self._popup_raise(dlg)
        if auto_close:
            dlg.after(auto_close, close)

    # ───「新物品」卡片（仿游戏里开箱/掉落弹出的样式，纯文字 + 稀有度配色） ───
    def _draw_newitem_card(self, parent, text, rarity, big=False, tag="新物品"):
        """一张「新物品」卡片：稀有度色描边 + 左上角「新物品」角标 + 大字物品名 + 稀有度名。
        big=True 单件定格后的大卡片；big=False 多件列表里的小卡片。"""
        color = _rarity_color(rarity)
        border = tk.Frame(parent, bg=color, padx=2, pady=2)   # 2px 稀有度色描边
        border.pack(fill="x", pady=3)
        card = tk.Frame(border, bg="#0d1622")
        card.pack(fill="both", expand=True)
        top = tk.Frame(card, bg="#0d1622")
        top.pack(fill="x", padx=(12 if big else 8), pady=(6, 0))
        tk.Label(top, text=tag, font=("Microsoft YaHei", 8, "bold"),
                 bg=color, fg="#101018", padx=5).pack(side="left")
        tk.Label(top, text=_rarity_name(rarity), font=("Microsoft YaHei", 8, "bold"),
                 bg="#0d1622", fg=color).pack(side="right")
        tk.Label(card, text=text,
                 font=("Microsoft YaHei", 14 if big else 10, "bold"),
                 bg="#0d1622", fg="#ffffff", wraplength=560 if big else 380,
                 justify="center").pack(padx=(30 if big else 14), pady=(4, 10))
        return card

    def _draw_item_grid(self, holder, items):
        """多件结果：每件一张「新物品」卡片（超过 6 件给滚动条）。"""
        wrap = tk.Frame(holder, bg="#1a1a2e")
        wrap.pack(padx=18, pady=(0, 6))
        visible = min(6, max(1, len(items)))
        canvas = tk.Canvas(wrap, bg="#1a1a2e", highlightthickness=0,
                           width=440, height=visible * 64)
        canvas.pack(side="left")
        box = tk.Frame(canvas, bg="#1a1a2e")
        canvas.create_window((0, 0), window=box, anchor="nw", width=438)
        for text, rar in items:
            self._draw_newitem_card(box, text, rar)
        box.update_idletasks()
        canvas.configure(scrollregion=canvas.bbox("all"))
        if len(items) > 6:
            bar = tk.Scrollbar(wrap, orient="vertical", command=canvas.yview)
            canvas.configure(yscrollcommand=bar.set)
            bar.pack(side="right", fill="y")

            def _wheel(event):
                canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")

            def _bind_wheel(w):
                w.bind("<MouseWheel>", _wheel)
                for child in w.winfo_children():
                    _bind_wheel(child)

            _bind_wheel(box)
            _bind_wheel(canvas)

    def _draw_result_rows(self, parent, headline, rows, lines, note):
        """数值拆解行 + 明细文本行 + 底部提示（各结果窗口共用）。"""
        if headline:
            tk.Label(parent, text=headline, font=("Microsoft YaHei", 15, "bold"),
                     fg="#2ecc71", bg="#1a1a2e").pack(pady=(2, 4))
        if rows:
            grid = tk.Frame(parent, bg="#16213e")
            grid.pack(fill="x", padx=18, pady=6)
            for i, row in enumerate(rows):
                k = row[0] if len(row) > 0 else ""
                v = row[1] if len(row) > 1 else ""
                nt = row[2] if len(row) > 2 else ""
                tk.Label(grid, text=str(k), font=("Microsoft YaHei", 10),
                         fg="#8899aa", bg="#16213e").grid(row=i, column=0, sticky="w",
                                                          padx=(10, 8), pady=1)
                tk.Label(grid, text=str(v), font=("Microsoft YaHei", 11, "bold"),
                         fg="#FFD700", bg="#16213e").grid(row=i, column=1, sticky="w",
                                                          padx=(0, 12), pady=1)
                if nt:
                    tk.Label(grid, text=str(nt), font=("Microsoft YaHei", 9),
                             fg="#9aa5b1", bg="#16213e").grid(row=i, column=2,
                                                              sticky="w", padx=(0, 12), pady=1)
        if lines:
            box = tk.Text(parent, height=min(8, max(2, len(lines))), width=48,
                          bg="#0f3460", fg="#e6e6e6", bd=0, relief="flat",
                          font=("Microsoft YaHei", 9), wrap="word",
                          cursor="arrow", padx=6, pady=4)
            box.pack(fill="x", padx=18, pady=(0, 4))
            for ln in lines:
                box.insert("end", f" {ln}\n")
            box.config(state="disabled")
        if note:
            tk.Label(parent, text=note, font=("Microsoft YaHei", 9), fg="#7f8c8d",
                     bg="#1a1a2e", wraplength=560, justify="left").pack(
                     anchor="w", padx=18, pady=(2, 0))

    def _draw_item_roll(self, holder, winner, alive, on_finish, pool=None):
        """单件：横向奖池滚动减速，把结果格停在中央指针下。
        winner = (展示文字, 稀有度)；alive() 判定窗口是否还在；on_finish 动画结束回调。
        pool() 返回陪跑格的原始 label —— 只从「本次真实可能产出」里抽，不随机跨类别。"""
        w_text, w_rar = winner
        cw, ch = 104, 116          # 单个格子宽高
        canvas_w = 660
        total_cells = 46
        win_index = total_cells - 3
        canvas = tk.Canvas(holder, width=canvas_w, height=ch + 18, bg="#0f3460",
                           highlightthickness=0)
        canvas.pack(padx=14, pady=(8, 4))
        # 造奖池：除中奖格外都是"陪跑"，只从本次操作真实可能的产出池里抽
        # （买刀只会出现刀、5 级汰换只会出现刀/手套、抽奖按抽奖概率池）
        cells = []
        used = {w_text}                       # 已用展示文字：陪跑格尽量不重复，也不与中奖格撞车
        for i in range(total_cells):
            if i == win_index:
                cells.append((w_text, w_rar))
                continue
            text, rar = "—", None
            for _try in range(6):             # 最多重抽 6 次避重；池子太小抽不出新的就用最后的
                lbl = ""
                try:
                    if pool:
                        lbl = pool() or ""
                except Exception:
                    lbl = ""
                if not lbl:                   # 没给池子或池子为空 → 退回抽奖池兜底
                    try:
                        lbl = _lottery_filler_label() or ""
                    except Exception:
                        lbl = ""
                text = _pretty_label(lbl) or "—"
                rar = _label_rarity(lbl)
                if text == "—" or text not in used:
                    break
            used.add(text)
            cells.append((text, rar))
        for i, (text, rar) in enumerate(cells):
            x = i * cw
            canvas.create_rectangle(x + 3, 6, x + cw - 3, ch + 6,
                                    fill=_rarity_color(rar), outline="#101018",
                                    width=1, tags="cell")
            canvas.create_text(x + cw / 2, ch / 2 + 6, text=text,
                               width=cw - 18, justify="center",
                               font=("Microsoft YaHei", 8), fill="#101018",
                               tags="cell")
        # 中央指针（不随奖池移动）
        canvas.create_line(canvas_w / 2, 0, canvas_w / 2, ch + 14,
                           fill="#FFD700", width=2)

        final_off = win_index * cw - (canvas_w // 2 - cw // 2)
        duration = 3.2
        t0 = time.time()
        pos = {"off": 0.0}

        def finish():
            canvas.create_rectangle(canvas_w / 2 - cw / 2 + 1, 4,
                                    canvas_w / 2 + cw / 2 - 1, ch + 8,
                                    outline="#FFD700", width=3)
            self._draw_newitem_card(holder, w_text, w_rar, big=True)
            on_finish()

        def frame():
            if not alive():
                return
            p = min(1.0, (time.time() - t0) / duration)
            off = final_off * (1 - (1 - p) ** 3)      # 先快后慢
            canvas.move("cell", pos["off"] - off, 0)
            pos["off"] = off
            if p < 1.0:
                canvas.after(16, frame)
            else:
                finish()

        canvas.after(60, frame)

    # ─── 列表滚动辅助（勾选/选中后保持滚动位置，支持鼠标滚轮） ───
    @staticmethod
    def _wheel_scroll(widget, event):
        """鼠标滚轮滚动：滚轮一格 = 列表 3 行（向上 -3 / 向下 +3）。
        Windows 上 event.delta 为 120 的整数倍；返回 "break" 避免事件继续上抛。"""
        delta = getattr(event, "delta", 0)
        if delta == 0:
            return "break"
        widget.yview_scroll(-3 if delta > 0 else 3, "units")
        return "break"

    @staticmethod
    def _restore_yview(get_view, set_view, rebuild):
        """重建列表内容前后保持纵向滚动位置，避免「点一个物品就跳回最上面」。
        返回 (重建前的滚动位置, 重建后的滚动位置)。"""
        before = get_view()
        rebuild()
        set_view(before[0] if before else 0.0)
        return before, get_view()

    # ─── 汰换系统 ───
    def on_tradeup(self):
        """打开汰换入口窗口：显示 6 个稀有度按钮，点击进入对应选择。"""
        dlg = self._make_dialog()
        dlg.title("汰换系统")
        dlg.configure(bg="#1a1a2e")
        dlg.resizable(False, False)
        dlg.transient(self.root)
        dlg.grab_set()

        tk.Label(dlg, text="选择要汰换的稀有度", font=("Microsoft YaHei", 13, "bold"),
                 fg="#FFD700", bg="#1a1a2e").pack(pady=(14, 2))
        tk.Label(dlg, text="CSGO 汰换规则：1~4 级需 10 件，5 级需 5 件，6 级（刀/手套）需 3 件",
                 font=("Microsoft YaHei", 9), fg="#aaaaaa", bg="#1a1a2e").pack(pady=(0, 8))

        frame = tk.Frame(dlg, bg="#1a1a2e")
        frame.pack(padx=18, pady=6)

        def choose(r):
            dlg.destroy()
            self._open_tradeup_select(r)

        for i in range(1, 7):
            name, color = RARITY_INFO[i]
            btn = tk.Button(frame, text=f"{i}\n{name}",
                            font=("Microsoft YaHei", 10, "bold"),
                            bg=color, fg="white", bd=0, width=6,
                            padx=6, pady=10, cursor="hand2",
                            command=lambda r=i: choose(r))
            btn.grid(row=0, column=i - 1, padx=5)

        tk.Button(dlg, text="关闭", font=("Microsoft YaHei", 10),
                  bg="#34495e", fg="white", bd=0, padx=15, pady=6,
                  cursor="hand2", command=dlg.destroy).pack(pady=10)

    def _open_tradeup_select(self, rarity):
        """打开指定稀有度的物品多选窗口。"""
        name, color = RARITY_INFO[rarity]
        need = TRADE_UP_NEEDED[rarity]
        items = get_tradeup_items(rarity)

        dlg = self._make_dialog()
        dlg.title(f"汰换 - 稀有度{rarity}（{name}）")
        dlg.configure(bg="#1a1a2e")
        dlg.geometry("620x540")
        dlg.transient(self.root)
        dlg.grab_set()

        info = tk.Frame(dlg, bg="#1a1a2e")
        info.pack(fill="x", padx=12, pady=(10, 4))
        tk.Label(info, text=f"稀有度 {rarity}（{name}）  需选择 {need} 件",
                 font=("Microsoft YaHei", 12, "bold"), fg=color, bg="#1a1a2e").pack(side="left")
        count_lbl = tk.Label(info, text=f"已选 0 / {need}",
                             font=("Microsoft YaHei", 11, "bold"),
                             fg="#FFD700", bg="#1a1a2e")
        count_lbl.pack(side="right")

        if not items:
            tk.Label(dlg, text="该稀有度下没有可汰换的武器", font=("Microsoft YaHei", 12),
                     fg="#e74c3c", bg="#1a1a2e").pack(pady=40)
            tk.Button(dlg, text="关闭", font=("Microsoft YaHei", 10),
                      bg="#34495e", fg="white", bd=0, padx=15, pady=6,
                      cursor="hand2", command=dlg.destroy).pack(pady=8)
            return

        container = tk.Frame(dlg, bg="#16213e")
        container.pack(fill="both", expand=True, padx=12, pady=6)
        canvas = tk.Canvas(container, bg="#16213e", highlightthickness=0)
        scroll = tk.Scrollbar(container, orient="vertical", command=canvas.yview)
        list_frame = tk.Frame(canvas, bg="#16213e")
        list_frame.bind("<Configure>", lambda ev: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas_window = canvas.create_window((0, 0), window=list_frame, anchor="nw")
        canvas.bind("<Configure>",
                    lambda e: canvas.itemconfig(canvas_window, width=e.width))
        canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        # 鼠标滚轮滚动：绑在画布与每个条目上（Windows 下 Tk 不会自动给子控件转发）
        canvas.bind("<MouseWheel>", lambda ev: self._wheel_scroll(canvas, ev))

        vars_ = {}
        for it in items:
            v = tk.BooleanVar(value=False)
            vars_[it["inv_id"]] = v
            txt = f'#{it["inv_id"]}  {it["name"]}   磨损{wear_text(it["wear"])}  模板{it["pattern"]}'
            cb = tk.Checkbutton(list_frame, text=txt, variable=v,
                                bg="#16213e", fg="#eeeeee", selectcolor="#0f3460",
                                activebackground="#16213e", activeforeground="#ffffff",
                                font=("Microsoft YaHei", 9), anchor="w",
                                command=lambda: _count_update())
            cb.pack(fill="x", padx=8, pady=2)
            cb.bind("<MouseWheel>", lambda ev: self._wheel_scroll(canvas, ev))

        def _count_update():
            n = sum(1 for v in vars_.values() if v.get())
            count_lbl.config(text=f"已选 {n} / {need}")
            confirm_btn.config(state="normal" if n == need else "disabled",
                               text=f"确认汰换（{n}/{need}）")

        def _confirm():
            sel = [iid for iid, v in vars_.items() if v.get()]
            if len(sel) != need:
                return
            # 汰换会销毁选中物品，游戏运行中写入会被插件覆盖，先确认游戏已关闭
            if not self._confirm_game_closed("汰换"):
                return
            dlg.destroy()
            self.tradeup_btn.config(state="disabled", text="⏳ 汰换中...")

            def task():
                try:
                    result_item, details = perform_tradeup(rarity, sel)
                    self.root.after(0, lambda: self._tradeup_done(rarity, result_item, details))
                except Exception as e:
                    self.root.after(0, lambda e=e: self._error("汰换失败", str(e)))

            threading.Thread(target=task, daemon=True).start()

        btn_bar = tk.Frame(dlg, bg="#1a1a2e")
        btn_bar.pack(fill="x", padx=12, pady=10)
        confirm_btn = tk.Button(btn_bar, text=f"确认汰换（0/{need}）",
                                font=("Microsoft YaHei", 11, "bold"),
                                bg="#2ecc71", fg="white", bd=0, padx=15, pady=7,
                                state="disabled", cursor="hand2", command=_confirm)
        confirm_btn.pack(side="right")
        tk.Button(btn_bar, text="取消", font=("Microsoft YaHei", 11),
                  bg="#34495e", fg="white", bd=0, padx=15, pady=7,
                  cursor="hand2", command=dlg.destroy).pack(side="left")

    def _tradeup_done(self, rarity, result_item, details):
        self.tradeup_btn.config(state="normal", text="🔁 汰换")
        cache_msg = clear_cache()
        rname = RARITY_INFO[rarity][0]
        res_name = resolve_item_name(result_item)
        destroyed = len(details) - 1
        self.log_separator()
        self.log(f"汰换完成：{destroyed} 件 {rname}(r{rarity}) 销毁，获得 {res_name}", "green")
        for d in details:
            self.log(f"  {d}", "cyan")
        self.log(f"缓存处理：{cache_msg}", "cyan")
        # 汰换后自动刷新（先排序重编号再读取）
        self.on_refresh(auto=True)
        # 结果窗口：滚动定格到新物品（底色 = 稀有度）
        disp, res_rar = drop_display(result_item)
        # 陪跑池 = 本次汰换真实可能的产出（同武器同稀有度皮肤 / 刀与手套）
        self._reveal([(disp, res_rar)], title="汰换结果", spin=True,
                     pool=lambda: _tradeup_filler_label(result_item),
                     rows=[("销毁", f"{destroyed} 件", f"{rname} r{rarity}"),
                           ("模板", result_item.get("pattern"), ""),
                           ("磨损", f"{result_item.get('wear', 0):.6f}", "")],
                     lines=details, note=cache_msg)

    # ─── 清除对局日志 ───
    def on_clear_log(self):
        if not messagebox.askyesno("清除对局日志",
                                   "将清空 console.log 全部内容，并刷新读取行数。继续吗？"):
            return
        self.clear_log_btn.config(state="disabled", text="⏳ 清除中...")

        def task():
            try:
                msg = clear_console_log()
                # 重置 LogWatcher 的读取偏移与比分状态，重新定位
                self.watcher.reset_offset()
                self.watcher.reset_match()
                self.root.after(0, lambda: self._clear_log_done(msg))
            except Exception as e:
                self.root.after(0, lambda e=e: self._error("清除日志失败", str(e)))

        threading.Thread(target=task, daemon=True).start()

    def _clear_log_done(self, msg):
        self.clear_log_btn.config(state="normal", text="📄 清除对局日志")
        self.log(f"{msg}，已重置读取位置", "green")
        messagebox.showinfo("清除对局日志", f"{msg}\n已刷新读取行数")

    # ─── 商店 ───
    def on_shop(self):
        """商店主页：选择「抽奖」或「出售」。"""
        dlg = self._make_dialog()
        dlg.title("🛒 商店")
        dlg.configure(bg="#1a1a2e")
        dlg.transient(self.root)
        dlg.resizable(False, False)

        tk.Label(dlg, text="🛒 商店", font=("Microsoft YaHei", 16, "bold"),
                 fg="#FFD700", bg="#1a1a2e").pack(pady=(20, 2))
        tk.Label(dlg, text="选择你要进行的操作", font=("Microsoft YaHei", 10),
                 fg="#888", bg="#1a1a2e").pack(pady=(0, 16))

        frame = tk.Frame(dlg, bg="#1a1a2e")
        frame.pack(padx=30, pady=6)

        tk.Button(frame, text="🎲 抽奖\n花金币随机获得物品", font=("Microsoft YaHei", 13, "bold"),
                  bg="#f39c12", fg="#1a1a2e", bd=0, width=18, padx=20, pady=16,
                  cursor="hand2", activebackground="#2ecc71", activeforeground="white",
                  command=lambda: (dlg.destroy(), self._open_shop_buy_page())).pack(pady=6)

        tk.Button(frame, text="💰 出售\n把库存物品换成金币", font=("Microsoft YaHei", 13, "bold"),
                  bg="#e74c3c", fg="white", bd=0, width=18, padx=20, pady=16,
                  cursor="hand2", activebackground="#c0392b",
                  command=lambda: (dlg.destroy(), self._open_shop_sell_page())).pack(pady=6)

        tk.Button(frame, text="🔧 磨损重生成\n花金币重新随机库存武器的磨损值", font=("Microsoft YaHei", 13, "bold"),
                  bg="#3498db", fg="white", bd=0, width=18, padx=20, pady=16,
                  cursor="hand2", activebackground="#2980b9",
                  command=lambda: (dlg.destroy(), self._open_shop_regen_page())).pack(pady=6)

        tk.Button(frame, text="暗金转换器\n花 稀有度×10金币 在普通与暗金之间互转", font=("Microsoft YaHei", 13, "bold"),
                  bg="#9b59b6", fg="white", bd=0, width=18, padx=20, pady=16,
                  cursor="hand2", activebackground="#8e44ad",
                  command=lambda: (dlg.destroy(), self._open_shop_convert_page())).pack(pady=6)

        tk.Button(dlg, text="关闭", font=("Microsoft YaHei", 10),
                  bg="#34495e", fg="white", bd=0, padx=15, pady=6,
                  cursor="hand2", command=dlg.destroy).pack(pady=10)

        dlg.grab_set()

    def _open_shop_buy_page(self):
        """商店抽奖页面：单发/十连 + 6 个分类抽奖卡片
        （枪/刀/手套/探员/音乐盒/箱子），点击任意卡片 = 从该类随机抽一件。"""
        dlg = self._make_dialog()
        dlg.title("🛒 商店 - 抽奖")
        dlg.configure(bg="#1a1a2e")
        dlg.transient(self.root)
        dlg.resizable(False, False)

        tk.Label(dlg, text="🎲 抽奖",
                 font=("Microsoft YaHei", 16, "bold"), fg="#FFD700",
                 bg="#1a1a2e").pack(pady=(14, 2))
        tk.Label(dlg, text="每类一个按钮，点击 = 从该类随机抽一件（枪/刀/手套含随机皮肤/磨损/模板）",
                 font=("Microsoft YaHei", 9), fg="#888",
                 bg="#1a1a2e").pack(pady=(0, 6))

        # 单发 / 十连
        lottery_row = tk.Frame(dlg, bg="#1a1a2e")
        lottery_row.pack(fill="x", padx=18, pady=(0, 6))
        self.lottery_btn = tk.Button(lottery_row, text="🎰 单发 50金币",
                                     font=("Microsoft YaHei", 11, "bold"),
                                     bg="#3498db", fg="white", bd=0, padx=14, pady=6,
                                     cursor="hand2", command=self.on_lottery)
        self.lottery_btn.pack(side="left", fill="x", expand=True, padx=(0, 5))
        self.lottery10_btn = tk.Button(lottery_row, text="🎰 十连 500金币",
                                       font=("Microsoft YaHei", 11, "bold"),
                                       bg="#2980b9", fg="white", bd=0, padx=14, pady=6,
                                       cursor="hand2", command=self.on_lottery_ten)
        self.lottery10_btn.pack(side="left", fill="x", expand=True, padx=(5, 0))

        # ─── 底部：待结算数量 + 总结算 / 关闭（先占底部空间，按钮永远留在弹窗里） ───
        bar = tk.Frame(dlg, bg="#16213e")
        bar.pack(side="bottom", fill="x", padx=18, pady=(0, 12))

        groups = [
            ("🎯 枪械", "Weapon"),
            ("🔪 刀", "Knife"),
            ("🧤 手套", "Glove"),
            ("🕵 探员", "Agent"),
            ("🎵 音乐盒", "Music Kit"),
            ("📦 箱子", "Case"),
        ]
        grid = tk.Frame(dlg, bg="#1a1a2e")
        grid.pack(padx=18, pady=(0, 10))
        for i, (title, cat) in enumerate(groups):
            self._add_shop_card(grid, title, cat, row=i // 2, col=i % 2)
        for c in range(2):
            grid.grid_columnconfigure(c, weight=1, uniform="col")
        pending_lbl = tk.Label(bar, text="", font=("Microsoft YaHei", 11, "bold"),
                               fg="#FFD700", bg="#16213e")
        pending_lbl.pack(side="left", padx=(10, 6), pady=8)

        def _refresh_pending():
            try:
                n = len(load_save().get("pending_drops", []))
            except Exception:
                n = 0
            try:
                pending_lbl.config(text=f"待结算 {n} 件")
            except tk.TclError:
                pass

        self._shop_pending_refresh = _refresh_pending
        _refresh_pending()

        tk.Button(bar, text="关闭", font=("Microsoft YaHei", 11),
                  bg="#34495e", fg="white", bd=0, padx=18, pady=6,
                  cursor="hand2", command=dlg.destroy).pack(
                  side="right", padx=(6, 10), pady=6)
        tk.Button(bar, text="💠 总结算", font=("Microsoft YaHei", 11, "bold"),
                  bg="#8e44ad", fg="white", bd=0, padx=18, pady=6,
                  cursor="hand2", activebackground="#7d3c98",
                  command=lambda: self.on_finalize(parent=dlg)).pack(
                  side="right", padx=6, pady=6)

        dlg.update_idletasks()
        # 按内容自适应尺寸（不再固定 680x650，避免卡片上的按钮被裁掉）
        w, h = dlg.winfo_reqwidth(), dlg.winfo_reqheight()
        sw, sh = dlg.winfo_screenwidth(), dlg.winfo_screenheight()
        w, h = min(w, sw - 40), min(h, sh - 80)
        dlg.geometry(f"{w}x{h}"
                     f"+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 2)}")
        dlg.grab_set()

    def _open_shop_sell_page(self):
        """商店出售页面：选择要出售的物品类别（武器/音乐盒/探员/箱子/贴纸）。"""
        dlg = self._make_dialog()
        dlg.title("💰 商店 - 出售")
        dlg.configure(bg="#1a1a2e")
        dlg.transient(self.root)
        dlg.resizable(False, False)

        tk.Label(dlg, text="💰 出售", font=("Microsoft YaHei", 16, "bold"),
                 fg="#FFD700", bg="#1a1a2e").pack(pady=(16, 2))
        tk.Label(dlg, text="选择要出售的物品类别，勾选具体物品出售换成金币",
                 font=("Microsoft YaHei", 9), fg="#888", bg="#1a1a2e").pack(pady=(0, 10))

        rows = [
            ("🔫", "武器", "weapon"),
            ("🎵", "音乐盒", "music"),
            ("🕵", "探员", "agent"),
            ("📦", "箱子", "case"),
            ("🏷", "贴纸", "sticker"),
            ("🎖", "胸章", "medal"),
        ]
        frame = tk.Frame(dlg, bg="#1a1a2e")
        frame.pack(padx=24, pady=4)
        cat_labels = {}  # cat -> 数量/金币 Label

        def _refresh_stats():
            stats = sell_stats()
            for cat, lbl in cat_labels.items():
                count, coin = stats[cat]
                lbl.config(text=f"{count} 件  +{coin} 金币")

        for emoji, cn, cat in rows:
            count, coin = sell_stats()[cat]
            row = tk.Frame(frame, bg="#0f3460", bd=1, relief="flat")
            row.pack(fill="x", pady=3)
            tk.Label(row, text=f"{emoji} {cn}", font=("Microsoft YaHei", 12, "bold"),
                     fg="#FFD700", bg="#0f3460", width=8, anchor="w").pack(side="left", padx=10, pady=8)
            lbl = tk.Label(row, text=f"{count} 件  +{coin} 金币",
                           font=("Microsoft YaHei", 10), fg="#aaa", bg="#0f3460")
            lbl.pack(side="left", padx=6)
            cat_labels[cat] = lbl
            tk.Button(row, text="出售", font=("Microsoft YaHei", 10, "bold"),
                      bg="#e74c3c", fg="white", bd=0, padx=14, pady=4, cursor="hand2",
                      command=lambda c=cat: self._open_sell_select(c)).pack(side="right", padx=10, pady=6)

        tk.Button(dlg, text="关闭", font=("Microsoft YaHei", 10),
                  bg="#34495e", fg="white", bd=0, padx=15, pady=6,
                  cursor="hand2", command=dlg.destroy).pack(pady=10)

        # 保存引用：出售完成后若本页仍打开，自动刷新类别数量/金币
        self._sell_page_dlg = dlg
        self._sell_page_refresh = _refresh_stats

        dlg.grab_set()

    def _open_shop_regen_page(self):
        """磨损重生成页面：选择库存里的一把武器（枪/刀/手套），
        花 稀有度×100 金币 重新随机磨损值。"""
        items = get_regen_items()
        dlg = self._make_dialog()
        dlg.title("🔧 磨损重生成")
        dlg.configure(bg="#1a1a2e")
        dlg.geometry("640x560")
        dlg.transient(self.root)
        dlg.grab_set()

        tk.Label(dlg, text="🔧 磨损重生成",
                 font=("Microsoft YaHei", 16, "bold"), fg="#FFD700",
                 bg="#1a1a2e").pack(pady=(14, 2))
        tk.Label(dlg, text="选择库存里的一把武器，花 稀有度×100 金币 重新随机磨损值",
                 font=("Microsoft YaHei", 9), fg="#888",
                 bg="#1a1a2e").pack(pady=(0, 8))

        if not items:
            tk.Label(dlg, text="库存里没有可重生成磨损的武器",
                     font=("Microsoft YaHei", 12), fg="#e74c3c",
                     bg="#1a1a2e").pack(pady=40)
            tk.Button(dlg, text="关闭", font=("Microsoft YaHei", 10),
                      bg="#34495e", fg="white", bd=0, padx=15, pady=6,
                      cursor="hand2", command=dlg.destroy).pack(pady=8)
            return

        container = tk.Frame(dlg, bg="#16213e")
        container.pack(fill="both", expand=True, padx=12, pady=6)

        lb = tk.Listbox(container, bg="#16213e", fg="#eeeeee",
                        selectbackground="#0f3460", selectforeground="#ffffff",
                        font=("Microsoft YaHei", 10), highlightthickness=0, bd=0,
                        activestyle="none", exportselection=False,
                        selectmode="single")
        scroll = tk.Scrollbar(container, orient="vertical", command=lb.yview)
        lb.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        lb.pack(side="left", fill="both", expand=True)

        for it in items:
            lb.insert("end", it["label"])
        lb.selection_set(0)

        def _update(_evt=None):
            sel = lb.curselection()
            if not sel:
                confirm_btn.config(text="确认重生成", state="disabled")
                return
            it = items[sel[0]]
            confirm_btn.config(text=f"重生成（#{it['inv_id']} - {it['cost']}金币）",
                               state="normal")

        lb.bind("<<ListboxSelect>>", _update)

        def _confirm():
            sel = lb.curselection()
            if not sel:
                return
            it = items[sel[0]]
            # 磨损重生成会改写物品属性，游戏运行中写入会被插件覆盖，先确认游戏已关闭
            if not self._confirm_game_closed("磨损重生成"):
                return
            if not messagebox.askyesno(
                    "确认重生成",
                    f"将重新随机 磨损值：\n{it['label']}\n\n"
                    f"花费 {it['cost']} 金币，当前金币 {load_save()['coin']}。\n继续吗？"):
                return
            dlg.destroy()
            self.on_regen_wear(it["inv_id"])

        btn_bar = tk.Frame(dlg, bg="#1a1a2e")
        btn_bar.pack(fill="x", padx=12, pady=10)
        confirm_btn = tk.Button(btn_bar, text="确认重生成",
                                font=("Microsoft YaHei", 11, "bold"),
                                bg="#2ecc71", fg="white", bd=0, padx=15, pady=7,
                                cursor="hand2", command=_confirm)
        confirm_btn.pack(side="right")
        tk.Button(btn_bar, text="取消", font=("Microsoft YaHei", 11),
                  bg="#34495e", fg="white", bd=0, padx=15, pady=7,
                  cursor="hand2", command=dlg.destroy).pack(side="right", padx=(0, 8))

        _update()

    def on_regen_wear(self, inv_id):
        """磨损重生成：后台执行，完成后刷新并弹窗。"""

        def task():
            try:
                new_wear, cost, coin = apply_regen_wear(inv_id)
                self.root.after(0, lambda: self._regen_done(inv_id, new_wear, cost, coin))
            except Exception as e:
                self.root.after(0, lambda e=e: self._error("磨损重生成失败", str(e)))

        threading.Thread(target=task, daemon=True).start()

    def _regen_done(self, inv_id, new_wear, cost, coin):
        """磨损重生成完成：日志 + 弹窗 + 刷新。"""
        cache_msg = clear_cache()
        self.log_separator()
        self.log(f"磨损重生成：物品 #{inv_id} 新磨损 {new_wear:.4f}（花费 {cost} 金币）", "green")
        self.log(f"当前金币: {coin}", "prize")
        self.log(f"缓存处理：{cache_msg}", "cyan")
        self.on_refresh(auto=True)
        self._reveal(title="磨损重生成", btn_text="✓ 完成",
                     headline=f"#{inv_id} 新磨损 {new_wear:.4f}",
                     rows=[("花费", f"{cost} 金币", ""),
                           ("当前金币", f"{coin}", "")],
                     note=cache_msg)

    def _open_shop_convert_page(self):
        """暗金转换器页面：选择库存里的一把枪/刀，
        花 稀有度×10 金币 在 普通 与 暗金(StatTrak) 之间互转。"""
        items = get_convert_items()
        dlg = self._make_dialog()
        dlg.title("暗金转换器")
        dlg.configure(bg="#1a1a2e")
        dlg.geometry("660x560")
        dlg.transient(self.root)
        dlg.grab_set()

        tk.Label(dlg, text="暗金转换器",
                 font=("Microsoft YaHei", 16, "bold"), fg="#FFD700",
                 bg="#1a1a2e").pack(pady=(14, 2))
        tk.Label(dlg, text="选择一把枪/刀，花 稀有度×10 金币 在 普通 与 暗金 之间互转\n"
                          "抽奖掉落的枪/刀有 10% 概率直接是暗金",
                 font=("Microsoft YaHei", 9), fg="#888",
                 bg="#1a1a2e").pack(pady=(0, 8))

        if not items:
            tk.Label(dlg, text="库存里没有可转换的枪/刀",
                     font=("Microsoft YaHei", 12), fg="#e74c3c",
                     bg="#1a1a2e").pack(pady=40)
            tk.Button(dlg, text="关闭", font=("Microsoft YaHei", 10),
                      bg="#34495e", fg="white", bd=0, padx=15, pady=6,
                      cursor="hand2", command=dlg.destroy).pack(pady=8)
            return

        container = tk.Frame(dlg, bg="#16213e")
        container.pack(fill="both", expand=True, padx=12, pady=6)

        lb = tk.Listbox(container, bg="#16213e", fg="#eeeeee",
                        selectbackground="#0f3460", selectforeground="#ffffff",
                        font=("Microsoft YaHei", 10), highlightthickness=0, bd=0,
                        activestyle="none", exportselection=False,
                        selectmode="single")
        scroll = tk.Scrollbar(container, orient="vertical", command=lb.yview)
        lb.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        lb.pack(side="left", fill="both", expand=True)

        for it in items:
            lb.insert("end", it["label"])
        lb.selection_set(0)

        def _update(_evt=None):
            sel = lb.curselection()
            if not sel:
                confirm_btn.config(text="确认转换", state="disabled")
                return
            it = items[sel[0]]
            act = "转回普通" if it["is_st"] else "转为暗金"
            confirm_btn.config(text=f"{act}（#{it['inv_id']} - {it['cost']}金币）",
                               state="normal")

        lb.bind("<<ListboxSelect>>", _update)

        def _confirm():
            sel = lb.curselection()
            if not sel:
                return
            it = items[sel[0]]
            act = "转回普通" if it["is_st"] else "转为暗金"
            # 暗金转换会改写物品属性，游戏运行中写入会被插件覆盖，先确认游戏已关闭
            if not self._confirm_game_closed("暗金转换"):
                return
            if not messagebox.askyesno(
                    "确认转换",
                    f"将把该物品 {act}：\n{it['label']}\n\n"
                    f"花费 {it['cost']} 金币，当前金币 {load_save()['coin']}。\n继续吗？"):
                return
            dlg.destroy()
            self.on_convert(it["inv_id"])

        btn_bar = tk.Frame(dlg, bg="#1a1a2e")
        btn_bar.pack(fill="x", padx=12, pady=10)
        confirm_btn = tk.Button(btn_bar, text="确认转换",
                                font=("Microsoft YaHei", 11, "bold"),
                                bg="#2ecc71", fg="white", bd=0, padx=15, pady=7,
                                cursor="hand2", command=_confirm)
        confirm_btn.pack(side="right")
        tk.Button(btn_bar, text="取消", font=("Microsoft YaHei", 11),
                  bg="#34495e", fg="white", bd=0, padx=15, pady=7,
                  cursor="hand2", command=dlg.destroy).pack(side="right", padx=(0, 8))

        _update()

    def on_convert(self, inv_id):
        """暗金转换：后台执行，完成后刷新并弹窗。"""

        def task():
            try:
                state, cost, coin = apply_convert(inv_id)
                self.root.after(0, lambda: self._convert_done(inv_id, state, cost, coin))
            except Exception as e:
                self.root.after(0, lambda e=e: self._error("暗金转换失败", str(e)))

        threading.Thread(target=task, daemon=True).start()

    def _convert_done(self, inv_id, state, cost, coin):
        """暗金转换完成：日志 + 弹窗 + 刷新。"""
        cache_msg = clear_cache()
        self.log_separator()
        self.log(f"暗金转换器：物品 #{inv_id} 已转为 {state}（花费 {cost} 金币）", "green")
        self.log(f"当前金币: {coin}", "prize")
        self.log(f"缓存处理：{cache_msg}", "cyan")
        self.on_refresh(auto=True)
        self._reveal(title="暗金转换器", btn_text="✓ 完成",
                     headline=f"物品 #{inv_id} 已转为 {state}",
                     rows=[("花费", f"{cost} 金币", ""),
                           ("当前金币", f"{coin}", "")],
                     note=cache_msg)

    def _open_sell_select(self, cat):
        """打开指定分类的物品多选出售窗口：勾选具体物品后确认出售。"""
        cn = SELL_CAT_CN[cat]
        items = get_sell_items(cat)

        dlg = self._make_dialog()
        dlg.title(f"出售 - {cn}")
        dlg.configure(bg="#1a1a2e")
        dlg.geometry("620x540")
        dlg.transient(self.root)
        dlg.grab_set()

        info = tk.Frame(dlg, bg="#1a1a2e")
        info.pack(fill="x", padx=12, pady=(10, 4))
        tk.Label(info, text=f"{cn} 共 {len(items)} 件",
                 font=("Microsoft YaHei", 12, "bold"), fg="#FFD700",
                 bg="#1a1a2e").pack(side="left")
        total_lbl = tk.Label(info, text="已选 0 件  +0 金币",
                             font=("Microsoft YaHei", 11, "bold"),
                             fg="#FFD700", bg="#1a1a2e")
        total_lbl.pack(side="right")

        if not items:
            tk.Label(dlg, text="该分类下没有可出售的物品",
                     font=("Microsoft YaHei", 12),
                     fg="#e74c3c", bg="#1a1a2e").pack(pady=40)
            tk.Button(dlg, text="关闭", font=("Microsoft YaHei", 10),
                      bg="#34495e", fg="white", bd=0, padx=15, pady=6,
                      cursor="hand2", command=dlg.destroy).pack(pady=8)
            return

        container = tk.Frame(dlg, bg="#16213e")
        container.pack(fill="both", expand=True, padx=12, pady=6)

        lb = tk.Listbox(container, bg="#16213e", fg="#eeeeee",
                        selectbackground="#0f3460", selectforeground="#ffffff",
                        font=("Microsoft YaHei", 10), highlightthickness=0, bd=0,
                        activestyle="none", exportselection=False,
                        selectmode="multiple")
        scroll = tk.Scrollbar(container, orient="vertical", command=lb.yview)
        lb.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        lb.pack(side="left", fill="both", expand=True)

        selected = set()  # 选中的物品索引（items 下标）

        def _make_grouped(its):
            out = []
            if cat == "weapon":
                groups = sorted({it["group"] for it in its if it["group"]})
                for g in groups:
                    out.append(("header", g))
                    for it in its:
                        if it["group"] == g:
                            out.append(("item", it))
            else:
                for it in its:
                    out.append(("item", it))
            return out

        grouped = _make_grouped(items)

        row_map = []  # listbox 行号 -> items 下标；分组标题行为 None

        def _refresh():
            """重建列表内容。
            注意：Listbox 一旦 delete 清空，视口会回到顶部，
            所以重建前先记住 yview、重建后原样恢复，勾选后不会跳到最上面。"""
            def _rebuild():
                lb.delete(0, "end")
                row_map.clear()
                for kind, payload in grouped:
                    if kind == "header":
                        lb.insert("end", f"──── {payload} ────")
                        row_map.append(None)
                    else:
                        it = payload
                        idx = items.index(it)
                        mark = "[x]" if idx in selected else "[ ]"
                        lb.insert("end", f"{mark}  {it['label']}")
                        row_map.append(idx)
                for row, idx in enumerate(row_map):
                    if idx is not None and idx in selected:
                        lb.selection_set(row)
            self._restore_yview(lb.yview, lb.yview_moveto, _rebuild)
            _update()

        lb.bind("<MouseWheel>", lambda ev: self._wheel_scroll(lb, ev))

        def _toggle(_evt=None):
            selected.clear()
            for row in lb.curselection():
                idx = row_map[row]
                if idx is not None and not items[idx].get("locked"):
                    selected.add(idx)
            _refresh()

        lb.bind("<<ListboxSelect>>", _toggle)

        def _update():
            n = len(selected)
            coin = sum(items[i]["gain"] for i in selected)
            total_lbl.config(text=f"已选 {n} 件  +{coin} 金币")
            confirm_btn.config(text=f"确认出售（{n} 件 +{coin} 金币）",
                               state="normal" if n > 0 else "disabled")

        def _toggle_all():
            free = [i for i in range(len(items)) if not items[i].get("locked")]
            if free and all(i in selected for i in free):
                for i in free:
                    selected.discard(i)
            else:
                selected.update(free)
            _refresh()

        def _toggle_lock():
            nonlocal items, grouped
            row = lb.index("active")
            idx = row_map[row] if 0 <= row < len(row_map) else None
            if idx is None:
                messagebox.showinfo("锁定物品", "请先点选一件物品")
                return
            sig = signature_for_inv_id(items[idx]["inv_id"])
            if not sig:
                return
            value = toggle_locked(sig)
            keep = {items[i]["inv_id"] for i in selected}
            new_items = get_sell_items(cat)
            selected.clear()
            for i, it in enumerate(new_items):
                if it["inv_id"] in keep and not it.get("locked"):
                    selected.add(i)
            items = new_items
            grouped = _make_grouped(new_items)
            _refresh()

        def _confirm():
            if not selected:
                return
            sel = [items[i]["inv_id"] for i in selected]
            coin = sum(items[i]["gain"] for i in selected)
            # 出售会删除物品，游戏运行中写入会被插件覆盖，先确认游戏已关闭
            if not self._confirm_game_closed("出售"):
                return
            if not messagebox.askyesno("确认出售",
                                       f"将出售选中的 {len(sel)} 件{cn}，获得 +{coin} 金币。\n"
                                       f"出售后无法找回，继续吗？"):
                return
            dlg.destroy()
            self.on_sell_selected(cat, sel)

        btn_bar = tk.Frame(dlg, bg="#1a1a2e")
        btn_bar.pack(fill="x", padx=12, pady=10)
        confirm_btn = tk.Button(btn_bar, text="确认出售（0 件 +0 金币）",
                                font=("Microsoft YaHei", 11, "bold"),
                                bg="#2ecc71", fg="white", bd=0, padx=15, pady=7,
                                state="disabled", cursor="hand2", command=_confirm)
        confirm_btn.pack(side="right")
        tk.Button(btn_bar, text="全选", font=("Microsoft YaHei", 11),
                  bg="#f39c12", fg="#1a1a2e", bd=0, padx=15, pady=7,
                  cursor="hand2", command=_toggle_all).pack(side="left")
        tk.Button(btn_bar, text="🔒 锁定/解锁", font=("Microsoft YaHei", 10, "bold"),
                  bg="#9b59b6", fg="white", bd=0, padx=12, pady=7,
                  cursor="hand2", command=_toggle_lock).pack(side="left", padx=(8, 0))
        tk.Button(btn_bar, text="取消", font=("Microsoft YaHei", 11),
                  bg="#34495e", fg="white", bd=0, padx=15, pady=7,
                  cursor="hand2", command=dlg.destroy).pack(side="left", padx=(0, 8))

        _refresh()  # 初始渲染列表（此时 confirm_btn 已创建）

    def on_sell_selected(self, cat, sel):
        """确认并出售指定分类中选中的物品。"""

        def task():
            try:
                result = apply_sell_category(cat, sel)
                self.root.after(0, lambda: self._sell_done(*result))
            except Exception as e:
                self.root.after(0, lambda e=e: self._error("出售失败", str(e)))

        threading.Thread(target=task, daemon=True).start()

    def _sell_done(self, cat, removed, coin_gain, coin_total, details):
        """出售完成：日志 + 弹窗 + 自动刷新（排序重编号 + 读取）。"""
        cache_msg = clear_cache()
        cn = SELL_CAT_CN[cat]
        self.log_separator()
        self.log(f"出售完成：{cn} {removed} 件，获得 +{coin_gain} 金币", "green")
        for d in details:
            self.log(f"  {d}", "cyan")
        self.log(f"当前金币: {coin_total}", "prize")
        self.log(f"缓存处理：{cache_msg}", "cyan")
        self.on_refresh(auto=True)
        # 若出售类别页仍打开，自动刷新其数量/金币数据
        try:
            dlg = getattr(self, "_sell_page_dlg", None)
            if dlg is not None and dlg.winfo_exists():
                self._sell_page_refresh()
        except Exception:
            pass
        self._reveal(title=f"出售完成 · {cn}", btn_text="✓ 完成",
                     headline=f"+{coin_gain} 金币",
                     rows=[("出售", f"{removed} 件", cn),
                           ("当前金币", f"{coin_total}", "")],
                     lines=details, note=cache_msg)

    def _add_shop_card(self, parent, title, cat, row, col):
        """商店单类抽奖卡片：大按钮，点击 = 从该类随机抽一件。"""
        price = SHOP_PRICES.get(cat, 50)
        desc = SHOP_DESC.get(cat, "")
        card = tk.Frame(parent, bg="#0f3460", bd=2, relief="ridge",
                        highlightthickness=2, highlightbackground="#f39c12")
        card.grid(row=row, column=col, sticky="nsew", padx=9, pady=9)
        card.grid_columnconfigure(0, weight=1)

        tk.Label(card, text=title, font=("Microsoft YaHei", 15, "bold"),
                 fg="#FFD700", bg="#0f3460").pack(pady=(14, 2))
        tk.Label(card, text=f"{price} 金币/次", font=("Microsoft YaHei", 11),
                 fg="#f39c12", bg="#0f3460").pack()
        tk.Label(card, text=desc, font=("Microsoft YaHei", 9),
                 fg="#aaa", bg="#0f3460", wraplength=250,
                 justify="center").pack(pady=(4, 12))

        tk.Button(card, text="🎲 抽一次", font=("Microsoft YaHei", 12, "bold"),
                  bg="#f39c12", fg="#1a1a2e", bd=0, cursor="hand2",
                  activebackground="#2ecc71", activeforeground="white",
                  padx=30, pady=8,
                  command=lambda k=cat: self.on_shop_buy(k)).pack(pady=(0, 14))

    def on_shop_buy(self, cat):
        """商店抽奖购买：点击分类按钮，花金币从该类随机抽一件（累积到待结算）。"""
        price = SHOP_PRICES.get(cat, 50)
        data = load_save()
        if data["coin"] < price:
            self.log(f"🛒 金币不足！{SHOP_CAT_CN.get(cat, cat)} 需要 {price}，当前 {data['coin']}", "red")
            messagebox.showwarning("商店",
                                   f"金币不足！\n{SHOP_CAT_CN.get(cat, cat)} 抽奖需要 {price} 金币\n当前只有 {data['coin']} 金币",
                                   parent=self._grab_owner())
            return

        def task():
            item, label = _shop_buy(cat)
            self.root.after(0, lambda: self._shop_buy_done(price, item, label, cat))
        threading.Thread(target=task, daemon=True).start()

    def _shop_buy_done(self, price, item, label, cat=None):
        """购买结果：日志 + 开箱动画展示获得的物品。"""
        data = load_save()
        pending = len(data.get("pending_drops", []))
        self.log(f"🛒 获得 {label}（-{price} 金币，剩余 {data['coin']}，待结算 {pending} 件）", "prize")
        self._refresh_status()
        self._refresh_shop_pending()
        # 与抽奖一致：走一次定格动画（底色 = 稀有度）
        # 陪跑池 = 本次购买分类（买刀只出刀、买手套只出手套）
        self._show_lottery_animation([label], "商店",
                                     pool=lambda: _shop_filler_label(cat))

    def run(self):
        try:
            # 启动时自动刷新一次（不弹窗）
            self.root.after(500, lambda: self.on_refresh(auto=True))
            self.root.mainloop()
        finally:
            if getattr(self, 'watcher', None):
                self.watcher.stop()
            # 正常退出：清掉对局进度快照。关闭时仍有未结算进度则视为「残留」，
            # 下次启动会提示并并入下一局结算（避免闪退/强杀白打）。
            if not getattr(self, '_settling', False) and self._carry:
                log("退出时仍有未结算进度，保留 session_state.json 供下次恢复")
            else:
                clear_session_state()
            log("程序退出")


