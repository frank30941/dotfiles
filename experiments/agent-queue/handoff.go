package main

import (
	"encoding/json"
	"errors"
	"io"

	enumspb "go.temporal.io/api/enums/v1"
)

type handoffEvidence struct {
	Source    string `json:"source"`
	Reference string `json:"reference"`
	Status    string `json:"status"`
}

type handoffReport struct {
	TaskID              string          `json:"task_id"`
	Goal                string          `json:"goal"`
	Responsibility      string          `json:"responsibility"`
	PendingUserDecision bool            `json:"pending_user_decision"`
	Stage               string          `json:"stage"`
	Evidence            handoffEvidence `json:"evidence"`
	NextStep            string          `json:"next_step"`
	Limits              []string        `json:"limits"`
}

func writeHandoff(out io.Writer, task string, status enumspb.WorkflowExecutionStatus) error {
	if !taskIDPattern.MatchString(task) {
		return errors.New("invalid handoff task ID")
	}
	result := handoffReport{
		TaskID:              task,
		Goal:                "verify_synthetic_record",
		Responsibility:      "user",
		PendingUserDecision: true,
		Stage:               "unverified",
		Evidence:            handoffEvidence{Source: "temporal_workflow_status", Reference: workflowID(task), Status: "other"},
		NextStep:            "review_with_user",
		Limits:              []string{"read_only", "synthetic_only", "no_execution_authority", "record_not_checked"},
	}

	switch status {
	case enumspb.WORKFLOW_EXECUTION_STATUS_RUNNING:
		result.Stage = "waiting_evidence"
		result.Evidence.Status = "running"
		result.NextStep = "await_evidence_and_user"
	case enumspb.WORKFLOW_EXECUTION_STATUS_COMPLETED:
		result.Responsibility = "receiving_agent"
		result.PendingUserDecision = false
		result.Stage = "completed"
		result.Evidence.Status = "completed"
		result.NextStep = "verify_existing_record"
	case enumspb.WORKFLOW_EXECUTION_STATUS_CANCELED:
		result.Responsibility = "none"
		result.PendingUserDecision = false
		result.Stage = "canceled"
		result.Evidence.Status = "canceled"
		result.NextStep = "stop_without_resubmit"
	}
	return json.NewEncoder(out).Encode(result)
}
