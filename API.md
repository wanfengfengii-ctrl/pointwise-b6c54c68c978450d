# 环回 JSON API

场务端所有请求使用 `POST` 和 JSON 对象，成功返回 HTTP 200 与 JSON。字符串标识区分大小写，原文和摘要保留原输入，空白文本无效。班序是正整数。班号加原题号定位原问，转交号在场务库中唯一。交班、讲解、接续分别有各自的操作号空间，接题及封席操作号分别由各席持久化。

| 场务路径 | JSON 字段 | 成功返回 |
| --- | --- | --- |
| `/seed` | 空对象 | 本次补齐的班号 `inserted` |
| `/open` | `shift_id`，可选 `desks`、`position` | `receipt_id` 和 `roster`。`desks` 是两席到展项列表的对象，省略时采用种子覆盖。新增自定班须同时提供 `position` 和 `desks` |
| `/roster` | `shift_id` | 冻结班号、班序、席与覆盖 |
| `/register` | `shift_id`, `origin_desk`, `question_id`, `original_text`, `exhibit` | 固定原问 |
| `/original` | `shift_id`, `question_id` | 按原号读原问 |
| `/recommend` | `shift_id`, `question_id` | `desk_id`, `reason`, `loads` 和可用的留办 `basis` |
| `/transfer` | `shift_id`, `question_id`, `source_desk`, `destination_desk`, `transfer_id` | 固定发送记录、发单执和发送序 |
| `/transfer/get` | `shift_id`, `transfer_id` | 原发单记录，目的席据此核验正式发送 |
| `/transfers` | `shift_id` | 本班正式发单清单 |
| `/accept` | `shift_id`, `desk_id`, `transfer_id`, `operation_id` | 向合法目的席投递并读回正式接题执 |
| `/delivery` | `shift_id`, `transfer_id` | `sent`、`started` 或 `acknowledged`。已回告时附原执 |
| `/receipt` | `desk_id`, `operation_id` | 从原席读正式接题执 |
| `/receipts` | `shift_id`, `desk_id` | 指定席当前班接题执列表 |
| `/answer` | `shift_id`, `question_id`, `operation_id`, `summary`, `basis` | 正式答毕执及实际办理班 `work_shift` |
| `/seal` | `shift_id`, `desk_id`, `operation_id` | 正式封席执与本地顺序 |
| `/close` | `shift_id`, `operation_id` | `waiting` 或 `closed`。闭班后返回 `book` 和 `receipt_id` |
| `/lookup` | `operation_id` | 读取同一交班申请的当前持久结果 |
| `/continue` | `book_id`, `next_shift`, `transfer_id`, `operation_id` | 下班正式接续执，保留原班、原题及原转交 |
| `/continuation/receipt` | `operation_id` | 按原号读正式接续执 |

席端直接提供 `/accept`、`/seal`、`/receipt` 和 `/receipts`。席端身份由监听端口绑定，调用时省略 `desk_id`。供场务使用的 `/sealed` 以 `shift_id` 读取正式结局，尚未封席时返回 JSON `null`。正式结局有 `complete: true`、封席顺序和完整的边界内 `receipts`，其中空列表表示确无实接。席端当前接题列表供负担读取。场务冻结交班册时保存两席封席依据与每笔发单的 `assignment`，`original` 条目带本班 `accept_receipt`，`next` 条目可由 `next_shift` 办理。

答毕请求始终用原题班号。现席接题依据为 `{"kind":"accept","desk_id":"A","operation_id":"AP"}`。留办用推荐返回的 `{"kind":"local","desk_id":"B"}`，正式转交后改用相应接题执。班级接续依据为 `{"kind":"continue","operation_id":"NQ"}`。接续执的班级归属体现在办理班，无席号的接续不计入逐席推荐负担。

同号同参读回既有结果。不同转交或班号使用同一操作号、或已办成后换号竞争同一接题资格时拒绝。待齐的交班只保留请求绑定，补封后以原操作号继续。封席只阻止本席首次接题。结清以后可复领原发单，已冻结班的发送范围不再增长。存在需要接续的题时须有持久班序中的下一班。

错误体含 `error` 和 `detail`。`invalid` 为 400，`not_found` 为 404，`conflict`、`uncovered`、`sealed`、`not_eligible`、`no_successor` 为 409，`unavailable` 为 503。席端结局尚未齐备时，交班返回 200 及 `waiting`。

## 固定请求片段

按 README 启动三个服务后，在场务端提交以下请求。`demo.py` 包含完整的双席、讲解和接续样例。

```text
POST /open       {"shift_id":"S01"}
POST /open       {"shift_id":"S02"}
POST /register   {"shift_id":"S01","origin_desk":"B","question_id":"Q01","original_text":"杠杆为什么能省力？","exhibit":"力学"}
POST /recommend  {"shift_id":"S01","question_id":"Q01"}
POST /transfer   {"shift_id":"S01","question_id":"Q01","source_desk":"B","destination_desk":"A","transfer_id":"X01"}
POST /accept     {"shift_id":"S01","desk_id":"A","transfer_id":"X01","operation_id":"AP"}
POST /answer     {"shift_id":"S01","question_id":"Q01","operation_id":"D01","summary":"用长力臂举起同一重物","basis":{"kind":"accept","desk_id":"A","operation_id":"AP"}}
```
