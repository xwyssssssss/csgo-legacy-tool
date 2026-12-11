# -*- coding: utf-8 -*-
"""非 GUI 冒烟测试：结算、快照、数据表、路径隔离。"""
import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'src'))

from csgo_gc_tool import app, data, paths


def check(cond, msg):
    print(('PASS ' if cond else 'FAIL ') + msg)
    if not cond:
        raise SystemExit(1)


def main():
    sandbox = os.path.join(ROOT, 'tests', '.sandbox')
    shutil.rmtree(sandbox, ignore_errors=True)
    os.makedirs(sandbox)

    app.SAVE_PATH = os.path.join(sandbox, 'save.json')
    app.INV_PATH = os.path.join(sandbox, 'inventory.txt')
    app.SESSION_STATE_PATH = os.path.join(sandbox, 'session_state.json')
    app.RUN_LOG_PATH = os.path.join(sandbox, 'run.log')

    for path in (app.SAVE_PATH, app.INV_PATH, app.SESSION_STATE_PATH, app.RUN_LOG_PATH):
        check(os.path.abspath(path).startswith(os.path.abspath(sandbox) + os.sep), f'路径隔离 {path}')

    shutil.copyfile(paths.INV_PATH, app.INV_PATH)
    with open(app.SAVE_PATH, 'w', encoding='utf-8') as f:
        json.dump(app.default_save(), f, ensure_ascii=False, indent=2)

    check('Weapon' in data.csgo_item, '物品表包含 Weapon 分类')
    check(len(data.weapon_id) == 34, '武器 def 表 34 项')
    check(len(data.Knife_id) == 19, '刀 def 表 19 项')
    check(len(data.glove_id) == 8, '手套 def 表 8 项')

    check(app.rank_name_from_score(0)[2].endswith('1级'), '0 分段位为新手1级')
    check(app.rank_index_from_score(app.RANK_MAX_SCORE) == app.RANK_MAX_INDEX, '满分段位下标封顶')

    kills = {7: 31, 9: 27, 60: 16, 61: 12, 16: 9}
    before = app.load_save()
    r = app.do_settlement('匹配', 13, 5, 1, kills_by_weapon=kills, deaths=6, skip_rank=True)
    after = app.load_save()

    check(r['total_kills'] == sum(kills.values()), f"击杀合计 {r['total_kills']}")
    check(r['kill_coin'] == 2 * sum(kills.values()), f"击杀金币 {r['kill_coin']}")
    check(after['rank_score'] == before['rank_score'], 'skip_rank 不改段位分')
    check(sum(after['pending_stattrak'].values()) == sum(kills.values()), '暗金击杀进入待写入')
    check(after['pending_drops'], '本局掉落进入待结算')

    app.save_session_state({'ct': 13, 't': 5, 'kills': kills, 'deaths': 6,
                            'my_team': None, 'rounds_played': 18,
                            'saved_at': '2026-09-16 22:42:00'})
    st = app.load_session_state()
    check(bool(st) and st['ct'] == 13 and st['t'] == 5, '进度快照落盘并可读回')
    app.clear_session_state()
    check(app.load_session_state() is None, '进度快照可清除')

    ok, err = True, ''
    try:
        app.apply_stattrak_kills(after['pending_stattrak'], dry_run=True)
    except Exception as exc:
        ok, err = False, str(exc)
    check(ok, '暗金计数 dry-run 可执行 ' + err)

    print('ALL PASS')


if __name__ == '__main__':
    main()