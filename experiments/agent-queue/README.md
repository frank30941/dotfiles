# 本機 Temporal 任務 PoC

這個 Go module 示範固定 ID 提交、Worker 重啟接續，以及等待期間取消。Client 只連指定的 loopback IP 和連接埠，使用固定 namespace `agent-queue-poc` 與 task queue `synthetic-agent-queue`。任務只接受 1–32 個小寫英文字母、數字或連字號，開頭須是字母或數字。

每個 Workflow 先等待人工送出 `release` 訊號，再排程一次合成 Activity。同一任務 ID 對應固定的 Workflow ID `agent-queue/<任務 ID>`。只要 Temporal 仍保留該 ID 的紀錄，重送就回報 `duplicate`。Activity 以原子性的排他建立，在私有暫存目錄寫入一個空的 `<任務 ID>.record` 檔作為完成紀錄。**Temporal 可能重跑 Activity 函式**，同一暫存目錄中的紀錄仍只建立一次。取消保證適用於仍等待釋放的工作。已經啟動的 Activity 可能先完成寫入，取消不會刪除紀錄。

## 本機驗證

從本目錄使用 Go 1.26 以上版本。下列測試可使用已快取的 Go 依賴離線執行。SDK 測試環境使用真實的本機檔案 Activity，另有並行重試、輸入及暫存目錄測試。

```sh
GOWORK=off GOTOOLCHAIN=local GOPROXY=off go test -mod=readonly -v ./...
```

### 使用既有 Temporal CLI 驗證實際重啟

在一個專用終端機執行以下步驟。若 17233 已使用，改用另一個未使用的連接埠。流程使用自己的 SQLite 檔，只停止本次啟動的 Worker 與伺服器。暫存目錄保留供查驗。

```sh
set -eu
command -v temporal >/dev/null
command -v lsof >/dev/null
server_port=17233
endpoint="127.0.0.1:$server_port"
if lsof -nP -t -iTCP:"$server_port" -sTCP:LISTEN; then
  printf 'Port %s is in use.\n' "$server_port" >&2
  exit 1
fi
scratch=$(mktemp -d "${TMPDIR:-/tmp}/agent-queue.XXXXXX")
GOWORK=off GOTOOLCHAIN=local GOPROXY=off go build -mod=readonly -o "$scratch/agent-queue" .
temporal server start-dev --ip 127.0.0.1 --port "$server_port" --headless \
  --namespace agent-queue-poc --db-filename "$scratch/temporal.db" &
server_pid=$!
worker_pid=

stop_worker() {
  if [ -n "$worker_pid" ]; then
    kill -TERM "$worker_pid" 2>/dev/null || true
    wait "$worker_pid" || true
    worker_pid=
  fi
}
cleanup() {
  stop_worker
  kill -TERM "$server_pid" 2>/dev/null || true
  wait "$server_pid" || true
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

q() { "$scratch/agent-queue" -address "$endpoint" "$@"; }
start_worker() {
  "$scratch/agent-queue" -address "$endpoint" -records "$scratch" worker &
  worker_pid=$!
}
wait_phase() {
  for attempt in 1 2 3 4 5; do
    if [ "$(q phase "$1" 2>/dev/null)" = waiting ]; then return 0; fi
    sleep 1
  done
  return 1
}

listening=
for attempt in 1 2 3 4 5 6 7 8 9 10; do
  if lsof -nP -t -a -p "$server_pid" -iTCP:"$server_port" -sTCP:LISTEN >/dev/null; then
    listening=yes
    break
  fi
  kill -0 "$server_pid"
  sleep 1
done
test "$listening" = yes

start_worker
test "$(q submit recover-1)" = submitted
wait_phase recover-1
test "$(q submit recover-1)" = duplicate
test ! -e "$scratch/recover-1.record"
stop_worker
q handoff recover-1 | grep -F '"stage":"waiting_evidence"'
q release recover-1
test ! -e "$scratch/recover-1.record"
start_worker
test "$(q wait recover-1)" = completed
test -f "$scratch/recover-1.record"
q handoff recover-1 | grep -F '"next_step":"verify_existing_record"'
test "$(q submit recover-1)" = duplicate

test "$(q submit cancel-1)" = submitted
wait_phase cancel-1
stop_worker
q cancel cancel-1
start_worker
test "$(q wait cancel-1)" = canceled
test ! -e "$scratch/cancel-1.record"
q handoff cancel-1 | grep -F '"next_step":"stop_without_resubmit"'
set -- "$scratch"/*.record
test "$#" -eq 1
test "$1" = "$scratch/recover-1.record"
printf 'PASS: duplicate rejected, restart resumed, canceled task wrote nothing\n'
```

## Agent 交接

執行 `agent-queue -address 127.0.0.1:17233 handoff <任務 ID>` 取得一筆 JSON。這個命令只向 Temporal 查詢 Workflow 狀態，Worker 停止時仍可查。輸出包含任務 ID、固定驗收目標、責任歸屬、是否待使用者決定、階段、證據、下一步及限制。除了受驗證的合成任務 ID 與由它推導的 Workflow ID，其餘值都來自固定清單。

交接格式改用 `pending_user_decision` 表示是否等待使用者決定。對應的 `responsibility` 為 `user`，`next_step` 為 `await_evidence_and_user` 或 `review_with_user`。讀取舊版交接格式的工具須同步更新欄位與列舉值。Workflow ID、訊號及紀錄格式維持不變。

| 階段 | 接手方式 |
| --- | --- |
| `completed` | 依 `verify_existing_record` 唯讀確認現有紀錄，避免重送工作。 |
| `waiting_evidence` | Temporal 仍回報工作執行中，證據尚未齊全。等到取得進一步證據並由使用者決定，再繼續。 |
| `canceled` | 依 `stop_without_resubmit` 結束交接，避免重送工作。 |
| `unverified` | 其餘 Temporal 狀態需與使用者釐清。 |

交接結果的 `record_not_checked` 表示證據只涵蓋 Temporal 回報的狀態。本機紀錄須另行查驗。查不到 Workflow 時，命令以非零狀態結束。交接不授予執行權限。

用 SDK 測試環境驗證釋放、取消、去重與交接狀態。再用隔離的 loopback Server 確認執行中與完成後重送相同 Workflow ID 都遭拒。Worker 停止期間送出釋放訊號，重啟後應只寫入一筆。等待中取消的任務重啟後不得寫入。重複查閱交接摘要不得重建任務。
