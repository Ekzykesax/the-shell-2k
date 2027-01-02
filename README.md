# The Shell Part I（壳之少女）原生 2K 高清化补丁与构建工具链

将 **《壳之少女》（The Shell Part I / 殻ノ少女，Steam Artemis 引擎版）** 从原生 `1280×720` 无损升级至 **真原生 `2560×1440`（整 2.0×）** 的补丁工具链与构建方案。

- **零修改 `TheShell.exe` 与任何 DLL**（完全不影响 Steam CRC 校验、成就与云存档）
- **即插即用 / 无损卸载**：仅利用 Artemis 原生分包覆盖机制挂载 `TheShell.pfs.098` + `TheShell.pfs.099`，删除即可 100% 还原
- **全兼容原有存档**：`savedata` 路径与结构零改动（旧存档 `156×88` 缩略图仅显示为槽位 1/4 大小，重新覆盖保存即自动更新为 `312×176`）

> **免责声明**：本仓库**不包含任何游戏本体美术、音频、剧本或成人内容资源**，仅开源解包/修补/超分/矢量重绘/封包脚本与效果对比展示图（所有展示图均精选开篇日常/UI，**无剧透、全年龄**）。请使用正版游戏自行构建。

---

## 效果对比（无剧透）

### 实机场景分屏（原版 720p 全屏拉伸 vs 原生 2K）
![实机场景分屏对比](docs/images/scene_split.png)

### 立绘与背景 100% 2K 裁切
![立绘与背景对比](docs/images/scene_face.png)

### 常规背景 2K 对比（`4x-UltraSharp`）
![樱花校门背景对比](docs/images/bg_sakura_gate.png)
![教室背景对比](docs/images/bg_classroom.png)

### 大地图与有字背景重绘（Nano Banana 3 · 2K，对齐偏移 `0px`）
![大地图与有字背景对比](docs/images/bg_map_nb3.png)

### 事件 CG（`4x_foolhardy_Remacri`）
![CG e003 对比](docs/images/cg_e003.png)

### 全屏 UI 重绘（Nano Banana 3 · 2K，对齐偏移 `0px`）
![UI 重绘对比](docs/images/ui_nb3_showcase.png)

### 对话框快捷图标与弹窗按钮
![mw 图标对比](docs/images/mw_icons.png)
![dialog.png 矢量重绘对比](docs/images/dialog_vector.png)

---

## 实现原理

Artemis 引擎启动时按 `.pfs` 编号递增挂载虚拟文件系统，高编号自动覆盖低编号：

```mermaid
flowchart BT
    Base["TheShell.pfs（本体）"] --> P000["TheShell.pfs.000"]
    P000 --> P040["TheShell.pfs.040"]
    P040 --> P050["TheShell.pfs.050（可选无修补丁）"]
    P050 --> P060["TheShell.pfs.060 / .065"]
    P060 --> P098["TheShell.pfs.098（bg / bg2 / ev / cg，< 2 GB）"]
    P098 --> P099["TheShell.pfs.099（fg / fa / UI / 脚本，< 2 GB）"]
```

1. **为什么拆成 `.098` 和 `.099` 两个包？**  
   实测 Windows 64 位 Artemis 的 `fseek` 使用有符号 32 位偏移（`int32` 上限 **`2.0 GiB`**），单包超过 2 GB 会导致靠后的 `system.ini` 读取失败并回退寻找 `main.iet`。拆分后两包均严格 `< 2 GB`。
2. **为什么不用改 710 个剧情脚本（`.ast`）？**  
   `system\init.lua` 原生支持 `game.scale = game.width / init.game_scale[1]`，将 `system.ini` 改为 `2560×1440` 后 `mulpos()` 自动将剧情坐标 ×2。只需通过 `patch_scripts_2k.py` 修补未走 `mulpos()` 的配置与表字段（含 `cx/cy/cw/ch`、`date01~10` 的 `p1/p2/p3`、滑块 `p2`、6 个 `.ipt` 与 10 个硬编码 `.lua`）。
3. **分类超分策略（经实机 A/B 对比选定）**：

| 资产类型 | 处理方案 | 理由 |
| --- | --- | --- |
| `image\bg` / 纯场景 `bg2` | `4x-UltraSharp`（4× → 2×） | 建筑与室内线条最锐利 |
| 16 张高优先有字背景 + `map_base.png` 大地图 | Nano Banana 3（2K，保留透明通道与顶栏/侧栏） | 汉字/日文招牌、车站牌、书页与 28 处地图地名清晰无粘连（`bg71b.png` 待补） |
| `image\ev` / 大图 `cg` | `4x_foolhardy_Remacri`（4× → 2×） | 保留水彩与纸纹肌理 |
| `image\fg` / `image\fa`（透明立绘） | RGB 外扩 + Alpha 分离 `RealESRGAN_x4plus_anime_6B` | 零黑边/白边，线稿干净，速度快 |
| 18 张全屏 UI + `mw` 图标 + 6 个确认弹窗 | Nano Banana 3（2K）+ 纯黑底无损 Alpha 还原 | 细小空心汉字零粘连，对齐 `0px` |
| `pc\cn\mw\dialog.png` | Python 真矢量重绘（`msyhbd.ttc`） | 彻底消除原版模糊粉光晕 |
| 遮罩 / 字幕 / 人员表 / 缩略图 | `Lanczos 2×` | 防止渐变条纹与文字畸变 |

---

## 成品补丁安装 / 卸载（如有获取 Releases 或网盘成品）

> **前置条件**：以下成品基于官方 R18 补丁（`TheShell.pfs.040`）与 `.050` / `.060` / `.065` 构建，**不含 `.040` 本身**。如使用 R18 版本，请先安装官方 `.040` 补丁后再放入本补丁。

1. 将 `TheShell.pfs.098` 与 `TheShell.pfs.099` 放入游戏根目录（与 `TheShell.exe` 同级）。
2. 启动游戏即可生效（支持 Steam 直接启动）。
3. **卸载**：删除 `TheShell.pfs.098` 与 `TheShell.pfs.099` 即可 100% 还原。

### 简体中文版实测参考校验值（SHA-256 · `v1.0.1`）

| 文件 | 大小 | SHA-256 |
| --- | --- | --- |
| `TheShell.pfs.098` | `1,668.9 MB` | `4479E793C9B0DCF4F38BAF0C71069BBF3F36AC4A81587F46661C45FCB52E1EF8` |
| `TheShell.pfs.099` | `1,039.0 MB` | `043BF181DCEA021A2379F0CF820A6CA49693E9D18A40A0A835F650AD9A64B028` |

> 注：以上校验值为包含 `.040` / `.050` 补丁资源合并构建的个人实测成品；如发布至公开平台，请自行确保遵守当地法规与平台条款。

### 更新日志
- **`v1.0.1`**：使用 Nano Banana 3（2K，`0px` 偏移）重绘大地图 `map_base.png`（保留顶栏/侧栏及透明通道，28 处地名与图例零错字）及 16 张高优先有字背景（`bg63a~c`、`bg77a`、`bg59a~c`、`bg15a~b`、`bg33a~c,e`、`bg03a~b`、`bg71a`，严格保留 `bg03`「高城医院」与 `bg71a`「高成医院」字形差异）；补充背景与大地图对比图及 `.040` 前置说明。`bg71b.png` 暂保持 `4x-UltraSharp` 2K，待后续补跑。
- **`v1.0.0`**：首次发布原生 2K 工具链与全量超分/UI 重绘方案。

---

## 从零自行构建

### 环境依赖
- Python 3.10+、NVIDIA GPU（推荐 8 GB 显存及以上）
- `pip install -r requirements.txt`（需安装带 CUDA 的 PyTorch）
- 将以下 3 个模型放入同一目录（如 `models/`）：
  - `RealESRGAN_x4plus_anime_6B.pth`
  - `4x_foolhardy_Remacri.pth`
  - `4x-UltraSharp.pth`

### 构建步骤

```powershell
# 1. 按优先级解包合并原版资源（支持 cn / tw / en）
python scripts/extract_pfs.py --game-dir "D:\SteamLibrary\steamapps\common\The Shell Part I" --out-dir work/raw --lang cn

# 2. 修补原生 2K 舞台、UI 表、字体与硬编码脚本
python scripts/patch_scripts_2k.py --raw-dir work/raw --out-dir work/overlay --lang cn

# 3. 分类 AI 超分（支持断点续跑，CPU 分块累加防 8GB 显存溢出）
python scripts/upscale_2k.py --raw-dir work/raw --out-dir work/stage_2k --models-dir models --ev-model remacri --tile 384 --compress 6

# 4. 真矢量重绘确认弹窗按钮图集
python scripts/redraw_dialog_2k.py --raw-png work/raw/pc/cn/mw/dialog.png --out-png work/stage_2k/pc/cn/mw/dialog.png

# 5. 将 work/overlay 合并进 work/stage_2k 后，按 < 2 GB 拆成两个目录分别封包
python scripts/pack_pfs.py work/stage_p98 work/out/TheShell.pfs.098
python scripts/pack_pfs.py work/stage_p99 work/out/TheShell.pfs.099
```

---

## 致谢
- Innocent Grey / Artemis Engine
- Real-ESRGAN / `4x_foolhardy_Remacri` / `4x-UltraSharp` 模型作者
- `spandrel` 推理库作者

## License
本仓库代码采用 [MIT License](LICENSE)。
