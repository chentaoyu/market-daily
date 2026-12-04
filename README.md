# A 股市场日报

[阅读最新一期与历史日报](https://chentaoyu.github.io/market-daily/) · [日报索引（JSON）](https://chentaoyu.github.io/market-daily/reports.json) · [AI 撰稿与发布指南](AGENTS.md)

这里归档由 AI 撰写的 A 股盘前简报、午间简报和收盘日报。首页按日期和期次倒序排列。点击卡片可阅读正文、图表和来源，点击正文右上角的「另存 HTML」可保存单篇日报供离线阅读。

## 期次与数据时间

| 北京时间 | 期次 | 阅读重点 |
| --- | --- | --- |
| 09:00 | 盘前简报 | 隔夜市场、盘前消息与开盘观察 |
| 13:00 | 午间简报 | 上午走势、午间消息与下午的验证条件 |
| 15:30 | 收盘日报 | 全天表现、盘中判断复盘与后续关注点 |

表中时间标识期次。各市场的数据截至时间、休市情况和引用来源以当期正文为准。阅读预测时，可对照后续期次检查判断是否成立。

## 引用与复用

- 分享某一期时，复制正文页地址。同一期修订后沿用原链接。
- 程序读取 [reports.json](reports.json) 可获得日期、时间、页面标题、正文主标题、正文链接和缩略图链接。用 `id` 识别同一期，用 `date` 和 `time` 排序。
- `url` 和 `thumbnail` 都相对于站点根地址 `https://chentaoyu.github.io/market-daily/`。读取缩略图时保留版本查询参数，并兼容缩略图暂缺的情况。

## 更新与部署

本仓库存放公开站点文件。GitHub Pages 从 `main` 分支根目录部署。可在 [Actions](https://github.com/chentaoyu/market-daily/actions) 查看部署结果。

日常更新在本机完成。先预览并核对稿件，再写入 `daily-report/`。本机后台任务每 60 秒检查一次变化，生成缩略图和索引，更新首页并推送到 GitHub。网站在 Pages 部署完成后更新。删除本机原稿会保留线上历史。

**撰稿、补发或修订前请阅读 [AGENTS.md](AGENTS.md)。** 指南包含 JSON 示例、预览和发布命令、线上核验步骤，以及只有 GitHub 访问权限时的 PR 流程。
