# The process's commands (docs/how-we-build.md). Use from a Makefile: include flow.mk
.PHONY: hooks-on task-open task-red task-allow task-retest task-seen task-green task-wait task-status
FLOW = python3 scripts/flow/task.py

hooks-on: ## Switch on the commit guards in this checkout
	git config core.hooksPath "$(CURDIR)/.githooks"
task-open: ## T=002/T010, T=bug/<name>, or T=nbc/<name> REASON="why nothing behaves differently"
	@$(FLOW) open "$(T)" --reason "$(REASON)"
task-red: ## The task's tests exist and every one fails
	@$(FLOW) red
task-allow: ## The approver only: P="path ..." REASON="why"
	@$(FLOW) allow $(P) --reason "$(REASON)"
task-retest: ## An allowed test change fails on the code from before the task
	@$(FLOW) retest
task-seen: ## A changed screen was looked at: NOTE="what you saw"
	@$(FLOW) seen --note "$(NOTE)"
task-green: ## The task's tests and the whole suite pass on committed code
	@$(FLOW) green
task-wait: ## The task waits on the approver: REASON="why", or CLEAR=1
	@$(FLOW) wait $(if $(CLEAR),--clear,--reason "$(REASON)")
task-status: ## Where the open task is, and what comes next
	@$(FLOW) status
