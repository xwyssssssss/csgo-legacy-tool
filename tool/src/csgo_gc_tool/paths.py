# -*- coding: utf-8 -*-
"""运行路径解析：游戏根目录、数据目录与外部文件位置。"""
import os
import re
import shutil
import sys

DEFAULT_STEAMID = ""


def _find_game_root(start):
    cur = os.path.abspath(start)
    while True:
        if os.path.isfile(os.path.join(cur, 'csgo.exe')):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            return None
        cur = parent


if getattr(sys, 'frozen', False):
    _START_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    _START_DIR = os.path.dirname(os.path.abspath(__file__))

GAME_ROOT = _find_game_root(_START_DIR) or _START_DIR
GC_DIR = os.path.join(GAME_ROOT, 'csgo_gc')
DATA_DIR = os.path.join(GAME_ROOT, 'csgo_gc_save')

SAVE_PATH = os.path.join(DATA_DIR, 'save.json')
STEAMID_PATH = os.path.join(DATA_DIR, 'steamid.txt')
BACKUP_DIR = os.path.join(DATA_DIR, 'sava')
LOG_DIR = os.path.join(DATA_DIR, 'logs')
SESSION_STATE_PATH = os.path.join(DATA_DIR, 'session_state.json')

INV_PATH = os.path.join(GC_DIR, 'inventory.txt')
CONSOLE_LOG = os.path.join(GAME_ROOT, 'csgo', 'console.log')
CACHE_DIR = os.path.join(GAME_ROOT, 'csgo', 'resource', 'flash', 'econ', 'weapons', 'cached')
CSGO_EXE = os.path.join(GAME_ROOT, 'csgo.exe')


def _find_bot_cfg():
    candidates = (
        os.path.join(GAME_ROOT, 'csgo', 'addons', 'sourcemod', 'configs', 'bot_stuff.cfg'),
        os.path.join(GAME_ROOT, 'addons', 'sourcemod', 'configs', 'bot_stuff.cfg'),
    )
    for path in candidates:
        if os.path.isfile(path):
            return path
    return candidates[0]


BOT_STUFF_CFG_PATH = _find_bot_cfg()


def _load_steamid():
    candidates = (
        STEAMID_PATH,
        os.path.join(GC_DIR, 'steamid.txt'),
        os.path.join(GAME_ROOT, 'steamid.txt'),
    )
    for path in candidates:
        try:
            if os.path.isfile(path):
                value = open(path, encoding='utf-8-sig').read().strip()
                if value:
                    return value
        except OSError:
            pass
    return DEFAULT_STEAMID


PLAYER_STEAMID = _load_steamid()

_STEAMID_RE = re.compile(r'^STEAM_[0-5]:([01]):(\d+)$', re.IGNORECASE)
_STEAMID64_BASE = 76561197960265728


def normalize_steamid(value):
    """把用户输入规范成 STEAM_X:Y:Z；支持 17 位 SteamID64。无法识别返回 None。"""
    v = (value or '').strip()
    if not v:
        return None
    m = _STEAMID_RE.match(v)
    if m:
        return f"STEAM_1:{m.group(1)}:{m.group(2)}"
    if v.isdigit() and len(v) == 17:
        account = int(v) - _STEAMID64_BASE
        if account > 0:
            return f"STEAM_1:{account & 1}:{account >> 1}"
    return None


def save_player_steamid(value):
    """写入 csgo_gc_save/steamid.txt 并同步内存中的 PLAYER_STEAMID。"""
    global PLAYER_STEAMID
    PLAYER_STEAMID = value
    with open(STEAMID_PATH, 'w', encoding='utf-8') as f:
        f.write(value)


def ensure_player_steamid():
    """没有 SteamID 时弹窗要求填写；取消或格式错误不通过则返回 False（不启动主界面）。"""
    global PLAYER_STEAMID
    if PLAYER_STEAMID:
        return True

    import tkinter as tk
    from tkinter import simpledialog, messagebox

    root = tk.Tk()
    root.withdraw()
    root.title("填写 SteamID")
    try:
        while True:
            value = simpledialog.askstring(
                "填写 SteamID",
                "请输入你的 SteamID 后才能使用本工具。\n\n"
                "格式：STEAM_1:1:12345678\n"
                "也支持直接粘贴 17 位 SteamID64。",
                parent=root)
            if value is None:
                return False
            sid = normalize_steamid(value)
            if sid:
                save_player_steamid(sid)
                return True
            messagebox.showerror("格式错误", "无法识别该 SteamID，请检查后重新输入。", parent=root)
    finally:
        try:
            root.destroy()
        except tk.TclError:
            pass


def ensure_data_dir():
    for path in (DATA_DIR, BACKUP_DIR, LOG_DIR):
        os.makedirs(path, exist_ok=True)


def migrate_legacy_files():
    for name, dst in (('save.json', SAVE_PATH), ('steamid.txt', STEAMID_PATH)):
        src = os.path.join(GC_DIR, name)
        if os.path.isfile(src) and not os.path.exists(dst):
            try:
                shutil.copyfile(src, dst)
            except OSError:
                pass