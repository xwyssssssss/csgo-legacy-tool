# -*- coding: utf-8 -*-
import sys

from csgo_gc_tool import paths


def selftest():
    from csgo_gc_tool import data
    print(f"GAME_ROOT: {paths.GAME_ROOT}")
    print(f"DATA_DIR: {paths.DATA_DIR}")
    print(f"INV_PATH: {paths.INV_PATH}")
    print(f"BOT_CFG: {paths.BOT_STUFF_CFG_PATH}")
    print(f"PLAYER_STEAMID: {paths.PLAYER_STEAMID}")
    print(f"categories: {len(data.csgo_item)}")
    print(f"weapons: {len(data.weapon_id)} knives: {len(data.Knife_id)} gloves: {len(data.glove_id)}")
    try:
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        root.destroy()
        print("tkinter: OK")
    except Exception as exc:
        print(f"tkinter: FAIL {exc}")
        return 1
    return 0


def main():
    if '--selftest' in sys.argv:
        raise SystemExit(selftest())
    paths.ensure_data_dir()
    paths.migrate_legacy_files()
    paths.ensure_player_steamid()
    if not paths.PLAYER_STEAMID:
        raise SystemExit(1)
    from csgo_gc_tool.app import CSGOGameApp
    CSGOGameApp().run()


if __name__ == '__main__':
    main()