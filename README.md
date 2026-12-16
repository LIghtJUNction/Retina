# 回望　/　RETINA

**[在线运行 · 无需安装](https://lightjunction.github.io/Retina/)**　/　[下载源码 ZIP](https://github.com/LIghtJUNction/Retina/archive/refs/heads/main.zip)

200 万个体如何在看不见全局的情况下走出一张网？按住画面，在岔路口加一滴养分。观察原来的路有没有变细，再点一次「扰动」。

浏览器需支持 WebGPU。打开后点「开始模拟」，默认用 50 万个体和 1280 × 720 网格。右上角切到 [200 万个体](https://lightjunction.github.io/Retina/?mode=full) 可使用完整网格。点「看全景」观察汇聚，展开下方说明可勾选对照组。两档共用 `src/colony.wgsl`。模拟在设备上运行，性能取决于显卡，内置浏览器可能不提供 WebGPU。

## 在 Linux 上运行原版

先安装 Git、Rust 稳定版、Vulkan 显卡驱动、Python 3 和 Tk。桌面版只需要 Pillow。需要合成声音或导出视频时再安装 FFmpeg、NumPy 和 SciPy。首次启动会编译 Rust 依赖。

```bash
git clone https://github.com/LIghtJUNction/Retina.git
cd Retina
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install Pillow
python3 live.py
```

本地浏览器版可在项目根目录执行 `python3 -m http.server 8080 --bind 127.0.0.1`，然后打开 [localhost:8080](http://localhost:8080/)。

## 成片的模拟参数

**40 秒 · 30 帧/秒 · 2,000,000 个体 · 随机种子 0x51edb10d**
画面由 Rust、wgpu 与 WGSL 在 Vulkan 上演算。Python 合成 5 层立体声拟音。`render.sh` 导出无字的原始镜头。

## 操作

需要 Linux x86-64、Vulkan 显卡、含 Cargo 的 Rust 工具链、Python 3、Tk 和 Pillow。默认选独显。每个存储缓冲区上限需要至少 118 MB，并且每个计算阶段能同时绑定 8 个存储缓冲区。实测平台为 Arch Linux，RTX 4060 Laptop GPU，驱动 620.85.02，Rust 1.100.0，wgpu 30.0.1。用 `python3 live.py --width 640` 降低成像负担，个体数量和底层网格保持不变。启动或重置时需要先预演 180 步。

| 操作 | 效果 |
| --- | --- |
| 按住鼠标左键、右键 | 局部补充养分、驱离附近群体 |
| [ 和 ] | 缩小和放大作用半径 |
| 滚轮、中键拖动 | 在光标位置缩放、平移 |
| A、C | 全景观察、恢复跟拍 |
| D | 向介质注入一次剪切扰动 |
| 空格、R、Esc | 冻结或继续、原种重置、退出 |

前 40 秒用成片的环境脚本，之后仍继续演化。交互窗口默认为静音，固定混音随成片导出。插入扰动以后可观察它如何重新结网。没有音频时钟牵引，机器慢时每步会花更长时间。

### 复现操作

```bash
python3 live.py --record my-take.jsonl
python3 live.py --replay my-take.jsonl
python3 live.py --replay proof/mouse.jsonl
python3 live.py --control
python3 live.py --seed 20261216
```

录制只保存本窗口内逐帧的作用点、剂量、作用半径、镜头、扰动和控制状态，以及每 30 帧一次的图像校验值。请使用新文件名。附带示范在虚拟显示器上运行，包含投喂、缩放、扰动、暂停和重置。93 帧回放的 4 个采样点全部匹配。

## 重算成片

在可安装依赖的新环境中先准备 Python 包。系统已安装时可跳过。另需 FFmpeg 和 ffprobe。

```bash
python3 -m pip install -r requirements.txt
bash render.sh
```

默认使用 libx264，NVIDIA 设备可用 `ENCODER=nvenc bash render.sh` 加速编码。GPU 模拟保持不变。输出包括 2560×1440 的母版和 1920×1080 的观看版，均为 BT.709、H.264、AAC 48 kHz 双声道。音画各 40 秒。重算时查看脚本打印的输出目录。单独运行 `python3 sound.py --stems` 会生成混音和五个浮点 WAV 分轨。声音按摩擦、沙粒、纤维撕裂、振翅、呼吸来建模，没有外录采样。原混音的随机数、库版本、响度和校验值在 `run.json`。

## 为什么会看见眼睛

1. 先均匀播种。每个个体占 32 字节，保留位置、速度向量、能量、近期摄食均值、转向记忆和感受器差异。方向取速度的单位向量。每步只在当前位置和沿前、左、右方向的短距离取样。感知半径不超过 30 格。细丝探索群与两种主要沉积群采用不同的响应系数。
2. 个体按附近的同类、异类分泌物、光照、食物、组织、拥挤和记忆转弯。进入同一格的个体通过整数原子计数共同消费资源。浓度和纤维有不同的扩散与衰减时间。细胞数固定，生长指细胞外组织的沉积和吸收。
3. `matrix` 使用四邻域拉普拉斯算子，显式更新 Gray–Scott 的 U、V。局部供养控制补给和清除项，沉积物会改变 V，V 又参与感知和组织形成。这里是艺术模拟，参数没有做生物实验标定。
4. 营养和照明的几何分布经过设计。初始岛屿从左向右被弧形供养带、中心高亲和区、带角向变化的环形养分及局部避让区替换。某处何时换液由 `12.85 + 0.00435x + 0.48 sin(0.007y)` 决定，过渡历时 1.98 秒。每个位置按时序改变环境。群体没有目标坐标表、图像输入或全局误差反馈。
5. `bodies` 投影真实个体的朝向和亚像素位置。`photograph` 只使用模拟沉积、个体投影和成像参数生成透光、组织阴影、边缘反光、浮泡和景深。镜头于 26.8 秒开始最终拉远。第 39 秒引入时变剪切流、扩散散射和更强的蒸发，流场同时影响个体与基质。
6. 运行 `python3 compare.py` 重算两组的第 38 秒，打开生成的 `comparison.html` 拖动对比。图片和统计数值都由本次运行生成。用 `--control` 可以在原始供养下实时观察。对照组同时关闭第二套营养与光照，不能据此单独估计两种引导的贡献。

## 校验与文件

```bash
python3 verify.py
```

该命令会重新跑完 1,380 步，仅降低输出取样频率。它在 6 帧回读全部个体，检查位置、能量、运动数量，并以每 64 位字为单位更新状态摘要。第 0、450、570、900、1140、1199 帧的对照基准在 `proof/master.log`。同卡复跑已通过。不同 GPU、驱动或编译器的浮点舍入会在迭代中放大，跨设备可能长出不同的支路。影片编码器也可能生成不同的 MP4 字节。状态摘要与文件 SHA-256 各自回答不同问题。

| 路径 | 内容 |
| --- | --- |
| src/main.rs | Vulkan 设备、缓冲区、调度、交互协议、状态读回 |
| src/colony.wgsl | 全部模拟规则、场参数、镜头和显微成像 |
| run.json、plan.json | 实际运行参数、时间点、镜头与声音提示 |
| live.py、sound.py、render.sh | 交互控制、拟音和可重复导出 |
| proof/ | 基准记录、动作回放数据与音频测量 |

高级用法可直接调用 Rust 程序。默认向标准输出写无文件头的 RGBA8 像素，诊断信息发往标准错误。帧号从零开始，终点排除。跳过输出的帧仍执行全量模拟。命令示例取出第 38 秒保留原养分和光照的画面。

```bash
cargo run --release --locked -- --width 960 --start 1140 --end 1141 --study 2 \
  | ffmpeg -v error -f rawvideo -pix_fmt rgba -s 960x540 -i - -frames:v 1 control.png
```

## 重剪带解说字幕的开源版

[项目二维码（SVG）](film/project-qr.svg) 指向本仓库。扫描后可从文档顶部进入在线模拟。剪辑表在 [film/open.json](film/open.json)。

在上面激活的虚拟环境里安装依赖，准备中文字体 Noto Serif CJK SC Bold 和 Noto Sans CJK SC Bold。可用环境变量 `RETINA_SERIF`、`RETINA_SANS` 指向相应的 TTC 文件。片头数字、等宽字和网址分别使用 Bodoni Moda Bold、DM Mono Regular、DejaVu Sans Bold，可用 `RETINA_LATIN`、`RETINA_MONO`、`RETINA_URL` 传入字体路径。缺少前两种西文字体时会尝试 DejaVu。

```bash
python3 -m pip install -r film/requirements.txt
bash render.sh
bash film/cut.sh output/Retina.mp4 Retina-Open.mp4
```

如果已生成过无字幕版，可直接在最后一行传入 1080p、30 fps、带声音的原片路径。多次渲染时请以 `render.sh` 输出的新目录为准。剪辑器使用光流给录制的两个半速片段补帧，放大镜按个体位置跟拍。三条指示线由速度、感受器参数和短期记忆的变化重建，表示下一步的探测方向和距离。

随附 [轨迹数据](film/track.csv) 来自本片第 75 至 185 帧，跟踪编号为 565246 的个体。列依次为记录类型、帧号、编号、位置 x 和 y、速度 x 和 y、能量、短期记忆、转向、感受器参数。要在自己的机器上取样，可用同一块显卡和同一随机种子执行以下命令。

```bash
cargo run --release --locked -- --width 320 --start 75 --end 186 --track-id 565246 --bench 2>tracking.log
grep '^cell,' tracking.log > my-track.csv
RETINA_TRACK=my-track.csv bash film/cut.sh output/Retina.mp4 my-cut.mp4
```

若换设备后该个体游出了拍摄范围，可将 `--track-id 565246` 换成 `--pick-x 890 --pick-y 719`，从第一帧起跟拍该点附近的一名非探索型个体。取样只读回 GPU 数据，不改动模拟状态。

## 许可和反馈

源码以 [MIT](LICENSE) 发布。欢迎将实验条件、运行结果或改进通过 [Issues](https://github.com/LIghtJUNction/Retina/issues) 和 Pull Request 分享给上游。反馈跨设备差异时，请带上显卡、驱动、种子与出现分岔的时刻。
