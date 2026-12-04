# 武将语音包

生成脚本：`../tools/get_voices.py`
生成日期：2026-12-03

## 内容
- `<武将>_死亡.mp3`：阵亡语音
- `<武将>_<技能>.mp3`：技能语音（同名技能多句时后缀 `_2`）
- `manifest.json`：200 将的语音索引（死亡/技能）
- `缺失清单.txt`：无语音、无死亡、无技能名单
- 格式：MP3 编码，563 个 .mp3，共 12.4MB；单声道 44100Hz / 48kbps

## 覆盖
- 死亡语音：194 / 200
- 技能语音：183 / 200
- 至少一条：197 / 200
- 完全缺失：霍弋、胡轸、陈兰

## 来源
1. GitHub `Alisa3028/sanguosha-heroes`（无名杀武将图鉴）
   - `assets/audio/die/<id>.mp3`
   - `assets/audio/skill/<sid>1.mp3`
2. GitHub `faiz-lab/SGS-VOICE-LINES`（补缺）
   - `audio/<武将>/<皮肤>/<技能>_1.mp3`、`阵亡.mp3`

## 重新生成
```bash
cd 正式版
~/opt/venv-learn/bin/python tools/get_voices.py
```
首次会下载约 90MB + 28MB 的仓库压缩包到 `tools/_voice_cache/`（当前已删除，下次重下）。

抓取后统一转 MP3（安卓 WebView 的 decodeAudioData 对 Ogg/Opus 支持不稳，会出现配乐有声、角色语音无声）：
```bash
cd 正式版
~/opt/venv-learn/bin/python tools/voices_to_mp3.py --bitrate 48k
```
转换会改写 `manifest.json` 为 .mp3 并删除 .ogg。ogg 原件备份在 `../备份_语音ogg_20261204/`。

## 版权
语音版权归游卡/三国杀及原权利人。本目录仅供个人学习、非商业使用，不要随公开版本分发。
