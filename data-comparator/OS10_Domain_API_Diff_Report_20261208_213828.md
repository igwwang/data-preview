# 域名接口响应差异比对报告

- 域名A: `https://saas.zeasn.tv` (OS10-prod-QA.html)
  - 解析IP: `108.128.156.113`
- B 对比 A: `https://saas.wtvcld.com` (OS10-prod-QA.html)
  - 解析IP: `34.251.105.255`
- C 对比 A: `https://saas.wcldservice.com` (OS10-prod-QA.html)
  - 解析IP: `34.251.105.255`
- 生成时间: 2026-12-08 21:38:28

## 1. 总体概况

| 比对轮次 | 比对项 | 一致 | 差异 | 失败 | 跳过 | 通过率 |
| --- | --- | --- | --- | --- | --- | --- |
| B 对比 A | 49 | 49 | 0 | 0 | 0 | 100.0% |
| C 对比 A | 49 | 49 | 0 | 0 | 0 | 100.0% |

## 2. 接口 / 节点

| 接口 / 节点 | API Path | A数据量 | B 数据量 | C 数据量 | B 对比 A | C 对比 A | 主要差异 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| column list | `/sp/api/device/v1/column?token={token}` | 8 | 8 | 8 | ✓ | ✓ |  |
| column tokenDetail | `/sp/api/device/v1/column/tokenDetail?token={token}` | 1 | 1 | 1 | ✓ | ✓ |  |
| video recommend | `/sp/api/device/v1/video/recommend?token={token}&userToken={user_token}&videoType=MOVIE&size=30&needPoster=true&imgStyle=...` | 30 | 30 | 30 | ✓ | ✓ |  |
| video recommend ad | `/sp/api/device/v1/video/recommend/ad?token={token}&searchType=REC_CHANNEL&size=1&scopeId=1&typeWeight=100&supportAD=true...` | 1 | 1 | 1 | ✓ | ✓ |  |
| video recommend choices | `/sp/api/device/v1/video/recommend/choices?token={token}&objectTypes=REC_CHANNEL,REC_PROGRAM,MOVIE,SEASON&size=30&moreFie...` | 30 | 30 | 30 | ✓ | ✓ |  |
| search byContentType | `/sp/api/device/v1/search/byContentType?token={token}&searchType=MOVIE%2CSEASON%2CSHORTVIDEO%2CAPP%2CACTOR%2CREC_CHANNEL_...` | 93 | 93 | 93 | ✓ | ✓ |  |
| column content: Home/Banner (id=932383004570559318, contentType=1, type=Banner) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559318` | 5 | 5 | 5 | ✓ | ✓ |  |
| column content: Home/Menu (id=932383004570559328, contentType=1, type=Banner) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559328` | 22 | 22 | 22 | ✓ | ✓ |  |
| column content: Home/Prime Video 二级推荐 (id=932383004570559348, contentType=9, type=Video Provider) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559348` | 30 | 30 | 30 | ✓ | ✓ |  |
| column content: Home/Whale TV+二级推荐 (id=932383004570559356, contentType=21, type=Video Provider - Mixed Video Type) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559356` | 30 | 30 | 30 | ✓ | ✓ |  |
| column content: Home/Prime Video (id=932383004570559361, contentType=9, type=Video Provider) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559361` | 30 | 30 | 30 | ✓ | ✓ |  |
| column content: Home/Hot Movies (id=932383004570559365, contentType=9, type=Video Provider) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559365` | 30 | 30 | 30 | ✓ | ✓ |  |
| column content: Home/Lives (id=932383004570559367, contentType=11, type=Live Recommendation) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559367` | 0 | 0 | 0 | ✓ | ✓ |  |
| column content: Home/Mvmnt二级推荐 (id=1025490506895337065, contentType=6, type=Video Topic) | `/sp/api/device/v1/column/content?token={token}&columnIds=1025490506895337065` | 20 | 20 | 20 | ✓ | ✓ |  |
| column content: Home/Dazn二级推荐 (id=1041388145272755481, contentType=6, type=Video Topic) | `/sp/api/device/v1/column/content?token={token}&columnIds=1041388145272755481` | 20 | 20 | 20 | ✓ | ✓ |  |
| column content: Home/Public Value (id=1036390649224044562, contentType=2, type=App Topic) | `/sp/api/device/v1/column/content?token={token}&columnIds=1036390649224044562` | 8 | 8 | 8 | ✓ | ✓ |  |
| column content: Discovery/tab (id=932383004570559322, contentType=1, type=Banner) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559322` | 4 | 4 | 4 | ✓ | ✓ |  |
| column content: Apps/Banner (id=932383004570559317, contentType=1, type=Banner) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559317` | 3 | 3 | 3 | ✓ | ✓ |  |
| column content: Apps/Category (id=932383004570559323, contentType=1, type=Banner) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559323` | 9 | 9 | 9 | ✓ | ✓ |  |
| column content: Apps/Top Apps (id=932383004570559335, contentType=1, type=Banner) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559335` | 6 | 6 | 6 | ✓ | ✓ |  |
| column content: Apps/Recommended Apps (id=932383004570559341, contentType=1, type=Banner) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559341` | 6 | 6 | 6 | ✓ | ✓ |  |
| column content: Featured/Latest Movies & TV (id=932383004570559319, contentType=20, type=Video Standard Category - Mixed Video Type) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559319` | 30 | 30 | 30 | ✓ | ✓ |  |
| column content: Featured/Latest News (id=932383004570559327, contentType=8, type=Video Standard Category) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559327` | 30 | 30 | 30 | ✓ | ✓ |  |
| column content: Featured/Latest Trailers (id=932383004570559333, contentType=9, type=Video Provider) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559333` | 30 | 30 | 30 | ✓ | ✓ |  |
| column content: Movies/Recommended (id=932383004570559320, contentType=10, type=Video Recommendation) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559320` | 30 | 30 | 30 | ✓ | ✓ |  |
| column content: Movies/Comedy (id=932383004570559326, contentType=8, type=Video Standard Category) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559326` | 28 | 28 | 28 | ✓ | ✓ |  |
| column content: Movies/Action (id=932383004570559331, contentType=8, type=Video Standard Category) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559331` | 29 | 29 | 29 | ✓ | ✓ |  |
| column content: Movies/Drama (id=932383004570559342, contentType=8, type=Video Standard Category) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559342` | 29 | 29 | 29 | ✓ | ✓ |  |
| column content: Movies/Crime (id=932383004570559347, contentType=8, type=Video Standard Category) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559347` | 30 | 30 | 30 | ✓ | ✓ |  |
| column content: Movies/Fantasy (id=932383004570559350, contentType=8, type=Video Standard Category) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559350` | 27 | 27 | 27 | ✓ | ✓ |  |
| column content: Movies/Family (id=932383004570559354, contentType=8, type=Video Standard Category) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559354` | 26 | 26 | 26 | ✓ | ✓ |  |
| column content: Movies/Western (id=932383004570559360, contentType=8, type=Video Standard Category) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559360` | 29 | 29 | 29 | ✓ | ✓ |  |
| column content: Movies/Documentary (id=932383004570559364, contentType=8, type=Video Standard Category) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559364` | 30 | 30 | 30 | ✓ | ✓ |  |
| column content: TV Shows/Recommended (id=932383004570559321, contentType=10, type=Video Recommendation) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559321` | 30 | 30 | 30 | ✓ | ✓ |  |
| column content: TV Shows/Comedy (id=932383004570559325, contentType=8, type=Video Standard Category) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559325` | 17 | 17 | 17 | ✓ | ✓ |  |
| column content: TV Shows/Action (id=932383004570559336, contentType=8, type=Video Standard Category) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559336` | 22 | 22 | 22 | ✓ | ✓ |  |
| column content: TV Shows/Kids (id=932383004570559339, contentType=8, type=Video Standard Category) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559339` | 0 | 0 | 0 | ✓ | ✓ |  |
| column content: TV Shows/Drama (id=932383004570559345, contentType=8, type=Video Standard Category) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559345` | 15 | 15 | 15 | ✓ | ✓ |  |
| column content: TV Shows/Family (id=932383004570559353, contentType=8, type=Video Standard Category) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559353` | 24 | 24 | 24 | ✓ | ✓ |  |
| column content: TV Shows/Western (id=932383004570559357, contentType=8, type=Video Standard Category) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559357` | 4 | 4 | 4 | ✓ | ✓ |  |
| column content: TV Shows/Reality TV (id=932383004570559358, contentType=8, type=Video Standard Category) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559358` | 25 | 25 | 25 | ✓ | ✓ |  |
| column content: Live/Recommended (id=932383004570559316, contentType=10, type=Video Recommendation) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559316` | 28 | 28 | 28 | ✓ | ✓ |  |
| column content: Live/Movie & Series (id=932383004570559324, contentType=21, type=Video Provider - Mixed Video Type) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559324` | 30 | 30 | 30 | ✓ | ✓ |  |
| column content: Free TV/Hero Banner (id=932383004570559315, contentType=1, type=Banner) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559315` | 4 | 4 | 4 | ✓ | ✓ |  |
| column content: Free TV/Program Guide (id=932383004570559332, contentType=1, type=Banner) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559332` | 1 | 1 | 1 | ✓ | ✓ |  |
| column content: Free TV/Live Now (id=932383004570559330, contentType=9, type=Video Provider) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559330` | 28 | 28 | 28 | ✓ | ✓ |  |
| column content: Free TV/Recommended Channels (id=932383004570559343, contentType=15, type=rlaxxTV Channel Category) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559343` | 10 | 10 | 10 | ✓ | ✓ |  |
| column content: Free TV/Trending Free Movies (id=932383004570559344, contentType=9, type=Video Provider) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559344` | 13 | 13 | 13 | ✓ | ✓ |  |
| column content: Free TV/Free Apps (id=932383004570559352, contentType=2, type=App Topic) | `/sp/api/device/v1/column/content?token={token}&columnIds=932383004570559352` | 10 | 10 | 10 | ✓ | ✓ |  |

> `✓` 表示两侧完全一致，`✗` 后为差异状态与差异条数，`-` 表示该轮未比对该接口。

## 3. 差异明细

> 路径为JSON中的位置，[i]表示数组下标；单接口明细默认最多展示20条，完整明细见同名JSON文件。

未发现字段级差异。

## 4. 结论

- **B 对比 A**: 所有已比对接口的响应结构与取值均一致。
- **C 对比 A**: 所有已比对接口的响应结构与取值均一致。

## 5. 附录：请求参数比对

- 两侧设备参数完全一致

---
*generated by domain_api_comparator.py*
