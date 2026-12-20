package main

import (
	"context"
	"errors"
	"fmt"
	"io/fs"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"time"

	"go.temporal.io/sdk/temporal"
	"go.temporal.io/sdk/workflow"
)

const (
	namespace      = "agent-queue-poc"
	taskQueue      = "synthetic-agent-queue"
	workflowName   = "SyntheticJob"
	releaseSignal  = "release"
	phaseQuery     = "phase"
	recordActivity = "record"
)

var taskIDPattern = regexp.MustCompile(`^[a-z0-9][a-z0-9-]{0,31}$`)

func workflowID(task string) string {
	return "agent-queue/" + task
}

func SyntheticJob(ctx workflow.Context, task string) error {
	if !taskIDPattern.MatchString(task) || workflow.GetInfo(ctx).WorkflowExecution.ID != workflowID(task) {
		return temporal.NewNonRetryableApplicationError("invalid synthetic task", "InvalidTask", nil)
	}

	phase := "waiting"
	if err := workflow.SetQueryHandler(ctx, phaseQuery, func() (string, error) {
		return phase, nil
	}); err != nil {
		return err
	}
	gate := workflow.NewSelector(ctx)
	gate.AddReceive(workflow.GetSignalChannel(ctx, releaseSignal), func(ch workflow.ReceiveChannel, _ bool) {
		ch.Receive(ctx, nil)
	})
	gate.AddReceive(ctx.Done(), func(workflow.ReceiveChannel, bool) {})
	gate.Select(ctx)
	if err := ctx.Err(); err != nil {
		return err
	}

	phase = "running"
	ctx = workflow.WithActivityOptions(ctx, workflow.ActivityOptions{
		StartToCloseTimeout:    5 * time.Second,
		ScheduleToCloseTimeout: 30 * time.Second,
		RetryPolicy:            &temporal.RetryPolicy{MaximumAttempts: 3},
	})
	if err := workflow.ExecuteActivity(ctx, recordActivity, task).Get(ctx, nil); err != nil {
		return err
	}
	phase = "completed"
	return nil
}

type records struct {
	root *os.Root
}

func openRecords(path string) (*os.Root, error) {
	path = filepath.Clean(path)
	temp, err := filepath.EvalSymlinks(os.TempDir())
	if err != nil {
		return nil, err
	}
	parent, err := filepath.EvalSymlinks(filepath.Dir(path))
	if err != nil {
		return nil, err
	}
	suffix, ok := strings.CutPrefix(filepath.Base(path), "agent-queue.")
	if !filepath.IsAbs(path) || parent != temp || !ok || suffix == "" {
		return nil, errors.New("records must be a private agent-queue.* directory directly under the system temp directory")
	}
	info, err := os.Lstat(path)
	if err != nil {
		return nil, err
	}
	if !info.IsDir() || info.Mode().Perm() != 0700 {
		return nil, errors.New("records directory must be a real directory with mode 0700")
	}
	return os.OpenRoot(path)
}

func (r records) Record(ctx context.Context, task string) error {
	if !taskIDPattern.MatchString(task) {
		return temporal.NewNonRetryableApplicationError("invalid synthetic task", "InvalidTask", nil)
	}
	if err := ctx.Err(); err != nil {
		return err
	}
	name := task + ".record"
	// The empty file is the entire record, so exclusive creation publishes it in one operation.
	file, err := r.root.OpenFile(name, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
	if errors.Is(err, fs.ErrExist) {
		info, statErr := r.root.Lstat(name)
		if statErr != nil {
			return statErr
		}
		if info.Mode().IsRegular() && info.Size() == 0 {
			return nil
		}
		return fmt.Errorf("record %q is occupied by a non-marker", name)
	}
	if err != nil {
		return err
	}
	return file.Close()
}
