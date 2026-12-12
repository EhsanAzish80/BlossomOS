#[cfg(unix)]
use crate::MemoryApprovalPreview;
use crate::request::{RequestError, RequestId};
use crate::{
    BatteryObservation, BatteryState, ContextValue, NetworkConnectivity,
    NetworkConnectivityObservation,
};
use crate::{DurableMemoryRecord, MemoryRetention};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::fmt::{self, Write};

pub const SHELL_PROTOCOL_VERSION: u16 = 1;
pub const SHELL_BUS_NAME: &str = "org.blossomos.Shell1";
pub const SHELL_OBJECT_PATH: &str = "/org/blossomos/Shell1";
pub const SHELL_INTERFACE: &str = "org.blossomos.Shell1";
pub const MAX_SHELL_MESSAGE_BYTES: usize = 4_096;
pub const MAX_ACTIVITY_BATCH: u16 = 64;
pub const MAX_AGENT_PROMPT_BYTES: usize = 4_096;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum ShellMemoryStatus {
    Disabled,
    Enabled,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
pub struct ShellMemorySummaryProjection {
    pub version: u16,
    pub status: ShellMemoryStatus,
    pub record_count: usize,
}

impl ShellMemorySummaryProjection {
    pub fn fixed(enabled: bool, record_count: usize) -> Self {
        Self {
            version: SHELL_PROTOCOL_VERSION,
            status: if enabled {
                ShellMemoryStatus::Enabled
            } else {
                ShellMemoryStatus::Disabled
            },
            record_count,
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
pub struct ShellMemoryRecordProjection {
    pub version: u16,
    pub record_id: String,
    pub value: String,
    pub retention: MemoryRetention,
    pub created_at_unix_ms: u64,
    pub last_user_edit_at_unix_ms: u64,
}

impl From<&DurableMemoryRecord> for ShellMemoryRecordProjection {
    fn from(record: &DurableMemoryRecord) -> Self {
        Self {
            version: SHELL_PROTOCOL_VERSION,
            record_id: record.record_id.clone(),
            value: record.value.clone(),
            retention: record.retention,
            created_at_unix_ms: record.created_at_unix_ms,
            last_user_edit_at_unix_ms: record.last_user_edit_at_unix_ms,
        }
    }
}

#[cfg(unix)]
#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
pub struct ShellMemoryApprovalProjection {
    pub version: u16,
    pub request_id: String,
    pub operation: crate::MemoryOperation,
    pub record_id: String,
    pub value: Option<String>,
    pub purpose: &'static str,
    pub scope: &'static str,
    pub retention: &'static str,
    pub consumers: [&'static str; 1],
    pub approval: &'static str,
    pub expires_at_ms: u64,
    pub preview_sha256: String,
}

#[cfg(unix)]
impl From<&MemoryApprovalPreview> for ShellMemoryApprovalProjection {
    fn from(preview: &MemoryApprovalPreview) -> Self {
        Self {
            version: SHELL_PROTOCOL_VERSION,
            request_id: preview.request_id.clone(),
            operation: preview.operation,
            record_id: preview.record_id.clone(),
            value: preview.value.clone(),
            purpose: preview.purpose,
            scope: preview.scope,
            retention: preview.retention,
            consumers: preview.consumers,
            approval: preview.approval,
            expires_at_ms: preview.expires_at_ms,
            preview_sha256: preview.preview_sha256.clone(),
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum ShellBatteryStatus {
    Present,
    Absent,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
pub struct ShellBatteryProjection {
    pub version: u16,
    pub status: ShellBatteryStatus,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub percentage: Option<u8>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub state: Option<BatteryState>,
    pub expires_at_ms: u64,
}

impl ShellBatteryProjection {
    pub fn from_verified(observation: &BatteryObservation) -> Self {
        let (status, percentage, state) = match observation.observation {
            ContextValue::Present(summary) => (
                ShellBatteryStatus::Present,
                Some(summary.percentage),
                Some(summary.state),
            ),
            ContextValue::Absent => (ShellBatteryStatus::Absent, None, None),
        };
        Self {
            version: SHELL_PROTOCOL_VERSION,
            status,
            percentage,
            state,
            expires_at_ms: observation
                .observed_at_unix_ms
                .saturating_add(observation.max_age_ms),
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
pub struct ShellNetworkProjection {
    pub version: u16,
    pub connectivity: NetworkConnectivity,
    pub expires_at_ms: u64,
}

impl ShellNetworkProjection {
    pub fn from_verified(observation: &NetworkConnectivityObservation) -> Option<Self> {
        let ContextValue::Present(connectivity) = observation.observation else {
            return None;
        };
        Some(Self {
            version: SHELL_PROTOCOL_VERSION,
            connectivity,
            expires_at_ms: observation
                .observed_at_unix_ms
                .saturating_add(observation.max_age_ms),
        })
    }
}

const DIGEST_HEX_BYTES: usize = 64;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ShellDecision {
    ApproveOnce,
    Deny,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum ShellClientRequest {
    StartSystemUname,
    SubmitDecision {
        request_id: RequestId,
        preview_sha256: String,
        decision: ShellDecision,
    },
    CancelPending {
        request_id: RequestId,
        preview_sha256: String,
    },
    ReadActivity {
        after_sequence: Option<u64>,
        limit: u16,
    },
}

#[derive(Debug, Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case", deny_unknown_fields)]
enum ShellClientWire {
    StartSystemUname {
        version: u16,
    },
    SubmitDecision {
        version: u16,
        request_id: String,
        preview_sha256: String,
        decision: ShellDecision,
    },
    CancelPending {
        version: u16,
        request_id: String,
        preview_sha256: String,
    },
    ReadActivity {
        version: u16,
        after_sequence: Option<u64>,
        limit: u16,
    },
}

pub fn decode_shell_client_request(input: &[u8]) -> Result<ShellClientRequest, ShellProtocolError> {
    if input.len() > MAX_SHELL_MESSAGE_BYTES {
        return Err(ShellProtocolError::MessageTooLarge);
    }
    let wire: ShellClientWire =
        serde_json::from_slice(input).map_err(|_| ShellProtocolError::MalformedMessage)?;
    let version = match &wire {
        ShellClientWire::StartSystemUname { version }
        | ShellClientWire::SubmitDecision { version, .. }
        | ShellClientWire::CancelPending { version, .. }
        | ShellClientWire::ReadActivity { version, .. } => *version,
    };
    if version != SHELL_PROTOCOL_VERSION {
        return Err(ShellProtocolError::UnsupportedVersion);
    }

    match wire {
        ShellClientWire::StartSystemUname { .. } => Ok(ShellClientRequest::StartSystemUname),
        ShellClientWire::SubmitDecision {
            request_id,
            preview_sha256,
            decision,
            ..
        } => Ok(ShellClientRequest::SubmitDecision {
            request_id: parse_request_id(request_id)?,
            preview_sha256: validate_digest(preview_sha256)?,
            decision,
        }),
        ShellClientWire::CancelPending {
            request_id,
            preview_sha256,
            ..
        } => Ok(ShellClientRequest::CancelPending {
            request_id: parse_request_id(request_id)?,
            preview_sha256: validate_digest(preview_sha256)?,
        }),
        ShellClientWire::ReadActivity {
            after_sequence,
            limit,
            ..
        } => {
            if !(1..=MAX_ACTIVITY_BATCH).contains(&limit) {
                return Err(ShellProtocolError::InvalidActivityLimit);
            }
            Ok(ShellClientRequest::ReadActivity {
                after_sequence,
                limit,
            })
        }
    }
}

fn parse_request_id(value: String) -> Result<RequestId, ShellProtocolError> {
    RequestId::parse(value).map_err(|_: RequestError| ShellProtocolError::InvalidRequestId)
}

fn validate_digest(value: String) -> Result<String, ShellProtocolError> {
    if value.len() == DIGEST_HEX_BYTES
        && value
            .bytes()
            .all(|byte| byte.is_ascii_digit() || (b'a'..=b'f').contains(&byte))
    {
        Ok(value)
    } else {
        Err(ShellProtocolError::InvalidDigest)
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
pub struct ShellApprovalPreview {
    pub version: u16,
    pub request_id: String,
    pub operation: &'static str,
    pub purpose: &'static str,
    pub executable: &'static str,
    pub arguments: [&'static str; 1],
    pub capability: &'static str,
    pub resource_scope: &'static str,
    pub filesystem: &'static str,
    pub network: &'static str,
    pub privilege: &'static str,
    pub expected_side_effects: &'static str,
    pub approval: &'static str,
    pub expires_at_ms: u64,
    pub preview_sha256: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub destination: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub user_request: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub content: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub content_sha256: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub content_bytes: Option<usize>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub proposal_source: Option<&'static str>,
}

impl ShellApprovalPreview {
    pub fn system_uname(request_id: &RequestId, expires_at_ms: u64) -> Self {
        let mut preview = Self {
            version: SHELL_PROTOCOL_VERSION,
            request_id: request_id.as_str().into(),
            operation: "system.uname",
            purpose: "read the kernel operating-system name",
            executable: "/usr/bin/uname",
            arguments: ["-s"],
            capability: "system.read:kernel.identity",
            resource_scope: "kernel identity only",
            filesystem: "code-owned read-only runtime mounts",
            network: "denied",
            privilege: "unprivileged user",
            expected_side_effects: "none",
            approval: "once only",
            expires_at_ms,
            preview_sha256: String::new(),
            destination: None,
            user_request: None,
            content: None,
            content_sha256: None,
            content_bytes: None,
            proposal_source: None,
        };
        preview.preview_sha256 = preview.compute_digest();
        preview
    }

    pub fn workspace_create(
        request_id: &RequestId,
        expires_at_ms: u64,
        user_request: &str,
        destination: String,
        content: &str,
        origin: crate::RequestOrigin,
    ) -> Self {
        let proposal_source = match origin {
            crate::RequestOrigin::UserPromptResolved => "parsed_directly",
            crate::RequestOrigin::ModelProposed => "model_proposed",
            _ => "trusted_internal",
        };
        let mut preview = Self {
            version: SHELL_PROTOCOL_VERSION,
            request_id: request_id.as_str().into(),
            operation: "files.write:create",
            purpose: "create one file in the displayed destination folder",
            executable: "none",
            arguments: ["none"],
            capability: "files.write:create",
            resource_scope: "displayed destination folder only",
            filesystem: "create-only publication; overwrite denied",
            network: "denied during tool execution",
            privilege: "unprivileged user",
            expected_side_effects: "exactly one new file",
            approval: "once only",
            expires_at_ms,
            preview_sha256: String::new(),
            destination: Some(destination),
            user_request: Some(user_request.into()),
            content: Some(content.into()),
            content_sha256: Some(crate::audit::digest_bytes(content.as_bytes())),
            content_bytes: Some(content.len()),
            proposal_source: Some(proposal_source),
        };
        preview.preview_sha256 = preview.compute_digest();
        preview
    }

    pub fn model_read(
        request_id: &RequestId,
        expires_at_ms: u64,
        prompt: &str,
        workspace_root: &str,
        intent: &crate::ProposedToolIntent,
    ) -> Self {
        let spec = crate::capability_catalogue::tool_for_model_intent(intent.kind())
            .expect("registered intent");
        let mut preview = Self::system_uname(request_id, expires_at_ms);
        preview.operation = spec.tool_name;
        preview.capability = spec.capability.as_str();
        preview.purpose = spec
            .model_description
            .expect("registered model description");
        preview.resource_scope = match spec.scope {
            crate::capability_catalogue::ScopeContract::HeldSelectedFile => {
                "one selected workspace text file only"
            }
            crate::capability_catalogue::ScopeContract::AllowlistedService => {
                "one exact service state; no service actions"
            }
            _ => "fixed bounded system observation only",
        };
        if intent.kind() != crate::ModelIntentKind::SystemUname {
            preview.executable = "none";
            preview.arguments = ["none"];
        }
        preview.user_request = Some(prompt.into());
        preview.destination = intent.selection().map(|name| {
            if intent.kind() == crate::ModelIntentKind::FilesReadContent {
                std::path::Path::new(workspace_root)
                    .join(name)
                    .to_string_lossy()
                    .into_owned()
            } else {
                name.to_owned()
            }
        });
        preview.proposal_source = Some("model_proposed");
        preview.preview_sha256 = preview.compute_digest();
        preview
    }

    pub fn verify_digest(&self) -> bool {
        self.preview_sha256 == self.compute_digest()
    }

    pub(crate) fn compute_digest(&self) -> String {
        let mut hasher = Sha256::new();
        for field in [
            self.version.to_string(),
            self.request_id.clone(),
            self.operation.into(),
            self.purpose.into(),
            self.executable.into(),
            self.arguments[0].into(),
            self.capability.into(),
            self.resource_scope.into(),
            self.filesystem.into(),
            self.network.into(),
            self.privilege.into(),
            self.expected_side_effects.into(),
            self.approval.into(),
            self.expires_at_ms.to_string(),
            self.destination.clone().unwrap_or_default(),
            self.user_request.clone().unwrap_or_default(),
            self.content.clone().unwrap_or_default(),
            self.content_sha256.clone().unwrap_or_default(),
            self.content_bytes
                .map(|value| value.to_string())
                .unwrap_or_default(),
        ] {
            hasher.update((field.len() as u64).to_be_bytes());
            hasher.update(field.as_bytes());
        }
        let hash = hasher.finalize();
        let mut encoded = String::with_capacity(hash.len() * 2);
        for byte in hash {
            write!(&mut encoded, "{byte:02x}").expect("writing to a String cannot fail");
        }
        encoded
    }
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct ShellAgentTurnRequest {
    pub prompt: String,
    pub context: Option<String>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct ShellAgentTurnWire {
    version: u16,
    prompt: String,
    #[serde(default)]
    context: Option<String>,
}

pub fn decode_shell_agent_turn_request(
    input: &[u8],
) -> Result<ShellAgentTurnRequest, ShellProtocolError> {
    if input.len() > MAX_SHELL_MESSAGE_BYTES {
        return Err(ShellProtocolError::MessageTooLarge);
    }
    let wire: ShellAgentTurnWire =
        serde_json::from_slice(input).map_err(|_| ShellProtocolError::MalformedMessage)?;
    if wire.version != SHELL_PROTOCOL_VERSION {
        return Err(ShellProtocolError::UnsupportedVersion);
    }
    if wire.prompt.is_empty()
        || wire.prompt.len() > MAX_AGENT_PROMPT_BYTES
        || wire.prompt.contains('\0')
        || wire
            .context
            .as_ref()
            .is_some_and(|c| c.len() > 1024 || c.contains('\0'))
    {
        return Err(ShellProtocolError::MalformedMessage);
    }
    Ok(ShellAgentTurnRequest {
        prompt: wire.prompt,
        context: wire.context,
    })
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum ShellActivityKind {
    Request,
    Policy,
    Approval,
    Execution,
    Verification,
    Terminal,
    Context,
    Effect,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum ShellActivityCategory {
    Accepted,
    PolicyAsk,
    PolicyAllow,
    PolicyDenied,
    ApprovalIssued,
    AuthenticationAuthorized,
    AuthenticationRejected,
    AuthenticationChallengeExpired,
    AuthenticationChallengeUnavailable,
    AuthenticationInvalidEnvironment,
    AuthenticationRateLimited,
    ApprovalRejected,
    ApprovedOnce,
    Denied,
    Cancelled,
    Expired,
    Started,
    ExecutionFinished,
    ExecutionFailed,
    Verified,
    VerificationFailed,
    Indeterminate,
    ReadStarted,
    ReadFinished,
    ReadFailed,
    PublicationStarted,
    PublicationFinished,
    PublicationFailed,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
pub struct ShellActivityProjection {
    pub version: u16,
    pub sequence: u64,
    pub request_id: RequestId,
    pub kind: ShellActivityKind,
    pub category: ShellActivityCategory,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub content_sha256: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub content_bytes: Option<usize>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ShellProtocolError {
    MessageTooLarge,
    MalformedMessage,
    UnsupportedVersion,
    InvalidRequestId,
    InvalidDigest,
    InvalidActivityLimit,
}

impl fmt::Display for ShellProtocolError {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        formatter.write_str(match self {
            Self::MessageTooLarge => "shell message exceeded the byte limit",
            Self::MalformedMessage => "shell message did not match the closed schema",
            Self::UnsupportedVersion => "shell protocol version is unsupported",
            Self::InvalidRequestId => "shell request identifier is invalid",
            Self::InvalidDigest => "shell preview digest is invalid",
            Self::InvalidActivityLimit => "shell activity limit is invalid",
        })
    }
}

impl std::error::Error for ShellProtocolError {}

#[cfg(test)]
mod tests {
    use super::*;

    const DIGEST: &str = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";

    #[test]
    fn chat_context_is_bounded_data_and_does_not_replace_the_request() {
        let input = serde_json::json!({"version":1,"prompt":"Read notes.txt","context":"prior user and assistant text"});
        let parsed = decode_shell_agent_turn_request(&serde_json::to_vec(&input).unwrap()).unwrap();
        assert_eq!(parsed.prompt, "Read notes.txt");
        assert_eq!(
            parsed.context.as_deref(),
            Some("prior user and assistant text")
        );
        for context in ["x".repeat(1025), "bad\0context".into()] {
            let input =
                serde_json::json!({"version":1,"prompt":"Read notes.txt","context":context});
            assert!(decode_shell_agent_turn_request(&serde_json::to_vec(&input).unwrap()).is_err());
        }
    }

    #[test]
    fn accepts_only_the_fixed_diagnostic_start() {
        assert_eq!(
            decode_shell_client_request(br#"{"kind":"start_system_uname","version":1}"#),
            Ok(ShellClientRequest::StartSystemUname)
        );
        for rejected in [
            br#"{"kind":"start_system_uptime","version":1}"#.as_slice(),
            br#"{"kind":"start_system_uname","version":1,"arguments":["-a"]}"#.as_slice(),
            br#"{"kind":"start_system_uname","version":1,"path":"/bin/sh"}"#.as_slice(),
        ] {
            assert_eq!(
                decode_shell_client_request(rejected),
                Err(ShellProtocolError::MalformedMessage)
            );
        }
    }

    #[test]
    fn rejects_version_size_and_malformed_messages() {
        assert_eq!(
            decode_shell_client_request(br#"{"kind":"start_system_uname","version":2}"#),
            Err(ShellProtocolError::UnsupportedVersion)
        );
        assert_eq!(
            decode_shell_client_request(&vec![b' '; MAX_SHELL_MESSAGE_BYTES + 1]),
            Err(ShellProtocolError::MessageTooLarge)
        );
        assert_eq!(
            decode_shell_client_request(b"not-json"),
            Err(ShellProtocolError::MalformedMessage)
        );
    }

    #[test]
    fn decision_is_closed_and_identifiers_are_bounded() {
        let accepted = format!(
            r#"{{"kind":"submit_decision","version":1,"request_id":"req-1","preview_sha256":"{DIGEST}","decision":"approve_once"}}"#
        );
        assert!(matches!(
            decode_shell_client_request(accepted.as_bytes()),
            Ok(ShellClientRequest::SubmitDecision {
                decision: ShellDecision::ApproveOnce,
                ..
            })
        ));

        for rejected in [
            accepted.replace("approve_once", "approve_always"),
            accepted.replace("req-1", "../req-1"),
            accepted.replace(DIGEST, "ABCDEF"),
            accepted.replace(DIGEST, &"A".repeat(DIGEST_HEX_BYTES)),
        ] {
            assert!(decode_shell_client_request(rejected.as_bytes()).is_err());
        }
    }

    #[test]
    fn cancellation_requires_exact_request_and_digest_shape() {
        let accepted = format!(
            r#"{{"kind":"cancel_pending","version":1,"request_id":"req-2","preview_sha256":"{DIGEST}"}}"#
        );
        assert!(matches!(
            decode_shell_client_request(accepted.as_bytes()),
            Ok(ShellClientRequest::CancelPending { .. })
        ));
        assert_eq!(
            decode_shell_client_request(accepted.replace(DIGEST, "00").as_bytes()),
            Err(ShellProtocolError::InvalidDigest)
        );
    }

    #[test]
    fn activity_reads_are_bounded() {
        for limit in [0, MAX_ACTIVITY_BATCH + 1] {
            let input = format!(
                r#"{{"kind":"read_activity","version":1,"after_sequence":null,"limit":{limit}}}"#
            );
            assert_eq!(
                decode_shell_client_request(input.as_bytes()),
                Err(ShellProtocolError::InvalidActivityLimit)
            );
        }
        let input = br#"{"kind":"read_activity","version":1,"after_sequence":41,"limit":16}"#;
        assert_eq!(
            decode_shell_client_request(input),
            Ok(ShellClientRequest::ReadActivity {
                after_sequence: Some(41),
                limit: 16,
            })
        );
    }

    #[test]
    fn preview_is_exact_and_mutation_changes_its_digest() {
        let request_id = RequestId::parse("req-shell-1".into()).expect("valid request id");
        let preview = ShellApprovalPreview::system_uname(&request_id, 31_000);
        assert_eq!(preview.executable, "/usr/bin/uname");
        assert_eq!(preview.arguments, ["-s"]);
        assert_eq!(preview.capability, "system.read:kernel.identity");
        assert_eq!(preview.network, "denied");
        assert!(preview.verify_digest());

        let mut mutated = preview.clone();
        mutated.expires_at_ms += 1;
        assert!(!mutated.verify_digest());
    }

    #[test]
    fn workspace_preview_serializes_complete_maximum_name_request_and_content() {
        let request_id = RequestId::parse("req-exact-effect".into()).expect("request id");
        let name = format!("{}.txt", "n".repeat(60));
        assert_eq!(name.len(), 64);
        let content = "x".repeat(crate::MAX_MODEL_WORKSPACE_CONTENT_BYTES);
        let user_request = format!("create {name} containing {content}");
        let destination = format!("/home/blossom/Workspace/{name}");
        let preview = ShellApprovalPreview::workspace_create(
            &request_id,
            31_000,
            &user_request,
            destination.clone(),
            &content,
            crate::RequestOrigin::ModelProposed,
        );
        assert_eq!(preview.user_request.as_deref(), Some(user_request.as_str()));
        assert_eq!(preview.destination.as_deref(), Some(destination.as_str()));
        assert_eq!(preview.content.as_deref(), Some(content.as_str()));
        assert_eq!(preview.content_bytes, Some(content.len()));
        assert!(preview.verify_digest());
        let encoded = serde_json::to_string(&preview).expect("preview serializes");
        assert!(encoded.contains(&name));
        assert!(encoded.contains(&content));

        let mut mutated = preview;
        mutated.content = Some(format!("{}y", "x".repeat(content.len() - 1)));
        assert!(!mutated.verify_digest());
    }

    #[test]
    fn preview_serialization_contains_no_token_or_generic_authority() {
        let request_id = RequestId::parse("req-ui-2".into()).expect("valid request id");
        let encoded =
            serde_json::to_string(&ShellApprovalPreview::system_uname(&request_id, 31_000))
                .expect("preview should serialize");
        for forbidden in ["token", "shell", "sudo", "command_arguments", "tool_name"] {
            assert!(!encoded.contains(forbidden));
        }
    }

    #[test]
    fn memory_projection_is_fixed_and_contains_no_storage_authority() {
        let record = DurableMemoryRecord {
            record_id: "mem-fixed".into(),
            schema_version: crate::MEMORY_SCHEMA_VERSION,
            purpose: crate::MemoryPurpose::UserPreference,
            scope: crate::MemoryScope::User,
            retention: MemoryRetention::UntilDeleted,
            consumers: vec![crate::MemoryConsumer::UserControls],
            created_at_unix_ms: 10,
            last_user_edit_at_unix_ms: 11,
            value: "visible user value".into(),
        };
        let projection = ShellMemoryRecordProjection::from(&record);
        let encoded = serde_json::to_string(&projection).expect("projection serialized");
        assert!(encoded.contains("visible user value"));
        for forbidden in ["path", "key", "query", "database", "capability"] {
            assert!(!encoded.contains(forbidden));
        }
        assert_eq!(
            ShellMemorySummaryProjection::fixed(false, 0).status,
            ShellMemoryStatus::Disabled
        );
    }

    #[test]
    fn battery_projection_contains_only_fixed_fresh_display_fields() {
        let observation = BatteryObservation::new(
            crate::ContextSource::SystemBatterySummary,
            10_000,
            ContextValue::Present(crate::BatterySummary {
                percentage: 73,
                state: BatteryState::Charging,
            }),
        );
        let projection = ShellBatteryProjection::from_verified(&observation);
        assert_eq!(projection.expires_at_ms, 15_000);
        assert_eq!(projection.status, ShellBatteryStatus::Present);
        assert_eq!(projection.percentage, Some(73));
        assert_eq!(projection.state, Some(BatteryState::Charging));
        assert_eq!(
            serde_json::to_value(projection).expect("projection"),
            serde_json::json!({
                "version": 1,
                "status": "present",
                "percentage": 73,
                "state": "charging",
                "expires_at_ms": 15_000
            })
        );
    }

    #[test]
    fn network_projection_contains_only_fixed_fresh_display_fields() {
        let observation = crate::NetworkConnectivityObservation::new(
            crate::ContextSource::SystemNetworkConnectivity,
            10_000,
            ContextValue::Present(crate::NetworkConnectivity::Limited),
        );
        let projection = ShellNetworkProjection::from_verified(&observation)
            .expect("present verified network projection");
        assert_eq!(projection.version, SHELL_PROTOCOL_VERSION);
        assert_eq!(projection.connectivity, crate::NetworkConnectivity::Limited);
        assert_eq!(projection.expires_at_ms, 15_000);
        let encoded = serde_json::to_string(&projection).expect("projection serializes");
        assert_eq!(
            encoded,
            r#"{"version":1,"connectivity":"limited","expires_at_ms":15000}"#
        );
        assert!(!encoded.contains("interface"));
        assert!(!encoded.contains("address"));
    }
}
