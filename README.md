# Flow Skill

让 AI 助手通过已登录的 Ego Lite 操作 Google Flow 中文网页。可以按作品编号下载图片、视频，核对生成报价，或将多条任务排队执行。无需在脚本里填写 Google 密码或 API Key。生成和高清处理仍可能消耗 Flow 积分。

**[下载最新版 ZIP](https://github.com/smaball117/flow-skill/releases/latest/download/flow-skill.zip)** · [版本记录](https://github.com/smaball117/flow-skill/releases) · [报告问题](https://github.com/smaball117/flow-skill/issues)

## 交给 AI 安装

把下面这段话发给有本机文件和终端权限的助手。

> 请从 https://github.com/smaball117/flow-skill 下载最新版发布包，阅读 README 和安装脚本，检查本机依赖并安装到当前客户端的技能目录。保留已有数据。安装后只检查命令能否启动，不提交生成任务，不消耗积分。

## 自己安装

1. 准备 [Python 3.10 或更高版本](https://www.python.org/downloads/)、[FFmpeg](https://ffmpeg.org/download.html)（含 ffprobe）和带 ego-browser 命令的 Ego Lite。将命令加入 PATH，重新打开终端。安装器只检测依赖，不会下载其他软件。
2. 下载并完整解压 ZIP。Windows 用户双击 **install.cmd**。默认安装在用户主目录的 `.agents/skills/flow-skill`，适用于 Codex。无需管理员权限。
3. 重启客户端，新建会话。在 Ego Lite 中自行登录 [Google Flow](https://flow.google.com/)，复制目标项目的网址，发给助手。请勿分享密码、验证码、Cookie 或带签名的下载链接。

其他客户端请先确认支持 SKILL.md，在解压目录运行 `python install.py --skills-dir "你的技能父目录"`。macOS 或 Linux 可用 python3，运行环境需自行验证。只想检查环境时运行 `python install.py --check`。

## 第一次试用

先试一个不需要生成的任务，把括号里的内容换成自己的信息。

> 用 $flow-skill 打开我的 Flow 项目（项目网址），列出已有图片让我选择。只下载我指定的那一张到（保存目录），告诉我尺寸和文件位置。不要重新生成。

需要生成时可以说：

> 用 $flow-skill 为一张 16:9 雪山日出图片设置参数，先告诉我模型和报价，等我确认后再提交一次。

批量任务请逐项核对报价、参考素材使用权和总预算。单项失败后批处理可能继续执行后续项。具体命令见 [SKILL.md](SKILL.md)。

## 下载与故障排查

| 现象 | 处理方式 |
| --- | --- |
| 找不到命令 | 在解压目录执行 `python install.py --check`，按提示补齐 PATH 中缺失的程序 |
| tabs 看不到项目 | 默认只查看 hualun-flow 任务空间。可提供项目网址让助手在该空间打开，或指定 HUALUN_FLOW_SPACE |
| 找不到作品 | 确认为生成图片且已加载。超过 100 张图片时枚举会停止。先核对项目、卡片和资产编号 |
| 401、403 或登录提示 | 在浏览器中自行检查登录和访问权限，不重新生成 |
| generated 或 uncertain | 保存任务编号，先核对原作品和扣费情况，避免重复提交 |
| 文件格式或尺寸不同 | 优先请求原尺寸，必要时回退。以实际文件扩展名和解码尺寸为准 |

## 数据与更新

程序在本机使用浏览器登录状态，可能刷新项目页以读取作品记录。先保存草稿。提交的提示词和选定的参考素材会发送给 Flow。任务记录默认保存在安装目录的 state 下，可用 HUALUN_FLOW_STATE 指定独立目录。不要公开任务数据库、报价、原始日志或作品。反馈问题请附系统、版本、脱敏报错和复现步骤。

升级前停止运行中的任务，备份整个旧目录并移到技能目录之外，再安装新版。需续接任务时保留原 state 路径或恢复备份中的 state，先查状态。卸载前备份作品和记录，再移走安装目录。

## 验证范围与许可

在 Windows、Python 3.10、Ego Lite 0.6.5.30 和 Flow 中文界面实测通过已有图片下载。视频、付费生成、批量提交和其他系统尚未完成在线验收。网页改版可能影响操作。源码目录运行 `python -m unittest discover -s tests` 可进行离线测试。

基于 AI训练师花伦的 hualun-hajimi-flow 和本地 flow-batch 修改版，沿用 [MIT 许可](LICENSE)。本项目与 Google 无隶属关系。
