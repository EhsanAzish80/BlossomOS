//! Code-owned catalogue of executable core tools. Descriptions grant no authority.
//! No deserializer, model prompt, policy file or IPC caller can add an executor.

use crate::{Capability, ModelIntentKind, ToolRequest};
use serde::Serialize;

/// Classification grants no capability, executor, scope or policy permission.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum ApprovalTier {
    Read,
    Reversible,
    #[default]
    Authenticated,
}
impl ApprovalTier {
    pub fn requires_polkit(self) -> bool {
        self == Self::Authenticated
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
pub enum ArgumentContract {
    FolderQuery,
    FolderMutation,
    Empty,
    SelectedFile,
    WorkspaceCreate,
    SelectedService,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
pub enum ScopeContract {
    AllowedUserRoots,
    FixedSystemObservation,
    FixedDisplayBattery,
    FixedNetworkState,
    OwnProcess,
    BoundedProcessList,
    HeldSelectedFile,
    HeldWorkspaceCreateOnly,
    AllowlistedService,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
pub enum ExecutorBoundary {
    DescriptorFolderRead,
    DescriptorFolderPlan,
    FixedSandboxCommand,
    TypedReadOnlyProvider,
    DescriptorFileRead,
    DescriptorWorkspaceCreate,
    FixedServiceQuery,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
pub enum ModelExposure {
    ExplicitOnly,
    UnifiedTurn,
}

/// Policy is still evaluated per request; model-originated effects cannot use
/// a configured Allow to skip exact prepared-request approval.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
pub enum ApprovalContract {
    PolicyAndOriginBoundPreparedRequest,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
pub enum VerificationContract {
    IndependentTypedResult,
}

/// A description of existing, implemented code; never an approval or authority.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
pub struct ToolSpec {
    pub kind: ToolKind,
    pub tool_name: &'static str,
    pub capability: Capability,
    pub arguments: ArgumentContract,
    pub scope: ScopeContract,
    pub executor: ExecutorBoundary,
    pub approval: ApprovalContract,
    pub tier: ApprovalTier,
    pub verification: VerificationContract,
    pub model_intent: Option<ModelIntentKind>,
    pub model_name: Option<&'static str>,
    pub model_description: Option<&'static str>,
    pub model_exposure: ModelExposure,
}

macro_rules! catalogue {
    ($($kind:ident => ($name:literal, $cap:ident, $tier:ident, $args:ident, $scope:ident, $executor:ident, $intent:expr, $model_name:expr, $description:expr, $exposure:ident)),+ $(,)?) => {
        #[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize)]
        pub enum ToolKind { $($kind),+ }
        pub static TOOL_CATALOGUE: &[ToolSpec] = &[$(ToolSpec {
            kind: ToolKind::$kind, tool_name: $name, capability: Capability::$cap,
            tier: ApprovalTier::$tier, arguments: ArgumentContract::$args, scope: ScopeContract::$scope,
            executor: ExecutorBoundary::$executor,
            approval: ApprovalContract::PolicyAndOriginBoundPreparedRequest,
            verification: VerificationContract::IndependentTypedResult,
            model_intent: $intent,
            model_name: $model_name, model_description: $description,
            model_exposure: ModelExposure::$exposure,
        }),+];
        impl ToolKind {
            pub fn spec(self) -> &'static ToolSpec {
                TOOL_CATALOGUE.iter().find(|spec| spec.kind == self)
                    .expect("every closed tool kind is generated with its specification")
            }
        }
    };
}

catalogue! {
    FilesOrganize => ("files.organize", FilesMove, Reversible, FolderMutation, AllowedUserRoots, DescriptorFolderPlan, Some(ModelIntentKind::FilesOrganize), Some("files.organize"), Some("Propose organizing all immediate regular files in folder by type (extension) or date (month). Code discovers files and builds the complete mkdir/move plan for one click."), UnifiedTurn),
    FilesMoveMatching => ("files.move_matching", FilesMove, Reversible, FolderMutation, AllowedUserRoots, DescriptorFolderPlan, Some(ModelIntentKind::FilesMoveMatching), Some("files.move_matching"), Some("Propose moving matching regular files from a folder to a destination folder. Pattern is a glob or screenshots/images/pdfs/videos; code discovers names and adds filenames to destinations. One approval."), UnifiedTurn),
    FilesTrashMatching => ("files.trash_matching", FilesTrash, Reversible, FolderMutation, AllowedUserRoots, DescriptorFolderPlan, Some(ModelIntentKind::FilesTrashMatching), Some("files.trash_matching"), Some("Propose sending matching regular files in folder to freedesktop Trash. Pattern is a glob or screenshots/images/pdfs/videos. Not permanent deletion."), UnifiedTurn),
    FilesList => ("files.list", FilesList, Read, FolderQuery, AllowedUserRoots, DescriptorFolderRead, Some(ModelIntentKind::FilesList), Some("files.list"), Some("List a folder in the seven permitted roots; at most 200 entries. Read only. For organizing groups use files.organize."), UnifiedTurn),
    FilesSearch => ("files.search", FilesSearch, Read, FolderQuery, AllowedUserRoots, DescriptorFolderRead, Some(ModelIntentKind::FilesSearch), Some("files.search"), Some("Find files by name_glob OR extension below root; depth 5, at most 5000 scanned and 100 returned. Read only."), UnifiedTurn),
    FilesRead => ("files.read", FilesRead, Read, FolderQuery, AllowedUserRoots, DescriptorFolderRead, Some(ModelIntentKind::FilesRead), Some("files.read"), Some("Read UTF-8 text from an allowed root, up to 64 KiB. Refuse binary files."), UnifiedTurn),
    FilesUsage => ("files.usage", FilesUsage, Read, FolderQuery, AllowedUserRoots, DescriptorFolderRead, Some(ModelIntentKind::FilesUsage), Some("files.usage"), Some("Read the twenty biggest items under an allowed folder."), UnifiedTurn),
    FilesMove => ("files.move", FilesMove, Reversible, FolderMutation, AllowedUserRoots, DescriptorFolderPlan, Some(ModelIntentKind::FilesMove), Some("files.move"), Some("Propose moving ONE existing regular file, never a folder or pattern. If file names are unknown, use files.list or files.search first. Destination includes the file name. Collected into one click-only plan."), ExplicitOnly),
    FilesRename => ("files.rename", FilesRename, Reversible, FolderMutation, AllowedUserRoots, DescriptorFolderPlan, Some(ModelIntentKind::FilesRename), Some("files.rename"), Some("Propose renaming ONE existing regular file. Source is its exact full path; destination is the new basename in the same folder or an exact full destination path."), UnifiedTurn),
    FilesMkdir => ("files.mkdir", FilesMkdir, Reversible, FolderMutation, AllowedUserRoots, DescriptorFolderPlan, Some(ModelIntentKind::FilesMkdir), Some("files.mkdir"), Some("Propose creating a folder. Include parent mkdir proposals first if needed."), UnifiedTurn),
    FilesTrash => ("files.trash", FilesTrash, Reversible, FolderMutation, AllowedUserRoots, DescriptorFolderPlan, Some(ModelIntentKind::FilesTrash), Some("files.trash"), Some("Propose sending ONE exact regular file to freedesktop Trash. Never a directory, root or pattern, never permanent deletion. For groups use files.trash_matching."), ExplicitOnly),
    SystemUname => ("system.uname", SystemReadKernelIdentity, Read, Empty, FixedSystemObservation, FixedSandboxCommand, Some(ModelIntentKind::SystemUname), Some("system.uname"), Some("Read the kernel operating-system name with uname -s, not distribution identity or a version."), UnifiedTurn),
    SystemOsIdentity => ("system.os.identity", SystemReadOsIdentity, Read, Empty, FixedSystemObservation, TypedReadOnlyProvider, Some(ModelIntentKind::SystemOsIdentity), Some("system.os.identity"), Some("Read the operating-system identity."), UnifiedTurn),
    SystemUptime => ("system.uptime", SystemReadUptime, Read, Empty, FixedSystemObservation, TypedReadOnlyProvider, Some(ModelIntentKind::SystemUptime), Some("system.uptime"), Some("Read the system uptime."), UnifiedTurn),
    SystemMemorySummary => ("system.memory.summary", SystemReadMemorySummary, Read, Empty, FixedSystemObservation, TypedReadOnlyProvider, Some(ModelIntentKind::SystemMemorySummary), Some("system.memory.summary"), Some("Read a bounded memory summary."), UnifiedTurn),
    SystemStorageSummary => ("system.storage.summary", SystemReadStorageSummary, Read, Empty, FixedSystemObservation, TypedReadOnlyProvider, Some(ModelIntentKind::SystemStorageSummary), Some("system.storage.summary"), Some("Read a bounded root-storage summary."), UnifiedTurn),
    SystemBatterySummary => ("system.battery.summary", SystemReadBatterySummary, Read, Empty, FixedDisplayBattery, TypedReadOnlyProvider, Some(ModelIntentKind::SystemBatterySummary), Some("system.battery.summary"), Some("Read battery charge and state."), UnifiedTurn),
    SystemNetworkConnectivity => ("system.network.connectivity", SystemReadNetworkConnectivity, Read, Empty, FixedNetworkState, TypedReadOnlyProvider, Some(ModelIntentKind::SystemNetworkConnectivity), Some("system.network.connectivity"), Some("Read network connectivity state."), UnifiedTurn),
    ProcessSelf => ("process.self", ProcessReadSelf, Read, Empty, OwnProcess, TypedReadOnlyProvider, Some(ModelIntentKind::ProcessSelf), Some("process.self"), Some("Read the current Blossom process identity."), UnifiedTurn),
    ProcessList => ("process.list", ProcessReadList, Read, Empty, BoundedProcessList, TypedReadOnlyProvider, Some(ModelIntentKind::ProcessList), Some("process.list"), Some("Propose reading a bounded process list."), UnifiedTurn),
    FilesReadContent => ("files.read.content", FilesReadContent, Read, SelectedFile, HeldSelectedFile, DescriptorFileRead, Some(ModelIntentKind::FilesReadContent), Some("files.read.content"), Some("Read one root-level .txt or .md file in the workspace, using its relative_path."), ExplicitOnly),
    FilesWriteCreate => ("files.write.create", FilesWriteCreate, Reversible, WorkspaceCreate, HeldWorkspaceCreateOnly, DescriptorWorkspaceCreate, Some(ModelIntentKind::FilesWriteCreate), Some("files.write:create"), Some("Propose creating one bounded workspace file."), UnifiedTurn),
    ServicesReadStatus => ("services.read.status", ServicesReadStatus, Read, SelectedService, AllowlistedService, FixedServiceQuery, Some(ModelIntentKind::ServicesReadStatus), Some("services.read.status"), Some("Read the state of one exact systemd service unit; never change it."), UnifiedTurn),
}

/// Existing separate memory capabilities and reserved plan classifications.
/// These entries do not add tools to TOOL_CATALOGUE or expose a desktop bridge.
pub const AUXILIARY_TIERS: &[(&str, ApprovalTier)] = &[
    ("memory.durable:create", ApprovalTier::Reversible),
    ("memory.durable:edit", ApprovalTier::Reversible),
    ("memory.durable:inspect", ApprovalTier::Read),
    ("memory.durable:recall", ApprovalTier::Read),
    ("memory.durable:delete", ApprovalTier::Authenticated),
    ("memory.durable:export", ApprovalTier::Authenticated),
    ("memory.durable:disable", ApprovalTier::Authenticated),
    ("memory.durable:set_retention", ApprovalTier::Authenticated),
    ("memory.durable:enable", ApprovalTier::Authenticated),
    ("files.plan:apply", ApprovalTier::Reversible),
    ("workspace.plan:move", ApprovalTier::Reversible),
    ("workspace.plan:rename", ApprovalTier::Reversible),
    ("workspace.plan:mkdir", ApprovalTier::Reversible),
];

pub fn approval_tier(capability: &str) -> ApprovalTier {
    TOOL_CATALOGUE
        .iter()
        .find(|s| s.capability.as_str() == capability)
        .map(|s| s.tier)
        .or_else(|| {
            AUXILIARY_TIERS
                .iter()
                .find(|(name, _)| *name == capability)
                .map(|(_, tier)| *tier)
        })
        .unwrap_or_default()
}

pub fn tool_by_name(name: &str) -> Option<&'static ToolSpec> {
    TOOL_CATALOGUE.iter().find(|spec| spec.tool_name == name)
}

pub fn tool_for_model_intent(intent: ModelIntentKind) -> Option<&'static ToolSpec> {
    TOOL_CATALOGUE
        .iter()
        .find(|spec| spec.model_intent == Some(intent))
}

pub fn model_intent_by_name(name: &str) -> Option<ModelIntentKind> {
    TOOL_CATALOGUE
        .iter()
        .find(|spec| spec.model_name == Some(name))?
        .model_intent
}

pub fn workspace_agent_intents() -> impl Iterator<Item = ModelIntentKind> {
    TOOL_CATALOGUE
        .iter()
        .filter(|spec| matches!(spec.tier, ApprovalTier::Read | ApprovalTier::Reversible))
        .filter(|spec| spec.model_exposure == ModelExposure::UnifiedTurn)
        .filter_map(|spec| spec.model_intent)
}

impl ToolRequest {
    /// Exhaustive bridge: adding a request requires selecting a registered kind.
    pub fn tool_kind(&self) -> ToolKind {
        match self {
            Self::SystemUname { .. } => ToolKind::SystemUname,
            Self::SystemOsIdentity { .. } => ToolKind::SystemOsIdentity,
            Self::SystemUptime { .. } => ToolKind::SystemUptime,
            Self::SystemMemorySummary { .. } => ToolKind::SystemMemorySummary,
            Self::SystemStorageSummary { .. } => ToolKind::SystemStorageSummary,
            Self::SystemBatterySummary { .. } => ToolKind::SystemBatterySummary,
            Self::SystemNetworkConnectivity { .. } => ToolKind::SystemNetworkConnectivity,
            Self::ProcessSelf { .. } => ToolKind::ProcessSelf,
            Self::ProcessList { .. } => ToolKind::ProcessList,
            Self::FilesReadContent { .. } => ToolKind::FilesReadContent,
            Self::FilesWriteCreate { .. } => ToolKind::FilesWriteCreate,
            Self::ServicesReadStatus { .. } => ToolKind::ServicesReadStatus,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{ToolRequestWire, TurnIntentCatalogue, validate_provider_completion};
    use std::collections::HashSet;

    #[test]
    fn every_capability_has_a_reviewed_tier_and_unknown_is_authenticated() {
        for spec in TOOL_CATALOGUE {
            assert_eq!(approval_tier(spec.capability.as_str()), spec.tier);
        }
        for capability in [
            Capability::MemoryDurableCreate,
            Capability::MemoryDurableEdit,
            Capability::MemoryDurableInspect,
            Capability::MemoryDurableRecall,
            Capability::MemoryDurableDelete,
            Capability::MemoryDurableExport,
            Capability::MemoryDurableDisable,
            Capability::MemoryDurableSetRetention,
            Capability::MemoryDurableEnable,
        ] {
            assert!(
                AUXILIARY_TIERS
                    .iter()
                    .any(|(name, _)| *name == capability.as_str())
            );
        }
        for name in [
            "workspace.plan:move",
            "workspace.plan:rename",
            "workspace.plan:mkdir",
        ] {
            assert_eq!(approval_tier(name), ApprovalTier::Reversible);
            assert!(tool_by_name(name).is_none());
        }
        assert_eq!(
            approval_tier("unknown.capability"),
            ApprovalTier::Authenticated
        );
    }

    #[test]
    fn registry_names_capabilities_and_model_aliases_are_unique() {
        let mut names = HashSet::new();
        let mut capabilities = std::collections::HashMap::new();
        let mut models = HashSet::new();
        for spec in TOOL_CATALOGUE {
            assert!(names.insert(spec.tool_name));
            let binding = (spec.tier, spec.scope, spec.executor, spec.arguments);
            if let Some(previous) = capabilities.insert(spec.capability, binding) {
                assert_eq!(
                    previous, binding,
                    "capability aliases must preserve every security contract"
                );
            }
            assert_eq!(tool_by_name(spec.tool_name), Some(spec));
            assert_eq!(spec.kind.spec(), spec);
            if let Some(intent) = spec.model_intent {
                let name = spec.model_name.expect("model intent must have a name");
                assert!(models.insert(name));
                assert_eq!(intent.name(), name);
                assert_eq!(model_intent_by_name(name), Some(intent));
                assert_eq!(tool_for_model_intent(intent), Some(spec));
            } else {
                assert_eq!(spec.model_name, None);
                assert_eq!(spec.model_description, None);
                assert_eq!(spec.model_exposure, ModelExposure::ExplicitOnly);
            }
        }
    }

    #[test]
    fn every_registered_wire_uses_its_closed_argument_contract() {
        for spec in TOOL_CATALOGUE {
            if matches!(
                spec.arguments,
                ArgumentContract::FolderQuery | ArgumentContract::FolderMutation
            ) {
                // Folder calls are parsed by the bounded session loop, never the legacy fixed-tool wire.
                assert!(ToolRequestWire::parse_json(&serde_json::json!({"request_id":"catalogue-test","tool":spec.tool_name,"arguments":{}}).to_string()).is_err());
                continue;
            }
            let arguments = match spec.arguments {
                ArgumentContract::FolderQuery | ArgumentContract::FolderMutation => unreachable!(),
                ArgumentContract::Empty => serde_json::json!({}),
                ArgumentContract::SelectedFile => {
                    serde_json::json!({"absolute_path":"/home/blossom/Workspace/note.txt"})
                }
                ArgumentContract::WorkspaceCreate => {
                    serde_json::json!({"name":"note.txt","content":"text, not a command"})
                }
                ArgumentContract::SelectedService => serde_json::json!({"unit":"example.service"}),
            };
            let wire = serde_json::json!({"request_id":"catalogue-test","tool":spec.tool_name,"arguments":arguments});
            assert!(
                ToolRequestWire::parse_json(&wire.to_string()).is_ok(),
                "{}",
                spec.tool_name
            );
            let mut injected = wire.clone();
            injected["arguments"]["command"] = serde_json::json!("/bin/sh");
            assert!(
                ToolRequestWire::parse_json(&injected.to_string()).is_err(),
                "{}",
                spec.tool_name
            );
            let mut injected = wire;
            injected["capability"] = serde_json::json!("root.everything");
            assert!(ToolRequestWire::parse_json(&injected.to_string()).is_err());
        }
    }

    #[test]
    fn no_unimplemented_or_arbitrary_execution_can_be_selected() {
        let catalogue = TurnIntentCatalogue::workspace_agent().unwrap();
        for name in [
            "shell.exec",
            "terminal.run",
            "packages.install",
            "files.delete",
            "workspace.plan.execute",
        ] {
            assert_eq!(tool_by_name(name), None);
            assert_eq!(model_intent_by_name(name), None);
            let wire = serde_json::json!({"request_id":"forged","tool":name,"arguments":{}});
            assert!(ToolRequestWire::parse_json(&wire.to_string()).is_err());
            let proposal =
                serde_json::json!({"kind":"tool_intents","intents":[{"name":name,"arguments":{}}]});
            assert!(
                validate_provider_completion(&serde_json::to_vec(&proposal).unwrap(), &catalogue)
                    .is_err()
            );
        }
    }

    #[test]
    fn evaluated_tool_fixture_matches_the_actual_definitions_and_prompt() {
        let fixture: serde_json::Value = serde_json::from_slice(include_bytes!(
            "../../../tests/fixtures/model_eval/provider.json"
        ))
        .unwrap();
        let tools: Vec<_> = TurnIntentCatalogue::folder_agent_for_qualification()
            .unwrap()
            .iter()
            .map(|intent| serde_json::json!({"type":"function","function":intent.folder_definition()}))
            .collect();
        assert_eq!(fixture["tools"], serde_json::json!(tools));
        assert_eq!(
            fixture["tool_system"],
            crate::model_runtime::TOOL_SYSTEM_PROMPT_V2
        );
    }

    #[test]
    fn unified_projection_contains_only_implemented_reads_and_reversible_tools() {
        let catalogue = TurnIntentCatalogue::folder_agent_for_qualification().unwrap();
        assert_eq!(
            catalogue.iter().count(),
            TOOL_CATALOGUE
                .iter()
                .filter(|s| s.model_exposure == ModelExposure::UnifiedTurn)
                .count()
        );
        for spec in TOOL_CATALOGUE {
            assert!(matches!(
                spec.tier,
                ApprovalTier::Read | ApprovalTier::Reversible
            ));
            assert_eq!(
                catalogue.contains(spec.model_intent.unwrap()),
                spec.model_exposure == ModelExposure::UnifiedTurn
            );
        }
        assert_eq!(model_intent_by_name("blossom.unsupported"), None);
        assert_eq!(
            approval_tier(Capability::FilesPlanApply.as_str()),
            ApprovalTier::Reversible
        );
    }

    #[test]
    fn failed_folder_tools_are_not_exposed_to_the_desktop_model() {
        let shipped = TurnIntentCatalogue::workspace_agent().unwrap();
        assert_eq!(shipped.iter().count(), 12);
        assert!(shipped.iter().all(|intent| !intent.is_folder()));
        assert!(shipped.contains(ModelIntentKind::FilesReadContent));
        assert_eq!(
            crate::model_runtime::TOOL_SYSTEM_PROMPT,
            crate::model_runtime::TOOL_SYSTEM_PROMPT_V1
        );
        for name in [
            "files.list",
            "files.search",
            "files.read",
            "files.organize",
            "files.move_matching",
            "files.trash_matching",
        ] {
            let value =
                serde_json::json!({"kind":"tool_intents","intents":[{"name":name,"arguments":{}}]});
            assert!(
                validate_provider_completion(&serde_json::to_vec(&value).unwrap(), &shipped)
                    .is_err()
            );
        }
    }
    #[test]
    fn model_cannot_supply_scope_or_authority_instead_of_file_data() {
        let catalogue = TurnIntentCatalogue::workspace_agent().unwrap();
        for extra in [
            "capability",
            "scope",
            "approval",
            "executor",
            "program",
            "arguments",
        ] {
            let mut arguments = serde_json::json!({"name":"note.txt","content":"hello"});
            arguments[extra] = serde_json::json!("/etc/passwd");
            let proposal = serde_json::json!({"kind":"tool_intents","intents":[{"name":"files.write:create","arguments":arguments}]});
            assert!(
                validate_provider_completion(&serde_json::to_vec(&proposal).unwrap(), &catalogue)
                    .is_err()
            );
        }
    }
    #[test]
    fn registered_resource_tool_cannot_bypass_its_resolver_as_a_fixed_request() {
        use crate::{ApprovalCapacity, RequestId, RequestOrigin, RequestResolver, SessionContext};
        let capacity = ApprovalCapacity::new(1).unwrap();
        for spec in TOOL_CATALOGUE
            .iter()
            .filter(|spec| spec.arguments != ArgumentContract::Empty)
        {
            let result = RequestResolver::resolve(
                ToolRequestWire::Fixed {
                    request_id: RequestId::parse("forged-fixed".into()).unwrap(),
                    tool: spec.tool_name.into(),
                },
                SessionContext {
                    workspace_root: "/tmp",
                    origin: RequestOrigin::InternalFixed,
                },
                capacity.reserve().unwrap(),
            );
            assert!(result.is_err(), "{}", spec.tool_name);
            assert_eq!(capacity.used(), 0);
        }
    }
}
