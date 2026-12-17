package main

import (
	"context"
	"errors"
	"flag"
	"fmt"
	"io"
	"log/slog"
	"net/netip"
	"os"
	"time"

	enumspb "go.temporal.io/api/enums/v1"
	"go.temporal.io/api/serviceerror"
	"go.temporal.io/sdk/activity"
	"go.temporal.io/sdk/client"
	"go.temporal.io/sdk/log"
	"go.temporal.io/sdk/temporal"
	"go.temporal.io/sdk/worker"
	"go.temporal.io/sdk/workflow"
	"google.golang.org/grpc"
)

type config struct {
	address string
	records string
	command string
	task    string
}

func parseConfig(args []string) (config, error) {
	var cfg config
	flags := flag.NewFlagSet("agent-queue", flag.ContinueOnError)
	flags.SetOutput(io.Discard)
	flags.StringVar(&cfg.address, "address", "", "literal loopback address and port")
	flags.StringVar(&cfg.records, "records", "", "private temporary record directory (worker only)")
	if err := flags.Parse(args); err != nil {
		return cfg, err
	}
	address, err := netip.ParseAddrPort(cfg.address)
	if err != nil || !address.Addr().IsLoopback() || address.Addr().Zone() != "" || address.Port() == 0 {
		return cfg, errors.New("address must be a literal loopback IP and nonzero port")
	}
	switch flags.Arg(0) {
	case "worker":
		if flags.NArg() != 1 || cfg.records == "" {
			return cfg, errors.New("worker requires -records and takes no task ID")
		}
	case "submit", "phase", "release", "cancel", "wait", "handoff":
		if flags.NArg() != 2 || cfg.records != "" || !taskIDPattern.MatchString(flags.Arg(1)) {
			return cfg, errors.New("expected one synthetic task ID (1–32 lowercase letters, digits or hyphens)")
		}
		cfg.task = flags.Arg(1)
	default:
		return cfg, errors.New("expected worker, submit, phase, release, cancel, wait or handoff")
	}
	cfg.command = flags.Arg(0)
	return cfg, nil
}

func submissionOptions(task string) client.StartWorkflowOptions {
	return client.StartWorkflowOptions{
		ID:                                       workflowID(task),
		TaskQueue:                                taskQueue,
		WorkflowIDReusePolicy:                    enumspb.WORKFLOW_ID_REUSE_POLICY_REJECT_DUPLICATE,
		WorkflowIDConflictPolicy:                 enumspb.WORKFLOW_ID_CONFLICT_POLICY_FAIL,
		WorkflowExecutionErrorWhenAlreadyStarted: true,
	}
}

func run(args []string, out io.Writer) error {
	cfg, err := parseConfig(args)
	if err != nil {
		return err
	}
	var store records
	if cfg.command == "worker" {
		store.root, err = openRecords(cfg.records)
		if err != nil {
			return err
		}
		defer store.root.Close()
	}

	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()
	c, err := client.DialContext(ctx, client.Options{
		HostPort:  cfg.address,
		Namespace: namespace,
		Logger:    log.NewStructuredLogger(slog.New(slog.NewTextHandler(os.Stderr, nil))),
		ConnectionOptions: client.ConnectionOptions{
			DialOptions: []grpc.DialOption{grpc.WithNoProxy()},
		},
	})
	if err != nil {
		return err
	}
	defer c.Close()

	id := workflowID(cfg.task)
	switch cfg.command {
	case "worker":
		w := worker.New(c, taskQueue, worker.Options{})
		w.RegisterWorkflowWithOptions(SyntheticJob, workflow.RegisterOptions{Name: workflowName})
		w.RegisterActivityWithOptions(store.Record, activity.RegisterOptions{Name: recordActivity})
		return w.Run(worker.InterruptCh())
	case "submit":
		_, err := c.ExecuteWorkflow(ctx, submissionOptions(cfg.task), workflowName, cfg.task)
		_, duplicate := errors.AsType[*serviceerror.WorkflowExecutionAlreadyStarted](err)
		switch {
		case duplicate:
			fmt.Fprintln(out, "duplicate")
		case err == nil:
			fmt.Fprintln(out, "submitted")
		default:
			return err
		}
	case "phase":
		result, err := c.QueryWorkflow(ctx, id, "", phaseQuery)
		if err != nil {
			return err
		}
		var phase string
		if err := result.Get(&phase); err != nil {
			return err
		}
		fmt.Fprintln(out, phase)
	case "release":
		return c.SignalWorkflow(ctx, id, "", releaseSignal, nil)
	case "cancel":
		return c.CancelWorkflow(ctx, id, "")
	case "handoff":
		result, err := c.DescribeWorkflowExecution(ctx, id, "")
		if err != nil {
			return err
		}
		info := result.GetWorkflowExecutionInfo()
		if info.GetType().GetName() != workflowName {
			return errors.New("handoff requires a synthetic job from this PoC")
		}
		return writeHandoff(out, cfg.task, info.GetStatus())
	case "wait":
		err := c.GetWorkflow(ctx, id, "").Get(ctx, nil)
		switch {
		case temporal.IsCanceledError(err):
			fmt.Fprintln(out, "canceled")
		case err == nil:
			fmt.Fprintln(out, "completed")
		default:
			return err
		}
	}
	return nil
}

func main() {
	if err := run(os.Args[1:], os.Stdout); err != nil {
		if !errors.Is(err, flag.ErrHelp) {
			fmt.Fprintln(os.Stderr, err)
		}
		fmt.Fprintln(os.Stderr, "Usage: agent-queue -address IP:PORT [-records DIR] worker|submit|phase|release|cancel|wait|handoff [TASK]")
		if !errors.Is(err, flag.ErrHelp) {
			os.Exit(1)
		}
	}
}
