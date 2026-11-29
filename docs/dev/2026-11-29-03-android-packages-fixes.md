# 软件包收尾：pkg 装过 numpy 后 pip 提示一致、设备测试照样通过，卸载和全部清掉的提示说清楚（29-01、29-02 没做到的部分）

- 状态：待实现
- 日期：2026-11-29
- 上一份：[2026-11-29-02-android-packages](2026-11-29-02-android-packages.md)、[2026-11-29-01-android-python](2026-11-29-01-android-python.md)
- 涉及：安卓

## 现在的样子

29-02 的软件包功能在模拟器上都能用：装 Node、ffmpeg、SSH、zip / unzip、NumPy，Codex 自己装包，强停、覆盖安装后还在，`pkg reset --yes` 能清掉。但验收不通过，有三处没做到（详见 29-02 的验收记录）：

1. 用 `pkg install numpy` 装过 numpy 以后，再敲 `pip install numpy`，先显示「Waddle pip 仅支持纯 Python wheel……numpy 请运行 pkg install numpy」，接着又显示 `Requirement already satisfied`，退出码 0。提示自相矛盾。设备上装过 pkg 的 numpy 时，国际版完整设备测试 73 项里有 2 项 Python 用例因此失败（其中一项是不联网也会跑的默认用例）。
2. `pkg uninstall nodejs` 以后，新开的终端里敲 `node` 提示找不到命令；但卸载前已经运行过 `node` 的那个终端，提示的是 `.../p/bin/node: No such file or directory`，用户看不懂。ffmpeg 等其他包也一样。
3. `pkg reset --yes` 的输出是「准备 0 个包（含依赖），原环境在安装完成前仍可使用。完成。已装的软件可在任意终端直接使用。」，沿用了安装的文案，看不出清掉了什么、保留了什么。
4. （29-01）推到 GitHub 后，29-01 新加的「问 AI 生成的 Python 命令要确认后才运行」这条设备测试，在国际版 allow 组失败（命令编辑框没拿到焦点）；本地模拟器上是通过的。见 [Android 运行](https://github.com/wu-zhonghua/Waddle/actions/runs/46263932731)。

## 要做什么

把这四处补好，让 29-01、29-02 能通过验收。这是小红书宣传「手机上一条命令装软件」之前的收尾。

- 用 pkg 装过 numpy 以后，`pip install numpy`（以及 `pip3`、`python -m pip`）给出和实际情况一致的提示，比如告诉用户 numpy 已经由 pkg 装好、可以直接 `import`。没用 pkg 装过时，继续提示改用 `pkg install numpy`，并且算失败。两种情况都不能把已有的环境弄坏。
- 设备测试不能依赖设备上装没装过软件包：不管 pkg 装没装过 numpy 等包，默认设备测试都要全部通过；按实现说明的顺序跑网络、持久化、reset 的用例，以及同时打开 Python 和软件包的网络参数跑完整套，也都要全部通过。
- 卸载或 `pkg reset` 以后，在**任何**终端里（包括卸载前已经用过这个命令的终端）敲这个命令，都要提示找不到命令，或者给出一句能看懂的提示告诉用户怎么办。不能只显示 `No such file or directory`。
- GitHub 上的安卓设备测试里，29-01 加的 Python 命令确认用例要稳定通过（国际版、国内版的 allow、deny 组都是）。国际版账号页那两条老失败由 2026-11-24-01 处理，不算在这份里。
- `pkg reset --yes` 的输出说清楚这次清掉了什么（下载的软件包和缓存）、保留了什么（用户文件、pip 库、npm 项目、登录、设置、自带工具），不要用安装完成的文案。没装过任何包时执行也要给出合适的提示。

## 不做

- 新增可装的软件包，或者改动现有包的版本、下载来源。
- 改 29-02 已经验收做到的其他行为（安装进度、持久化、Codex 装包审批等）。
- 桌面端、官网、小红书文字。

## 怎样算做好

在安卓模拟器 `Waddle_API_35` 上装国际版和国内版各看一遍（`Youzai_API_35` 是别的项目的，不要用）。能连 Fold7 时也在 Fold7 上看。Fold7 只对用户 0 覆盖安装，不卸载、不清数据，不要装到用户 95。

- `pkg install numpy` 之后敲 `pip install numpy`，提示和实际一致，用户能看懂 numpy 已经能用；`python3 -c 'import numpy'` 正常。`pkg reset --yes` 之后再敲 `pip install numpy`，提示改用 `pkg install numpy`，退出码不是 0。requests、openpyxl 前后都能用。
- 同一个终端里先运行 `node`，再 `pkg uninstall nodejs`，然后在这个终端和一个新终端里分别敲 `node`，都显示能看懂的「找不到命令」或怎么办的提示。`pkg reset --yes` 之后对 ffmpeg 做同样的检查，结果一样。
- `pkg reset --yes` 的输出说清楚清掉了什么、保留了什么；没装过任何包时执行，提示也合理。之后用户文件、pip 库、Codex 登录、设置、自带的 Bash、Git、curl、ripgrep、Python、Codex 都还在。
- 设备测试：先按实现说明跑软件包的网络用例（装好包后留在设备上），接着不清掉、直接跑一次完整设备测试（同时打开 Python 和软件包的网络参数），全部通过；再强停、覆盖安装，跑持久化和 reset 用例，也全部通过。国际版、国内版都要这样跑一遍。
- 29-02 已做到的功能照常：Node / npm、ffmpeg、SSH / SCP / git over ssh、zip / unzip、NumPy、Codex 对话里装包并每条命令请用户允许、强停和覆盖安装后包还在。两种发行版的构建、单测、lint 通过。推到 GitHub 后，Android checks 里除了 2026-11-24-01 负责的账号页两条以外都通过，29-01 的 Python 命令确认用例在四组里都通过。

---

## 实现说明（实现者填写）

## 验收记录（验收者填写）
