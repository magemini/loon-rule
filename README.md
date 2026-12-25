# loon-rule

把 [MagicRule](https://magicrule.pages.dev/#/c/Loon) Loon 分类里常用的 15 条分流规则同步到 GitHub，方便在 Loon 里用稳定的 raw 直链引用。

同步的规则：Advertising、Google、Gemini、AppleIntelligence、Apple、OpenAI、Netflix、GlobalMedia、WeChat、CHT、Line、PayPal、China、BiliBili、GitHub。

- 规则文件在 `rules/` 目录，一条规则一个 `.list` 文件，文件名即规则名，如 `rules/WeChat.list`、`rules/Advertising.list`。Advertising 为完整单文件，不拆分。
- `sources.json` 记录每条规则当前的上游直链；`index.json` 记录中文名、条数、更新时间和同步状态。
- 每天自动同步一次，有变化才提交。MagicRule 会挡 GitHub Actions 的 IP，所以同步不在 Actions 里跑，由本地定时任务拉取后推送；上游限流（HTTP 429）时整轮停手，仓库保留上一版。

## 在 Loon 中引用

在配置文件的 `[Remote Rule]` 段加入下面的规则（策略按当前 Loon 配置填写，可按自己的策略组名修改）：

```ini
[Remote Rule]
https://raw.githubusercontent.com/magemini/loon-rule/main/rules/Advertising.list, policy=REJECT, tag=Advertising, enabled=true
https://raw.githubusercontent.com/magemini/loon-rule/main/rules/AppleIntelligence.list, policy=AI服务, tag=AppleIntelligence, enabled=true
https://raw.githubusercontent.com/magemini/loon-rule/main/rules/Apple.list, policy=苹果服务, tag=Apple, enabled=true
https://raw.githubusercontent.com/magemini/loon-rule/main/rules/Gemini.list, policy=AI服务, tag=Gemini, enabled=true
https://raw.githubusercontent.com/magemini/loon-rule/main/rules/OpenAI.list, policy=AI服务, tag=OpenAI, enabled=true
https://raw.githubusercontent.com/magemini/loon-rule/main/rules/Google.list, policy=台湾节点, tag=Google, enabled=true
https://raw.githubusercontent.com/magemini/loon-rule/main/rules/Line.list, policy=台湾节点, tag=LINE, enabled=true
https://raw.githubusercontent.com/magemini/loon-rule/main/rules/CHT.list, policy=台湾节点, tag=CHT, enabled=true
https://raw.githubusercontent.com/magemini/loon-rule/main/rules/Netflix.list, policy=奈飞视频, tag=Netflix, enabled=true
https://raw.githubusercontent.com/magemini/loon-rule/main/rules/WeChat.list, policy=DIRECT, tag=WeChat, enabled=true
https://raw.githubusercontent.com/magemini/loon-rule/main/rules/China.list, policy=DIRECT, tag=China, enabled=true
https://raw.githubusercontent.com/magemini/loon-rule/main/rules/PayPal.list, policy=DIRECT, tag=PayPal, enabled=true
https://raw.githubusercontent.com/magemini/loon-rule/main/rules/GlobalMedia.list, policy=AI服务, tag=GlobalMedia, enabled=true
https://raw.githubusercontent.com/magemini/loon-rule/main/rules/GitHub.list, policy=节点选择, tag=GitHub, enabled=true
#https://raw.githubusercontent.com/magemini/loon-rule/main/rules/BiliBili.list, policy=DIRECT, tag=BiliBili, enabled=true
```

说明：

- 顺序不要乱动：Advertising 放最前；AppleIntelligence 必须在 Apple 之前（否则 relay、Siri 等域名会被 Apple 的宽后缀先命中）；WeChat、China 在 GlobalMedia 之前。
- BiliBili 默认注释未启用，需要时去掉行首 `#` 并改成合适的策略。
- GitHub 暂填“节点选择”，尚未确认；想走台湾就改成 `policy=台湾节点`。

## 同步机制与限制

- 上游直链带内容哈希、会随规则更新变化，且只在 MagicRule 站内通过人机验证后显示，所以直链记录在 `sources.json` 里人工维护，脚本每天按这些直链拉取并核对公开索引的更新时间。
- 若某条规则上游已更新但直链内容没变（或直链失效），`index.json` 里该条会标记 `needs_link_refresh: true`，仓库保留上一版文件，等人工补拿新直链后恢复更新。
- 本仓库为个人学习自用镜像，规则内容版权归 MagicRule 及各规则文件头中标注的上游项目所有，请勿商用或推广。
