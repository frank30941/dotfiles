package main

import (
	"bytes"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"slices"
	"sync"
	"testing"
	"time"

	enumspb "go.temporal.io/api/enums/v1"
	"go.temporal.io/sdk/activity"
	"go.temporal.io/sdk/client"
	"go.temporal.io/sdk/temporal"
	"go.temporal.io/sdk/testsuite"
)

func TestSubmissionOptionsRejectDuplicateIDs(t *testing.T) {
	opts := submissionOptions("fixed-1")
	if opts.ID != "agent-queue/fixed-1" ||
		opts.WorkflowIDReusePolicy != enumspb.WORKFLOW_ID_REUSE_POLICY_REJECT_DUPLICATE ||
		opts.WorkflowIDConflictPolicy != enumspb.WORKFLOW_ID_CONFLICT_POLICY_FAIL ||
		!opts.WorkflowExecutionErrorWhenAlreadyStarted {
		t.Fatalf("unexpected submission options: %+v", opts)
	}
}

func TestRecordConcurrentRetriesCreateOneMarker(t *testing.T) {
	dir := t.TempDir()
	root, err := os.OpenRoot(dir)
	if err != nil {
		t.Fatal(err)
	}
	defer root.Close()
	store := records{root: root}

	var wg sync.WaitGroup
	for range 16 {
		wg.Go(func() {
			if err := store.Record(t.Context(), "retry-1"); err != nil {
				t.Error(err)
			}
		})
	}
	wg.Wait()

	got, err := os.ReadDir(dir)
	if err != nil {
		t.Fatal(err)
	}
	if len(got) != 1 || got[0].Name() != "retry-1.record" {
		t.Fatalf("wanted one marker, got %v", got)
	}
}

func TestRecordRejectsInvalidOrConflictingFiles(t *testing.T) {
	dir := t.TempDir()
	root, err := os.OpenRoot(dir)
	if err != nil {
		t.Fatal(err)
	}
	defer root.Close()
	store := records{root: root}
	if err := store.Record(t.Context(), "../outside"); err == nil {
		t.Fatal("accepted an invalid task ID")
	}
	const marker = "fixture"
	path := filepath.Join(dir, "occupied.record")
	if err := os.WriteFile(path, []byte(marker), 0600); err != nil {
		t.Fatal(err)
	}
	if err := store.Record(t.Context(), "occupied"); err == nil {
		t.Fatal("accepted a non-marker file")
	}
	data, err := os.ReadFile(path)
	if err != nil || string(data) != marker {
		t.Fatalf("existing file changed: %q, %v", data, err)
	}
}

func TestOpenRecordsRequiresPrivateTemporaryDirectory(t *testing.T) {
	dir, err := os.MkdirTemp("", "agent-queue.")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { os.RemoveAll(dir) })

	root, err := openRecords(dir)
	if err != nil {
		t.Fatal(err)
	}
	if err := root.Close(); err != nil {
		t.Fatal(err)
	}

	nested, err := os.MkdirTemp(dir, "agent-queue.")
	if err != nil {
		t.Fatal(err)
	}
	if root, err := openRecords(nested); err == nil {
		root.Close()
		t.Fatal("accepted a nested directory")
	}
	if err := os.Chmod(dir, 0755); err != nil {
		t.Fatal(err)
	}
	if root, err := openRecords(dir); err == nil {
		root.Close()
		t.Fatal("accepted a directory accessible to other users")
	}
}

func TestWorkflowGate(t *testing.T) {
	for _, name := range []string{"release", "cancel", "cancel-with-buffered-release"} {
		t.Run(name, func(t *testing.T) {
			dir := t.TempDir()
			root, err := os.OpenRoot(dir)
			if err != nil {
				t.Fatal(err)
			}
			defer root.Close()
			store := records{root: root}
			var suite testsuite.WorkflowTestSuite
			env := suite.NewTestWorkflowEnvironment()
			env.SetStartWorkflowOptions(client.StartWorkflowOptions{ID: "agent-queue/gate-1"})
			env.RegisterActivityWithOptions(store.Record, activity.RegisterOptions{Name: recordActivity})
			marker := filepath.Join(dir, "gate-1.record")
			env.RegisterDelayedCallback(func() {
				response, err := env.QueryWorkflow(phaseQuery)
				var phase string
				if err != nil {
					t.Error(err)
				} else if err := response.Get(&phase); err != nil || phase != "waiting" {
					t.Errorf("expected waiting phase, got %q (%v)", phase, err)
				}
				if _, err := os.Stat(marker); !errors.Is(err, os.ErrNotExist) {
					t.Errorf("marker exists before release, stat error: %v", err)
				}
				if name != "release" {
					env.CancelWorkflow()
				}
				if name != "cancel" {
					env.SignalWorkflow(releaseSignal, nil)
				}
			}, time.Second)
			env.ExecuteWorkflow(SyntheticJob, "gate-1")
			err = env.GetWorkflowError()
			_, statErr := os.Stat(marker)
			if name != "release" {
				if !temporal.IsCanceledError(err) || !errors.Is(statErr, os.ErrNotExist) {
					t.Fatalf("expected canceled without marker, got %v, stat: %v", err, statErr)
				}
			} else if err != nil || statErr != nil {
				t.Fatalf("expected success with marker, got %v, stat: %v", err, statErr)
			}
		})
	}
}

func TestCLIRejectsUnsafeInputsBeforeDial(t *testing.T) {
	for _, args := range [][]string{
		{"-address", "localhost:17233", "submit", "safe"},
		{"-address", "192.0.2.1:17233", "submit", "safe"},
		{"-address", "127.0.0.1:17233", "submit", "../escape"},
		{"-address", "127.0.0.1:17233", "handoff", "/private/escape"},
		{"-address", "127.0.0.1:17233", "exec", "safe"},
	} {
		if _, err := parseConfig(args); err == nil {
			t.Errorf("accepted %v", args)
		}
	}
}

func TestHandoffStates(t *testing.T) {
	for _, tc := range []struct {
		status      enumspb.WorkflowExecutionStatus
		stage       string
		next        string
		evidence    string
		owner       string
		pendingUser bool
	}{
		{enumspb.WORKFLOW_EXECUTION_STATUS_COMPLETED, "completed", "verify_existing_record", "completed", "receiving_agent", false},
		{enumspb.WORKFLOW_EXECUTION_STATUS_RUNNING, "waiting_evidence", "await_evidence_and_user", "running", "user", true},
		{enumspb.WORKFLOW_EXECUTION_STATUS_CANCELED, "canceled", "stop_without_resubmit", "canceled", "none", false},
		{enumspb.WORKFLOW_EXECUTION_STATUS_FAILED, "unverified", "review_with_user", "other", "user", true},
	} {
		t.Run(tc.stage, func(t *testing.T) {
			var buf bytes.Buffer
			if err := writeHandoff(&buf, "handoff-1", tc.status); err != nil {
				t.Fatal(err)
			}
			if !bytes.Contains(buf.Bytes(), []byte(`"pending_user_decision":`)) {
				t.Fatal("missing user decision field")
			}
			var report handoffReport
			if err := json.Unmarshal(buf.Bytes(), &report); err != nil {
				t.Fatal(err)
			}
			if report.TaskID != "handoff-1" || report.Goal != "verify_synthetic_record" ||
				report.Stage != tc.stage || report.NextStep != tc.next || report.PendingUserDecision != tc.pendingUser ||
				report.Responsibility != tc.owner ||
				!slices.Equal(report.Limits, []string{"read_only", "synthetic_only", "no_execution_authority", "record_not_checked"}) ||
				report.Evidence != (handoffEvidence{Source: "temporal_workflow_status", Reference: "agent-queue/handoff-1", Status: tc.evidence}) {
				t.Fatalf("unexpected handoff: %+v", report)
			}
		})
	}
}

func TestHandoffConsumerVerifiesExistingMarkerWithoutRecreatingIt(t *testing.T) {
	dir := t.TempDir()
	root, err := os.OpenRoot(dir)
	if err != nil {
		t.Fatal(err)
	}
	defer root.Close()
	store := records{root: root}
	if err := store.Record(t.Context(), "existing"); err != nil {
		t.Fatal(err)
	}
	before, err := root.Stat("existing.record")
	if err != nil {
		t.Fatal(err)
	}
	for range 2 {
		var wire bytes.Buffer
		if err := writeHandoff(&wire, "existing", enumspb.WORKFLOW_EXECUTION_STATUS_COMPLETED); err != nil {
			t.Fatal(err)
		}
		var reading struct {
			Task string `json:"task_id"`
			Next string `json:"next_step"`
		}
		if err := json.NewDecoder(&wire).Decode(&reading); err != nil {
			t.Fatal(err)
		}
		if reading.Next != "verify_existing_record" {
			t.Fatalf("handoff did not select read-only verification: %q", reading.Next)
		}
		after, err := root.Stat(reading.Task + ".record")
		if err != nil || !os.SameFile(before, after) || before.ModTime() != after.ModTime() {
			t.Fatalf("existing record changed: %v", err)
		}
	}
	got, err := os.ReadDir(dir)
	if err != nil || len(got) != 1 {
		t.Fatalf("expected one unchanged record: %v, %v", got, err)
	}
}
