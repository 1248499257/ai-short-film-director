# AI 短片导演

把「后半段很怪」「打得不够紧」这样的反馈，变成能定位到时间码、能拍出来、也能检查改没改对的具体动作。

适合用 Claude Code、Codex 等编程助手和视频生成模型制作叙事短片的个人创作者。可以从剧本、试片或已有剪辑开始。无需看过示例中的作品。

如果只需要格式转换、批量加字幕或查询某个模型的用法，直接用相应工具即可。这里提供导演判断、制作流程和本地审片脚本，不附带视频模型、账号或自动发布服务。

[先看一个短例子 · 为什么推开对手就跳到了街上？](examples/paper-wall.md)

## 安装

解压后找到直接包含 `SKILL.md` 的 `ai-short-film-director` 文件夹。选一个位置放入整个文件夹，避免出现两层同名目录。已有同名技能时先备份，避免覆盖自己的改动。

### Claude Code

仅在一个项目使用时，放在项目根目录的 `.claude/skills/ai-short-film-director/`。个人跨项目使用时，放在 `~/.claude/skills/ai-short-film-director/`。打开项目，在会话中输入 `/ai-short-film-director`，再写任务。参见 [Claude Code 技能文档](https://code.claude.com/docs/en/skills)。

### Codex

仅在一个仓库使用时，放在仓库根目录的 `.agents/skills/ai-short-film-director/`。个人跨项目使用时，放在 `~/.agents/skills/ai-short-film-director/`。在项目会话中输入 `$ai-short-film-director` 加任务。若尚未发现技能，重开会话检查。参见 [Codex 技能文档](https://developers.openai.com/codex/skills/)。

### 其他编程助手

按工具自己的说明确认技能搜索目录。如果支持 `SKILL.md`，保留目录结构安装。如果不支持，直接让助手先读取 `SKILL.md`，再按任务加载其中链接的文件。无需复制任何账号配置。

## 装好后直接说这句话

把示例文件名换成你的本地素材，确保助手能访问文件。

**审片**

> 看一下我的 rough.mp4，重点看开头三秒。给我第一个看不清的动作、时间码和一处改法。只评片，先别剪。

**诊断转折**

> 看 duel.mp4。前半段别动，后半段两个人突然并肩作战，我看不懂。按断点表找出少了哪个动作，给我最小改法。

**写分镜**

> 一条没有眼睛的小龙追着白珠穿过瓷绘和刺绣，最后才发现白珠是自己的眼睛。写一份分镜，每镜给首尾状态、动作、声音和可直接粘贴的提示词。只写分镜。

## 可选的本地审片工具

写剧本、读案例无需安装脚本依赖。运行 `scripts/reel.py` 需要 Python 3.9+、`ffmpeg` 和 `ffprobe`，三个命令都要在终端中可用。脚本仅用 Python 标准库。预览和试剪需要 FFmpeg 支持 H.264 编码器 `libx264` 和 AAC。

### 用一条已有短片试跑

从解压出的技能根目录操作。把自己的一条带声音的短片复制到这里，命名为 `film.mp4`。使用至少 72 帧、恒定帧率、正向、方形像素的 SDR 视频，音画起点对齐。测试文件不随技能分发。准备一个新文件 `edit.json`，写入以下内容。

```json
[
  {"file":"film.mp4","in":0,"out":24},
  {"file":"film.mp4","in":48,"out":72}
]
```

依次运行下列三条命令。输出目录和试剪文件须事先不存在，重跑时请换新名称。

```bash
python3 scripts/reel.py review film.mp4 review-check --samples 12
python3 scripts/reel.py seam film.mp4 seam-check --frame 48 --radius 4 --context 1
python3 scripts/reel.py cut edit.json rough.mp4
```

| 命令 | 检查什么 |
|---|---|
| `review` | 打开 `review-check/sheet.png` 看全片抽帧，再从 `review.json` 查帧号。另有首尾帧。 |
| `seam` | 看 `seam-check/before.png` 和 `after.png`，播放 `context.mp4`。第 48 帧是人为指定的检查位置，脚本不自动找剪点。 |
| `cut` | 打开 `rough.mp4`。帧号从 0 开始，入帧包含、出帧不包含。保留第 0–23 帧和第 48–71 帧，共 48 帧。 |

`review` 只导出检查图和索引。`seam` 和 `cut` 会在本地编码检查片，不调用生成模型。实做时可把输入输出放在项目目录，详见[本地制作与验收](references/post.md)。检查报告可能包含本机路径，分享前请检查。

## 文件结构

| 文件 | 用途 |
|---|---|
| [SKILL.md](SKILL.md) | 技能入口、任务分流、交接和授权边界 |
| [references/story.md](references/story.md) | 从创意到成片，含《点睛》梗概、取舍和传播复盘 |
| [references/turning-point.md](references/turning-point.md) | 五类断点、最小改法与通过条件 |
| [references/action.md](references/action.md) | 追逐、交手、受力、速度与动作验收 |
| [references/kling.md](references/kling.md) | 跨模型分镜、试拍和续拍，含一次实测案例 |
| [references/post.md](references/post.md) | 本地剪辑、声音、配乐卡点与交付检查 |
| [examples/paper-wall.md](examples/paper-wall.md) | 用时间码定位和修复一次剧情跳切，纯文字 |
| [scripts/reel.py](scripts/reel.py) | 本地抽帧、检查切点、按帧试剪 |
| agents/openai.yaml | 仅供 Codex 使用的界面元数据，其他工具可忽略。部分分发渠道不含此文件，不影响使用 |
| [LICENSE.txt](LICENSE.txt) | MIT 许可证 |
