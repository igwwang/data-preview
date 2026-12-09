# 域名接口响应差异比对脚本

`domain_api_comparator.py` 对同一批 API 逐字段比对多个域名的响应，以域名 A 为基准：

- 两域名：B 对比 A
- 三域名：B 对比 A + C 对比 A，两轮结果合并为一份报告

适用于域名迁移验证、机房/集群切换、CDN 回源一致性校验。

## 1. 快速开始

### 1.1 准备

```bash
pip install requests urllib3
```

需能访问待比对域名。Windows 下若 `python` 不可用，改用 `py -3`。

### 1.2 常用命令

```bash
cd data-comparator

# 无参数运行：默认使用 os10 预设与三域名
python domain_api_comparator.py

# 显式指定（等价于默认）
python domain_api_comparator.py --profile os10 --a https://saas.zeasn.tv --b https://saas.wtvcld.com --c https://saas.wcldservice.com

# 快速冒烟：只比对固定接口
python domain_api_comparator.py --profile os10 --a https://saas.zeasn.tv --b https://saas.wtvcld.com --only fixed

# 只比对栏目节点（前 5 个）
python domain_api_comparator.py --profile osa --a https://saas.zeasn.tv --b https://saas.wtvcld.com --only nodes --max-nodes 5

# 位置参数形式：一个 HTML 配置 + 域名
python domain_api_comparator.py OS10-prod-QA.html https://saas.zeasn.tv https://saas.wtvcld.com

# 两侧配置不同时分别指定 HTML
python domain_api_comparator.py --a-html OS10-prod-QA.html --a https://saas.zeasn.tv --b-html OS10-acc-QA.html --b https://acc-saas.zeasn.tv
```

### 1.3 输出

生成两份文件，文件名格式为 `{时间戳}_{配置名}_Domain_API_Diff_Report.md` 和 `{时间戳}_{配置名}_Domain_API_Diff_Detail.json`。

- 时间戳精确到分钟（`YYYYMMDD_HHMM`）
- 配置名取 `--profile` 的预设名并转大写，如 `OS10`、`OSA`、`AOSP`；未用 profile 时为 `HTML`
- 文件名不含域名，域名写在报告头部
- 同一分钟内以同一配置重复运行会覆盖同名文件

## 2. 配置

### 2.1 来源与优先级

优先级：命令行 `--a` / `--b` / `--c`、`--a-key` 等 > `--profile` > HTML 配置。

- **预设配置（推荐）**：`--profile <预设名>` 从 `profiles.json` 读取一份共用配置；`--profile-file` 可指定其他 JSON 文件。一份配置供 A/B/C 共用凭据与设备参数，域名由命令行逐侧指定。与 HTML 参数同时出现时忽略 HTML 并给出英文 warning。
- **HTML 文件**：位置参数 `<HTML>` 各侧共用，或 `--a-html` / `--b-html` / `--c-html` 分别指定；填 `none` 或 `""` 表示不读配置。
- **默认值**：不带参数时等价于 `--profile os10 --a https://saas.zeasn.tv --b https://saas.wtvcld.com --c https://saas.wcldservice.com`；只有在不给任何域名时才套用这套默认，显式给出部分域名时不会自动补 C。`--profile none` 可切回 HTML 模式。

### 2.2 profiles.json

预设文件位于脚本目录，顶层为预设名。必填 `ACCESS_KEY`、`SECRET_KEY`、`DEFAULT_PARAMS`；`API_BASE_URL` 可选，仅在未传对应域名时作为兜底。`DEFAULT_PARAMS` 的标量统一转为字符串。

```json
{
  "os10": {
    "ACCESS_KEY": "<access key>",
    "SECRET_KEY": "<secret key>",
    "DEFAULT_PARAMS": {
      "productId": "wtv10",
      "brandId": "19",
      "mac": "A8%3A2C%3A3E%3A72%3AEC%3A4C"
    }
  }
}
```

当前预设及其来源：

| 预设名 | 来源 HTML | 设备参数特征 |
| --- | --- | --- |
| `os10` | `OS10-prod-QA.html` | `productId=wtv10`，`brandId=19` |
| `osa` | `OSA-prod-QA.html` | `productId=wm100`，`brandId=25` |
| `aosp` | `AOSP-prod-KTC.html` | `productId=ktc01`，`brandId=13` |

### 2.3 参数

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `<HTML>` / `<域名A>` / `<域名B>` / `<域名C>` | 无 | 位置参数，分别为共用 HTML 与各侧域名；域名 C 可省略 |
| `--a` / `--b` / `--c` | 三域名默认值（仅未给任何域名时） | 各侧域名；显式给出部分域名时不会自动补 C |
| `--a-html` / `--b-html` / `--c-html` | `OS10-prod-QA.html` / `OS10-prod-QA-JDK17.html` / 同 A | 配置来源 HTML |
| `--profile` / `--profile-file` | `os10` / `profiles.json` | 预设名 / 预设文件路径；`--profile none` 切回 HTML 模式 |
| `--a-key` / `--b-key` / `--c-key` | 取自配置 | 覆盖 ACCESS_KEY |
| `--a-secret` / `--b-secret` / `--c-secret` | 取自配置 | 覆盖 SECRET_KEY |
| `--only` | `all` | `all` 全量 / `fixed` 仅固定接口 / `nodes` 仅栏目节点 |
| `--max-nodes` | `0` | 栏目节点数量上限，0 为不限 |
| `--list-limit` | `10` | `dataList` 只比对前 N 条，0 为全部 |
| `--compare-volatile` | 关闭 | 动态流节点按 id 集合比对（默认只比数量） |
| `--delay` / `--timeout` / `--retries` | `0.3` / `30` / `3` | 请求间隔秒数 / 超时秒数 / 重试次数 |
| `--keyword` / `--region-id` / `--app-channel` | `batman` / `65524` / `freely` | 搜索接口参数 |
| `--lang` / `--output-dir` | `zh` / 脚本目录 | 报告语言 / 输出目录 |
| `--label-a` / `--label-b` / `--label-c` | `A` / `B` / `C` | 日志与报告中的显示名 |

## 3. 比对规则

### 3.1 范围与状态

- 固定接口：`column`、`column/tokenDetail`、`video/recommend`、`video/recommend/ad`、`video/recommend/choices`、`search/byContentType`、`column/content`
- 栏目节点：取两侧栏目树节点 ID 并集，逐节点比对 `column/content`，单侧缺失单独标记
- 搜索结果：按 `searchType` 分组、组内按 `value.id` 对齐，只统计 `resultList` 条目数之和

| 状态 | 含义 |
| --- | --- |
| `PASS` | 结构与取值完全一致 |
| `SCHEMA_DIFF` / `COUNT_DIFF` / `VALUE_DIFF` | 字段缺失或类型不同 / 仅数组长度不同 / 仅取值不同 |
| `ERROR` | 任一侧请求失败或 `errorCode != 0` |

差异类型：`MISSING_IN_B`（字段仅在 A）、`MISSING_IN_A`（字段仅在 B）、`TYPE_DIFF`、`VALUE_DIFF`、`COUNT_DIFF`。

### 3.2 降噪策略

| 策略 | 说明 |
| --- | --- |
| 忽略易变字段 | 字段名包含 `token`、`signature`、`sign`、`nonce`、`timestamp`、`servertime`、`requestid`、`traceid`、`requesttime`、`costtime`、`expire`、`secretkey`、`appsecret` 即忽略 |
| 忽略统计字段 | 仅忽略完全同名的 `downloads`、`downloadcount`、`downloadnum`、`playcount`、`viewcount`、`views`、`popularity`、`hotvalue` |
| 集合比对 | `categories`、`tags`、`labels`、`genres`、`keywords`、`contributors` 按内容匹配，顺序不同不算差异 |
| 只比数量 | `content.type` 为 `Video Recommendation` / `Live Recommendation`；`contentType` 为 `21` / `6` / `20`；固定推荐接口 `video/recommend`、`video/recommend/ad`、`video/recommend/choices` |
| 只比前 10 条 | 栏目节点 `dataList` 默认只比前 10 条，避免推荐流尾部轮换噪声 |
| 域名归一化 | URL 中的两侧域名替换为 `{host}`，避免 CDN/环境域名不同造成假差异 |
| 上限保护 | 单接口差异明细最多 200 条 |

`--compare-volatile` 可让动态流节点按 id 集合比对（忽略顺序但保留内容差异）；`--list-limit 0` 恢复全量比对。

### 3.3 认证与解析

- 各侧独立登录：HMAC-SHA1(`secretKey` + 请求路径 + 时间戳) Base64 后作为 `Authorization`，token 不共用
- 启动解析域名 IPv4，写入控制台、报告头部与 JSON；解析失败不中断比对
- 报告附录列出两侧 `DEFAULT_PARAMS` 差异，便于排查参数引起的差异

## 4. 报告

Markdown 报告共 5 节，每节一张表：

| 小节 | 内容 |
| --- | --- |
| 1. 总体概况 | 按轮次汇总比对项、一致、差异、失败、跳过与通过率 |
| 2. 接口 / 节点 | 合并总表：一行一个接口，含 `API Path`、A/B/C 数据量、各轮状态与主要差异 |
| 3. 差异明细 | 合并明细表，带「比对轮次」列，单接口最多展示 20 条 |
| 4. 结论 | 按轮次给出一致 / 存在差异的结论 |
| 5. 附录 | 合并参数比对表 |

总表示例（三域名）：

```text
| 接口 / 节点 | API Path | A数据量 | B 数据量 | C 数据量 | B 对比 A | C 对比 A | 主要差异 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| column list | `/sp/api/device/v1/column?token={token}` | 8 | 8 | 8 | ✓ | ✓ |  |
| search byContentType | `...` | 93 | 93 | 91 | ✓ | ✗ VALUE_DIFF (3) | C: $.data[MOVIE][12].title VALUE_DIFF |
> `✓` 一致，`✗ 状态 (条数)` 有差异，`-` 该轮未比对该接口。
```

`API Path` 是实际请求路径，token 已替换为 `{token}` / `{user_token}`，栏目节点带真实 `columnIds`，超长截断到 120 字符；完整路径见 JSON 明细的 `path` 字段。JSON 明细不截断差异。

## 5. 排障与扩展

### 5.1 常见问题

| 现象 | 原因与处理 |
| --- | --- |
| `HTML file not found` | HTML 不在项目根目录；改用 `--a-html none` 或 `--profile` |
| `side A is missing credentials` | 未配置 AK/SK；指定 HTML / profile，或补 `--a-key` / `--a-secret` |
| `profile xxx not found` / `profile file not found` | 预设名或文件路径错误；检查 `profiles.json` 与 `--profile-file` |
| `profile xxx is missing ACCESS_KEY` | 预设字段缺失；补齐 `ACCESS_KEY`、`SECRET_KEY`、`DEFAULT_PARAMS` |
| `side A has no base URL` | 未传域名且配置无 `API_BASE_URL`；补 `--a` / `--b` / `--c` |
| `deviceSign failed` | AK/SK 与域名不匹配；核对配置来源 |
| `request failed after 3 attempts` | 网络或域名不可达；检查连通性，调大 `--timeout` / `--retries` |
| 报告为英文 | 脚本目录缺少合法的 `report_labels_zh.json` |
| Windows 控制台中文乱码 | 执行 `chcp 65001`，报告文件本身为 UTF-8 |
| 大量 CDN 图片/视频地址 `VALUE_DIFF` | 两侧 CDN 域名不同，通常属预期 |
| 大量 `MISSING_IN_A` / `MISSING_IN_B` | 设备参数不同；先看报告附录的参数比对 |

### 5.2 扩展

- 新增接口：在脚本顶部 `FIXED_ENDPOINTS` 追加，支持 `{token}`、`{user_token}`、`{column_ids}` 占位符
- 调整忽略字段：修改 `IGNORED_KEY_PATTERNS`（字段名包含即忽略）与 `IGNORED_KEY_EXACT`
- 修改报告文案：改 `report_labels_zh.json`，无需改脚本

### 5.3 退出码

| 退出码 | 含义 |
| --- | --- |
| `0` | 全部一致 |
| `1` | 存在差异或请求失败 |
| `2` | 配置错误或某一轮比对完全无法执行 |
