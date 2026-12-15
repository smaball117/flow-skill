---
name: flow-skill
description: 使用已登录的 Ego 浏览器下载 Google Flow 项目中的现有图片或视频，核验媒体，或经授权排队生成作品。适用于 Flow 下载失败、按资产编号取回作品、Nano Banana 和 Veo 网页任务。
---

# Google Flow

在本文件所在目录执行，使用 Python 3.10+、ego-browser、ffmpeg 和 ffprobe。确保用户已授权使用目标空间，设置 HUALUN_FLOW_SPACE 指向该空间。遇到登录、人工验证或权限拒绝时停止，交给用户处理。

## 优先取回现有作品

1. 运行 `python flow-batch tabs`，按项目核对标签。下面的 p1 和 ASSET_ID 均需替换。若项目不明确，先询问。
   若没有目标标签，仅使用用户提供的 https://flow.google.com/project/ 项目地址运行 `python flow-batch open --url "项目网址"`。保存草稿后再操作。禁止用 open 打开其他域名。用户正在控制空间时先等待明确交还。
2. 运行 `python flow-batch assets --tab p1 --kind image`。根据用户指定的作品匹配唯一资产，视频改用 video。
3. 图片用 `python flow-batch download-image --tab p1 --asset ASSET_ID --output outputs/result`。视频用 `python flow-batch download --tab p1 --asset ASSET_ID --output outputs/result.mp4`。选择未占用的文件名。
4. 仅在 complete 后报告返回的 file、实际尺寸和校验结果。图片会优先请求原尺寸，失败时可能取得较小版本。不要把回退结果称为原图。遇到 blocked 或 generated 时保留资产编号和临时文件，核对原因。绝不为下载失败重新生成。

## 用户明确要求生成时

用 `python flow-batch configure --help` 核对模型和参数。确认提示框没有用户草稿。运行 `python flow-batch quote --tab p1 > quote.json`，向用户确认报价和总预算后才可 enqueue 或 batch。输入文件使用 UTF-8。
用唯一 request-id 入队，运行 work 前检查队列是否有其他任务。超时先用 status 和 reconcile 核对，禁止换编号重提。各命令可加 --help 查询参数。不要分享登录凭据、签名地址或 state 目录。
