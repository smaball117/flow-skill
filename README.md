# Flow Skill

通过 Ego 浏览器操作 Google Flow 中文网页。基于 AI训练师花伦的 hualun-hajimi-flow 与本地 flow-batch 修改版，保留 MIT 许可。

## 安装与使用

将仓库克隆到 ~/.agents/skills/flow-skill，重新打开 Codex 会话。需要 Python 3.10+、Ego 浏览器及其 ego-browser 命令、FFmpeg 和 ffprobe。登录 Flow 后在相应空间打开项目。默认空间名为 hualun-flow，可通过 HUALUN_FLOW_SPACE 指定。队列默认在 state 下，可通过 HUALUN_FLOW_STATE 隔离。

示例请求「用 $flow-skill 下载当前 Flow 项目里我指定的图片，只下载，不生成。」

[操作步骤与命令](SKILL.md) · [许可证](LICENSE)

## 下载修复

根据项目卡片的媒体编号与项目记录匹配图片，读取 /asb/ 地址，优先请求原尺寸。文件通过 FFprobe 和 FFmpeg 检查后按返回格式保存。遇到 HTTP 401 或 403 立即停止。Windows 下显式使用 UTF-8 读取浏览器脚本和提示词。

仅能匹配已加载且有项目记录的作品。一次查询超过 100 张图片时会停止。网页结构变化后需重新核对。勿提交个人作品、提示词、报价和队列数据。

## 本地测试

运行 `python -m unittest discover -s tests`。测试模拟网页响应，实际调用 FFmpeg 检查图片，不消耗 Flow 积分。
