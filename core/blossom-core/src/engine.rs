use crate::approval::{ApprovalError, ApprovalToken};
use crate::audit::{AuditEvent, AuditLog};
use crate::battery_summary::{
    BatteryObservation, BatteryReadError, BatterySummaryProvider, UnavailableBatterySummaryProvider,
};
use crate::executor::{CommandSpec, Executor, ExecutorError};
use crate::file_read::{FileContent, FileContentProvider, FileReadError};
use crate::memory_summary::{
    MemorySummary, MemorySummaryError, MemorySummaryProvider, UnavailableMemorySummaryProvider,
};
use crate::network_connectivity::{
    NetworkConnectivityObservation, NetworkConnectivityProvider, NetworkConnectivityReadError,
    UnavailableNetworkConnectivityProvider,
};
use crate::os_identity::{
    OsIdentity, OsIdentityError, OsIdentityProvider, UnavailableOsIdentityProvider,
};
use crate::policy::{PolicyDecision, PolicyEngine};
use crate::prepared_request::{
    ApprovalCapacity, CapacityError, PreparedApprovalStore, PreparedAuthority, PreparedToolRequest,
    RequestResolver, ResolveError, SessionContext, ToolRequestWire,
};
use crate::process_list::{
    ProcessList, ProcessListError, ProcessListProvider, UnavailableProcessListProvider,
};
use crate::process_self::{
    ProcessSelf, ProcessSelfError, ProcessSelfProvider, UnavailableProcessSelfProvider,
};
use crate::request::{RequestError, ToolRequest};
use crate::service_status::{
    ServiceStatus, ServiceStatusError, ServiceStatusProvider, UnavailableServiceStatusProvider,
};
use crate::storage_summary::{
    StorageSummary, StorageSummaryError, StorageSummaryProvider, UnavailableStorageSummaryProvider,
};
use crate::uptime::{SystemUptime, UnavailableUptimeProvider, UptimeError, UptimeProvider};
use crate::verification::{
    Verification, verify_battery_summary, verify_execution, verify_file_content,
    verify_memory_summary, verify_network_connectivity, verify_os_identity, verify_process_list,
    verify_process_self, verify_service_status, verify_storage_summary, verify_uptime,
    verify_workspace_file_created,
};
use crate::workspace_create::{
    WorkspaceCreateError, WorkspaceCreateProvider, WorkspaceFileCreated,
};

pub struct BlossomEngine<
    E,
    O = UnavailableOsIdentityProvider,
    U = UnavailableUptimeProvider,
    M = UnavailableMemorySummaryProvider,
    S = UnavailableStorageSummaryProvider,
    P = UnavailableProcessSelfProvider,
    L = UnavailableProcessListProvider,
    V = UnavailableServiceStatusProvider,
    B = UnavailableBatterySummaryProvider,
> {
    policy: PolicyEngine,
    approvals: PreparedApprovalStore,
    capacity: ApprovalCapacity,
    executor: E,
    os_identity: O,
    uptime: U,
    memory_summary: M,
    storage_summary: S,
    process_self: P,
    process_list: L,
    service_status: V,
    battery_summary: B,
    network_connectivity: Box<dyn NetworkConnectivityProvider + Send>,
    audit: AuditLog,
    last_create: Option<(
        crate::RequestId,
        crate::AtomicWorkspaceFileCreator,
        WorkspaceFileCreated,
    )>,
}

impl<E: Executor>
    BlossomEngine<
        E,
        UnavailableOsIdentityProvider,
        UnavailableUptimeProvider,
        UnavailableMemorySummaryProvider,
        UnavailableStorageSummaryProvider,
        UnavailableProcessSelfProvider,
        UnavailableProcessListProvider,
    >
{
    pub fn new(policy: PolicyEngine, approvals: PreparedApprovalStore, executor: E) -> Self {
        Self {
            policy,
            approvals,
            capacity: ApprovalCapacity::new(32).expect("non-zero approval capacity"),
            executor,
            os_identity: UnavailableOsIdentityProvider,
            uptime: UnavailableUptimeProvider,
            memory_summary: UnavailableMemorySummaryProvider,
            storage_summary: UnavailableStorageSummaryProvider,
            process_self: UnavailableProcessSelfProvider,
            process_list: UnavailableProcessListProvider,
            service_status: UnavailableServiceStatusProvider,
            battery_summary: UnavailableBatterySummaryProvider,
            network_connectivity: Box::new(UnavailableNetworkConnectivityProvider),
            audit: AuditLog::default(),
            last_create: None,
        }
    }
}

impl<E: Executor, O: OsIdentityProvider>
    BlossomEngine<E, O, UnavailableUptimeProvider, UnavailableMemorySummaryProvider>
{
    pub fn with_os_identity(
        policy: PolicyEngine,
        approvals: PreparedApprovalStore,
        executor: E,
        os_identity: O,
    ) -> Self {
        Self {
            policy,
            approvals,
            capacity: ApprovalCapacity::new(32).expect("non-zero approval capacity"),
            executor,
            os_identity,
            uptime: UnavailableUptimeProvider,
            memory_summary: UnavailableMemorySummaryProvider,
            storage_summary: UnavailableStorageSummaryProvider,
            process_self: UnavailableProcessSelfProvider,
            process_list: UnavailableProcessListProvider,
            service_status: UnavailableServiceStatusProvider,
            battery_summary: UnavailableBatterySummaryProvider,
            network_connectivity: Box::new(UnavailableNetworkConnectivityProvider),
            audit: AuditLog::default(),
            last_create: None,
        }
    }
}

impl<E: Executor, U: UptimeProvider>
    BlossomEngine<E, UnavailableOsIdentityProvider, U, UnavailableMemorySummaryProvider>
{
    pub fn with_uptime(
        policy: PolicyEngine,
        approvals: PreparedApprovalStore,
        executor: E,
        uptime: U,
    ) -> Self {
        Self {
            policy,
            approvals,
            capacity: ApprovalCapacity::new(32).expect("non-zero approval capacity"),
            executor,
            os_identity: UnavailableOsIdentityProvider,
            uptime,
            memory_summary: UnavailableMemorySummaryProvider,
            storage_summary: UnavailableStorageSummaryProvider,
            process_self: UnavailableProcessSelfProvider,
            process_list: UnavailableProcessListProvider,
            service_status: UnavailableServiceStatusProvider,
            battery_summary: UnavailableBatterySummaryProvider,
            network_connectivity: Box::new(UnavailableNetworkConnectivityProvider),
            audit: AuditLog::default(),
            last_create: None,
        }
    }
}

impl<E: Executor, M: MemorySummaryProvider>
    BlossomEngine<E, UnavailableOsIdentityProvider, UnavailableUptimeProvider, M>
{
    pub fn with_memory_summary(
        policy: PolicyEngine,
        approvals: PreparedApprovalStore,
        executor: E,
        memory_summary: M,
    ) -> Self {
        Self {
            policy,
            approvals,
            capacity: ApprovalCapacity::new(32).expect("non-zero approval capacity"),
            executor,
            os_identity: UnavailableOsIdentityProvider,
            uptime: UnavailableUptimeProvider,
            memory_summary,
            storage_summary: UnavailableStorageSummaryProvider,
            process_self: UnavailableProcessSelfProvider,
            process_list: UnavailableProcessListProvider,
            service_status: UnavailableServiceStatusProvider,
            battery_summary: UnavailableBatterySummaryProvider,
            network_connectivity: Box::new(UnavailableNetworkConnectivityProvider),
            audit: AuditLog::default(),
            last_create: None,
        }
    }
}

impl<E: Executor, S: StorageSummaryProvider>
    BlossomEngine<
        E,
        UnavailableOsIdentityProvider,
        UnavailableUptimeProvider,
        UnavailableMemorySummaryProvider,
        S,
    >
{
    pub fn with_storage_summary(
        policy: PolicyEngine,
        approvals: PreparedApprovalStore,
        executor: E,
        storage_summary: S,
    ) -> Self {
        Self {
            policy,
            approvals,
            capacity: ApprovalCapacity::new(32).expect("non-zero approval capacity"),
            executor,
            os_identity: UnavailableOsIdentityProvider,
            uptime: UnavailableUptimeProvider,
            memory_summary: UnavailableMemorySummaryProvider,
            storage_summary,
            process_self: UnavailableProcessSelfProvider,
            process_list: UnavailableProcessListProvider,
            service_status: UnavailableServiceStatusProvider,
            battery_summary: UnavailableBatterySummaryProvider,
            network_connectivity: Box::new(UnavailableNetworkConnectivityProvider),
            audit: AuditLog::default(),
            last_create: None,
        }
    }
}

impl<E: Executor, P: ProcessSelfProvider>
    BlossomEngine<
        E,
        UnavailableOsIdentityProvider,
        UnavailableUptimeProvider,
        UnavailableMemorySummaryProvider,
        UnavailableStorageSummaryProvider,
        P,
        UnavailableProcessListProvider,
    >
{
    pub fn with_process_self(
        policy: PolicyEngine,
        approvals: PreparedApprovalStore,
        executor: E,
        process_self: P,
    ) -> Self {
        Self {
            policy,
            approvals,
            capacity: ApprovalCapacity::new(32).expect("non-zero approval capacity"),
            executor,
            os_identity: UnavailableOsIdentityProvider,
            uptime: UnavailableUptimeProvider,
            memory_summary: UnavailableMemorySummaryProvider,
            storage_summary: UnavailableStorageSummaryProvider,
            process_self,
            process_list: UnavailableProcessListProvider,
            service_status: UnavailableServiceStatusProvider,
            battery_summary: UnavailableBatterySummaryProvider,
            network_connectivity: Box::new(UnavailableNetworkConnectivityProvider),
            audit: AuditLog::default(),
            last_create: None,
        }
    }
}

impl<E: Executor, L: ProcessListProvider>
    BlossomEngine<
        E,
        UnavailableOsIdentityProvider,
        UnavailableUptimeProvider,
        UnavailableMemorySummaryProvider,
        UnavailableStorageSummaryProvider,
        UnavailableProcessSelfProvider,
        L,
    >
{
    pub fn with_process_list(
        policy: PolicyEngine,
        approvals: PreparedApprovalStore,
        executor: E,
        process_list: L,
    ) -> Self {
        Self {
            policy,
            approvals,
            capacity: ApprovalCapacity::new(32).expect("non-zero approval capacity"),
            executor,
            os_identity: UnavailableOsIdentityProvider,
            uptime: UnavailableUptimeProvider,
            memory_summary: UnavailableMemorySummaryProvider,
            storage_summary: UnavailableStorageSummaryProvider,
            process_self: UnavailableProcessSelfProvider,
            process_list,
            service_status: UnavailableServiceStatusProvider,
            battery_summary: UnavailableBatterySummaryProvider,
            network_connectivity: Box::new(UnavailableNetworkConnectivityProvider),
            audit: AuditLog::default(),
            last_create: None,
        }
    }
}

impl<E: Executor, V: ServiceStatusProvider>
    BlossomEngine<
        E,
        UnavailableOsIdentityProvider,
        UnavailableUptimeProvider,
        UnavailableMemorySummaryProvider,
        UnavailableStorageSummaryProvider,
        UnavailableProcessSelfProvider,
        UnavailableProcessListProvider,
        V,
    >
{
    pub fn with_service_status(
        policy: PolicyEngine,
        approvals: PreparedApprovalStore,
        executor: E,
        service_status: V,
    ) -> Self {
        Self {
            policy,
            approvals,
            capacity: ApprovalCapacity::new(32).expect("non-zero approval capacity"),
            executor,
            os_identity: UnavailableOsIdentityProvider,
            uptime: UnavailableUptimeProvider,
            memory_summary: UnavailableMemorySummaryProvider,
            storage_summary: UnavailableStorageSummaryProvider,
            process_self: UnavailableProcessSelfProvider,
            process_list: UnavailableProcessListProvider,
            service_status,
            battery_summary: UnavailableBatterySummaryProvider,
            network_connectivity: Box::new(UnavailableNetworkConnectivityProvider),
            audit: AuditLog::default(),
            last_create: None,
        }
    }
}

impl<E: Executor, B: BatterySummaryProvider>
    BlossomEngine<
        E,
        UnavailableOsIdentityProvider,
        UnavailableUptimeProvider,
        UnavailableMemorySummaryProvider,
        UnavailableStorageSummaryProvider,
        UnavailableProcessSelfProvider,
        UnavailableProcessListProvider,
        UnavailableServiceStatusProvider,
        B,
    >
{
    pub fn with_battery_summary(
        policy: PolicyEngine,
        approvals: PreparedApprovalStore,
        executor: E,
        battery_summary: B,
    ) -> Self {
        Self {
            policy,
            approvals,
            capacity: ApprovalCapacity::new(32).expect("non-zero approval capacity"),
            executor,
            os_identity: UnavailableOsIdentityProvider,
            uptime: UnavailableUptimeProvider,
            memory_summary: UnavailableMemorySummaryProvider,
            storage_summary: UnavailableStorageSummaryProvider,
            process_self: UnavailableProcessSelfProvider,
            process_list: UnavailableProcessListProvider,
            service_status: UnavailableServiceStatusProvider,
            battery_summary,
            network_connectivity: Box::new(UnavailableNetworkConnectivityProvider),
            audit: AuditLog::default(),
            last_create: None,
        }
    }
}

impl<E: Executor, B: BatterySummaryProvider>
    BlossomEngine<
        E,
        crate::OsReleaseReader,
        crate::ProcUptimeReader,
        crate::ProcMeminfoReader,
        crate::RootStorageReader,
        crate::NativeProcessSelfReader,
        crate::ProcProcessListReader,
        crate::SystemdServiceStatusProvider,
        B,
    >
{
    pub fn with_catalogue_reads(
        policy: PolicyEngine,
        approvals: PreparedApprovalStore,
        executor: E,
        battery_summary: B,
    ) -> Self {
        Self {
            policy,
            approvals,
            capacity: ApprovalCapacity::new(32).expect("nonzero capacity"),
            executor,
            os_identity: crate::OsReleaseReader::default(),
            uptime: crate::ProcUptimeReader::default(),
            memory_summary: crate::ProcMeminfoReader::default(),
            storage_summary: crate::RootStorageReader,
            process_self: crate::NativeProcessSelfReader,
            process_list: crate::ProcProcessListReader,
            service_status: crate::SystemdServiceStatusProvider,
            battery_summary,
            network_connectivity: Box::new(UnavailableNetworkConnectivityProvider),
            audit: AuditLog::default(),
            last_create: None,
        }
    }
}

impl<
    E: Executor,
    O: OsIdentityProvider,
    U: UptimeProvider,
    M: MemorySummaryProvider,
    S: StorageSummaryProvider,
    P: ProcessSelfProvider,
    L: ProcessListProvider,
    V: ServiceStatusProvider,
    B: BatterySummaryProvider,
> BlossomEngine<E, O, U, M, S, P, L, V, B>
{
    pub fn begin_wire(
        &mut self,
        wire: ToolRequestWire,
        session: SessionContext<'_>,
        preview_sha256: Option<String>,
        now_ms: u64,
    ) -> Result<BeginOutcome, EngineError> {
        let prepared = self.prepare_wire(wire, session)?;
        match preview_sha256 {
            Some(preview_sha256) => {
                self.begin_prepared_with_preview(prepared, preview_sha256, now_ms)
            }
            None => self.begin_prepared(prepared, now_ms),
        }
    }

    pub fn prepare_wire(
        &self,
        wire: ToolRequestWire,
        session: SessionContext<'_>,
    ) -> Result<PreparedToolRequest, EngineError> {
        let reservation = self.capacity.reserve().map_err(EngineError::Capacity)?;
        RequestResolver::resolve(wire, session, reservation).map_err(EngineError::Resolve)
    }

    #[cfg(test)]
    fn begin_test_wire(&mut self, input: &str, now_ms: u64) -> Result<BeginOutcome, EngineError> {
        let wire =
            crate::ToolRequestWire::parse_json(input).map_err(EngineError::InvalidRequest)?;
        self.begin_wire(
            wire,
            crate::SessionContext {
                workspace_root: "/tmp",
                origin: crate::RequestOrigin::UserCli,
            },
            None,
            now_ms,
        )
    }

    pub fn with_network_connectivity<N: NetworkConnectivityProvider + Send + 'static>(
        mut self,
        provider: N,
    ) -> Self {
        self.network_connectivity = Box::new(provider);
        self
    }

    pub fn begin_prepared(
        &mut self,
        prepared: PreparedToolRequest,
        now_ms: u64,
    ) -> Result<BeginOutcome, EngineError> {
        let preview_sha256 = request_preview_sha256(prepared.request());
        self.begin_prepared_with_preview(prepared, preview_sha256, now_ms)
    }

    pub fn begin_prepared_with_preview(
        &mut self,
        prepared: PreparedToolRequest,
        preview_sha256: String,
        now_ms: u64,
    ) -> Result<BeginOutcome, EngineError> {
        let request = prepared.request();
        self.audit.append(AuditEvent::RequestAccepted {
            request_id: request.request_id().as_str().into(),
            tool: request.tool_name().into(),
            origin: prepared.origin(),
        });
        let capability = PolicyEngine::required_capability(request);
        // A model may propose a request but can never authorize it. Keep this
        // invariant at the final policy boundary so an allow rule cannot turn
        // a model proposal into automatic execution.
        let decision = effective_policy_decision(
            prepared.origin(),
            self.policy.evaluate(request),
            crate::capability_catalogue::approval_tier(capability.as_str()),
        );
        self.audit.append(AuditEvent::PolicyEvaluated {
            request_id: request.request_id().as_str().into(),
            capability,
            decision,
        });
        match decision {
            PolicyDecision::Deny => {
                self.audit.append(AuditEvent::Denied {
                    request_id: request.request_id().as_str().into(),
                });
                Ok(BeginOutcome::Denied)
            }
            PolicyDecision::Ask => {
                let request = request.clone();
                let token = self
                    .approvals
                    .issue(prepared, preview_sha256.clone(), now_ms);
                self.audit.append(AuditEvent::ApprovalIssued {
                    request_id: request.request_id().as_str().into(),
                });
                Ok(BeginOutcome::ApprovalRequired {
                    request,
                    token,
                    preview_sha256,
                })
            }
            PolicyDecision::Allow => self.execute(prepared, now_ms).map(BeginOutcome::Completed),
        }
    }

    pub fn approve(
        &mut self,
        token: ApprovalToken,
        preview_sha256: &str,
        now_ms: u64,
    ) -> Result<CompletionOutcome, EngineError> {
        let request_id = self
            .approvals
            .request(token)
            .map(|request| request.request_id().as_str().to_owned())
            .unwrap_or_else(|| "unknown".into());
        let prepared = match self.approvals.consume(token, preview_sha256, now_ms) {
            Ok(prepared) => prepared,
            Err(error) => {
                self.audit
                    .append(AuditEvent::ApprovalRejected { request_id, error });
                return Err(EngineError::Approval(error));
            }
        };
        self.audit.append(AuditEvent::ApprovalConsumed {
            request_id: prepared.request().request_id().as_str().into(),
        });
        self.execute(prepared, now_ms)
    }

    pub fn deny_approval(
        &mut self,
        token: ApprovalToken,
        preview_sha256: &str,
        now_ms: u64,
    ) -> Result<(), EngineError> {
        let request_id = self
            .approvals
            .request(token)
            .map(|request| request.request_id().as_str().to_owned())
            .unwrap_or_else(|| "unknown".into());
        let prepared = match self.approvals.consume(token, preview_sha256, now_ms) {
            Ok(prepared) => prepared,
            Err(error) => {
                self.audit
                    .append(AuditEvent::ApprovalRejected { request_id, error });
                return Err(EngineError::Approval(error));
            }
        };
        self.audit.append(AuditEvent::ApprovalDenied {
            request_id: prepared.request().request_id().as_str().into(),
        });
        Ok(())
    }

    pub fn cancel_approval(
        &mut self,
        token: ApprovalToken,
        preview_sha256: &str,
        now_ms: u64,
    ) -> Result<(), EngineError> {
        let request_id = self
            .approvals
            .request(token)
            .map(|request| request.request_id().as_str().to_owned())
            .unwrap_or_else(|| "unknown".into());
        if let Err(error) = self.approvals.remove(token, preview_sha256, now_ms) {
            self.audit.append(AuditEvent::ApprovalRejected {
                request_id: request_id.clone(),
                error,
            });
            if error != ApprovalError::Expired {
                return Err(EngineError::Approval(error));
            }
        }
        self.audit
            .append(AuditEvent::ApprovalCancelled { request_id });
        Ok(())
    }

    pub(crate) fn cancel_pending(
        &mut self,
        token: ApprovalToken,
        now_ms: u64,
    ) -> Result<(), EngineError> {
        let request_id = self
            .approvals
            .request(token)
            .map(|request| request.request_id().as_str().to_owned())
            .unwrap_or_else(|| "unknown".into());
        if let Err(error) = self.approvals.discard(token, now_ms) {
            self.audit.append(AuditEvent::ApprovalRejected {
                request_id: request_id.clone(),
                error,
            });
            if error != ApprovalError::Expired {
                return Err(EngineError::Approval(error));
            }
        }
        self.audit
            .append(AuditEvent::ApprovalCancelled { request_id });
        Ok(())
    }

    #[cfg(all(target_os = "linux", target_env = "gnu"))]
    pub(crate) fn record_folder_event(&mut self, event: AuditEvent) {
        self.audit.append(event);
    }

    pub fn audit(&self) -> &AuditLog {
        &self.audit
    }

    pub fn record_approval_authentication(
        &mut self,
        request_id: &crate::RequestId,
        action: &str,
        preview_sha256: &str,
        outcome: crate::ApprovalAuthenticationOutcome,
    ) {
        self.audit.append(AuditEvent::ApprovalAuthentication {
            request_id: request_id.as_str().into(),
            action: action.into(),
            preview_sha256: preview_sha256.into(),
            outcome,
        });
    }

    pub fn forget_latest_create(&mut self) {
        self.last_create = None;
    }

    pub fn undo_latest_create(
        &mut self,
    ) -> Result<(), crate::workspace_create::WorkspaceUndoError> {
        let Some((id, provider, receipt)) = self.last_create.as_mut() else {
            return Err(crate::workspace_create::WorkspaceUndoError::Unavailable);
        };
        let result = provider.undo_created_file(receipt);
        self.audit.append(AuditEvent::WorkspaceCreateUndone {
            request_id: id.as_str().into(),
            succeeded: result.is_ok(),
            reason: result.as_ref().err().copied(),
        });
        if result.is_ok() {
            self.last_create = None;
        }
        result
    }

    fn execute(
        &mut self,
        prepared: PreparedToolRequest,
        now_ms: u64,
    ) -> Result<CompletionOutcome, EngineError> {
        let (request, _origin, authority) = prepared.into_parts();
        match request.tool_kind() {
            crate::capability_catalogue::ToolKind::FilesList
            | crate::capability_catalogue::ToolKind::FilesSearch
            | crate::capability_catalogue::ToolKind::FilesRead
            | crate::capability_catalogue::ToolKind::FilesUsage
            | crate::capability_catalogue::ToolKind::FilesMove
            | crate::capability_catalogue::ToolKind::FilesRename
            | crate::capability_catalogue::ToolKind::FilesMkdir
            | crate::capability_catalogue::ToolKind::FilesTrash
            | crate::capability_catalogue::ToolKind::FilesOrganize
            | crate::capability_catalogue::ToolKind::FilesMoveMatching
            | crate::capability_catalogue::ToolKind::FilesTrashMatching => {
                unreachable!("folder calls cannot manufacture legacy prepared authority")
            }
            crate::capability_catalogue::ToolKind::SystemUname => self.execute_command(request),
            crate::capability_catalogue::ToolKind::SystemOsIdentity => {
                self.execute_os_identity(request)
            }
            crate::capability_catalogue::ToolKind::SystemUptime => self.execute_uptime(request),
            crate::capability_catalogue::ToolKind::SystemMemorySummary => {
                self.execute_memory_summary(request)
            }
            crate::capability_catalogue::ToolKind::SystemStorageSummary => {
                self.execute_storage_summary(request)
            }
            crate::capability_catalogue::ToolKind::SystemBatterySummary => {
                self.execute_battery_summary(request, now_ms)
            }
            crate::capability_catalogue::ToolKind::SystemNetworkConnectivity => {
                self.execute_network_connectivity(request, now_ms)
            }
            crate::capability_catalogue::ToolKind::ProcessSelf => {
                self.execute_process_self(request)
            }
            crate::capability_catalogue::ToolKind::ProcessList => {
                self.execute_process_list(request)
            }
            crate::capability_catalogue::ToolKind::FilesReadContent => match authority {
                PreparedAuthority::FileRead(mut provider) => {
                    self.execute_file_content_with(request, &mut provider)
                }
                _ => unreachable!("prepared file read must retain file authority"),
            },
            crate::capability_catalogue::ToolKind::FilesWriteCreate => match authority {
                PreparedAuthority::WorkspaceCreate(mut provider) => {
                    let id = request.request_id().clone();
                    let completion = self.execute_workspace_create_with(request, &mut provider)?;
                    if completion.verification.succeeded
                        && let ToolOutput::WorkspaceFileCreated(result) = &completion.output
                    {
                        self.last_create = Some((id, provider, (**result).clone()));
                    }
                    Ok(completion)
                }
                _ => unreachable!("prepared workspace create must retain workspace authority"),
            },
            crate::capability_catalogue::ToolKind::ServicesReadStatus => {
                self.execute_service_status(request)
            }
        }
    }

    fn execute_command(&mut self, request: ToolRequest) -> Result<CompletionOutcome, EngineError> {
        let command = command_for(&request).expect("command request has a fixed command");
        self.audit.append(AuditEvent::ExecutionStarted {
            request_id: request.request_id().as_str().into(),
            program: command.program.display().to_string(),
        });
        let result = match self.executor.execute(&command) {
            Ok(result) => result,
            Err(error) => {
                self.audit.append(AuditEvent::ExecutionFailed {
                    request_id: request.request_id().as_str().into(),
                    error: error.clone(),
                });
                return Err(EngineError::Executor(error));
            }
        };
        self.audit
            .append(AuditEvent::execution_finished(&request, &result));
        let verification = verify_execution(&result);
        self.audit.append(AuditEvent::VerificationFinished {
            request_id: request.request_id().as_str().into(),
            verification: verification.clone(),
        });
        Ok(CompletionOutcome {
            request,
            verification,
            output: ToolOutput::SystemUname,
        })
    }

    fn execute_os_identity(
        &mut self,
        request: ToolRequest,
    ) -> Result<CompletionOutcome, EngineError> {
        self.audit.append(AuditEvent::NativeReadStarted {
            request_id: request.request_id().as_str().into(),
            resource: "os.identity".into(),
        });
        let identity = match self.os_identity.read_os_identity() {
            Ok(identity) => identity,
            Err(error) => {
                self.audit.append(AuditEvent::NativeReadFailed {
                    request_id: request.request_id().as_str().into(),
                    resource: "os.identity".into(),
                    error,
                });
                return Err(EngineError::OsIdentity(error));
            }
        };
        self.audit
            .append(AuditEvent::os_identity_finished(&request, &identity));
        let verification = verify_os_identity(&identity);
        self.audit.append(AuditEvent::VerificationFinished {
            request_id: request.request_id().as_str().into(),
            verification: verification.clone(),
        });
        Ok(CompletionOutcome {
            request,
            verification,
            output: ToolOutput::OsIdentity(Box::new(identity)),
        })
    }

    fn execute_uptime(&mut self, request: ToolRequest) -> Result<CompletionOutcome, EngineError> {
        self.audit.append(AuditEvent::NativeReadStarted {
            request_id: request.request_id().as_str().into(),
            resource: "uptime".into(),
        });
        let uptime = match self.uptime.read_uptime() {
            Ok(uptime) => uptime,
            Err(error) => {
                self.audit.append(AuditEvent::UptimeReadFailed {
                    request_id: request.request_id().as_str().into(),
                    resource: "uptime".into(),
                    error,
                });
                return Err(EngineError::Uptime(error));
            }
        };
        self.audit
            .append(AuditEvent::uptime_finished(&request, &uptime));
        let verification = verify_uptime(&uptime);
        self.audit.append(AuditEvent::VerificationFinished {
            request_id: request.request_id().as_str().into(),
            verification: verification.clone(),
        });
        Ok(CompletionOutcome {
            request,
            verification,
            output: ToolOutput::Uptime(uptime),
        })
    }

    fn execute_memory_summary(
        &mut self,
        request: ToolRequest,
    ) -> Result<CompletionOutcome, EngineError> {
        self.audit.append(AuditEvent::NativeReadStarted {
            request_id: request.request_id().as_str().into(),
            resource: "memory.summary".into(),
        });
        let summary = match self.memory_summary.read_memory_summary() {
            Ok(summary) => summary,
            Err(error) => {
                self.audit.append(AuditEvent::MemorySummaryReadFailed {
                    request_id: request.request_id().as_str().into(),
                    resource: "memory.summary".into(),
                    error,
                });
                return Err(EngineError::MemorySummary(error));
            }
        };
        self.audit
            .append(AuditEvent::memory_summary_finished(&request, &summary));
        let verification = verify_memory_summary(&summary);
        self.audit.append(AuditEvent::VerificationFinished {
            request_id: request.request_id().as_str().into(),
            verification: verification.clone(),
        });
        Ok(CompletionOutcome {
            request,
            verification,
            output: ToolOutput::MemorySummary(summary),
        })
    }

    fn execute_storage_summary(
        &mut self,
        request: ToolRequest,
    ) -> Result<CompletionOutcome, EngineError> {
        self.audit.append(AuditEvent::NativeReadStarted {
            request_id: request.request_id().as_str().into(),
            resource: "storage.summary:/".into(),
        });
        let summary = match self.storage_summary.read_storage_summary() {
            Ok(summary) => summary,
            Err(error) => {
                self.audit.append(AuditEvent::StorageSummaryReadFailed {
                    request_id: request.request_id().as_str().into(),
                    resource: "storage.summary:/".into(),
                    error,
                });
                return Err(EngineError::StorageSummary(error));
            }
        };
        self.audit
            .append(AuditEvent::storage_summary_finished(&request, &summary));
        let verification = verify_storage_summary(&summary);
        self.audit.append(AuditEvent::VerificationFinished {
            request_id: request.request_id().as_str().into(),
            verification: verification.clone(),
        });
        Ok(CompletionOutcome {
            request,
            verification,
            output: ToolOutput::StorageSummary(summary),
        })
    }

    fn execute_battery_summary(
        &mut self,
        request: ToolRequest,
        now_ms: u64,
    ) -> Result<CompletionOutcome, EngineError> {
        let resource = crate::ContextSource::SystemBatterySummary;
        self.audit.append(AuditEvent::NativeReadStarted {
            request_id: request.request_id().as_str().into(),
            resource: resource.as_str().into(),
        });
        let observation = match self.battery_summary.read_battery_summary() {
            Ok(observation) => observation,
            Err(error) => {
                self.audit.append(AuditEvent::BatterySummaryReadFailed {
                    request_id: request.request_id().as_str().into(),
                    resource,
                    error,
                });
                return Err(EngineError::BatterySummary(error));
            }
        };
        self.audit
            .append(AuditEvent::battery_summary_finished(&request, &observation));
        let verification = verify_battery_summary(&observation, now_ms);
        self.audit.append(AuditEvent::VerificationFinished {
            request_id: request.request_id().as_str().into(),
            verification: verification.clone(),
        });
        Ok(CompletionOutcome {
            request,
            verification,
            output: ToolOutput::BatterySummary(observation),
        })
    }

    fn execute_network_connectivity(
        &mut self,
        request: ToolRequest,
        now_ms: u64,
    ) -> Result<CompletionOutcome, EngineError> {
        let resource = crate::ContextSource::SystemNetworkConnectivity;
        self.audit.append(AuditEvent::NativeReadStarted {
            request_id: request.request_id().as_str().into(),
            resource: resource.as_str().into(),
        });
        let observation = match self.network_connectivity.read_network_connectivity() {
            Ok(observation) => observation,
            Err(error) => {
                self.audit
                    .append(AuditEvent::NetworkConnectivityReadFailed {
                        request_id: request.request_id().as_str().into(),
                        resource,
                        error,
                    });
                return Err(EngineError::NetworkConnectivity(error));
            }
        };
        self.audit.append(AuditEvent::network_connectivity_finished(
            &request,
            &observation,
        ));
        let verification = verify_network_connectivity(&observation, now_ms);
        self.audit.append(AuditEvent::VerificationFinished {
            request_id: request.request_id().as_str().into(),
            verification: verification.clone(),
        });
        Ok(CompletionOutcome {
            request,
            verification,
            output: ToolOutput::NetworkConnectivity(observation),
        })
    }

    fn execute_process_self(
        &mut self,
        request: ToolRequest,
    ) -> Result<CompletionOutcome, EngineError> {
        self.audit.append(AuditEvent::NativeReadStarted {
            request_id: request.request_id().as_str().into(),
            resource: "process.self".into(),
        });
        let identity = match self.process_self.read_process_self() {
            Ok(identity) => identity,
            Err(error) => {
                self.audit.append(AuditEvent::ProcessSelfReadFailed {
                    request_id: request.request_id().as_str().into(),
                    resource: "process.self".into(),
                    error,
                });
                return Err(EngineError::ProcessSelf(error));
            }
        };
        self.audit
            .append(AuditEvent::process_self_finished(&request, &identity));
        let verification = verify_process_self(&identity);
        self.audit.append(AuditEvent::VerificationFinished {
            request_id: request.request_id().as_str().into(),
            verification: verification.clone(),
        });
        Ok(CompletionOutcome {
            request,
            verification,
            output: ToolOutput::ProcessSelf(identity),
        })
    }

    fn execute_process_list(
        &mut self,
        request: ToolRequest,
    ) -> Result<CompletionOutcome, EngineError> {
        self.audit.append(AuditEvent::NativeReadStarted {
            request_id: request.request_id().as_str().into(),
            resource: "process.list:same-effective-user".into(),
        });
        let list = match self.process_list.read_process_list() {
            Ok(list) => list,
            Err(error) => {
                self.audit.append(AuditEvent::ProcessListReadFailed {
                    request_id: request.request_id().as_str().into(),
                    resource: "process.list:same-effective-user".into(),
                    error,
                });
                return Err(EngineError::ProcessList(error));
            }
        };
        self.audit
            .append(AuditEvent::process_list_finished(&request, &list));
        let verification = verify_process_list(&list);
        self.audit.append(AuditEvent::VerificationFinished {
            request_id: request.request_id().as_str().into(),
            verification: verification.clone(),
        });
        Ok(CompletionOutcome {
            request,
            verification,
            output: ToolOutput::ProcessList(list),
        })
    }

    fn execute_file_content_with<R: FileContentProvider>(
        &mut self,
        request: ToolRequest,
        provider: &mut R,
    ) -> Result<CompletionOutcome, EngineError> {
        let selection = match &request {
            ToolRequest::FilesReadContent { selection, .. } => selection.clone(),
            _ => unreachable!("file content execution requires a file request"),
        };
        let path_sha256 = crate::audit::digest_bytes(selection.absolute_path.as_bytes());
        self.audit.append(AuditEvent::NativeReadStarted {
            request_id: request.request_id().as_str().into(),
            resource: format!("file.content:sha256:{path_sha256}"),
        });
        let result = match provider.read_selected_file(&selection) {
            Ok(result) => result,
            Err(error) => {
                self.audit.append(AuditEvent::FileContentReadFailed {
                    request_id: request.request_id().as_str().into(),
                    path_sha256,
                    error,
                });
                return Err(EngineError::FileContent(error));
            }
        };
        self.audit
            .append(AuditEvent::file_content_finished(&request, &result));
        let verification = verify_file_content(&result);
        self.audit.append(AuditEvent::VerificationFinished {
            request_id: request.request_id().as_str().into(),
            verification: verification.clone(),
        });
        Ok(CompletionOutcome {
            request,
            verification,
            output: ToolOutput::FileContent(Box::new(result)),
        })
    }

    fn execute_workspace_create_with<C: WorkspaceCreateProvider>(
        &mut self,
        request: ToolRequest,
        provider: &mut C,
    ) -> Result<CompletionOutcome, EngineError> {
        let selection = match &request {
            ToolRequest::FilesWriteCreate { selection, .. } => selection.clone(),
            _ => unreachable!("workspace creation requires a create request"),
        };
        self.audit
            .append(AuditEvent::workspace_create_started(&request, &selection));
        let result = match provider.create_selected_file(&selection) {
            Ok(result) => result,
            Err(error) => {
                self.audit.append(AuditEvent::WorkspaceCreateFailed {
                    request_id: request.request_id().as_str().into(),
                    workspace_sha256: crate::audit::digest_bytes(
                        selection.workspace_root.as_bytes(),
                    ),
                    destination_sha256: crate::audit::digest_bytes(
                        selection.relative_destination.as_bytes(),
                    ),
                    error,
                });
                return Err(EngineError::WorkspaceCreate(error));
            }
        };
        self.audit
            .append(AuditEvent::workspace_create_finished(&request, &result));
        let verification = verify_workspace_file_created(&result, &selection);
        self.audit.append(AuditEvent::VerificationFinished {
            request_id: request.request_id().as_str().into(),
            verification: verification.clone(),
        });
        Ok(CompletionOutcome {
            request,
            verification,
            output: ToolOutput::WorkspaceFileCreated(Box::new(result)),
        })
    }

    fn execute_service_status(
        &mut self,
        request: ToolRequest,
    ) -> Result<CompletionOutcome, EngineError> {
        let unit = match &request {
            ToolRequest::ServicesReadStatus { selection, .. } => selection.unit.clone(),
            _ => unreachable!("service status requires an exact service request"),
        };
        let unit_sha256 = crate::audit::digest_bytes(unit.as_bytes());
        self.audit.append(AuditEvent::NativeReadStarted {
            request_id: request.request_id().as_str().into(),
            resource: format!("service.status:sha256:{unit_sha256}"),
        });
        let result = match self.service_status.read_status(&unit) {
            Ok(result) => result,
            Err(error) => {
                self.audit.append(AuditEvent::ServiceStatusReadFailed {
                    request_id: request.request_id().as_str().into(),
                    requested_unit_sha256: unit_sha256,
                    error,
                });
                return Err(EngineError::ServiceStatus(error));
            }
        };
        self.audit
            .append(AuditEvent::service_status_finished(&request, &result));
        let verification = verify_service_status(&result, &unit);
        self.audit.append(AuditEvent::VerificationFinished {
            request_id: request.request_id().as_str().into(),
            verification: verification.clone(),
        });
        Ok(CompletionOutcome {
            request,
            verification,
            output: ToolOutput::ServiceStatus(Box::new(result)),
        })
    }
}

fn effective_policy_decision(
    origin: crate::RequestOrigin,
    configured: PolicyDecision,
    tier: crate::capability_catalogue::ApprovalTier,
) -> PolicyDecision {
    if origin == crate::RequestOrigin::ModelProposed
        && tier == crate::capability_catalogue::ApprovalTier::Read
        && configured != PolicyDecision::Deny
    {
        return PolicyDecision::Allow;
    }
    if matches!(
        origin,
        crate::RequestOrigin::ModelProposed | crate::RequestOrigin::UserPromptResolved
    ) && configured == PolicyDecision::Allow
    {
        PolicyDecision::Ask
    } else {
        configured
    }
}

impl<
    E: Executor,
    O: OsIdentityProvider,
    U: UptimeProvider,
    M: MemorySummaryProvider,
    S: StorageSummaryProvider,
    P: ProcessSelfProvider,
    L: ProcessListProvider,
    V: ServiceStatusProvider,
    B: BatterySummaryProvider,
> crate::orchestration::TypedRequestEngine for BlossomEngine<E, O, U, M, S, P, L, V, B>
{
    fn record_orchestration(&mut self, event: AuditEvent) {
        self.audit.append(event);
    }

    fn begin_typed(
        &mut self,
        request: ToolRequest,
        now_ms: u64,
    ) -> Result<BeginOutcome, EngineError> {
        let request_id = request.request_id().clone();
        let tool = request.tool_name().to_owned();
        match request {
            ToolRequest::SystemUname { .. }
            | ToolRequest::SystemOsIdentity { .. }
            | ToolRequest::SystemUptime { .. }
            | ToolRequest::SystemMemorySummary { .. }
            | ToolRequest::SystemStorageSummary { .. }
            | ToolRequest::SystemBatterySummary { .. }
            | ToolRequest::SystemNetworkConnectivity { .. }
            | ToolRequest::ProcessSelf { .. }
            | ToolRequest::ProcessList { .. } => {}
            ToolRequest::ServicesReadStatus { selection, .. } => {
                return self.begin_wire(
                    ToolRequestWire::ServiceStatus {
                        request_id,
                        unit: selection.unit,
                    },
                    SessionContext {
                        workspace_root: "/",
                        origin: crate::RequestOrigin::InternalFixed,
                    },
                    None,
                    now_ms,
                );
            }
            ToolRequest::FilesReadContent { .. } | ToolRequest::FilesWriteCreate { .. } => {
                return Err(EngineError::Resolve(ResolveError::UnsupportedOrigin));
            }
        }
        self.begin_wire(
            ToolRequestWire::Fixed { request_id, tool },
            SessionContext {
                workspace_root: "/",
                origin: crate::RequestOrigin::InternalFixed,
            },
            None,
            now_ms,
        )
    }

    fn approve_typed(
        &mut self,
        token: ApprovalToken,
        preview_sha256: &str,
        now_ms: u64,
    ) -> Result<CompletionOutcome, EngineError> {
        self.approve(token, preview_sha256, now_ms)
    }

    fn deny_typed(
        &mut self,
        token: ApprovalToken,
        preview_sha256: &str,
        now_ms: u64,
    ) -> Result<(), EngineError> {
        self.deny_approval(token, preview_sha256, now_ms)
    }

    fn cancel_typed(
        &mut self,
        token: ApprovalToken,
        preview_sha256: &str,
        now_ms: u64,
    ) -> Result<(), EngineError> {
        self.cancel_approval(token, preview_sha256, now_ms)
    }
}

pub fn command_for(request: &ToolRequest) -> Option<CommandSpec> {
    match request {
        ToolRequest::SystemUname { .. } => Some(CommandSpec::system_uname()),
        ToolRequest::SystemOsIdentity { .. } => None,
        ToolRequest::SystemUptime { .. } => None,
        ToolRequest::SystemMemorySummary { .. } => None,
        ToolRequest::SystemStorageSummary { .. } => None,
        ToolRequest::SystemBatterySummary { .. } => None,
        ToolRequest::SystemNetworkConnectivity { .. } => None,
        ToolRequest::ProcessSelf { .. } => None,
        ToolRequest::ProcessList { .. } => None,
        ToolRequest::FilesReadContent { .. } => None,
        ToolRequest::FilesWriteCreate { .. } => None,
        ToolRequest::ServicesReadStatus { .. } => None,
    }
}

pub fn request_preview_sha256(request: &ToolRequest) -> String {
    let encoded = serde_json::to_vec(request).expect("typed requests serialize deterministically");
    crate::audit::digest_bytes(&encoded)
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum BeginOutcome {
    Denied,
    ApprovalRequired {
        request: ToolRequest,
        token: ApprovalToken,
        preview_sha256: String,
    },
    Completed(CompletionOutcome),
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct CompletionOutcome {
    pub request: ToolRequest,
    pub verification: Verification,
    pub output: ToolOutput,
}

#[derive(Clone, Debug, PartialEq, Eq, serde::Serialize)]
pub enum ToolOutput {
    SystemUname,
    OsIdentity(Box<OsIdentity>),
    Uptime(SystemUptime),
    MemorySummary(MemorySummary),
    StorageSummary(StorageSummary),
    BatterySummary(BatteryObservation),
    NetworkConnectivity(NetworkConnectivityObservation),
    ProcessSelf(ProcessSelf),
    ProcessList(ProcessList),
    FileContent(Box<FileContent>),
    WorkspaceFileCreated(Box<WorkspaceFileCreated>),
    ServiceStatus(Box<ServiceStatus>),
}

#[derive(Debug)]
pub enum EngineError {
    InvalidRequest(RequestError),
    Approval(ApprovalError),
    Capacity(CapacityError),
    Resolve(ResolveError),
    Executor(ExecutorError),
    OsIdentity(OsIdentityError),
    Uptime(UptimeError),
    MemorySummary(MemorySummaryError),
    StorageSummary(StorageSummaryError),
    BatterySummary(BatteryReadError),
    NetworkConnectivity(NetworkConnectivityReadError),
    ProcessSelf(ProcessSelfError),
    ProcessList(ProcessListError),
    FileContent(FileReadError),
    WorkspaceCreate(WorkspaceCreateError),
    ServiceStatus(ServiceStatusError),
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::executor::ExecutionResult;
    use crate::policy::{Capability, PolicyRule};
    use std::collections::VecDeque;

    const REQUEST: &str = r#"{"request_id":"req-1","tool":"system.uname","arguments":{}}"#;

    #[test]
    fn model_origin_can_never_inherit_automatic_allow() {
        assert_eq!(
            effective_policy_decision(
                crate::RequestOrigin::ModelProposed,
                PolicyDecision::Allow,
                crate::capability_catalogue::ApprovalTier::Reversible
            ),
            PolicyDecision::Ask
        );
        assert_eq!(
            effective_policy_decision(
                crate::RequestOrigin::UserCli,
                PolicyDecision::Allow,
                crate::capability_catalogue::ApprovalTier::Reversible
            ),
            PolicyDecision::Allow
        );
    }

    #[derive(Debug)]
    struct ScriptedExecutor {
        outcomes: VecDeque<Result<ExecutionResult, ExecutorError>>,
        calls: Vec<CommandSpec>,
    }

    impl ScriptedExecutor {
        fn successful() -> Self {
            Self {
                outcomes: VecDeque::from([Ok(ExecutionResult {
                    exit_code: Some(0),
                    stdout: b"Linux\n".to_vec(),
                    stderr: Vec::new(),
                    timed_out: false,
                    output_truncated: false,
                })]),
                calls: Vec::new(),
            }
        }
    }

    impl Executor for ScriptedExecutor {
        fn execute(&mut self, command: &CommandSpec) -> Result<ExecutionResult, ExecutorError> {
            self.calls.push(command.clone());
            self.outcomes
                .pop_front()
                .unwrap_or(Err(ExecutorError::Failed))
        }
    }

    #[cfg(all(target_os = "linux", target_env = "gnu"))]
    #[test]
    fn model_workspace_proposal_resolves_previews_approves_creates_verifies_and_audits() {
        use crate::prepared_request::RequestOrigin;
        use crate::verification::VerificationReason;
        use std::fs;

        let workspace =
            std::env::temp_dir().join(format!("blossom-model-create-e2e-{}", std::process::id()));
        let _ = fs::remove_dir_all(&workspace);
        fs::create_dir(&workspace).unwrap();
        let destination = workspace.join("model-note.txt");
        let content = "qualification content must never enter the audit";
        let content_sha256 = crate::audit::digest_bytes(content.as_bytes());
        let preview = format!(
            "Create model-note.txt in the configured workspace\nContent: {content}\nSHA-256: {content_sha256}"
        );
        let preview_sha256 = crate::audit::digest_bytes(preview.as_bytes());
        let executor = ScriptedExecutor::successful();
        let mut engine = BlossomEngine::new(
            PolicyEngine::new(vec![PolicyRule {
                capability: Capability::FilesWriteCreate,
                decision: PolicyDecision::Allow,
            }]),
            PreparedApprovalStore::new(30_000),
            executor,
        );

        let catalogue = crate::TurnIntentCatalogue::from_code_owned_eligible([
            crate::ModelIntentKind::FilesWriteCreate,
        ])
        .unwrap();
        let fixture_completion = serde_json::json!({
            "kind": "tool_intents",
            "intents": [{
                "name": "files.write:create",
                "arguments": {"name": "model-note.txt", "content": content}
            }]
        });
        let intent = match crate::validate_provider_completion(
            fixture_completion.to_string().as_bytes(),
            &catalogue,
        )
        .unwrap()
        {
            crate::NormalizedCompletion::ToolIntents { intents } => {
                intents.into_iter().next().unwrap()
            }
            _ => panic!("fixture must propose a tool intent"),
        };
        let wire = ToolRequestWire::from_model_intent(
            crate::RequestId::parse("model-create-e2e".into()).unwrap(),
            &intent,
        )
        .unwrap();
        let begin = engine
            .begin_wire(
                wire,
                SessionContext {
                    workspace_root: workspace.to_str().unwrap(),
                    origin: RequestOrigin::ModelProposed,
                },
                Some(preview_sha256.clone()),
                1,
            )
            .unwrap();
        assert!(!destination.exists());
        assert!(engine.executor.calls.is_empty());
        let (token, bound_preview) = match begin {
            BeginOutcome::ApprovalRequired {
                token,
                preview_sha256,
                ..
            } => (token, preview_sha256),
            other => panic!("expected approval, got {other:?}"),
        };
        assert_eq!(bound_preview, preview_sha256);
        assert!(engine.audit().records().iter().any(|record| matches!(
            &record.event,
            AuditEvent::PolicyEvaluated {
                decision: PolicyDecision::Ask,
                ..
            }
        )));

        let completion = engine.approve(token, &bound_preview, 2).unwrap();
        assert_eq!(
            completion.verification.reason,
            VerificationReason::ValidWorkspaceFileCreated
        );
        assert!(completion.verification.succeeded);
        assert_eq!(fs::read_to_string(&destination).unwrap(), content);
        assert_eq!(
            crate::audit::digest_bytes(&fs::read(&destination).unwrap()),
            content_sha256
        );
        assert!(engine.executor.calls.is_empty());
        assert!(engine.audit().verify_chain());

        let audit_json = serde_json::to_string(engine.audit().records()).unwrap();
        assert!(audit_json.contains("model_proposed"));
        assert!(audit_json.contains(&content_sha256));
        assert!(!audit_json.contains(content));
        let _ = fs::remove_dir_all(workspace);
    }

    #[derive(Debug)]
    struct ScriptedOsIdentity {
        result: Option<Result<OsIdentity, OsIdentityError>>,
        calls: usize,
    }

    impl OsIdentityProvider for ScriptedOsIdentity {
        fn read_os_identity(&mut self) -> Result<OsIdentity, OsIdentityError> {
            self.calls += 1;
            self.result
                .take()
                .unwrap_or(Err(OsIdentityError::ReadFailed))
        }
    }

    #[derive(Debug)]
    struct ScriptedUptime {
        result: Option<Result<SystemUptime, UptimeError>>,
        calls: usize,
    }

    impl UptimeProvider for ScriptedUptime {
        fn read_uptime(&mut self) -> Result<SystemUptime, UptimeError> {
            self.calls += 1;
            self.result.take().unwrap_or(Err(UptimeError::ReadFailed))
        }
    }

    #[derive(Debug)]
    struct ScriptedMemorySummary {
        result: Option<Result<MemorySummary, MemorySummaryError>>,
        calls: usize,
    }

    impl MemorySummaryProvider for ScriptedMemorySummary {
        fn read_memory_summary(&mut self) -> Result<MemorySummary, MemorySummaryError> {
            self.calls += 1;
            self.result
                .take()
                .unwrap_or(Err(MemorySummaryError::ReadFailed))
        }
    }

    #[derive(Debug)]
    struct ScriptedStorageSummary {
        result: Option<Result<StorageSummary, StorageSummaryError>>,
        calls: usize,
    }

    #[derive(Debug)]
    struct ScriptedBatterySummary {
        result: Option<Result<BatteryObservation, BatteryReadError>>,
        calls: usize,
    }

    impl BatterySummaryProvider for ScriptedBatterySummary {
        fn read_battery_summary(&mut self) -> Result<BatteryObservation, BatteryReadError> {
            self.calls += 1;
            self.result
                .take()
                .unwrap_or(Err(BatteryReadError::ConnectionFailed))
        }
    }

    fn battery_observation(observed_at_unix_ms: u64) -> BatteryObservation {
        crate::ContextObservation::new(
            crate::ContextSource::SystemBatterySummary,
            observed_at_unix_ms,
            crate::ContextValue::Present(crate::BatterySummary {
                percentage: 73,
                state: crate::BatteryState::Discharging,
            }),
        )
    }

    struct ScriptedNetworkConnectivity {
        result: Option<Result<NetworkConnectivityObservation, NetworkConnectivityReadError>>,
    }

    impl NetworkConnectivityProvider for ScriptedNetworkConnectivity {
        fn read_network_connectivity(
            &mut self,
        ) -> Result<NetworkConnectivityObservation, NetworkConnectivityReadError> {
            self.result
                .take()
                .unwrap_or(Err(NetworkConnectivityReadError::ConnectionFailed))
        }
    }

    fn network_observation(observed_at_unix_ms: u64) -> NetworkConnectivityObservation {
        crate::ContextObservation::new(
            crate::ContextSource::SystemNetworkConnectivity,
            observed_at_unix_ms,
            crate::ContextValue::Present(crate::NetworkConnectivity::Online),
        )
    }

    impl StorageSummaryProvider for ScriptedStorageSummary {
        fn read_storage_summary(&mut self) -> Result<StorageSummary, StorageSummaryError> {
            self.calls += 1;
            self.result
                .take()
                .unwrap_or(Err(StorageSummaryError::StatFailed))
        }
    }

    #[derive(Debug)]
    struct ScriptedProcessSelf {
        result: Option<Result<ProcessSelf, ProcessSelfError>>,
        calls: usize,
    }

    impl ProcessSelfProvider for ScriptedProcessSelf {
        fn read_process_self(&mut self) -> Result<ProcessSelf, ProcessSelfError> {
            self.calls += 1;
            self.result
                .take()
                .unwrap_or(Err(ProcessSelfError::InvalidProcessId))
        }
    }

    fn process_self() -> ProcessSelf {
        ProcessSelf {
            source: crate::process_self::ProcessSelfSource::NativeProcessIdentity,
            process_id: 42,
            parent_process_id: 7,
            effective_user_id: 1000,
            effective_group_id: 1000,
        }
    }

    fn storage_summary() -> StorageSummary {
        StorageSummary {
            source: crate::storage_summary::StorageSummarySource::RootStatvfs,
            resource_path: "/".into(),
            total_bytes: 100,
            available_bytes: 25,
        }
    }

    fn memory_summary() -> MemorySummary {
        MemorySummary {
            total_bytes: 16 * 1024,
            available_bytes: 8 * 1024,
            swap_total_bytes: 4 * 1024,
            swap_free_bytes: 2 * 1024,
            source_path: "/proc/meminfo".into(),
            source_sha256: "c".repeat(64),
            source_bytes: 128,
        }
    }

    fn uptime() -> SystemUptime {
        SystemUptime {
            seconds: 42,
            nanoseconds: 250_000_000,
            source_path: "/proc/uptime".into(),
            source_sha256: "b".repeat(64),
            source_bytes: 16,
        }
    }

    fn os_identity() -> OsIdentity {
        OsIdentity {
            source: crate::os_identity::OsReleaseSource::EtcOsRelease,
            source_path: "/etc/os-release".into(),
            source_sha256: "a".repeat(64),
            source_bytes: 8,
            id: Some("arch".into()),
            name: Some("Arch Linux".into()),
            pretty_name: Some("Arch Linux".into()),
            version_id: None,
            version_codename: None,
            build_id: Some("rolling".into()),
            variant_id: None,
        }
    }

    fn engine(
        decision: PolicyDecision,
        executor: ScriptedExecutor,
    ) -> BlossomEngine<ScriptedExecutor> {
        BlossomEngine::new(
            PolicyEngine::new(vec![PolicyRule {
                capability: Capability::SystemReadKernelIdentity,
                decision,
            }]),
            PreparedApprovalStore::new(100),
            executor,
        )
    }

    #[test]
    fn completes_ask_approve_execute_verify_audit_flow() {
        let mut engine = engine(PolicyDecision::Ask, ScriptedExecutor::successful());
        let (request, token) = match engine
            .begin_test_wire(REQUEST, 1_000)
            .expect("begin should work")
        {
            BeginOutcome::ApprovalRequired { request, token, .. } => (request, token),
            outcome => panic!("unexpected begin outcome: {outcome:?}"),
        };
        let completed = engine
            .approve(token, &request_preview_sha256(&request), 1_001)
            .expect("approval should work");
        assert!(completed.verification.succeeded);
        assert!(engine.audit().verify_chain());
        assert_eq!(engine.executor.calls.len(), 1);
        assert_eq!(
            engine.executor.calls[0].program.to_string_lossy(),
            "/usr/bin/uname"
        );
        assert!(!engine.executor.calls[0].network_allowed);
    }

    #[test]
    fn deny_never_calls_executor() {
        let mut engine = engine(PolicyDecision::Deny, ScriptedExecutor::successful());
        assert_eq!(
            engine
                .begin_test_wire(REQUEST, 1_000)
                .expect("begin should work"),
            BeginOutcome::Denied
        );
        assert!(engine.executor.calls.is_empty());
        assert!(engine.audit().verify_chain());
    }

    #[test]
    fn user_denial_consumes_approval_without_execution() {
        let mut engine = engine(PolicyDecision::Ask, ScriptedExecutor::successful());
        let (request, token) = match engine
            .begin_test_wire(REQUEST, 1_000)
            .expect("begin should work")
        {
            BeginOutcome::ApprovalRequired { request, token, .. } => (request, token),
            outcome => panic!("unexpected begin outcome: {outcome:?}"),
        };
        engine
            .deny_approval(token, &request_preview_sha256(&request), 1_001)
            .expect("denial should consume approval");
        assert!(engine.executor.calls.is_empty());
        assert!(matches!(
            engine.approve(token, &request_preview_sha256(&request), 1_002),
            Err(EngineError::Approval(ApprovalError::Replay))
        ));
        assert!(engine.audit().verify_chain());
    }

    #[test]
    fn cancellation_consumes_approval_without_execution() {
        let mut engine = engine(PolicyDecision::Ask, ScriptedExecutor::successful());
        let (request, token) = match engine
            .begin_test_wire(REQUEST, 1_000)
            .expect("begin should work")
        {
            BeginOutcome::ApprovalRequired { request, token, .. } => (request, token),
            outcome => panic!("unexpected begin outcome: {outcome:?}"),
        };
        engine
            .cancel_approval(token, &request_preview_sha256(&request), 1_001)
            .expect("cancellation should consume approval");
        assert!(engine.executor.calls.is_empty());
        assert!(matches!(
            engine.approve(token, &request_preview_sha256(&request), 1_002),
            Err(EngineError::Approval(ApprovalError::Replay))
        ));
        assert!(matches!(
            engine.audit().records()[3].event,
            AuditEvent::ApprovalCancelled { .. }
        ));
    }

    #[test]
    fn cancellation_is_recorded_even_after_approval_expires() {
        let mut engine = engine(PolicyDecision::Ask, ScriptedExecutor::successful());
        let (request, token) = match engine
            .begin_test_wire(REQUEST, 1_000)
            .expect("begin should work")
        {
            BeginOutcome::ApprovalRequired { request, token, .. } => (request, token),
            outcome => panic!("unexpected begin outcome: {outcome:?}"),
        };
        engine
            .cancel_approval(token, &request_preview_sha256(&request), 1_101)
            .expect("cancellation should remain auditable after expiry");
        assert!(engine.executor.calls.is_empty());
        assert!(matches!(
            engine.audit().records().last().map(|record| &record.event),
            Some(AuditEvent::ApprovalCancelled { .. })
        ));
    }

    #[test]
    fn explicit_allow_executes_without_approval() {
        let mut engine = engine(PolicyDecision::Allow, ScriptedExecutor::successful());
        let outcome = engine
            .begin_test_wire(REQUEST, 1_000)
            .expect("begin should work");
        assert!(matches!(outcome, BeginOutcome::Completed(_)));
        assert_eq!(engine.executor.calls.len(), 1);
    }

    #[test]
    fn os_identity_allow_uses_native_provider_not_executor() {
        let policy = PolicyEngine::new(vec![PolicyRule {
            capability: Capability::SystemReadOsIdentity,
            decision: PolicyDecision::Allow,
        }]);
        let provider = ScriptedOsIdentity {
            result: Some(Ok(os_identity())),
            calls: 0,
        };
        let mut engine = BlossomEngine::with_os_identity(
            policy,
            PreparedApprovalStore::new(100),
            ScriptedExecutor::successful(),
            provider,
        );
        let outcome = engine
            .begin_test_wire(
                r#"{"request_id":"req-os","tool":"system.os.identity","arguments":{}}"#,
                1_000,
            )
            .expect("native read should complete");
        let completed = match outcome {
            BeginOutcome::Completed(completed) => completed,
            other => panic!("unexpected outcome: {other:?}"),
        };
        assert!(completed.verification.succeeded);
        assert!(matches!(completed.output, ToolOutput::OsIdentity(_)));
        assert!(engine.executor.calls.is_empty());
        assert_eq!(engine.os_identity.calls, 1);
        assert!(engine.audit().verify_chain());
        assert!(
            engine
                .audit()
                .records()
                .iter()
                .any(|record| matches!(record.event, AuditEvent::OsIdentityReadFinished { .. }))
        );
    }

    #[test]
    fn os_identity_failure_is_audited_without_executor_fallback() {
        let policy = PolicyEngine::new(vec![PolicyRule {
            capability: Capability::SystemReadOsIdentity,
            decision: PolicyDecision::Allow,
        }]);
        let provider = ScriptedOsIdentity {
            result: Some(Err(OsIdentityError::Missing)),
            calls: 0,
        };
        let mut engine = BlossomEngine::with_os_identity(
            policy,
            PreparedApprovalStore::new(100),
            ScriptedExecutor::successful(),
            provider,
        );
        assert!(matches!(
            engine.begin_test_wire(
                r#"{"request_id":"req-os","tool":"system.os.identity","arguments":{}}"#,
                1_000,
            ),
            Err(EngineError::OsIdentity(OsIdentityError::Missing))
        ));
        assert!(engine.executor.calls.is_empty());
        assert!(matches!(
            engine.audit().records().last().map(|record| &record.event),
            Some(AuditEvent::NativeReadFailed { .. })
        ));
    }

    #[test]
    fn uptime_allow_uses_native_provider_not_executor() {
        let policy = PolicyEngine::new(vec![PolicyRule {
            capability: Capability::SystemReadUptime,
            decision: PolicyDecision::Allow,
        }]);
        let provider = ScriptedUptime {
            result: Some(Ok(uptime())),
            calls: 0,
        };
        let mut engine = BlossomEngine::with_uptime(
            policy,
            PreparedApprovalStore::new(100),
            ScriptedExecutor::successful(),
            provider,
        );
        let outcome = engine
            .begin_test_wire(
                r#"{"request_id":"req-up","tool":"system.uptime","arguments":{}}"#,
                1_000,
            )
            .expect("native read should complete");
        let completed = match outcome {
            BeginOutcome::Completed(completed) => completed,
            other => panic!("unexpected outcome: {other:?}"),
        };
        assert!(completed.verification.succeeded);
        assert!(matches!(completed.output, ToolOutput::Uptime(_)));
        assert!(engine.executor.calls.is_empty());
        assert_eq!(engine.uptime.calls, 1);
        assert!(engine.audit().verify_chain());
        assert!(
            engine
                .audit()
                .records()
                .iter()
                .any(|record| matches!(record.event, AuditEvent::UptimeReadFinished { .. }))
        );
    }

    #[test]
    fn uptime_failure_is_audited_without_executor_fallback() {
        let policy = PolicyEngine::new(vec![PolicyRule {
            capability: Capability::SystemReadUptime,
            decision: PolicyDecision::Allow,
        }]);
        let provider = ScriptedUptime {
            result: Some(Err(UptimeError::Missing)),
            calls: 0,
        };
        let mut engine = BlossomEngine::with_uptime(
            policy,
            PreparedApprovalStore::new(100),
            ScriptedExecutor::successful(),
            provider,
        );
        assert!(matches!(
            engine.begin_test_wire(
                r#"{"request_id":"req-up","tool":"system.uptime","arguments":{}}"#,
                1_000,
            ),
            Err(EngineError::Uptime(UptimeError::Missing))
        ));
        assert!(engine.executor.calls.is_empty());
        assert!(matches!(
            engine.audit().records().last().map(|record| &record.event),
            Some(AuditEvent::UptimeReadFailed { .. })
        ));
    }

    #[test]
    fn memory_summary_allow_uses_native_provider_not_executor() {
        let policy = PolicyEngine::new(vec![PolicyRule {
            capability: Capability::SystemReadMemorySummary,
            decision: PolicyDecision::Allow,
        }]);
        let provider = ScriptedMemorySummary {
            result: Some(Ok(memory_summary())),
            calls: 0,
        };
        let mut engine = BlossomEngine::with_memory_summary(
            policy,
            PreparedApprovalStore::new(100),
            ScriptedExecutor::successful(),
            provider,
        );
        let outcome = engine
            .begin_test_wire(
                r#"{"request_id":"req-memory","tool":"system.memory.summary","arguments":{}}"#,
                1_000,
            )
            .expect("native read should complete");
        let completed = match outcome {
            BeginOutcome::Completed(completed) => completed,
            other => panic!("unexpected outcome: {other:?}"),
        };
        assert!(completed.verification.succeeded);
        assert!(matches!(completed.output, ToolOutput::MemorySummary(_)));
        assert!(engine.executor.calls.is_empty());
        assert_eq!(engine.memory_summary.calls, 1);
        assert!(engine.audit().verify_chain());
        assert!(
            engine
                .audit()
                .records()
                .iter()
                .any(|record| matches!(record.event, AuditEvent::MemorySummaryReadFinished { .. }))
        );
    }

    #[test]
    fn memory_summary_failure_is_audited_without_executor_fallback() {
        let policy = PolicyEngine::new(vec![PolicyRule {
            capability: Capability::SystemReadMemorySummary,
            decision: PolicyDecision::Allow,
        }]);
        let provider = ScriptedMemorySummary {
            result: Some(Err(MemorySummaryError::Missing)),
            calls: 0,
        };
        let mut engine = BlossomEngine::with_memory_summary(
            policy,
            PreparedApprovalStore::new(100),
            ScriptedExecutor::successful(),
            provider,
        );
        assert!(matches!(
            engine.begin_test_wire(
                r#"{"request_id":"req-memory","tool":"system.memory.summary","arguments":{}}"#,
                1_000,
            ),
            Err(EngineError::MemorySummary(MemorySummaryError::Missing))
        ));
        assert!(engine.executor.calls.is_empty());
        assert!(matches!(
            engine.audit().records().last().map(|record| &record.event),
            Some(AuditEvent::MemorySummaryReadFailed { .. })
        ));
    }

    #[test]
    fn storage_summary_allow_uses_native_provider_not_executor() {
        let policy = PolicyEngine::new(vec![PolicyRule {
            capability: Capability::SystemReadStorageSummary,
            decision: PolicyDecision::Allow,
        }]);
        let provider = ScriptedStorageSummary {
            result: Some(Ok(storage_summary())),
            calls: 0,
        };
        let mut engine = BlossomEngine::with_storage_summary(
            policy,
            PreparedApprovalStore::new(100),
            ScriptedExecutor::successful(),
            provider,
        );
        let outcome = engine
            .begin_test_wire(
                r#"{"request_id":"req-storage","tool":"system.storage.summary","arguments":{}}"#,
                1_000,
            )
            .expect("native read should complete");
        let completed = match outcome {
            BeginOutcome::Completed(completed) => completed,
            other => panic!("unexpected outcome: {other:?}"),
        };
        assert!(completed.verification.succeeded);
        assert!(matches!(completed.output, ToolOutput::StorageSummary(_)));
        assert!(engine.executor.calls.is_empty());
        assert_eq!(engine.storage_summary.calls, 1);
        assert!(engine.audit().verify_chain());
        assert!(
            engine.audit().records().iter().any(|record| matches!(
                record.event,
                AuditEvent::StorageSummaryReadFinished { .. }
            ))
        );
    }

    #[test]
    fn storage_summary_failure_is_audited_without_executor_fallback() {
        let policy = PolicyEngine::new(vec![PolicyRule {
            capability: Capability::SystemReadStorageSummary,
            decision: PolicyDecision::Allow,
        }]);
        let provider = ScriptedStorageSummary {
            result: Some(Err(StorageSummaryError::StatFailed)),
            calls: 0,
        };
        let mut engine = BlossomEngine::with_storage_summary(
            policy,
            PreparedApprovalStore::new(100),
            ScriptedExecutor::successful(),
            provider,
        );
        assert!(matches!(
            engine.begin_test_wire(
                r#"{"request_id":"req-storage","tool":"system.storage.summary","arguments":{}}"#,
                1_000,
            ),
            Err(EngineError::StorageSummary(StorageSummaryError::StatFailed))
        ));
        assert!(engine.executor.calls.is_empty());
        assert!(matches!(
            engine.audit().records().last().map(|record| &record.event),
            Some(AuditEvent::StorageSummaryReadFailed { .. })
        ));
    }

    #[test]
    fn battery_summary_uses_policy_native_provider_verification_and_minimal_audit() {
        let policy = PolicyEngine::new(vec![PolicyRule {
            capability: Capability::SystemReadBatterySummary,
            decision: PolicyDecision::Allow,
        }]);
        let provider = ScriptedBatterySummary {
            result: Some(Ok(battery_observation(10_000))),
            calls: 0,
        };
        let mut engine = BlossomEngine::with_battery_summary(
            policy,
            PreparedApprovalStore::new(100),
            ScriptedExecutor::successful(),
            provider,
        );
        let outcome = engine
            .begin_test_wire(
                r#"{"request_id":"req-battery","tool":"system.battery.summary","arguments":{}}"#,
                10_001,
            )
            .expect("native battery read should complete");
        let BeginOutcome::Completed(completed) = outcome else {
            panic!("battery request did not complete");
        };
        assert!(completed.verification.succeeded);
        assert!(matches!(completed.output, ToolOutput::BatterySummary(_)));
        assert!(engine.executor.calls.is_empty());
        assert_eq!(engine.battery_summary.calls, 1);
        assert!(engine.audit().verify_chain());
        let encoded = serde_json::to_string(engine.audit().records()).expect("serializable audit");
        assert!(!encoded.contains("discharging"));
        assert!(!encoded.contains("\"percentage\""));
    }

    #[test]
    fn battery_summary_ask_requires_bound_approval_and_never_uses_executor() {
        let policy = PolicyEngine::new(vec![PolicyRule {
            capability: Capability::SystemReadBatterySummary,
            decision: PolicyDecision::Ask,
        }]);
        let provider = ScriptedBatterySummary {
            result: Some(Ok(battery_observation(10_001))),
            calls: 0,
        };
        let mut engine = BlossomEngine::with_battery_summary(
            policy,
            PreparedApprovalStore::new(100),
            ScriptedExecutor::successful(),
            provider,
        );
        let (request, token) = match engine
            .begin_test_wire(
                r#"{"request_id":"req-battery","tool":"system.battery.summary","arguments":{}}"#,
                10_000,
            )
            .expect("ask should issue approval")
        {
            BeginOutcome::ApprovalRequired { request, token, .. } => (request, token),
            other => panic!("unexpected outcome: {other:?}"),
        };
        assert_eq!(engine.battery_summary.calls, 0);
        let completed = engine
            .approve(token, &request_preview_sha256(&request), 10_001)
            .expect("approval should execute exact request");
        assert!(completed.verification.succeeded);
        assert!(engine.executor.calls.is_empty());
        assert_eq!(engine.battery_summary.calls, 1);
    }

    #[test]
    fn battery_failure_is_audited_without_command_fallback() {
        let policy = PolicyEngine::new(vec![PolicyRule {
            capability: Capability::SystemReadBatterySummary,
            decision: PolicyDecision::Allow,
        }]);
        let provider = ScriptedBatterySummary {
            result: Some(Err(BatteryReadError::Timeout)),
            calls: 0,
        };
        let mut engine = BlossomEngine::with_battery_summary(
            policy,
            PreparedApprovalStore::new(100),
            ScriptedExecutor::successful(),
            provider,
        );
        assert!(matches!(
            engine.begin_test_wire(
                r#"{"request_id":"req-battery","tool":"system.battery.summary","arguments":{}}"#,
                10_000,
            ),
            Err(EngineError::BatterySummary(BatteryReadError::Timeout))
        ));
        assert!(engine.executor.calls.is_empty());
        assert!(matches!(
            engine.audit().records().last().map(|record| &record.event),
            Some(AuditEvent::BatterySummaryReadFailed { .. })
        ));
    }

    #[test]
    fn network_connectivity_uses_policy_native_provider_verification_and_minimal_audit() {
        let policy = PolicyEngine::new(vec![PolicyRule {
            capability: Capability::SystemReadNetworkConnectivity,
            decision: PolicyDecision::Allow,
        }]);
        let mut engine = BlossomEngine::new(
            policy,
            PreparedApprovalStore::new(100),
            ScriptedExecutor::successful(),
        )
        .with_network_connectivity(ScriptedNetworkConnectivity {
            result: Some(Ok(network_observation(10_000))),
        });
        let outcome = engine
            .begin_test_wire(
                r#"{"request_id":"req-network","tool":"system.network.connectivity","arguments":{}}"#,
                10_001,
            )
            .expect("native network read should complete");
        let BeginOutcome::Completed(completed) = outcome else {
            panic!("network request did not complete");
        };
        assert!(completed.verification.succeeded);
        assert!(matches!(
            completed.output,
            ToolOutput::NetworkConnectivity(_)
        ));
        assert!(engine.executor.calls.is_empty());
        assert!(engine.audit().verify_chain());
        let encoded = serde_json::to_string(engine.audit().records()).expect("serializable audit");
        assert!(!encoded.contains("online"));
        assert!(!encoded.contains("observation"));
    }

    #[test]
    fn network_connectivity_failure_is_audited_without_command_fallback() {
        let policy = PolicyEngine::new(vec![PolicyRule {
            capability: Capability::SystemReadNetworkConnectivity,
            decision: PolicyDecision::Allow,
        }]);
        let mut engine = BlossomEngine::new(
            policy,
            PreparedApprovalStore::new(100),
            ScriptedExecutor::successful(),
        )
        .with_network_connectivity(ScriptedNetworkConnectivity {
            result: Some(Err(NetworkConnectivityReadError::Timeout)),
        });
        assert!(matches!(
            engine.begin_test_wire(
                r#"{"request_id":"req-network","tool":"system.network.connectivity","arguments":{}}"#,
                10_000,
            ),
            Err(EngineError::NetworkConnectivity(
                NetworkConnectivityReadError::Timeout
            ))
        ));
        assert!(engine.executor.calls.is_empty());
        assert!(matches!(
            engine.audit().records().last().map(|record| &record.event),
            Some(AuditEvent::NetworkConnectivityReadFailed { .. })
        ));
    }

    #[test]
    fn process_self_allow_uses_native_provider_not_executor() {
        let policy = PolicyEngine::new(vec![PolicyRule {
            capability: Capability::ProcessReadSelf,
            decision: PolicyDecision::Allow,
        }]);
        let provider = ScriptedProcessSelf {
            result: Some(Ok(process_self())),
            calls: 0,
        };
        let mut engine = BlossomEngine::with_process_self(
            policy,
            PreparedApprovalStore::new(100),
            ScriptedExecutor::successful(),
            provider,
        );
        let outcome = engine
            .begin_test_wire(
                r#"{"request_id":"req-self","tool":"process.self","arguments":{}}"#,
                1_000,
            )
            .expect("native read should complete");
        let completed = match outcome {
            BeginOutcome::Completed(completed) => completed,
            other => panic!("unexpected outcome: {other:?}"),
        };
        assert!(completed.verification.succeeded);
        assert!(matches!(completed.output, ToolOutput::ProcessSelf(_)));
        assert!(engine.executor.calls.is_empty());
        assert_eq!(engine.process_self.calls, 1);
        assert!(engine.audit().verify_chain());
        assert!(
            engine
                .audit()
                .records()
                .iter()
                .any(|record| matches!(record.event, AuditEvent::ProcessSelfReadFinished { .. }))
        );
    }

    #[test]
    fn process_self_failure_is_audited_without_executor_fallback() {
        let policy = PolicyEngine::new(vec![PolicyRule {
            capability: Capability::ProcessReadSelf,
            decision: PolicyDecision::Allow,
        }]);
        let provider = ScriptedProcessSelf {
            result: Some(Err(ProcessSelfError::InvalidProcessId)),
            calls: 0,
        };
        let mut engine = BlossomEngine::with_process_self(
            policy,
            PreparedApprovalStore::new(100),
            ScriptedExecutor::successful(),
            provider,
        );
        assert!(matches!(
            engine.begin_test_wire(
                r#"{"request_id":"req-self","tool":"process.self","arguments":{}}"#,
                1_000,
            ),
            Err(EngineError::ProcessSelf(ProcessSelfError::InvalidProcessId))
        ));
        assert!(engine.executor.calls.is_empty());
        assert!(matches!(
            engine.audit().records().last().map(|record| &record.event),
            Some(AuditEvent::ProcessSelfReadFailed { .. })
        ));
    }

    #[test]
    fn records_executor_failure() {
        let executor = ScriptedExecutor {
            outcomes: VecDeque::from([Err(ExecutorError::Timeout)]),
            calls: Vec::new(),
        };
        let mut engine = engine(PolicyDecision::Allow, executor);
        assert!(matches!(
            engine.begin_test_wire(REQUEST, 1_000),
            Err(EngineError::Executor(ExecutorError::Timeout))
        ));
        assert!(engine.audit().verify_chain());
    }

    #[test]
    fn rejects_malformed_request_before_execution() {
        let mut engine = engine(PolicyDecision::Allow, ScriptedExecutor::successful());
        assert!(matches!(
            engine.begin_test_wire("not-json", 1_000),
            Err(EngineError::InvalidRequest(_))
        ));
        assert!(engine.executor.calls.is_empty());
        assert!(engine.audit().records().is_empty());
    }

    #[test]
    fn audit_preserves_cli_and_model_request_origins() {
        for origin in [
            crate::RequestOrigin::UserCli,
            crate::RequestOrigin::UserPromptResolved,
            crate::RequestOrigin::ModelProposed,
        ] {
            let mut engine = engine(PolicyDecision::Deny, ScriptedExecutor::successful());
            let wire = ToolRequestWire::Fixed {
                request_id: crate::RequestId::parse(format!("origin-{origin:?}").to_lowercase())
                    .unwrap(),
                tool: "system.uname".into(),
            };
            assert!(matches!(
                engine.begin_wire(
                    wire,
                    SessionContext {
                        workspace_root: "/tmp",
                        origin
                    },
                    None,
                    1_000,
                ),
                Ok(BeginOutcome::Denied)
            ));
            assert!(matches!(
                &engine.audit().records()[0].event,
                AuditEvent::RequestAccepted { origin: recorded, .. } if *recorded == origin
            ));
        }
    }
}
