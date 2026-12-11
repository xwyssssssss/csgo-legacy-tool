# CSGO 结算系统（csgo_gc 配套工具）

CS:GO Legacy（AppID 4465480）+ csgo_gc 的本地结算与养成工具：读取 `console.log` 自动统计比分/击杀/阵亡，
结算经验、等级、金币、掉落、段位，并提供开箱、抽奖、商店、汰换、出售、磨损重生成、任务、签到、图鉴、
统计、高光印记、历史记录等界面功能；建房前会按当前段位同步人机强度到 SourceMod 插件配置。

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