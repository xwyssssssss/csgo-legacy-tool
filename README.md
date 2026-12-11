# CSGO 结算系统（csgo_gc 配套工具）

CS:GO Legacy（AppID 4465480）+ csgo_gc 的本地结算与养成工具：读取 `console.log` 自动统计比分/击杀/阵亡，
结算经验、等级、金币、掉落、段位，并提供开箱、抽奖、商店、汰换、出售、磨损重生成、任务、签到、图鉴、
统计、高光印记、历史记录等界面功能；建房前会按当前段位同步人机强度到 SourceMod 插件配置。

## Downloads

前置安装包统一放在本仓库的 Releases（单个附件上限 2 GB）：

| 文件 | 用途 | 解压位置 | 下载 |
|---|---|---|---|
| `csgo_gc-windows-latest.zip` | csgo_gc 客户端（GC 模拟） | 游戏根目录，与 `csgo.exe` 同级 | [Releases](https://github.com/xwyssssssss/csgo-legacy-tool/releases/latest) |
| `【MySQL】CSGOBetterBots1.4.4整合包.zip` | SourceMod + 人机增强整合包 | 游戏根目录下的 `csgo\` 文件夹 | [Releases](https://github.com/xwyssssssss/csgo-legacy-tool/releases/latest) |
| `csgo_game.exe`、`bot_stuff.smx`、`autoexec.cfg`、`bot_stuff.cfg` | 本工具成品 | 见 Installation 第 3 步 | [release/](release) |

以 Steam 默认安装路径为例，游戏根目录是：

```
D:\SteamLibrary\steamapps\common\csgo legacy\
├─ csgo.exe
├─ csgo_gc\                  ← csgo_gc 压缩包解压到这里
└─ csgo\
   ├─ addons\                ← 整合包解压到这里（不是游戏根目录）
   ├─ cfg\
   ├─ materials\
   └─ ...
```

csgo_gc 上游发布页：https://github.com/GT-610/csgo-gc/releases

> GitHub 会自动去掉附件名里的特殊字符，Releases 里显示为
> `MySQL.CSGOBetterBots1.4.4.zip` 和 `csgo_gc-windows-latest.zip`，内容相同。

> Releases 里还没挂附件时，上表链接会跳到 Releases 首页，先按下面的安装顺序准备好文件即可。

## Installation

Install in this order. The **game root** is the folder that contains `csgo.exe`.

### 1. Install csgo_gc
1. Download `csgo_gc-windows-latest.zip` from [Releases](https://github.com/xwyssssssss/csgo-legacy-tool/releases/latest)
   (or the upstream [GT-610/csgo-gc releases](https://github.com/GT-610/csgo-gc/releases)).
2. Extract it into the game root, so that `csgo_gc\` sits next to `csgo.exe`
   (for example `...\common\csgo legacy\csgo_gc\csgo_gc.dll`).
3. Overwrite `csgo.exe` and `srcds.exe` with the launchers from the archive
   (they load `csgo_gc.dll`).
4. Check that `csgo_gc\csgo_gc.dll`, `config.txt`, `price_sheet.txt` and the
   loot lists exist.

### 2. Install the bot mod pack (CSGOBetterBots 1.4.4)
1. Download `【MySQL】CSGOBetterBots1.4.4整合包.zip` from
   [Releases](https://github.com/xwyssssssss/csgo-legacy-tool/releases/latest).
2. Extract it into the **`csgo`** folder (the one that contains `addons`, `cfg`,
   `materials`), not into the game root. For example:
   `...\common\csgo legacy\csgo\addons\sourcemod\`.
   If you extract it into the game root instead, you will get
   `...\common\csgo legacy\addons\` and SourceMod will not load.
3. After extraction you should have `csgo\addons\metamod`,
   `csgo\addons\sourcemod`, `csgo\cfg\sourcemod` and `csgo\botprofile.db`.
4. The pack already bundles SourceMod 1.12, MetaMod, the required extensions
   (`dhooks`, `PTaH`, `sdkhooks`, `sdktools`, `cleaner`) and plugins
   (`eItems`, `navmesh`, `botmimic`, `bot_steamids`, `bot_inventory`, `weapons`,
   ...), plus `addons\sourcemod\data\bot_info.json`.
5. This is the MySQL build: `kento_rankme`, `gloves` and `csgo_weaponstickers`
   expect a MySQL server. Without one they only print connection errors and do
   not affect local bot matches. Edit `csgo\cfg\sourcemod\kento.rankme.cfg` to
   configure it, or remove those plugins for a clean log.

### 3. Deploy this tool

| Copy from | To |
|---|---|
| `release/csgo_game.exe` | Game root (next to `csgo.exe`) |
| `release/bot_stuff.smx` | `csgo/addons/sourcemod/plugins/` |
| `release/bot_stuff.cfg` | `csgo/addons/sourcemod/configs/` |
| `release/autoexec.cfg` | `csgo/cfg/` |
| `gc_original/*` | `csgo_gc/` |

All destinations are relative to the game root. With the example path above:

```
D:\SteamLibrary\steamapps\common\csgo legacy\csgo_game.exe
D:\SteamLibrary\steamapps\common\csgo legacy\csgo\addons\sourcemod\plugins\bot_stuff.smx
D:\SteamLibrary\steamapps\common\csgo legacy\csgo\addons\sourcemod\configs\bot_stuff.cfg
D:\SteamLibrary\steamapps\common\csgo legacy\csgo\cfg\autoexec.cfg
D:\SteamLibrary\steamapps\common\csgo legacy\csgo_gc\
```

If you already have your own `csgo_gc/config.txt` or `inventory.txt`, keep them;
do not overwrite your own progress. `bot_stuff.cfg` is rewritten by the tool
before every match, so the shipped one is only a starting point.
The `bot_stuff.smx` from the mod pack is the original 1.4.4 build and is
replaced by `release/bot_stuff.smx` here.

### 4. Enable logging

`csgo/cfg/autoexec.cfg` must contain:

```
log on
developer 0
```

Without `log on`, `console.log` will not contain player/kill/score lines and
automatic settlement cannot work.

### 5. Steam launch options

```
-insecure -condebug -netconport 21212
```

### 6. First run
1. Double-click `csgo_game.exe` in the game root.
2. Enter your SteamID: `STEAM_X:Y:Z` or a 17-digit SteamID64.
   It is saved to `csgo_gc_save/steamid.txt`; no account is hardcoded.
3. Pick a mode and map, then start the match.
4. After the match ends, the result is settled automatically and the local
   server is closed after 12 seconds.

All generated data (save, backups, logs, session snapshots) stays in
`csgo_gc_save/` next to the game executable.

### 7. Updating
Replace `csgo_game.exe`, `bot_stuff.smx` and `bot_stuff.cfg` with the new release
files. Your data in `csgo_gc_save/` is kept.

### 8. Build from source (optional)
```
pip install -r requirements.txt
python src/main.py            # run from source
powershell -File scripts/build.ps1   # package and deploy with PyInstaller
```

The SourceMod plugin source is in `plugin/bot_stuff.sp`. Compile it with
SourceMod 1.12 `spcomp64` and include paths that contain `eItems`, `smlib`,
`navmesh`, `dhooks`, `botmimic`, `PTaH`, `bot_steamids` and `kento_rankme`.

## 目录结构

```
Trae_work/                     源码与构建工作区（不参与游戏运行）
├─ src/
│  ├─ main.py                  入口（--selftest 为非 GUI 自检）
│  └─ csgo_gc_tool/
│     ├─ paths.py              游戏根目录 / 数据目录 / 外部文件定位
│     ├─ data.py               物品数据表（武器、刀、手套、皮肤、探员、音乐盒、箱子）
│     └─ app.py                业务逻辑 + Tkinter 界面
├─ scripts/build.ps1           打包、自检并部署 exe
├─ plugin/                     bot_stuff 插件源码（改强度机制时才需要）
├─ build/                      PyInstaller 中间产物 + 编译好的 bot_stuff.smx
├─ tests/smoke_test.py         非 GUI 冒烟测试（结算、快照、数据表、路径隔离）
├─ csgo_game.spec              PyInstaller 配置
├─ requirements.txt
└─ .gitignore
```

运行时（游戏目录）：

```
csgo legacy/
├─ csgo.exe                    游戏主程序
├─ csgo_game.exe               本工具（打包产物，放在主目录）
├─ csgo_gc/                    GC 本体（csgo_gc.dll / config.txt / inventory.txt）
├─ csgo_gc_save/               本工具的全部运行数据（自动创建）
│  ├─ save.json                养成进度
│  ├─ steamid.txt              玩家 SteamID
│  ├─ session_state.json       对局进度快照（闪退恢复用，结算后自动删除）
│  ├─ sava/                    手动存档备份
│  └─ logs/                    运行日志（run_*.log + latest.log）
└─ csgo/                       游戏内容与 SourceMod 插件（addons/sourcemod）
```

> `inventory.txt` 是例外：它必须留在 `csgo_gc/` 下，因为 csgo_gc.dll 只从那里读取库存。
> 本工具对该文件的所有读写都指向 `csgo_gc/inventory.txt`；其余由本工具生成的文件全部集中在 `csgo_gc_save/`。

## 前置条件

1. Steam 安装 CS:GO Legacy（AppID `4465480`）。
2. `csgo_gc` 已放入游戏目录的 `csgo_gc/`（`csgo_gc.dll`、`config.txt` 等）。
3. 人机增强所需的 SourceMod 位于 `csgo/addons/sourcemod/`（`bot_stuff.smx`、`configs/bot_stuff.cfg` 等）。
   注意是 `csgo/addons`，不是游戏根目录的 `addons`。
4. 游戏需以 `-condebug -netconport 21212 -insecure` 启动（工具建房时会自动带上）。
5. `csgo/cfg/autoexec.cfg` 内必须有 `log on`（否则 console.log 不写连接/击杀/比分行，无法自动结算）。
   内容示例：

   ```
   log on
   developer 0
   ```

## 使用

1. 首次双击 `csgo_game.exe`：会弹窗要求填写 SteamID（`STEAM_1:1:xxxxxxxx` 或 17 位 SteamID64）。
   不填或取消将无法进入主界面；填好后保存到 `csgo_gc_save/steamid.txt`。
2. 之后启动会自动读取 `csgo_gc_save/steamid.txt`；换账号时直接改这个文件即可。
3. 界面上选模式/地图建房，正常打完一局后自动结算；日志见 `csgo_gc_save/logs/`。

### 从旧版本迁移

- 旧版 `csgo_gc/save.json` → 复制为 `csgo_gc_save/save.json`
- 旧版 `csgo_gc/steamid.txt` → 复制为 `csgo_gc_save/steamid.txt`
- 旧版 `csgo_gc/inventory.txt` → 保持在 `csgo_gc/inventory.txt`（不要移动）
- 旧版 `csgo_gc/sava/` → 可复制为 `csgo_gc_save/sava/`

启动时若 `csgo_gc_save/` 下缺少 `save.json` 或 `steamid.txt`，而 `csgo_gc/` 下存在同名文件，会自动复制一次。

## 构建与测试

```powershell
# 打包 + 自检 + 部署到游戏主目录
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\build.ps1

# 只打包不部署
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\build.ps1 -NoDeploy

# 非 GUI 冒烟测试
python .\tests\smoke_test.py
```

打包缓存、PyInstaller 中间产物、Python 字节码缓存分别落在 `build/`、`dist/`、`.cache/`，不会写进游戏目录。

## 人机强度（30 段位）

建房前，工具按当前段位分（新手1级 → 职业5级，每 200 分一级）把强度写进
`csgo/addons/sourcemod/configs/bot_stuff.cfg`；插件在 `OnMapStart` 读取后写入每个 ProBot 的引擎 BotProfile。
曲线取 7 个锚点做分段线性插值，全程单调平滑，不做阶跃补偿。

| 段位 | 反应(s) | 拉枪加速度 | 侵略性 | 开火容差 | 瞄准偏移 | 架枪质量 |
|---|---|---|---|---|---|---|
| 新手1级 | 0.90~1.00 | 700~1100 | 0.15~0.35 | 78 | 100 | 0.08 |
| 入门熟练1级 | 0.83~0.97 | 820~1350 | 0.20~0.42 | 70 | 92 | 0.13 |
| 强大1级 | 0.74~0.90 | 980~1700 | 0.26~0.50 | 62 | 82 | 0.20 |
| 高手1级 | 0.63~0.80 | 1200~2150 | 0.32~0.58 | 54 | 70 | 0.30 |
| 大师1级 | 0.52~0.70 | 1500~2700 | 0.38~0.66 | 47 | 57 | 0.43 |
| 大师5级 | 0.43~0.60 | 1820~3260 | 0.43~0.72 | 41 | 47 | 0.54 |
| 职业1级 | 0.41~0.58 | 1900~3400 | 0.44~0.74 | 40 | 44 | 0.57 |
| 职业5级 | 0.33~0.46 | 2300~4100 | 0.50~0.80 | 35 | 32 | 0.70 |

- 瞄准偏移 = 瞄准点相对人体的随机偏移半径（单位，人体宽约 20~24），越大越容易整枪打空；
- 架枪质量越低越不会「停车再打」，跑动时偏移还会被放大；低于 0.30 不允许边跑边打；
- 明星人机（sh1ro/ZywOo/ropz/donk/m0NESY）在同一段位基础上小幅增强，不做质变；
- 职业5级封顶仍保留偏移 32 与架枪 0.70，不会变成原版那种完美锁头。

## 数据文件

| 文件 | 说明 |
|---|---|
| `save.json` | 等级/经验/金币/段位分/模式进度/待结算掉落/暗金待写入/签到/任务/图鉴/统计/历史/锁定/印记 |
| `inventory.txt` | 游戏库存（KV 格式），由 csgo_gc 与本工具共同读写 |
| `session_state.json` | 每回合/每次击杀落盘；闪退或强杀后下次启动会并入下一局结算 |
| `sava/save.json` | 「保存存档」按钮生成的手动备份 |
| `sava/inventory.txt` | 同上（库存备份） |
| `logs/run_*.log` | 每次启动一份，含人机配置、比分、击杀、结算明细 |
| `logs/latest.log` | 指向本次运行的日志文件 |

## 排查

- 击杀数为 0：核对 `steamid.txt` 与 `console.log` 中的 `STEAM_1:x:y` 是否一致；启动日志会给出自检结论。
- 人机强度未生效：确认 `bot_stuff.cfg` 位于 `csgo/addons/sourcemod/configs/`，且 `csgo/addons/sourcemod/plugins/bot_stuff.smx` 是 `build/bot_stuff.smx` 这一版（原版不读 cfg）。
- 闪退丢进度：看 `csgo_gc_save/session_state.json` 是否还在，下次启动会自动恢复并提示。
- 日志位置：本工具 `csgo_gc_save/logs/`；游戏 `csgo/console.log`；插件诊断日志 `csgo/addons/sourcemod/logs/bot_debug.log`（仅在 cfg 的 `debug_log` 改为 1 时生成）。