# 多语言（简中 / 繁中 / 日服）资源

MaaPCR 的模板资源支持同一节点并列多个语言版本，靠 MaaFramework 的
**多模板匹配「任一命中即可」** 实现跨服通用，不需要任何切换逻辑。

---

## 1. 机制

一个节点的 `template` 写成数组，把各语言版本都列进去：

```json
"PCRArenaStart": {
    "recognition": "TemplateMatch",
    "template": [
        "arena/arena_battle.png",
        "arena/arena_battle.jz.png"
    ]
}
```

MaaFramework 会逐个尝试，命中任一个就算成功。所以：

- 繁中服跑 → 命中 `arena_battle.png`
- 简中服跑 → 命中 `arena_battle.jz.png`
- 同一份 pipeline，同一份 interface，不用分发行版

### 命名约定

| 后缀 | 含义 | 来源 |
|---|---|---|
| 无后缀 | 繁中（台服）| Rino 主资源集 |
| `.jz.png` | 简中（国服 / B服）| Rino GUI 发行版的 `image/JZ/` |
| `.jp.png` | 日服 | Rino GUI 发行版的 `image/JP/` |

`jz` = 简中，沿用 Rino 的叫法。

---

## 2. 这套资源从哪来

**Rino 的 git 仓库只有繁中一套图**，但它的 **GUI 发行版**（`Rino-GUI-Vx.x.x`）
里多了两个覆盖集：

```text
Rino-GUI-V1.7.1/Resource/base/
├── image/
│   ├── JZ/        93 张简中图（jz 前缀）
│   ├── JP/         6 张日服图（jp 前缀）
│   ├── Delicacy/  巡游料理
│   ├── role/      角色头像
│   └── *.png      繁中主资源
└── pipeline/      46 份 pipeline
```

Rino 自己的用法就是并列多模板：

```json
"template": ["活动剧情new.png", "JZ\\jz活动剧情new.png", "JP\\jp角色剧情new.png"]
```

MaaPCR 沿用这个思路，只是把目录式的 `JZ\xxx.png` 改成后缀式的 `xxx.jz.png`，
让同一节点的各语言版本在文件树里挨着放。

---

## 3. 导入

工具：`tools/import_locale_assets.py`

```powershell
# 先预览会做什么
python tools\import_locale_assets.py --source <Rino-GUI 目录> --dry-run

# 实际导入
python tools\import_locale_assets.py --source <Rino-GUI 目录>

# 只复制图片，不改 task JSON
python tools\import_locale_assets.py --source <Rino-GUI 目录> --no-rewrite
```

`--source` 可以指向 GUI 发行版根目录，也可以直接指向 `Resource/base`。

脚本做三件事：

1. **解析 Rino pipeline 建立映射** —— 每个含 `JZ`/`JP` 的 `template` 数组本身
   就是一组等价图，这是权威来源；
2. **复制变体** —— 对 MaaPCR 已迁移的模板，查出它原本的繁中名，若有 JZ/JP
   变体就复制过来，命名为 `<原名>.jz.png` / `.jp.png`；
3. **改写 task JSON** —— 把单模板引用扩成多模板数组。

### 为什么映射不能靠文件名猜

JZ 的命名和繁中名**不是简单前缀关系**：

| 繁中 | 简中 |
|---|---|
| `羁绊已上限.png` | `jz_好感度已上限.png` |
| `mana冒险.png` | `jz_mana扫荡.png` |
| `全部选择.png` | `jz一般商店全选.png` |
| `一键执行.png` | `行程表一键执行.png`（连 jz 前缀都没有）|

所以脚本从 pipeline 的 `template` 数组里读映射，而不是做字符串变换。

### 已迁移模板与 Rino 原名的对照表

`import_locale_assets.py` 里的 `MAAPCR_TO_RINO` 字典维护「MaaPCR 英文名 →
Rino 中文名」的映射。**新增模板时要同步补这张表**，否则该模板不会获得
多语言变体。

完整对照见本文 [附录 A](#附录-a-模板对照表)。

---

## 4. 当前状态

```text
assets/resource/image/   371 张
  ├── 繁中主图            270 张
  ├── .jz.png（简中）      93 张
  └── .jp.png（日服）       8 张
```

20 份 task JSON 的 `template` 已扩成多语言数组。

覆盖情况：Rino 的 JZ 集只有 93 张，覆盖的是**文字差异明显**的界面元素
（按钮文案、提示语、标题）。纯图形元素（图标、角色头像、料理图）繁简通用，
Rino 也只有一套，脚本会报告为「无对应变体」。

---

## 5. 哪些地方不用图片走 OCR

文字类判定优先用 OCR + 多写法列表，比维护多套图更省事：

```json
"expected": ["OK", "确认"]
"expected": ["前往標題", "前往标题"]
"expected": ["自动", "自動", "AUTO"]
```

这也是 Rino pipeline 里的常见写法。战斗轴的两个开关（自动 / 立即发动）
就是这么做的——JZ 集里本来也没有这两个按钮的图，见
[`BATTLE_REPLAY.md`](./BATTLE_REPLAY.md) §3.1。

**判断标准**：
- 纯文字、字体清晰 → OCR + 多写法
- 带图标 / 复杂背景 / 文字很小 → 模板 + 多语言变体

---

## 6. 注意

- **变体图不参与站位或坐标计算**，只影响识别命不中。所以给一个节点补变体
  是安全操作，不会改变行为。
- **`.jz` / `.jp` 后缀在 MaaFramework 眼里就是普通文件名**，没有特殊语义，
  纯粹是 MaaPCR 的命名约定。
- 目前 `interface.json` 的 `resource` 只声明了 `CN`。想做成 GUI 里可选的
  服务器切换，需要拆成多个 resource 条目并各自指定 path —— 但既然多模板
  匹配已经跨服通用，除非要**排除**某服的误匹配，否则没必要。

---

## 7. 相关文件

| 路径 | 说明 |
|---|---|
| `tools/import_locale_assets.py` | 多语言资源导入 + JSON 改写 |
| `tools/dump_locale_mapping.py` | 生成本文附录 A（支持 `--check` 做 CI 校验）|
| `tools/import_from_rino.py` | 从 Rino git 仓库导入基础资源 |
| `docs/RINO_INTEGRATION.md` | Rino 迁移总说明 |
| `docs/BATTLE_REPLAY.md` | 战斗轴（开关判定用 OCR 的实例）|

---

## 附录 A：模板对照表

182 条映射，覆盖 24 个功能域。「变体」列表示该模板当前已有哪些语言版本：

- `jz` — 有简中变体（`<名>.jz.png`）
- `jp` — 有日服变体（`<名>.jp.png`）
- `—` — Rino 也只有一套图（纯图形元素，繁简通用）

统计：**105 个有简中变体，8 个有日服变体，77 个无变体**。

> 本附录由脚本生成，请勿手工编辑。修改 `MAAPCR_TO_RINO` 后运行：
>
> ```powershell
> python tools\dump_locale_mapping.py
> ```

#### `activity/` — 日常活动

| MaaPCR 模板 | Rino 原名 | 变体 |
|---|---|---|
| `activity.png` | `活动.png` | jz |
| `beat_boss.png` | `击败一只活动BOSS.png` | — |
| `claim_task.png` | `领取活动任务奖励.png` | — |
| `leave.png` | `离开活动任务奖励.png` | — |
| `login_reward.png` | `活动登录奖励.png` | — |
| `rerun.png` | `复刻活动.png` | — |
| `story_menu.png` | `剧情菜单.png` | jz + jp |
| `sweep_btn.png` | `主线冒险扫荡.png` | jz |
| `sweep_done.png` | `活动日常扫荡完成.png` | — |
| `task_reward.png` | `活动任务奖励.png` | — |

#### `alchemy/` — 究极炼成

| MaaPCR 模板 | Rino 原名 | 变体 |
|---|---|---|
| `alchemy_icon.png` | `究极炼成.png` | — |
| `badge.png` | `究极炼成叹号.png` | — |
| `badge2.png` | `究极炼成叹号2.png` | — |
| `gained.png` | `探险门获得了.png` | jz |
| `locked.png` | `贯通上锁.png` | — |
| `ok.png` | `OK.png` | jz |
| `perforate.png` | `炼成.png` | — |
| `perforate_lv3.png` | `贯通3.png` | — |
| `result_ok.png` | `炼成结果确定.png` | — |
| `skip.png` | `跳过.png` | jz |

#### `arena/` — 竞技场

| MaaPCR 模板 | Rino 原名 | 变体 |
|---|---|---|
| `arena_battle.png` | `战斗jjc.png` | jz |
| `arena_done.png` | `竞技场已抵达主页.png` | — |
| `arena_entered.png` | `已进入jjc.png` | jz |
| `battle_skip.png` | `jjc跳过.png` | jz |
| `battle_start.png` | `jjc战斗开始.png` | jz |
| `cooldown.png` | `jjc冷却中.png` | jz |
| `defense_result.png` | `jjc防御结果.png` | — |
| `princess_arena.png` | `公主jjc.png` | jz |
| `rank.png` | `jjc排名.png` | jz |

#### `breeding/` — 角色养成

| MaaPCR 模板 | Rino 原名 | 变体 |
|---|---|---|
| `confirm.png` | `养成强化确认.png` | — |
| `enhance_gear.png` | `强化装备.png` | — |
| `fav_role.png` | `喜爱角色.png` | — |
| `none_to_enhance.png` | `没有可强化的部分.png` | — |
| `ore_cost.png` | `原矿消耗.png` | — |
| `stage_page.png` | `养成关卡界面.png` | — |
| `story_unlock.png` | `剧情解放.png` | — |
| `suggest.png` | `建议强化清单.png` | — |
| `use_ticket.png` | `使用1张扫荡券.png` | — |

#### `cake/` — 喂蛋糕好感

| MaaPCR 模板 | Rino 原名 | 变体 |
|---|---|---|
| `max.png` | `羁绊已上限.png` | jz |
| `no_cake.png` | `蛋糕不足.png` | — |
| `story.png` | `羁绊剧情.png` | jz |
| `story_leave.png` | `羁绊剧情离开.png` | jz |
| `story_skip.png` | `羁绊剧情跳过.png` | jz |

#### `common/` — 通用

| MaaPCR 模板 | Rino 原名 | 变体 |
|---|---|---|
| `level_up.png` | `等级提升.png` | jz |
| `level_up_ok.png` | `等级提升OK.png` | jz |
| `limited_shop.png` | `限定商店.png` | jz |

#### `daily/` — 日常（行程表 + 礼物）

| MaaPCR 模板 | Rino 原名 | 变体 |
|---|---|---|
| `dungeon_fail.png` | `地下城失败.png` | jz |
| `dungeon_sweep.png` | `地下城扫荡.png` | jz |
| `exp_adventure.png` | `经验值冒险.png` | jz |
| `gift_claim_all.png` | `礼物全部领取.png` | jz |
| `gift_icon.png` | `礼物.png` | — |
| `gift_limit.png` | `礼物持有上限.png` | jz |
| `guild_like.png` | `公会点赞.png` | jz |
| `mana_adventure.png` | `mana冒险.png` | jz |
| `mana_buy.png` | `购买mana.png` | jz |
| `schedule_claim.png` | `行程表_领取奖励.png` | jz |
| `schedule_icon.png` | `行程表.png` | — |
| `schedule_nothing.png` | `没有要扫荡的项目.png` | jz |
| `schedule_run_all.png` | `一键执行.png` | jz |

#### `dungeon/` — 露娜塔

| MaaPCR 模板 | Rino 原名 | 变体 |
|---|---|---|
| `main_adventure.png` | `主线冒险.png` | jz |
| `tower.png` | `露娜之塔.png` | jz |
| `tower_sweep.png` | `露娜塔扫荡.png` | — |

#### `enhance/` — 角色强化

| MaaPCR 模板 | Rino 原名 | 变体 |
|---|---|---|
| `all_enhance.png` | `角色全部强化.png` | jz |
| `auto_select.png` | `自动选择.png` | — |
| `confirm.png` | `强化确认.png` | — |
| `done.png` | `自动强化完成.png` | — |
| `pick_role.png` | `请选择角色.png` | — |
| `rank_up.png` | `Rank提升.png` | — |

#### `explore/` — 探险（每日）

| MaaPCR 模板 | Rino 原名 | 变体 |
|---|---|---|
| `all_returned.png` | `探险全部返回.png` | jz |
| `depart_again.png` | `探险再次出发.png` | jz |
| `explore_label.png` | `探险文字.png` | jz |
| `memory_event.png` | `探险回忆事件.png` | jz |
| `no_returned_team.png` | `探险没有已返回的队伍.png` | jz |
| `team_returned.png` | `探险已有返回的队伍.png` | jz |

#### `exploreEvent/` — 探险事件

| MaaPCR 模板 | Rino 原名 | 变体 |
|---|---|---|
| `all_returned.png` | `探险全部返回.png` | jz |
| `destination.png` | `冒险目的地.png` | jz |
| `door.png` | `探险门.png` | — |
| `door_fail.png` | `探险门失败.png` | — |
| `door_gain.png` | `探险门获得了.png` | — |
| `door_go.png` | `探险门前进.png` | jz |
| `end.png` | `探索结束.png` | jz |
| `event_70.png` | `概率事件70.png` | — |
| `talk_skip.png` | `探险对话事件跳过.png` | jz |

#### `fragments/` — 碎片商店

| MaaPCR 模板 | Rino 原名 | 变体 |
|---|---|---|
| `bought.png` | `购买完成.png` | — |
| `buy_once.png` | `角色碎片一次购买.png` | jz |
| `confirm.png` | `碎片购买确认0.png` | jz |
| `refresh_10.png` | `用10立即更新.png` | jz |
| `refresh_100.png` | `用100立即更新.png` | — |
| `refresh_200.png` | `用200立即更新.png` | — |
| `refresh_50.png` | `用50立即更新.png` | — |
| `refresh_500.png` | `用500立即更新.png` | — |
| `refresh_confirm.png` | `碎片重置确认.png` | jz |
| `shop_icon.png` | `商店.png` | jz |
| `tab_arena.png` | `竞技场商店.png` | — |
| `tab_dungeon.png` | `地下城商店.png` | jz |
| `tab_princess.png` | `公主竞技场商店.png` | — |

#### `gacha/` — 免费扭蛋

| MaaPCR 模板 | Rino 原名 | 变体 |
|---|---|---|
| `done.png` | `已抽完免费十连抽.png` | jz |
| `free10.png` | `免费10连抽.png` | — |
| `menu.png` | `扭蛋2.png` | — |
| `ok.png` | `OK.png` | jz |
| `ok3.png` | `OK3.png` | — |
| `updated.png` | `扭蛋更新了.png` | — |

#### `guild/` — 公会 / 小屋

| MaaPCR 模板 | Rino 原名 | 变体 |
|---|---|---|
| `already_like.png` | `已经Like.png` | — |
| `beg.png` | `装备请求.png` | — |
| `guild_icon.png` | `公会.png` | — |
| `house.png` | `公会小屋.png` | — |
| `house_claim_all.png` | `公会小屋全部领取.png` | jz |
| `house_confirm.png` | `公会小屋确定领取.png` | — |
| `house_done.png` | `公会小屋领取完毕.png` | — |
| `house_random.png` | `公会小屋随机前往.png` | jz |
| `like.png` | `Like.png` | — |
| `like_confirm.png` | `公会点赞确定.png` | — |
| `like_reward.png` | `获得Like奖励.png` | — |
| `random_confirm.png` | `随机外出确认.png` | — |

#### `knight/` — 公主骑士

| MaaPCR 模板 | Rino 原名 | 变体 |
|---|---|---|
| `enhance_all.png` | `公主骑士全部强化.png` | jz |
| `no_material.png` | `公主骑士素材不足.png` | — |

#### `relic/` — 遗迹

| MaaPCR 模板 | Rino 原名 | 变体 |
|---|---|---|
| `adventure_entry.png` | `遗迹调查.png` | jz |
| `leave_btn.png` | `遗迹取消.png` | jz |
| `level_up.png` | `等级提升.png` | jz |
| `limited_shop.png` | `限定商店.png` | jz |
| `restore_confirm.png` | `确定要恢复吗.png` | jz |
| `sweep_done.png` | `遗迹扫荡完成.png` | jz |
| `sweep_result.png` | `调查扫荡结果.png` | jz |
| `ticket_confirm.png` | `扫荡券确认.png` | jz |

#### `shop/` — 一般商店

| MaaPCR 模板 | Rino 原名 | 变体 |
|---|---|---|
| `ok.png` | `OK.png` | jz |
| `select_all.png` | `全部选择.png` | jz |
| `shop_done.png` | `商店已购买.png` | jz |
| `shop_entered.png` | `已进入商店.png` | jz |
| `shop_icon.png` | `商店.png` | jz |
| `shop_normal.png` | `一般商店.png` | jz |

#### `stamina/` — 宝石买体力

| MaaPCR 模板 | Rino 原名 | 变体 |
|---|---|---|
| `buy_stamina.png` | `购买体力.png` | jz |
| `confirm.png` | `确定购买体力.png` | jz |
| `gem_restore.png` | `宝石购买体力恢复.png` | jz |
| `restore.png` | `体力恢复.png` | jz |

#### `startup/` — 启动 / 登录

| MaaPCR 模板 | Rino 原名 | 变体 |
|---|---|---|
| `announce_close.png` | `游戏公告.png` | jz |
| `announce_page.png` | `公告.png` | jz |
| `clan_last_day.png` | `战队竞赛最终日.png` | jz |
| `clan_last_day_leave.png` | `战队竞赛最终日离开.png` | jz |
| `download_data.png` | `资料下载.png` | jz |
| `download_res.png` | `下载资源.png` | — |
| `exit_confirm.png` | `结束游戏确认.png` | jz |
| `home_confirm.png` | `确认主界面.png` | — |
| `home_shop.png` | `商店.png` | jz |
| `skip.png` | `跳过.png` | jz |

#### `story/` — 剧情

| MaaPCR 模板 | Rino 原名 | 变体 |
|---|---|---|
| `activity_new.png` | `活动剧情new.png` | jz + jp |
| `append_download.png` | `追加资料下载.png` | jz + jp |
| `choose_dialog.png` | `选择对话框.png` | — |
| `download_error.png` | `下载发生错误.png` | — |
| `extra_activity.png` | `额外活动剧情.png` | — |
| `gained_item.png` | `料理获得道具.png` | — |
| `main.png` | `主线剧情.png` | jz + jp |
| `menu.png` | `剧情菜单.png` | jz + jp |
| `no_voice.png` | `无配音.png` | jz + jp |
| `role_done.png` | `角色剧情已完成.png` | — |
| `role_new.png` | `角色剧情new.png` | jz + jp |
| `role_story.png` | `角色剧情.png` | — |
| `show_speed.png` | `显示速度.png` | — |
| `skip_anim.png` | `跳过动画.png` | jz + jp |
| `skip_anim2.png` | `跳过动画2.png` | — |
| `skip_story.png` | `跳过剧情.png` | — |
| `skip_story_confirm.png` | `确定跳过剧情.png` | — |
| `tower_new.png` | `露娜塔new.png` | jz |

#### `sweep/` — 主线扫荡

| MaaPCR 模板 | Rino 原名 | 变体 |
|---|---|---|
| `activity_content.png` | `活动特别内容解放.png` | — |
| `adventure_no_stamina.png` | `冒险体力不足.png` | jz |
| `guild_battle_bonus.png` | `工会战次数增加页面.png` | — |
| `level_up.png` | `等级提升.png` | jz |
| `level_up_ok.png` | `等级提升OK.png` | jz |
| `limited_shop.png` | `限定商店.png` | jz |
| `main_adventure.png` | `主线冒险.png` | jz |
| `main_no_stamina.png` | `主线扫荡体力不足.png` | jz |
| `main_sweep_btn.png` | `主线冒险扫荡.png` | jz |
| `restore_attempts.png` | `恢复挑战次数.png` | jz |
| `sweep_challenge_1.png` | `主线扫荡进行挑战.png` | jz |
| `sweep_challenge_2.png` | `主线扫荡进行挑战2.png` | — |
| `sweep_result.png` | `调查扫荡结果.png` | jz |

#### `task/` — 任务奖励

| MaaPCR 模板 | Rino 原名 | 变体 |
|---|---|---|
| `all_claimed.png` | `任务奖励全部领取if.png` | — |
| `claim_all.png` | `全部领取.png` | jz |
| `close.png` | `关闭按钮.png` | jz |
| `panel.png` | `每日任务界面.png` | — |
| `task_icon.png` | `任务.png` | jz |

#### `temple/` — 神殿

| MaaPCR 模板 | Rino 原名 | 变体 |
|---|---|---|
| `adventure_entry.png` | `遗迹调查.png` | jz |

#### `tools/` — 小工具

| MaaPCR 模板 | Rino 原名 | 变体 |
|---|---|---|
| `battle_menu.png` | `战斗页面菜单.png` | jz |
