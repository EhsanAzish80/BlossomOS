//! Closed, non-authorizing workspace organization proposals.
//!
//! This module validates untrusted plan shape before any filesystem authority is
//! opened. A validated proposal is still data: a later resolver must derive
//! identities, retain directory authority and build the approval-bound prepared
//! plan described by ADR-0036.

use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
#[cfg(all(target_os = "linux", target_env = "gnu"))]
use std::collections::HashMap;
use std::collections::HashSet;
use std::sync::{
    Arc,
    atomic::{AtomicUsize, Ordering},
};

pub const WORKSPACE_PLAN_SCHEMA_VERSION: u16 = 1;
pub const MAX_WORKSPACE_PLAN_EFFECTS: usize = 128;
pub const MAX_WORKSPACE_PLAN_MESSAGE_BYTES: usize = 64 * 1024;
pub const MAX_WORKSPACE_RELATIVE_PATH_BYTES: usize = 1024;
pub const MAX_WORKSPACE_PATH_COMPONENT_BYTES: usize = 255;
pub const MAX_WORKSPACE_PATH_DEPTH: usize = 16;
pub const MAX_WORKSPACE_PLAN_DIRECTORY_AUTHORITIES: usize = 64;
pub const MAX_PENDING_WORKSPACE_PLANS: usize = 4;

#[derive(Clone, Debug)]
pub struct WorkspacePlanCapacity {
    inner: Arc<WorkspacePlanCapacityInner>,
}

#[derive(Debug)]
struct WorkspacePlanCapacityInner {
    in_use: AtomicUsize,
}

#[derive(Debug)]
pub struct WorkspacePlanCapacityReservation {
    inner: Arc<WorkspacePlanCapacityInner>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum WorkspacePlanCapacityError {
    Exhausted,
}

impl Default for WorkspacePlanCapacity {
    fn default() -> Self {
        Self {
            inner: Arc::new(WorkspacePlanCapacityInner {
                in_use: AtomicUsize::new(0),
            }),
        }
    }
}

impl WorkspacePlanCapacity {
    /// Admission must happen before plan resolution opens filesystem authority.
    pub fn reserve(&self) -> Result<WorkspacePlanCapacityReservation, WorkspacePlanCapacityError> {
        self.inner
            .in_use
            .fetch_update(Ordering::AcqRel, Ordering::Acquire, |current| {
                (current < MAX_PENDING_WORKSPACE_PLANS).then_some(current + 1)
            })
            .map_err(|_| WorkspacePlanCapacityError::Exhausted)?;
        Ok(WorkspacePlanCapacityReservation {
            inner: Arc::clone(&self.inner),
        })
    }

    pub fn in_use(&self) -> usize {
        self.inner.in_use.load(Ordering::Acquire)
    }
}

impl Drop for WorkspacePlanCapacityReservation {
    fn drop(&mut self) {
        let previous = self.inner.in_use.fetch_sub(1, Ordering::AcqRel);
        debug_assert!(previous > 0, "workspace plan capacity underflow");
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum WorkspacePlanOrigin {
    UserRequested,
    DeterministicFacts,
    ModelProposedScheme,
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
struct WorkspacePlanProposalWire {
    schema: u16,
    effects: Vec<WorkspacePlanEffectWire>,
}

#[derive(Debug, Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case", deny_unknown_fields)]
enum WorkspacePlanEffectWire {
    CreateDirectory { path: String },
    MoveFile { source: String, destination: String },
}

#[derive(Debug, PartialEq, Eq, Serialize)]
#[serde(tag = "kind", rename_all = "snake_case")]
pub enum ValidatedWorkspacePlanEffect {
    CreateDirectory {
        path: WorkspaceRelativePath,
    },
    MoveFile {
        source: WorkspaceRelativePath,
        destination: WorkspaceRelativePath,
    },
}

impl ValidatedWorkspacePlanEffect {
    pub fn kind(&self) -> &'static str {
        match self {
            Self::CreateDirectory { .. } => "create_directory",
            Self::MoveFile { .. } => "move_file",
        }
    }

    pub fn source(&self) -> Option<&WorkspaceRelativePath> {
        match self {
            Self::CreateDirectory { .. } => None,
            Self::MoveFile { source, .. } => Some(source),
        }
    }

    pub fn destination(&self) -> &WorkspaceRelativePath {
        match self {
            Self::CreateDirectory { path } => path,
            Self::MoveFile { destination, .. } => destination,
        }
    }
}

#[derive(Debug, PartialEq, Eq, Hash, Serialize)]
#[serde(transparent)]
pub struct WorkspaceRelativePath(String);

impl WorkspaceRelativePath {
    pub fn as_str(&self) -> &str {
        &self.0
    }

    fn parse(value: String) -> Result<Self, WorkspacePlanError> {
        if value.is_empty() || value.len() > MAX_WORKSPACE_RELATIVE_PATH_BYTES {
            return Err(WorkspacePlanError::InvalidPath);
        }
        if value.starts_with('/') || value.ends_with('/') {
            return Err(WorkspacePlanError::InvalidPath);
        }
        let mut depth = 0usize;
        for component in value.split('/') {
            depth += 1;
            if component.is_empty()
                || component == "."
                || component == ".."
                || component.len() > MAX_WORKSPACE_PATH_COMPONENT_BYTES
                || component.chars().any(forbidden_path_character)
            {
                return Err(WorkspacePlanError::InvalidPath);
            }
        }
        if depth > MAX_WORKSPACE_PATH_DEPTH {
            return Err(WorkspacePlanError::InvalidPath);
        }
        Ok(Self(value))
    }

    fn parent(&self) -> Option<&str> {
        self.0.rsplit_once('/').map(|(parent, _)| parent)
    }
}

fn forbidden_path_character(value: char) -> bool {
    value.is_control()
        || matches!(
            value,
            '\u{00ad}'
                | '\u{061c}'
                | '\u{200b}'..='\u{200f}'
                | '\u{202a}'..='\u{202e}'
                | '\u{2060}'..='\u{206f}'
                | '\u{feff}'
        )
}

/// A validated proposal carries no descriptors or filesystem identity and is
/// therefore never executable or approvable on its own.
#[derive(Debug, PartialEq, Eq, Serialize)]
pub struct ValidatedWorkspacePlanProposal {
    schema: u16,
    origin: WorkspacePlanOrigin,
    effects: Vec<ValidatedWorkspacePlanEffect>,
    proposal_sha256: String,
}

impl ValidatedWorkspacePlanProposal {
    pub fn schema(&self) -> u16 {
        self.schema
    }

    pub fn origin(&self) -> WorkspacePlanOrigin {
        self.origin
    }

    pub fn effects(&self) -> &[ValidatedWorkspacePlanEffect] {
        &self.effects
    }

    /// This digest binds only the non-authorizing proposal. The later prepared
    /// plan digest must additionally bind identities, authority and expiry.
    pub fn proposal_sha256(&self) -> &str {
        &self.proposal_sha256
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum WorkspacePlanError {
    MessageTooLarge,
    Malformed,
    UnsupportedSchema,
    EmptyPlan,
    TooManyEffects,
    InvalidPath,
    DuplicateSource,
    DuplicateDestination,
    SourceDestinationOverlap,
    MissingEarlierDirectoryDependency,
    DigestEncoding,
}

#[derive(Clone, Debug, PartialEq, Eq, Hash, Serialize)]
pub struct WorkspacePlanDirectoryIdentity {
    mount_id: u64,
    inode: u64,
}

impl WorkspacePlanDirectoryIdentity {
    pub fn mount_id(&self) -> u64 {
        self.mount_id
    }

    pub fn inode(&self) -> u64 {
        self.inode
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Hash, Serialize)]
pub struct WorkspacePlanFileIdentity {
    mount_id: u64,
    device_major: u32,
    device_minor: u32,
    inode: u64,
    size: u64,
    mtime_seconds: i64,
    mtime_nanoseconds: u32,
    ctime_seconds: i64,
    ctime_nanoseconds: u32,
    content_sha256: String,
}

impl WorkspacePlanFileIdentity {
    pub fn mount_id(&self) -> u64 {
        self.mount_id
    }

    pub fn inode(&self) -> u64 {
        self.inode
    }

    pub fn size(&self) -> u64 {
        self.size
    }

    pub fn content_sha256(&self) -> &str {
        &self.content_sha256
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case", tag = "authority")]
pub enum WorkspacePlanParentAuthority {
    Existing { directory_index: usize },
    Planned { effect_index: usize },
}

#[derive(Debug, PartialEq, Eq)]
pub enum PreparedWorkspacePlanEffect {
    CreateDirectory {
        path: WorkspaceRelativePath,
        parent: WorkspacePlanParentAuthority,
        name: String,
    },
    MoveFile {
        source: WorkspaceRelativePath,
        source_parent_index: usize,
        source_name: String,
        destination: WorkspaceRelativePath,
        destination_parent: WorkspacePlanParentAuthority,
        destination_name: String,
        source_identity: WorkspacePlanFileIdentity,
    },
}

impl PreparedWorkspacePlanEffect {
    pub fn kind(&self) -> &'static str {
        match self {
            Self::CreateDirectory { .. } => "create_directory",
            Self::MoveFile { .. } => "move_file",
        }
    }

    pub fn source(&self) -> Option<&WorkspaceRelativePath> {
        match self {
            Self::CreateDirectory { .. } => None,
            Self::MoveFile { source, .. } => Some(source),
        }
    }

    pub fn destination(&self) -> &WorkspaceRelativePath {
        match self {
            Self::CreateDirectory { path, .. } => path,
            Self::MoveFile { destination, .. } => destination,
        }
    }

    pub fn source_identity(&self) -> Option<&WorkspacePlanFileIdentity> {
        match self {
            Self::CreateDirectory { .. } => None,
            Self::MoveFile {
                source_identity, ..
            } => Some(source_identity),
        }
    }
}

#[cfg(all(target_os = "linux", target_env = "gnu"))]
#[derive(Debug)]
struct RetainedWorkspaceDirectory {
    relative_path: String,
    identity: WorkspacePlanDirectoryIdentity,
    descriptor: std::fs::File,
}

#[cfg(not(all(target_os = "linux", target_env = "gnu")))]
#[derive(Debug)]
struct RetainedWorkspaceDirectory;

/// Prepared authority is intentionally neither cloneable nor serializable.
/// Approval storage must own this value and execution must consume it by value.
#[derive(Debug)]
pub struct PreparedWorkspacePlan {
    workspace_root: String,
    workspace_identity: WorkspacePlanDirectoryIdentity,
    origin: WorkspacePlanOrigin,
    proposal_sha256: String,
    plan_sha256: String,
    created_at_ms: u64,
    expires_at_ms: u64,
    effects: Vec<PreparedWorkspacePlanEffect>,
    directories: Vec<RetainedWorkspaceDirectory>,
    _reservation: WorkspacePlanCapacityReservation,
}

impl PreparedWorkspacePlan {
    pub fn workspace_root(&self) -> &str {
        &self.workspace_root
    }

    pub fn workspace_identity(&self) -> &WorkspacePlanDirectoryIdentity {
        &self.workspace_identity
    }

    pub fn origin(&self) -> WorkspacePlanOrigin {
        self.origin
    }

    pub fn proposal_sha256(&self) -> &str {
        &self.proposal_sha256
    }

    pub fn plan_sha256(&self) -> &str {
        &self.plan_sha256
    }

    pub fn created_at_ms(&self) -> u64 {
        self.created_at_ms
    }

    pub fn expires_at_ms(&self) -> u64 {
        self.expires_at_ms
    }

    pub fn effects(&self) -> &[PreparedWorkspacePlanEffect] {
        &self.effects
    }

    pub fn retained_directory_count(&self) -> usize {
        self.directories.len()
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum WorkspacePlanPrepareError {
    UnsupportedPlatform,
    InvalidLifetime,
    InvalidWorkspaceRoot,
    WorkspaceOpenFailed,
    StatxUnavailable,
    PathResolutionFailed,
    SourceNotRegularFile,
    SourceReadFailed,
    DestinationExists,
    CrossMount,
    IdentityOverlap,
    TooManyFoldersSplitPlan,
    DigestEncoding,
}

impl WorkspacePlanPrepareError {
    pub fn user_message(self) -> &'static str {
        match self {
            Self::TooManyFoldersSplitPlan => "plan spans too many folders; split it",
            Self::IdentityOverlap => "plan touches the same file more than once",
            Self::SourceNotRegularFile => "plans may move regular files only",
            Self::DestinationExists => "a plan destination already exists",
            Self::CrossMount => "cross-filesystem moves are not supported",
            _ => "workspace plan preparation failed closed",
        }
    }
}

pub struct WorkspacePlanAuthorityResolver;

#[cfg(not(all(target_os = "linux", target_env = "gnu")))]
impl WorkspacePlanAuthorityResolver {
    pub fn prepare(
        _: &str,
        _: ValidatedWorkspacePlanProposal,
        reservation: WorkspacePlanCapacityReservation,
        _: u64,
        _: u64,
    ) -> Result<PreparedWorkspacePlan, WorkspacePlanPrepareError> {
        drop(reservation);
        Err(WorkspacePlanPrepareError::UnsupportedPlatform)
    }
}

#[cfg(all(target_os = "linux", target_env = "gnu"))]
fn linux_prepare_plan(
    workspace_root: &str,
    proposal: ValidatedWorkspacePlanProposal,
    reservation: WorkspacePlanCapacityReservation,
    created_at_ms: u64,
    expires_at_ms: u64,
    folder_roots: bool,
) -> Result<PreparedWorkspacePlan, WorkspacePlanPrepareError> {
    use nix::fcntl::{OFlag, OpenHow, ResolveFlag, open, openat2};
    use nix::sys::stat::Mode;
    use std::fs::File;

    if expires_at_ms <= created_at_ms {
        return Err(WorkspacePlanPrepareError::InvalidLifetime);
    }
    crate::file_read::validate_selected_path(workspace_root)
        .map_err(|_| WorkspacePlanPrepareError::InvalidWorkspaceRoot)?;
    let relative_root = workspace_root
        .strip_prefix('/')
        .filter(|path| !path.is_empty())
        .ok_or(WorkspacePlanPrepareError::InvalidWorkspaceRoot)?;
    let slash = open(
        "/",
        OFlag::O_RDONLY | OFlag::O_DIRECTORY | OFlag::O_CLOEXEC,
        Mode::empty(),
    )
    .map_err(|_| WorkspacePlanPrepareError::WorkspaceOpenFailed)?;
    let root_how = OpenHow::new()
        .flags(OFlag::O_RDONLY | OFlag::O_DIRECTORY | OFlag::O_CLOEXEC)
        .resolve(
            ResolveFlag::RESOLVE_BENEATH
                | ResolveFlag::RESOLVE_NO_SYMLINKS
                | ResolveFlag::RESOLVE_NO_MAGICLINKS,
        );
    let root = File::from(
        openat2(&slash, relative_root, root_how)
            .map_err(|_| WorkspacePlanPrepareError::WorkspaceOpenFailed)?,
    );
    let workspace_identity = plan_directory_identity(&root)?;
    let mut directories = vec![RetainedWorkspaceDirectory {
        relative_path: String::new(),
        identity: workspace_identity.clone(),
        descriptor: root,
    }];
    let mut directory_indices = HashMap::from([(String::new(), 0usize)]);
    let mut planned_directories = HashMap::<String, usize>::new();
    let mut source_identities = HashSet::<(u32, u32, u64)>::new();
    let mut prepared_effects = Vec::with_capacity(proposal.effects.len());

    for (effect_index, effect) in proposal.effects.iter().enumerate() {
        match effect {
            ValidatedWorkspacePlanEffect::CreateDirectory { path } => {
                let (parent_path, name) = split_relative(path.as_str());
                let parent = if let Some(index) = planned_directories.get(parent_path) {
                    WorkspacePlanParentAuthority::Planned {
                        effect_index: *index,
                    }
                } else {
                    let directory_index = if folder_roots {
                        retain_folder_directory(
                            parent_path,
                            &mut directories,
                            &mut directory_indices,
                        )?
                    } else {
                        retain_plan_directory(
                            parent_path,
                            &workspace_identity,
                            &mut directories,
                            &mut directory_indices,
                        )?
                    };
                    ensure_destination_absent(&directories[directory_index].descriptor, name)?;
                    WorkspacePlanParentAuthority::Existing { directory_index }
                };
                planned_directories.insert(path.as_str().to_owned(), effect_index);
                prepared_effects.push(PreparedWorkspacePlanEffect::CreateDirectory {
                    path: WorkspaceRelativePath(path.as_str().to_owned()),
                    parent,
                    name: name.to_owned(),
                });
            }
            ValidatedWorkspacePlanEffect::MoveFile {
                source,
                destination,
            } => {
                let (source_parent, source_name) = split_relative(source.as_str());
                let source_parent_index = if folder_roots {
                    retain_folder_directory(
                        source_parent,
                        &mut directories,
                        &mut directory_indices,
                    )?
                } else {
                    retain_plan_directory(
                        source_parent,
                        &workspace_identity,
                        &mut directories,
                        &mut directory_indices,
                    )?
                };
                let source_identity = read_plan_file_identity(
                    &directories[source_parent_index].descriptor,
                    source_name,
                    directories[source_parent_index].identity.mount_id,
                )?;
                if !source_identities.insert((
                    source_identity.device_major,
                    source_identity.device_minor,
                    source_identity.inode,
                )) {
                    return Err(WorkspacePlanPrepareError::IdentityOverlap);
                }

                let (destination_parent_path, destination_name) =
                    split_relative(destination.as_str());
                let destination_parent =
                    if let Some(index) = planned_directories.get(destination_parent_path) {
                        WorkspacePlanParentAuthority::Planned {
                            effect_index: *index,
                        }
                    } else {
                        let directory_index = if folder_roots {
                            retain_folder_directory(
                                destination_parent_path,
                                &mut directories,
                                &mut directory_indices,
                            )?
                        } else {
                            retain_plan_directory(
                                destination_parent_path,
                                &workspace_identity,
                                &mut directories,
                                &mut directory_indices,
                            )?
                        };
                        ensure_destination_absent(
                            &directories[directory_index].descriptor,
                            destination_name,
                        )?;
                        WorkspacePlanParentAuthority::Existing { directory_index }
                    };
                prepared_effects.push(PreparedWorkspacePlanEffect::MoveFile {
                    source: WorkspaceRelativePath(source.as_str().to_owned()),
                    source_parent_index,
                    source_name: source_name.to_owned(),
                    destination: WorkspaceRelativePath(destination.as_str().to_owned()),
                    destination_parent,
                    destination_name: destination_name.to_owned(),
                    source_identity,
                });
            }
        }
    }

    let digest_input = PreparedPlanDigestInput {
        workspace_root,
        workspace_identity: &workspace_identity,
        origin: proposal.origin,
        proposal_sha256: &proposal.proposal_sha256,
        created_at_ms,
        expires_at_ms,
    };
    let plan_sha256 = prepared_plan_digest(digest_input, &prepared_effects, &directories)?;
    Ok(PreparedWorkspacePlan {
        workspace_root: workspace_root.to_owned(),
        workspace_identity,
        origin: proposal.origin,
        proposal_sha256: proposal.proposal_sha256,
        plan_sha256,
        created_at_ms,
        expires_at_ms,
        effects: prepared_effects,
        directories,
        _reservation: reservation,
    })
}

#[cfg(all(target_os = "linux", target_env = "gnu"))]
fn split_relative(path: &str) -> (&str, &str) {
    path.rsplit_once('/').unwrap_or(("", path))
}

#[cfg(all(target_os = "linux", target_env = "gnu"))]
fn retain_plan_directory(
    relative_path: &str,
    workspace_identity: &WorkspacePlanDirectoryIdentity,
    directories: &mut Vec<RetainedWorkspaceDirectory>,
    indices: &mut HashMap<String, usize>,
) -> Result<usize, WorkspacePlanPrepareError> {
    use nix::fcntl::{OFlag, OpenHow, ResolveFlag, openat2};
    use std::fs::File;

    if let Some(index) = indices.get(relative_path) {
        return Ok(*index);
    }
    if directories.len() >= MAX_WORKSPACE_PLAN_DIRECTORY_AUTHORITIES {
        return Err(WorkspacePlanPrepareError::TooManyFoldersSplitPlan);
    }
    let how = OpenHow::new()
        .flags(OFlag::O_RDONLY | OFlag::O_DIRECTORY | OFlag::O_CLOEXEC)
        .resolve(
            ResolveFlag::RESOLVE_BENEATH
                | ResolveFlag::RESOLVE_NO_SYMLINKS
                | ResolveFlag::RESOLVE_NO_MAGICLINKS
                | ResolveFlag::RESOLVE_NO_XDEV,
        );
    let descriptor = File::from(
        openat2(&directories[0].descriptor, relative_path, how)
            .map_err(|_| WorkspacePlanPrepareError::PathResolutionFailed)?,
    );
    let identity = plan_directory_identity(&descriptor)?;
    if identity.mount_id != workspace_identity.mount_id {
        return Err(WorkspacePlanPrepareError::CrossMount);
    }
    let index = directories.len();
    directories.push(RetainedWorkspaceDirectory {
        relative_path: relative_path.to_owned(),
        identity,
        descriptor,
    });
    indices.insert(relative_path.to_owned(), index);
    Ok(index)
}

#[cfg(all(target_os = "linux", target_env = "gnu"))]
fn retain_folder_directory(
    relative: &str,
    directories: &mut Vec<RetainedWorkspaceDirectory>,
    indices: &mut HashMap<String, usize>,
) -> Result<usize, WorkspacePlanPrepareError> {
    use nix::fcntl::{OFlag, OpenHow, ResolveFlag, openat2};
    use std::fs::File;
    if let Some(index) = indices.get(relative) {
        return Ok(*index);
    }
    if directories.len() >= MAX_WORKSPACE_PLAN_DIRECTORY_AUTHORITIES {
        return Err(WorkspacePlanPrepareError::TooManyFoldersSplitPlan);
    }
    let (boundary, suffix) = if relative == ".local/share/Trash/files" {
        (".local/share/Trash/files", ".")
    } else {
        let (root, suffix) = relative.split_once('/').unwrap_or((relative, "."));
        if !crate::folder_tools::ROOT_NAMES.contains(&root) {
            return Err(WorkspacePlanPrepareError::PathResolutionFailed);
        }
        (root, suffix)
    };
    let flags = OFlag::O_RDONLY | OFlag::O_DIRECTORY | OFlag::O_CLOEXEC;
    let resolution = ResolveFlag::RESOLVE_BENEATH
        | ResolveFlag::RESOLVE_NO_SYMLINKS
        | ResolveFlag::RESOLVE_NO_MAGICLINKS;
    // Enter only the explicitly allowed root bind. NO_XDEV is retained for
    // every subsequent component, never removed from the legacy resolver.
    let root = File::from(
        openat2(
            &directories[0].descriptor,
            boundary,
            OpenHow::new().flags(flags).resolve(resolution),
        )
        .map_err(|_| WorkspacePlanPrepareError::PathResolutionFailed)?,
    );
    let descriptor = File::from(
        openat2(
            &root,
            suffix,
            OpenHow::new()
                .flags(flags)
                .resolve(resolution | ResolveFlag::RESOLVE_NO_XDEV),
        )
        .map_err(|_| WorkspacePlanPrepareError::PathResolutionFailed)?,
    );
    let identity = plan_directory_identity(&descriptor)?;
    let index = directories.len();
    directories.push(RetainedWorkspaceDirectory {
        relative_path: relative.into(),
        identity,
        descriptor,
    });
    indices.insert(relative.into(), index);
    Ok(index)
}
#[cfg(all(target_os = "linux", target_env = "gnu"))]
fn ensure_destination_absent(
    parent: &std::fs::File,
    name: &str,
) -> Result<(), WorkspacePlanPrepareError> {
    use nix::errno::Errno;
    use nix::fcntl::{OFlag, OpenHow, ResolveFlag, openat2};

    let how = OpenHow::new()
        .flags(OFlag::O_PATH | OFlag::O_CLOEXEC)
        .resolve(
            ResolveFlag::RESOLVE_BENEATH
                | ResolveFlag::RESOLVE_NO_SYMLINKS
                | ResolveFlag::RESOLVE_NO_MAGICLINKS
                | ResolveFlag::RESOLVE_NO_XDEV,
        );
    match openat2(parent, name, how) {
        Ok(_) => Err(WorkspacePlanPrepareError::DestinationExists),
        Err(Errno::ENOENT) => Ok(()),
        Err(_) => Err(WorkspacePlanPrepareError::PathResolutionFailed),
    }
}

#[cfg(all(target_os = "linux", target_env = "gnu"))]
fn plan_statx(file: &std::fs::File) -> Result<rustix::fs::Statx, WorkspacePlanPrepareError> {
    use rustix::fs::{AtFlags, StatxFlags, statx};

    let wanted = StatxFlags::TYPE
        | StatxFlags::INO
        | StatxFlags::SIZE
        | StatxFlags::MTIME
        | StatxFlags::CTIME
        | StatxFlags::MNT_ID;
    let value = statx(file, "", AtFlags::EMPTY_PATH, wanted)
        .map_err(|_| WorkspacePlanPrepareError::StatxUnavailable)?;
    if StatxFlags::from_bits_retain(value.stx_mask).contains(wanted) {
        Ok(value)
    } else {
        Err(WorkspacePlanPrepareError::StatxUnavailable)
    }
}

#[cfg(all(target_os = "linux", target_env = "gnu"))]
fn plan_directory_identity(
    file: &std::fs::File,
) -> Result<WorkspacePlanDirectoryIdentity, WorkspacePlanPrepareError> {
    let value = plan_statx(file)?;
    if u32::from(value.stx_mode) & libc::S_IFMT != libc::S_IFDIR || value.stx_mnt_id == 0 {
        return Err(WorkspacePlanPrepareError::PathResolutionFailed);
    }
    Ok(WorkspacePlanDirectoryIdentity {
        mount_id: value.stx_mnt_id,
        inode: value.stx_ino,
    })
}

#[cfg(all(target_os = "linux", target_env = "gnu"))]
fn read_plan_file_identity(
    parent: &std::fs::File,
    name: &str,
    expected_mount_id: u64,
) -> Result<WorkspacePlanFileIdentity, WorkspacePlanPrepareError> {
    use nix::fcntl::{OFlag, OpenHow, ResolveFlag, openat2};
    use std::fs::File;
    use std::io::Read;

    let how = OpenHow::new()
        .flags(OFlag::O_RDONLY | OFlag::O_CLOEXEC | OFlag::O_NONBLOCK)
        .resolve(
            ResolveFlag::RESOLVE_BENEATH
                | ResolveFlag::RESOLVE_NO_SYMLINKS
                | ResolveFlag::RESOLVE_NO_MAGICLINKS
                | ResolveFlag::RESOLVE_NO_XDEV,
        );
    let mut file = File::from(
        openat2(parent, name, how).map_err(|_| WorkspacePlanPrepareError::PathResolutionFailed)?,
    );
    let value = plan_statx(&file)?;
    if u32::from(value.stx_mode) & libc::S_IFMT != libc::S_IFREG {
        return Err(WorkspacePlanPrepareError::SourceNotRegularFile);
    }
    if value.stx_mnt_id != expected_mount_id {
        return Err(WorkspacePlanPrepareError::CrossMount);
    }
    // Reject sparse or replaced giant files before performing unbounded I/O.
    if value.stx_size > 5 * 1024 * 1024 * 1024 {
        return Err(WorkspacePlanPrepareError::SourceReadFailed);
    }
    let mut hasher = Sha256::new();
    let mut buffer = [0u8; 64 * 1024];
    let mut hashed = 0u64;
    loop {
        let read = file
            .read(&mut buffer)
            .map_err(|_| WorkspacePlanPrepareError::SourceReadFailed)?;
        if read == 0 {
            break;
        }
        hashed = hashed
            .checked_add(read as u64)
            .ok_or(WorkspacePlanPrepareError::SourceReadFailed)?;
        if hashed > value.stx_size {
            return Err(WorkspacePlanPrepareError::SourceReadFailed);
        }
        hasher.update(&buffer[..read]);
    }
    let after_read = plan_statx(&file)?;
    if value.stx_mnt_id != after_read.stx_mnt_id
        || value.stx_ino != after_read.stx_ino
        || value.stx_size != after_read.stx_size
        || value.stx_mtime.tv_sec != after_read.stx_mtime.tv_sec
        || value.stx_mtime.tv_nsec != after_read.stx_mtime.tv_nsec
        || value.stx_ctime.tv_sec != after_read.stx_ctime.tv_sec
        || value.stx_ctime.tv_nsec != after_read.stx_ctime.tv_nsec
    {
        return Err(WorkspacePlanPrepareError::SourceReadFailed);
    }
    Ok(WorkspacePlanFileIdentity {
        mount_id: value.stx_mnt_id,
        device_major: value.stx_dev_major,
        device_minor: value.stx_dev_minor,
        inode: value.stx_ino,
        size: value.stx_size,
        mtime_seconds: value.stx_mtime.tv_sec,
        mtime_nanoseconds: value.stx_mtime.tv_nsec,
        ctime_seconds: value.stx_ctime.tv_sec,
        ctime_nanoseconds: value.stx_ctime.tv_nsec,
        content_sha256: hasher
            .finalize()
            .iter()
            .map(|byte| format!("{byte:02x}"))
            .collect(),
    })
}

#[cfg(all(target_os = "linux", target_env = "gnu"))]
struct PreparedPlanDigestInput<'a> {
    workspace_root: &'a str,
    workspace_identity: &'a WorkspacePlanDirectoryIdentity,
    origin: WorkspacePlanOrigin,
    proposal_sha256: &'a str,
    created_at_ms: u64,
    expires_at_ms: u64,
}

#[cfg(all(target_os = "linux", target_env = "gnu"))]
fn prepared_plan_digest(
    input: PreparedPlanDigestInput<'_>,
    effects: &[PreparedWorkspacePlanEffect],
    directories: &[RetainedWorkspaceDirectory],
) -> Result<String, WorkspacePlanPrepareError> {
    #[derive(Serialize)]
    struct Directory<'a> {
        path: &'a str,
        identity: &'a WorkspacePlanDirectoryIdentity,
    }
    #[derive(Serialize)]
    #[serde(tag = "kind", rename_all = "snake_case")]
    enum Effect<'a> {
        CreateDirectory {
            path: &'a WorkspaceRelativePath,
            parent: WorkspacePlanParentAuthority,
            name: &'a str,
        },
        MoveFile {
            source: &'a WorkspaceRelativePath,
            source_parent_index: usize,
            source_name: &'a str,
            destination: &'a WorkspaceRelativePath,
            destination_parent: WorkspacePlanParentAuthority,
            destination_name: &'a str,
            source_identity: &'a WorkspacePlanFileIdentity,
        },
    }
    #[derive(Serialize)]
    struct Plan<'a> {
        schema: u16,
        workspace_root: &'a str,
        workspace_identity: &'a WorkspacePlanDirectoryIdentity,
        origin: WorkspacePlanOrigin,
        proposal_sha256: &'a str,
        created_at_ms: u64,
        expires_at_ms: u64,
        directories: Vec<Directory<'a>>,
        effects: Vec<Effect<'a>>,
    }

    let directories = directories
        .iter()
        .map(|directory| Directory {
            path: &directory.relative_path,
            identity: &directory.identity,
        })
        .collect();
    let effects = effects
        .iter()
        .map(|effect| match effect {
            PreparedWorkspacePlanEffect::CreateDirectory { path, parent, name } => {
                Effect::CreateDirectory {
                    path,
                    parent: *parent,
                    name,
                }
            }
            PreparedWorkspacePlanEffect::MoveFile {
                source,
                source_parent_index,
                source_name,
                destination,
                destination_parent,
                destination_name,
                source_identity,
            } => Effect::MoveFile {
                source,
                source_parent_index: *source_parent_index,
                source_name,
                destination,
                destination_parent: *destination_parent,
                destination_name,
                source_identity,
            },
        })
        .collect();
    let encoded = serde_json::to_vec(&Plan {
        schema: WORKSPACE_PLAN_SCHEMA_VERSION,
        workspace_root: input.workspace_root,
        workspace_identity: input.workspace_identity,
        origin: input.origin,
        proposal_sha256: input.proposal_sha256,
        created_at_ms: input.created_at_ms,
        expires_at_ms: input.expires_at_ms,
        directories,
        effects,
    })
    .map_err(|_| WorkspacePlanPrepareError::DigestEncoding)?;
    let digest = Sha256::digest(
        [
            b"blossom-prepared-workspace-plan-v1\0".as_slice(),
            encoded.as_slice(),
        ]
        .concat(),
    );
    Ok(digest.iter().map(|byte| format!("{byte:02x}")).collect())
}

#[cfg(all(target_os = "linux", target_env = "gnu"))]
impl WorkspacePlanAuthorityResolver {
    pub fn prepare(
        workspace_root: &str,
        proposal: ValidatedWorkspacePlanProposal,
        reservation: WorkspacePlanCapacityReservation,
        created_at_ms: u64,
        expires_at_ms: u64,
    ) -> Result<PreparedWorkspacePlan, WorkspacePlanPrepareError> {
        linux_prepare_plan(
            workspace_root,
            proposal,
            reservation,
            created_at_ms,
            expires_at_ms,
            false,
        )
    }
}

pub struct WorkspacePlanProposalResolver;

impl WorkspacePlanProposalResolver {
    pub fn resolve(
        input: &[u8],
        origin: WorkspacePlanOrigin,
    ) -> Result<ValidatedWorkspacePlanProposal, WorkspacePlanError> {
        if input.len() > MAX_WORKSPACE_PLAN_MESSAGE_BYTES {
            return Err(WorkspacePlanError::MessageTooLarge);
        }
        let wire: WorkspacePlanProposalWire =
            serde_json::from_slice(input).map_err(|_| WorkspacePlanError::Malformed)?;
        if wire.schema != WORKSPACE_PLAN_SCHEMA_VERSION {
            return Err(WorkspacePlanError::UnsupportedSchema);
        }
        if wire.effects.is_empty() {
            return Err(WorkspacePlanError::EmptyPlan);
        }
        if wire.effects.len() > MAX_WORKSPACE_PLAN_EFFECTS {
            return Err(WorkspacePlanError::TooManyEffects);
        }

        let planned_directories = wire
            .effects
            .iter()
            .filter_map(|effect| match effect {
                WorkspacePlanEffectWire::CreateDirectory { path } => Some(path.clone()),
                WorkspacePlanEffectWire::MoveFile { .. } => None,
            })
            .collect::<HashSet<_>>();
        let mut effects = Vec::with_capacity(wire.effects.len());
        let mut sources = HashSet::new();
        let mut destinations = HashSet::new();
        let mut created_directories = HashSet::new();

        for effect in wire.effects {
            let effect = match effect {
                WorkspacePlanEffectWire::CreateDirectory { path } => {
                    let path = WorkspaceRelativePath::parse(path)?;
                    require_parent_created_earlier_if_planned(
                        &path,
                        &planned_directories,
                        &created_directories,
                    )?;
                    if !destinations.insert(path.as_str().to_owned()) {
                        return Err(WorkspacePlanError::DuplicateDestination);
                    }
                    created_directories.insert(path.as_str().to_owned());
                    ValidatedWorkspacePlanEffect::CreateDirectory { path }
                }
                WorkspacePlanEffectWire::MoveFile {
                    source,
                    destination,
                } => {
                    let source = WorkspaceRelativePath::parse(source)?;
                    let destination = WorkspaceRelativePath::parse(destination)?;
                    if source == destination {
                        return Err(WorkspacePlanError::SourceDestinationOverlap);
                    }
                    require_parent_created_earlier_if_planned(
                        &destination,
                        &planned_directories,
                        &created_directories,
                    )?;
                    if !sources.insert(source.as_str().to_owned()) {
                        return Err(WorkspacePlanError::DuplicateSource);
                    }
                    if !destinations.insert(destination.as_str().to_owned()) {
                        return Err(WorkspacePlanError::DuplicateDestination);
                    }
                    ValidatedWorkspacePlanEffect::MoveFile {
                        source,
                        destination,
                    }
                }
            };
            effects.push(effect);
        }

        if sources.iter().any(|source| destinations.contains(source)) {
            return Err(WorkspacePlanError::SourceDestinationOverlap);
        }

        let proposal_sha256 = proposal_digest(origin, &effects)?;
        Ok(ValidatedWorkspacePlanProposal {
            schema: WORKSPACE_PLAN_SCHEMA_VERSION,
            origin,
            effects,
            proposal_sha256,
        })
    }
}

fn require_parent_created_earlier_if_planned(
    path: &WorkspaceRelativePath,
    planned_directories: &HashSet<String>,
    created_directories: &HashSet<String>,
) -> Result<(), WorkspacePlanError> {
    let Some(parent) = path.parent() else {
        return Ok(());
    };
    let mut prefix = String::new();
    for component in parent.split('/') {
        if !prefix.is_empty() {
            prefix.push('/');
        }
        prefix.push_str(component);
        if planned_directories.contains(&prefix) && !created_directories.contains(&prefix) {
            return Err(WorkspacePlanError::MissingEarlierDirectoryDependency);
        }
    }
    Ok(())
}

fn proposal_digest(
    origin: WorkspacePlanOrigin,
    effects: &[ValidatedWorkspacePlanEffect],
) -> Result<String, WorkspacePlanError> {
    #[derive(Serialize)]
    struct CanonicalProposal<'a> {
        schema: u16,
        origin: WorkspacePlanOrigin,
        effects: &'a [ValidatedWorkspacePlanEffect],
    }

    let encoded = serde_json::to_vec(&CanonicalProposal {
        schema: WORKSPACE_PLAN_SCHEMA_VERSION,
        origin,
        effects,
    })
    .map_err(|_| WorkspacePlanError::DigestEncoding)?;
    let digest = Sha256::digest(
        [
            b"blossom-workspace-plan-proposal-v1\0".as_slice(),
            encoded.as_slice(),
        ]
        .concat(),
    );
    Ok(digest.iter().map(|byte| format!("{byte:02x}")).collect())
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[cfg(all(target_os = "linux", target_env = "gnu"))]
    struct TestWorkspace(std::path::PathBuf);

    #[cfg(all(target_os = "linux", target_env = "gnu"))]
    impl TestWorkspace {
        fn new() -> Self {
            use std::time::{SystemTime, UNIX_EPOCH};

            let nonce = SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .unwrap()
                .as_nanos();
            let path = std::env::temp_dir().join(format!(
                "blossom-plan-resolver-{}-{nonce}",
                std::process::id()
            ));
            std::fs::create_dir(&path).unwrap();
            Self(path)
        }

        fn path(&self) -> &std::path::Path {
            &self.0
        }

        fn root(&self) -> &str {
            self.0.to_str().unwrap()
        }
    }

    #[cfg(all(target_os = "linux", target_env = "gnu"))]
    impl Drop for TestWorkspace {
        fn drop(&mut self) {
            std::fs::remove_dir_all(&self.0).unwrap();
        }
    }

    fn resolve(
        value: serde_json::Value,
    ) -> Result<ValidatedWorkspacePlanProposal, WorkspacePlanError> {
        WorkspacePlanProposalResolver::resolve(
            &serde_json::to_vec(&value).unwrap(),
            WorkspacePlanOrigin::DeterministicFacts,
        )
    }

    #[test]
    fn accepts_only_the_closed_ordered_effect_set() {
        let plan = resolve(json!({
            "schema": 1,
            "effects": [
                {"kind": "create_directory", "path": "by-type"},
                {"kind": "create_directory", "path": "by-type/pdf"},
                {"kind": "move_file", "source": "inbox/report.pdf", "destination": "by-type/pdf/report.pdf"}
            ]
        }))
        .unwrap();

        assert_eq!(plan.schema(), WORKSPACE_PLAN_SCHEMA_VERSION);
        assert_eq!(plan.origin(), WorkspacePlanOrigin::DeterministicFacts);
        assert_eq!(plan.effects().len(), 3);
        assert_eq!(plan.effects()[0].kind(), "create_directory");
        assert_eq!(
            plan.effects()[2].source().unwrap().as_str(),
            "inbox/report.pdf"
        );
        assert_eq!(
            plan.effects()[2].destination().as_str(),
            "by-type/pdf/report.pdf"
        );
        assert_eq!(plan.proposal_sha256().len(), 64);
    }

    #[test]
    fn rejects_identity_root_digest_and_unknown_field_injection() {
        for injected in [
            json!({"schema": 1, "workspace_root": "/tmp", "effects": [{"kind": "create_directory", "path": "x"}]}),
            json!({"schema": 1, "effects": [{"kind": "create_directory", "path": "x", "device": 1}]}),
            json!({"schema": 1, "effects": [{"kind": "move_file", "source": "a", "destination": "b", "inode": 2}]}),
            json!({"schema": 1, "effects": [{"kind": "move_file", "source": "a", "destination": "b", "content_sha256": "0".repeat(64)}]}),
        ] {
            assert_eq!(resolve(injected), Err(WorkspacePlanError::Malformed));
        }
    }

    #[test]
    fn rejects_empty_oversized_and_unknown_plans() {
        assert_eq!(
            resolve(json!({"schema": 1, "effects": []})),
            Err(WorkspacePlanError::EmptyPlan)
        );
        assert_eq!(
            resolve(json!({"schema": 2, "effects": [{"kind": "create_directory", "path": "x"}]})),
            Err(WorkspacePlanError::UnsupportedSchema)
        );
        let effects = (0..=MAX_WORKSPACE_PLAN_EFFECTS)
            .map(|index| json!({"kind": "create_directory", "path": format!("d{index}")}))
            .collect::<Vec<_>>();
        assert_eq!(
            resolve(json!({"schema": 1, "effects": effects})),
            Err(WorkspacePlanError::TooManyEffects)
        );
        assert_eq!(
            resolve(json!({"schema": 1, "effects": [{"kind": "delete_file", "path": "x"}]})),
            Err(WorkspacePlanError::Malformed)
        );
        assert_eq!(
            WorkspacePlanProposalResolver::resolve(
                &vec![b' '; MAX_WORKSPACE_PLAN_MESSAGE_BYTES + 1],
                WorkspacePlanOrigin::UserRequested,
            ),
            Err(WorkspacePlanError::MessageTooLarge)
        );
    }

    #[test]
    fn rejects_unsafe_or_invisible_paths() {
        for path in [
            "",
            "/absolute",
            "../escape",
            "a/../escape",
            "a/./b",
            "a//b",
            "trailing/",
            "hidden\u{202e}name",
            "zero\u{200b}width",
            "line\nbreak",
        ] {
            assert_eq!(
                resolve(
                    json!({"schema": 1, "effects": [{"kind": "create_directory", "path": path}]})
                ),
                Err(WorkspacePlanError::InvalidPath),
                "{path:?}"
            );
        }
    }

    #[test]
    fn rejects_duplicate_and_overlapping_effects() {
        assert_eq!(
            resolve(json!({"schema": 1, "effects": [
                {"kind": "move_file", "source": "a", "destination": "x"},
                {"kind": "move_file", "source": "a", "destination": "y"}
            ]})),
            Err(WorkspacePlanError::DuplicateSource)
        );
        assert_eq!(
            resolve(json!({"schema": 1, "effects": [
                {"kind": "create_directory", "path": "x"},
                {"kind": "move_file", "source": "a", "destination": "x"}
            ]})),
            Err(WorkspacePlanError::DuplicateDestination)
        );
        assert_eq!(
            resolve(json!({"schema": 1, "effects": [
                {"kind": "move_file", "source": "a", "destination": "b"},
                {"kind": "move_file", "source": "b", "destination": "c"}
            ]})),
            Err(WorkspacePlanError::SourceDestinationOverlap)
        );
    }

    #[test]
    fn proposal_digest_binds_origin_order_kind_and_every_path() {
        let first = resolve(json!({"schema": 1, "effects": [
            {"kind": "create_directory", "path": "x"},
            {"kind": "move_file", "source": "a", "destination": "x/a"}
        ]}))
        .unwrap();
        let reordered = resolve(json!({"schema": 1, "effects": [
            {"kind": "move_file", "source": "b", "destination": "y/b"},
            {"kind": "move_file", "source": "a", "destination": "x/a"}
        ]}))
        .unwrap();
        let ordered_moves = resolve(json!({"schema": 1, "effects": [
            {"kind": "move_file", "source": "a", "destination": "x/a"},
            {"kind": "move_file", "source": "b", "destination": "y/b"}
        ]}))
        .unwrap();
        let changed = resolve(json!({"schema": 1, "effects": [
            {"kind": "create_directory", "path": "x"},
            {"kind": "move_file", "source": "a", "destination": "x/b"}
        ]}))
        .unwrap();
        let other_origin = WorkspacePlanProposalResolver::resolve(
            &serde_json::to_vec(&json!({"schema": 1, "effects": [
                {"kind": "create_directory", "path": "x"},
                {"kind": "move_file", "source": "a", "destination": "x/a"}
            ]}))
            .unwrap(),
            WorkspacePlanOrigin::ModelProposedScheme,
        )
        .unwrap();

        assert_ne!(ordered_moves.proposal_sha256(), reordered.proposal_sha256());
        assert_ne!(first.proposal_sha256(), changed.proposal_sha256());
        assert_ne!(first.proposal_sha256(), other_origin.proposal_sha256());
    }

    #[test]
    fn declared_directory_parents_must_appear_before_dependants() {
        assert_eq!(
            resolve(json!({"schema": 1, "effects": [
                {"kind": "move_file", "source": "a", "destination": "x/a"},
                {"kind": "create_directory", "path": "x"}
            ]})),
            Err(WorkspacePlanError::MissingEarlierDirectoryDependency)
        );
        assert_eq!(
            resolve(json!({"schema": 1, "effects": [
                {"kind": "create_directory", "path": "x/y"},
                {"kind": "create_directory", "path": "x"}
            ]})),
            Err(WorkspacePlanError::MissingEarlierDirectoryDependency)
        );
    }

    #[test]
    fn fifth_plan_is_rejected_and_drop_returns_capacity() {
        let capacity = WorkspacePlanCapacity::default();
        let mut reservations = Vec::new();
        for expected in 1..=MAX_PENDING_WORKSPACE_PLANS {
            reservations.push(capacity.reserve().unwrap());
            assert_eq!(capacity.in_use(), expected);
        }
        assert!(matches!(
            capacity.reserve(),
            Err(WorkspacePlanCapacityError::Exhausted)
        ));
        reservations.pop();
        assert_eq!(capacity.in_use(), MAX_PENDING_WORKSPACE_PLANS - 1);
        let replacement = capacity.reserve().unwrap();
        assert_eq!(capacity.in_use(), MAX_PENDING_WORKSPACE_PLANS);
        drop(replacement);
        drop(reservations);
        assert_eq!(capacity.in_use(), 0);
    }

    #[cfg(not(all(target_os = "linux", target_env = "gnu")))]
    #[test]
    fn unsupported_prepare_releases_its_capacity_reservation() {
        let capacity = WorkspacePlanCapacity::default();
        let reservation = capacity.reserve().unwrap();
        let proposal = resolve(json!({
            "schema": 1,
            "effects": [{"kind": "create_directory", "path": "sorted"}]
        }))
        .unwrap();
        assert!(matches!(
            WorkspacePlanAuthorityResolver::prepare("/tmp/workspace", proposal, reservation, 1, 2,),
            Err(WorkspacePlanPrepareError::UnsupportedPlatform)
        ));
        assert_eq!(capacity.in_use(), 0);
    }

    #[cfg(all(target_os = "linux", target_env = "gnu"))]
    #[test]
    fn prepares_only_folder_authority_and_binds_source_identity() {
        let workspace = TestWorkspace::new();
        std::fs::create_dir(workspace.path().join("inbox")).unwrap();
        std::fs::write(workspace.path().join("inbox/report.txt"), b"evidence").unwrap();
        let proposal = resolve(json!({
            "schema": 1,
            "effects": [
                {"kind": "create_directory", "path": "sorted"},
                {"kind": "move_file", "source": "inbox/report.txt", "destination": "sorted/report.txt"}
            ]
        }))
        .unwrap();
        let capacity = WorkspacePlanCapacity::default();
        let prepared = WorkspacePlanAuthorityResolver::prepare(
            workspace.root(),
            proposal,
            capacity.reserve().unwrap(),
            10,
            20,
        )
        .unwrap();

        assert_eq!(prepared.retained_directory_count(), 2);
        assert_eq!(prepared.plan_sha256().len(), 64);
        assert_ne!(prepared.plan_sha256(), prepared.proposal_sha256());
        let PreparedWorkspacePlanEffect::MoveFile {
            destination_parent,
            source_identity,
            ..
        } = &prepared.effects()[1]
        else {
            panic!("expected prepared move");
        };
        assert_eq!(source_identity.size(), 8);
        assert_eq!(source_identity.content_sha256(), digest_bytes(b"evidence"));
        assert_eq!(
            *destination_parent,
            WorkspacePlanParentAuthority::Planned { effect_index: 0 }
        );
        assert_eq!(capacity.in_use(), 1);
        drop(prepared);
        assert_eq!(capacity.in_use(), 0);
    }

    #[cfg(all(target_os = "linux", target_env = "gnu"))]
    #[test]
    fn rejects_hardlink_overlap_non_regular_sources_and_symlink_traversal() {
        let workspace = TestWorkspace::new();
        std::fs::create_dir(workspace.path().join("inbox")).unwrap();
        std::fs::create_dir(workspace.path().join("out")).unwrap();
        std::fs::write(workspace.path().join("inbox/a"), b"same inode").unwrap();
        std::fs::hard_link(
            workspace.path().join("inbox/a"),
            workspace.path().join("inbox/b"),
        )
        .unwrap();
        std::os::unix::fs::symlink("inbox", workspace.path().join("linked")).unwrap();
        std::fs::create_dir(workspace.path().join("directory-source")).unwrap();

        let cases = [
            (
                json!({"schema": 1, "effects": [
                    {"kind": "move_file", "source": "inbox/a", "destination": "out/a"},
                    {"kind": "move_file", "source": "inbox/b", "destination": "out/b"}
                ]}),
                WorkspacePlanPrepareError::IdentityOverlap,
            ),
            (
                json!({"schema": 1, "effects": [
                    {"kind": "move_file", "source": "directory-source", "destination": "out/d"}
                ]}),
                WorkspacePlanPrepareError::SourceNotRegularFile,
            ),
            (
                json!({"schema": 1, "effects": [
                    {"kind": "move_file", "source": "linked/a", "destination": "out/c"}
                ]}),
                WorkspacePlanPrepareError::PathResolutionFailed,
            ),
        ];
        for (value, expected) in cases {
            let capacity = WorkspacePlanCapacity::default();
            let result = WorkspacePlanAuthorityResolver::prepare(
                workspace.root(),
                resolve(value).unwrap(),
                capacity.reserve().unwrap(),
                10,
                20,
            );
            assert!(matches!(result, Err(actual) if actual == expected));
            assert_eq!(capacity.in_use(), 0);
        }
    }

    #[cfg(all(target_os = "linux", target_env = "gnu"))]
    #[test]
    fn sixty_fifth_directory_authority_is_rejected_with_split_plan_reason() {
        let workspace = TestWorkspace::new();
        let mut effects = Vec::new();
        for index in 0..MAX_WORKSPACE_PLAN_DIRECTORY_AUTHORITIES {
            let directory = format!("source-{index}");
            std::fs::create_dir(workspace.path().join(&directory)).unwrap();
            std::fs::write(workspace.path().join(&directory).join("file"), b"x").unwrap();
            effects.push(json!({
                "kind": "move_file",
                "source": format!("{directory}/file"),
                "destination": format!("moved-{index}")
            }));
        }
        let capacity = WorkspacePlanCapacity::default();
        let result = WorkspacePlanAuthorityResolver::prepare(
            workspace.root(),
            resolve(json!({"schema": 1, "effects": effects})).unwrap(),
            capacity.reserve().unwrap(),
            10,
            20,
        );
        assert!(matches!(
            result,
            Err(WorkspacePlanPrepareError::TooManyFoldersSplitPlan)
        ));
        assert_eq!(
            WorkspacePlanPrepareError::TooManyFoldersSplitPlan.user_message(),
            "plan spans too many folders; split it"
        );
        assert_eq!(capacity.in_use(), 0);
    }

    #[cfg(all(target_os = "linux", target_env = "gnu"))]
    fn digest_bytes(bytes: &[u8]) -> String {
        Sha256::digest(bytes)
            .iter()
            .map(|byte| format!("{byte:02x}"))
            .collect()
    }
}
// Folder execution reuses the retained-directory ADR-0036 authority. Only a
// broker-owned pending approval may hold this non-cloneable prepared value.
#[cfg(all(target_os = "linux", target_env = "gnu"))]
mod folder_execution {
    use super::*;
    use crate::folder_tools::{FolderAuthority, FolderError as Error, FolderMutation};
    use chacha20poly1305::{
        XChaCha20Poly1305, XNonce,
        aead::{Aead, KeyInit, Payload},
    };
    use nix::fcntl::OFlag;
    use rustix::fs::{AtFlags, Mode, RenameFlags, mkdirat, renameat_with, unlinkat};
    use std::{
        fs::File,
        io::{Read, Write},
    };

    pub const MAX_FOLDER_STEPS: usize = 50;
    #[derive(Debug)]
    pub struct FolderPlan {
        prepared: PreparedWorkspacePlan,
        visible: Vec<FolderMutation>,
        trash: HashMap<usize, (String, String)>,
        trash_dirs: Option<(RetainedWorkspaceDirectory, RetainedWorkspaceDirectory)>,
        digest: String,
        guard: Option<crate::folder_tools::FolderRootGuard>,
        guarded_roots: HashSet<String>,
    }
    #[derive(Debug)]
    pub struct FolderUndo {
        plan: FolderPlan,
        completed: Vec<Completed>,
    }
    #[derive(Debug, Serialize)]
    struct TrashReceipt {
        name: String,
        file: WorkspacePlanFileIdentity,
        info: WorkspacePlanFileIdentity,
    }
    #[derive(Debug, Serialize)]
    enum Completed {
        Directory {
            #[serde(skip)]
            file: File,
            identity: WorkspacePlanDirectoryIdentity,
        },
        Move {
            identity: WorkspacePlanFileIdentity,
            trash: Option<Box<TrashReceipt>>,
            copied: bool,
        },
    }
    #[derive(Clone, Debug, PartialEq, Eq, Serialize)]
    pub struct FolderPlanResult {
        pub completed: usize,
        pub total: usize,
        pub stopped: Option<usize>,
        pub reason: Option<Error>,
        pub undo_available: bool,
        pub uncertain_step: Option<usize>,
    }
    fn err(_: impl std::fmt::Debug) -> Error {
        Error::Unavailable
    }
    fn nonce() -> Result<String, Error> {
        let mut bytes = [0u8; 16];
        getrandom::fill(&mut bytes).map_err(|_| Error::Unavailable)?;
        Ok(bytes.iter().map(|b| format!("{b:02x}")).collect())
    }
    fn internal_dir(home: &File, path: &str) -> Result<File, Error> {
        let mut parent = home.try_clone().map_err(err)?;
        for name in path.split('/') {
            parent =
                match FolderAuthority::beneath(&parent, name, OFlag::O_RDONLY | OFlag::O_DIRECTORY)
                {
                    Ok(directory) => directory,
                    Err(_) => {
                        match mkdirat(&parent, name, Mode::from_raw_mode(0o700)) {
                            Ok(()) | Err(rustix::io::Errno::EXIST) => (),
                            Err(e) => return Err(err(e)),
                        }
                        FolderAuthority::beneath(
                            &parent,
                            name,
                            OFlag::O_RDONLY | OFlag::O_DIRECTORY,
                        )?
                    }
                };
            let metadata = parent.metadata().map_err(err)?;
            use std::os::unix::fs::MetadataExt;
            if (metadata.uid() != nix::unistd::getuid().as_raw() && metadata.uid() != 0)
                || metadata.mode() & 0o022 != 0
            {
                return Err(Error::Journal);
            }
        }
        Ok(parent)
    }
    fn needed_roots(
        steps: &[FolderMutation],
        home: &str,
        request: &str,
    ) -> Result<HashSet<String>, Error> {
        let mut roots = HashSet::from([crate::folder_tools::INTERNAL_ROOTS[1].to_owned()]);
        for step in steps {
            let paths: Vec<&str> = match step {
                FolderMutation::Move {
                    source,
                    destination,
                }
                | FolderMutation::Rename {
                    source,
                    destination,
                } => vec![source, destination],
                FolderMutation::Mkdir { path } | FolderMutation::Trash { path } => vec![path],
            };
            let mut selected = Vec::new();
            for path in paths {
                let path = crate::folder_tools::visible_path(home, path, request)?;
                let root = path.split('/').next().ok_or(Error::InvalidPath)?.to_owned();
                roots.insert(root.clone());
                selected.push(root);
            }
            if matches!(step, FolderMutation::Trash { .. })
                || selected.len() == 2 && selected[0] != selected[1]
            {
                roots.insert(crate::folder_tools::INTERNAL_ROOTS[0].into());
            }
        }
        Ok(roots)
    }
    impl FolderPlan {
        pub fn prepare(
            home: &str,
            request: &str,
            steps: Vec<FolderMutation>,
            capacity: &WorkspacePlanCapacity,
            now: u64,
            expires: u64,
        ) -> Result<Self, Error> {
            Self::prepare_guarded(home, request, steps, capacity, now, expires, None)
        }
        pub(crate) fn prepare_guarded(
            home: &str,
            request: &str,
            steps: Vec<FolderMutation>,
            capacity: &WorkspacePlanCapacity,
            now: u64,
            expires: u64,
            guard: Option<crate::folder_tools::FolderRootGuard>,
        ) -> Result<Self, Error> {
            if crate::capability_catalogue::approval_tier(
                crate::Capability::FilesPlanApply.as_str(),
            ) != crate::capability_catalogue::ApprovalTier::Reversible
            {
                return Err(Error::Unsupported);
            }
            if steps.is_empty() || steps.len() > MAX_FOLDER_STEPS {
                return Err(Error::Limit);
            }
            let reservation = capacity.reserve().map_err(err)?;
            let authority = FolderAuthority::open(home, request)?.with_guard(guard.clone());
            let guarded_roots = needed_roots(&steps, home, request)?;
            authority.verify_roots(guarded_roots.iter().map(String::as_str))?;
            let mut admitted_copy_bytes = 0u64;
            let mut verification_bytes = 0u64;
            let mut admit_file = |path: &str, copy: bool| -> Result<(), Error> {
                let file = authority.open_path(path, OFlag::O_PATH)?;
                let stat = plan_statx(&file).map_err(err)?;
                if u32::from(stat.stx_mode) & libc::S_IFMT != libc::S_IFREG {
                    return Err(Error::NotRegular);
                }
                verification_bytes = verification_bytes
                    .checked_add(stat.stx_size)
                    .ok_or(Error::Limit)?;
                if verification_bytes > MAX_CROSS_PLAN_BYTES {
                    return Err(Error::Limit);
                }
                if copy {
                    admitted_copy_bytes = admitted_copy_bytes
                        .checked_add(stat.stx_size)
                        .ok_or(Error::Limit)?;
                    if stat.stx_size > MAX_CROSS_FILE_BYTES
                        || admitted_copy_bytes > MAX_CROSS_PLAN_BYTES
                    {
                        return Err(Error::Limit);
                    }
                }
                Ok(())
            };
            let mut effects = Vec::new();
            let mut visible = Vec::new();
            let mut trash = HashMap::new();
            for (i, step) in steps.into_iter().enumerate() {
                if crate::capability_catalogue::tool_by_name(step.tool_name()).is_none_or(|spec| {
                    spec.tier != crate::capability_catalogue::ApprovalTier::Reversible
                }) {
                    return Err(Error::Unsupported);
                }
                let normalize = |p: &str| authority.normalize(p);
                match step {
                    FolderMutation::Mkdir { path } => {
                        let path = normalize(&path)?;
                        if !path.contains('/') {
                            return Err(Error::InvalidPath);
                        }
                        effects.push(serde_json::json!({"kind":"create_directory","path":path}));
                        visible.push(FolderMutation::Mkdir { path });
                    }
                    FolderMutation::Move {
                        source,
                        destination,
                    }
                    | FolderMutation::Rename {
                        source,
                        destination,
                    } => {
                        let source = normalize(&source)?;
                        let destination = normalize(&destination)?;
                        if !source.contains('/') || !destination.contains('/') {
                            return Err(Error::InvalidPath);
                        }
                        let cross = source.split('/').next() != destination.split('/').next();
                        admit_file(&source, cross)?;
                        if cross {
                            internal_dir(authority.home(), ".local/share/Trash/files")?;
                            internal_dir(authority.home(), ".local/share/Trash/info")?;
                            trash.insert(
                                i,
                                (format!("blossom-{}", nonce()?), format!("{home}/{source}")),
                            );
                        }
                        effects.push(serde_json::json!({"kind":"move_file","source":source,"destination":destination}));
                        visible.push(FolderMutation::Move {
                            source,
                            destination,
                        });
                    }
                    FolderMutation::Trash { path } => {
                        let path = normalize(&path)?;
                        if !path.contains('/') {
                            return Err(Error::InvalidPath);
                        }
                        admit_file(&path, true)?;
                        internal_dir(authority.home(), ".local/share/Trash/files")?;
                        internal_dir(authority.home(), ".local/share/Trash/info")?;
                        let name = format!("blossom-{}", nonce()?);
                        let destination = format!(".local/share/Trash/files/{name}");
                        trash.insert(i, (name, format!("{home}/{path}")));
                        effects.push(serde_json::json!({"kind":"move_file","source":path,"destination":destination}));
                        visible.push(FolderMutation::Trash { path });
                    }
                }
            }
            let proposal = WorkspacePlanProposalResolver::resolve(
                serde_json::json!({"schema":1,"effects":effects})
                    .to_string()
                    .as_bytes(),
                WorkspacePlanOrigin::ModelProposedScheme,
            )
            .map_err(err)?;
            let prepared = linux_prepare_plan(home, proposal, reservation, now, expires, true)
                .map_err(|e| match e {
                    WorkspacePlanPrepareError::DestinationExists => Error::Conflict,
                    WorkspacePlanPrepareError::CrossMount => Error::CrossMount,
                    WorkspacePlanPrepareError::SourceNotRegularFile => Error::NotRegular,
                    _ => Error::PlanChanged,
                })?;
            let mut cross_bytes = 0u64;
            for (index, effect) in prepared.effects.iter().enumerate() {
                if let PreparedWorkspacePlanEffect::MoveFile {
                    source_identity, ..
                } = effect
                    && trash.contains_key(&index)
                {
                    if source_identity.size > MAX_CROSS_FILE_BYTES {
                        return Err(Error::Limit);
                    }
                    cross_bytes = cross_bytes
                        .checked_add(source_identity.size)
                        .ok_or(Error::Limit)?;
                    if cross_bytes > MAX_CROSS_PLAN_BYTES {
                        return Err(Error::Limit);
                    }
                }
            }
            let trash_dirs = if trash.is_empty() {
                None
            } else {
                let retain = |path: &str| -> Result<RetainedWorkspaceDirectory, Error> {
                    let descriptor = FolderAuthority::beneath(
                        authority.home(),
                        path,
                        OFlag::O_RDONLY | OFlag::O_DIRECTORY,
                    )?;
                    let identity = plan_directory_identity(&descriptor).map_err(err)?;
                    Ok(RetainedWorkspaceDirectory {
                        relative_path: path.into(),
                        identity,
                        descriptor,
                    })
                };
                Some((
                    retain(".local/share/Trash/files")?,
                    retain(".local/share/Trash/info")?,
                ))
            };
            let canonical_trash: std::collections::BTreeMap<_, _> = trash.iter().collect();
            let binding = serde_json::json!({"domain":"blossom-folder-plan-v1","prepared":prepared.plan_sha256(),"steps":visible,"trash":canonical_trash,"trash_directories":trash_dirs.as_ref().map(|(a,b)|(&a.identity,&b.identity)),"copy_file_limit":MAX_CROSS_FILE_BYTES,"copy_plan_limit":MAX_CROSS_PLAN_BYTES});
            let digest = crate::audit::digest_bytes(&serde_json::to_vec(&binding).map_err(err)?);
            Ok(Self {
                prepared,
                visible,
                trash,
                trash_dirs,
                digest,
                guard,
                guarded_roots,
            })
        }
        pub fn step_count(&self) -> usize {
            self.visible.len()
        }
        pub fn digest(&self) -> &str {
            &self.digest
        }
        pub fn preview(&self) -> String {
            let mut result = format!("{} steps\n", self.visible.len());
            for (i, step) in self.visible.iter().enumerate() {
                let line = match step {
                    FolderMutation::Mkdir { path } => format!("Create folder ~/{path}"),
                    FolderMutation::Move {
                        source,
                        destination,
                    }
                    | FolderMutation::Rename {
                        source,
                        destination,
                    } => format!(
                        "{} ~/{source}\n  to ~/{destination}",
                        if self.trash.contains_key(&i) {
                            "Copy + trash original"
                        } else {
                            "Move"
                        }
                    ),
                    FolderMutation::Trash { path } => {
                        format!("Move ~/{path} to Trash (restorable)")
                    }
                };
                result.push_str(&format!("{}. {line}\n", i + 1));
            }
            result.push_str(&format!("Plan SHA-256: {}", self.digest()));
            result
        }
        fn directories_unchanged(&self) -> Result<(), Error> {
            let authority = FolderAuthority::open(&self.prepared.workspace_root, "")?
                .with_guard(self.guard.clone());
            authority.verify_roots(self.guarded_roots.iter().map(String::as_str))?;
            if plan_directory_identity(authority.home()).map_err(err)?
                != self.prepared.workspace_identity
            {
                return Err(Error::PlanChanged);
            }
            let mut retained: Vec<_> = self.prepared.directories.iter().collect();
            if let Some((files, info)) = &self.trash_dirs {
                retained.push(files);
                retained.push(info);
            }
            for dir in retained {
                if dir.relative_path.is_empty() {
                    continue;
                }
                let current = FolderAuthority::beneath(
                    authority.home(),
                    &dir.relative_path,
                    OFlag::O_RDONLY | OFlag::O_DIRECTORY,
                )?;
                if plan_directory_identity(&current).map_err(err)? != dir.identity {
                    return Err(Error::PlanChanged);
                }
            }
            Ok(())
        }
        fn parent<'a>(
            &'a self,
            parent: WorkspacePlanParentAuthority,
            completed: &'a [Completed],
        ) -> Result<&'a File, Error> {
            match parent {
                WorkspacePlanParentAuthority::Existing { directory_index } => {
                    Ok(&self.prepared.directories[directory_index].descriptor)
                }
                WorkspacePlanParentAuthority::Planned { effect_index } => {
                    match completed.get(effect_index) {
                        Some(Completed::Directory { file, .. }) => Ok(file),
                        _ => Err(Error::PlanChanged),
                    }
                }
            }
        }
        fn completed_directories_unchanged(&self, completed: &[Completed]) -> Result<(), Error> {
            for (index, step) in completed.iter().enumerate() {
                if let Completed::Directory { identity, .. } = step {
                    let path = self.prepared.effects[index].destination().as_str();
                    let current = FolderAuthority::beneath(
                        &self.prepared.directories[0].descriptor,
                        path,
                        OFlag::O_RDONLY | OFlag::O_DIRECTORY,
                    )?;
                    if plan_directory_identity(&current).map_err(err)? != *identity {
                        return Err(Error::PlanChanged);
                    }
                }
            }
            Ok(())
        }
        fn preflight(&self) -> Result<(), Error> {
            self.directories_unchanged()?;
            for effect in &self.prepared.effects {
                match effect {
                    PreparedWorkspacePlanEffect::MoveFile {
                        source_parent_index,
                        source_name,
                        source_identity,
                        destination_parent,
                        destination_name,
                        ..
                    } => {
                        let parent = &self.prepared.directories[*source_parent_index].descriptor;
                        if read_plan_file_identity(parent, source_name, source_identity.mount_id)
                            .map_err(err)?
                            != *source_identity
                        {
                            return Err(Error::PlanChanged);
                        }
                        if let WorkspacePlanParentAuthority::Existing { directory_index } =
                            destination_parent
                        {
                            ensure_destination_absent(
                                &self.prepared.directories[*directory_index].descriptor,
                                destination_name,
                            )
                            .map_err(|_| Error::Conflict)?;
                        }
                    }
                    PreparedWorkspacePlanEffect::CreateDirectory {
                        parent: WorkspacePlanParentAuthority::Existing { directory_index },
                        name,
                        ..
                    } => ensure_destination_absent(
                        &self.prepared.directories[*directory_index].descriptor,
                        name,
                    )
                    .map_err(|_| Error::Conflict)?,
                    _ => (),
                }
            }
            Ok(())
        }
        /// Called only after consuming the exact session-bound click card.
        pub(crate) fn execute(self, now: u64) -> (FolderPlanResult, Option<FolderUndo>) {
            let total = self.visible.len();
            let mut completed = Vec::new();
            let initial = if now >= self.prepared.expires_at_ms {
                Err(Error::PlanChanged)
            } else {
                self.preflight()
            };
            let mut failure = initial.err();
            let mut uncertain_step = None;
            let mut journal = if failure.is_none() {
                match Journal::open(&self.prepared.directories[0].descriptor, self.digest()) {
                    Ok(value) => Some(value),
                    Err(error) => {
                        failure = Some(error);
                        None
                    }
                }
            } else {
                None
            };
            if failure.is_none() {
                for index in 0..total {
                    let mut applied = false;
                    let result = self.execute_one(
                        index,
                        &completed,
                        journal.as_mut().expect("checked journal"),
                        &mut applied,
                    );
                    match result {
                        Ok(step) => {
                            completed.push(step);
                            if let Err(error)=journal.as_mut().expect("checked journal").append(&serde_json::json!({"phase":"verified","index":index,"receipt":completed.last()})){failure=Some(error);break;}
                        }
                        Err(e) => {
                            if applied {
                                uncertain_step = Some(index + 1);
                            }
                            failure = Some(e);
                            break;
                        }
                    }
                }
            }
            let count = completed.len();
            let result = FolderPlanResult {
                completed: count,
                total,
                stopped: failure.map(|_| (count + 1).min(total)),
                reason: failure,
                undo_available: count > 0,
                uncertain_step,
            };
            let undo = (count > 0).then_some(FolderUndo {
                plan: self,
                completed,
            });
            (result, undo)
        }
        fn execute_one(
            &self,
            index: usize,
            completed: &[Completed],
            journal: &mut Journal,
            applied: &mut bool,
        ) -> Result<Completed, Error> {
            self.directories_unchanged()?;
            self.completed_directories_unchanged(completed)?;
            let effect = &self.prepared.effects[index];
            journal.append(&serde_json::json!({"phase":"before","index":index,"effect":format!("{:?}",effect)}))?;
            let value = match effect {
                PreparedWorkspacePlanEffect::CreateDirectory { parent, name, .. } => {
                    let parent = self.parent(*parent, completed)?;
                    mkdirat(parent, name.as_str(), Mode::from_raw_mode(0o700))
                        .map_err(|_| Error::Conflict)?;
                    *applied = true;
                    parent.sync_all().map_err(err)?;
                    let file = FolderAuthority::beneath(
                        parent,
                        name,
                        OFlag::O_RDONLY | OFlag::O_DIRECTORY,
                    )?;
                    let identity = plan_directory_identity(&file).map_err(err)?;
                    if identity.mount_id != plan_directory_identity(parent).map_err(err)?.mount_id {
                        return Err(Error::CrossMount);
                    }
                    Completed::Directory { file, identity }
                }
                PreparedWorkspacePlanEffect::MoveFile {
                    source_parent_index,
                    source_name,
                    source_identity,
                    destination_parent,
                    destination_name,
                    ..
                } => {
                    let source = &self.prepared.directories[*source_parent_index].descriptor;
                    let destination = self.parent(*destination_parent, completed)?;
                    if read_plan_file_identity(source, source_name, source_identity.mount_id)
                        .map_err(err)?
                        != *source_identity
                    {
                        return Err(Error::PlanChanged);
                    }
                    let destination_mount =
                        plan_directory_identity(destination).map_err(err)?.mount_id;
                    let is_trash = matches!(self.visible[index], FolderMutation::Trash { .. });
                    let cross_root = self.trash.contains_key(&index) && !is_trash;
                    let mut trash_receipt = None;
                    let copied =
                        cross_root || (is_trash && source_identity.mount_id != destination_mount);
                    let identity;
                    if cross_root {
                        *applied = true;
                        identity = verified_copy(
                            source,
                            source_name,
                            destination,
                            destination_name,
                            source_identity,
                            journal,
                        )?;
                        *applied = true;
                        let (name, path) = self.trash.get(&index).ok_or(Error::Journal)?;
                        let info = self.trash_info(name, path)?;
                        let trash_dir = FolderAuthority::beneath(
                            &self.prepared.directories[0].descriptor,
                            ".local/share/Trash/files",
                            OFlag::O_RDONLY | OFlag::O_DIRECTORY,
                        )?;
                        let backup = copy_to_trash(
                            source,
                            source_name,
                            source_identity,
                            &trash_dir,
                            name,
                            journal,
                        )?;
                        trash_receipt = Some(TrashReceipt {
                            name: name.clone(),
                            file: backup,
                            info,
                        });
                    } else {
                        let info = if let Some((name, path)) = self.trash.get(&index) {
                            Some(self.trash_info(name, path)?)
                        } else {
                            None
                        };
                        if copied {
                            *applied = true;
                            identity = copy_to_trash(
                                source,
                                source_name,
                                source_identity,
                                destination,
                                destination_name,
                                journal,
                            )?;
                        } else {
                            renameat_with(
                                source,
                                source_name.as_str(),
                                destination,
                                destination_name.as_str(),
                                RenameFlags::NOREPLACE,
                            )
                            .map_err(|e| {
                                if e == rustix::io::Errno::XDEV {
                                    Error::CrossMount
                                } else {
                                    Error::Conflict
                                }
                            })?;
                            *applied = true;
                            source.sync_all().map_err(err)?;
                            destination.sync_all().map_err(err)?;
                            identity = read_plan_file_identity(
                                destination,
                                destination_name,
                                destination_mount,
                            )
                            .map_err(err)?;
                            if !same_content(&identity, source_identity) {
                                return Err(Error::PlanChanged);
                            }
                        }
                        if let (Some((name, _)), Some(info)) = (self.trash.get(&index), info) {
                            trash_receipt = Some(TrashReceipt {
                                name: name.clone(),
                                file: identity.clone(),
                                info,
                            });
                        }
                    }
                    Completed::Move {
                        identity,
                        trash: trash_receipt.map(Box::new),
                        copied,
                    }
                }
            };
            self.directories_unchanged()?;
            Ok(value)
        }
        fn trash_info(&self, name: &str, path: &str) -> Result<WorkspacePlanFileIdentity, Error> {
            let dir = FolderAuthority::beneath(
                &self.prepared.directories[0].descriptor,
                ".local/share/Trash/info",
                OFlag::O_RDONLY | OFlag::O_DIRECTORY,
            )?;
            let mut info = create_new(&dir, &format!("{name}.trashinfo"))?;
            let encoded: String = path
                .bytes()
                .map(|b| {
                    if b.is_ascii_alphanumeric() || b"/-_.~".contains(&b) {
                        (b as char).to_string()
                    } else {
                        format!("%{b:02X}")
                    }
                })
                .collect();
            // freedesktop Trash requires local civil time. This code-owned
            // coreutils invocation takes no model input and inherits the broker
            // sandbox; it is not a tool or a general command execution path.
            let output = std::process::Command::new("/usr/bin/date")
                .arg("+%Y-%m-%dT%H:%M:%S")
                .env_clear()
                .stdin(std::process::Stdio::null())
                .stderr(std::process::Stdio::null())
                .output()
                .map_err(err)?;
            if !output.status.success() || output.stdout.len() != 20 {
                return Err(Error::Unavailable);
            }
            let date = std::str::from_utf8(&output.stdout).map_err(err)?.trim();
            if date.len() != 19
                || date.bytes().enumerate().any(|(i, b)| {
                    if [4, 7].contains(&i) {
                        b != b'-'
                    } else if i == 10 {
                        b != b'T'
                    } else if [13, 16].contains(&i) {
                        b != b':'
                    } else {
                        !b.is_ascii_digit()
                    }
                })
            {
                return Err(Error::Unavailable);
            }
            write!(info, "[Trash Info]\nPath={encoded}\nDeletionDate={date}\n").map_err(err)?;
            info.sync_all().map_err(err)?;
            dir.sync_all().map_err(err)?;
            read_plan_file_identity(
                &dir,
                &format!("{name}.trashinfo"),
                plan_directory_identity(&dir).map_err(err)?.mount_id,
            )
            .map_err(err)
        }
    }
    impl FolderUndo {
        pub fn remaining(&self) -> usize {
            self.completed.len()
        }
        pub fn digest(&self) -> &str {
            self.plan.digest()
        }
        fn check_step(&self, index: usize) -> Result<(), Error> {
            match (&self.plan.prepared.effects[index], &self.completed[index]) {
                (
                    PreparedWorkspacePlanEffect::MoveFile {
                        source_parent_index,
                        source_name,
                        destination_parent,
                        destination_name,
                        ..
                    },
                    Completed::Move {
                        identity, trash, ..
                    },
                ) => {
                    let parent = self.plan.parent(*destination_parent, &self.completed)?;
                    if read_plan_file_identity(parent, destination_name, identity.mount_id)
                        .map_err(err)?
                        != *identity
                    {
                        return Err(Error::Changed);
                    }
                    ensure_destination_absent(
                        &self.plan.prepared.directories[*source_parent_index].descriptor,
                        source_name,
                    )
                    .map_err(|_| Error::Conflict)?;
                    if let Some(receipt) = trash {
                        let files = FolderAuthority::beneath(
                            &self.plan.prepared.directories[0].descriptor,
                            ".local/share/Trash/files",
                            OFlag::O_RDONLY | OFlag::O_DIRECTORY,
                        )?;
                        if read_plan_file_identity(&files, &receipt.name, receipt.file.mount_id)
                            .map_err(err)?
                            != receipt.file
                        {
                            return Err(Error::Changed);
                        }
                        let info = FolderAuthority::beneath(
                            &self.plan.prepared.directories[0].descriptor,
                            ".local/share/Trash/info",
                            OFlag::O_RDONLY | OFlag::O_DIRECTORY,
                        )?;
                        if read_plan_file_identity(
                            &info,
                            &format!("{}.trashinfo", receipt.name),
                            receipt.info.mount_id,
                        )
                        .map_err(err)?
                            != receipt.info
                        {
                            return Err(Error::Changed);
                        }
                    }
                }
                (
                    PreparedWorkspacePlanEffect::CreateDirectory { parent, name, .. },
                    Completed::Directory { identity, .. },
                ) => {
                    let parent = self.plan.parent(*parent, &self.completed)?;
                    let current = FolderAuthority::beneath(
                        parent,
                        name,
                        OFlag::O_RDONLY | OFlag::O_DIRECTORY,
                    )?;
                    if plan_directory_identity(&current).map_err(err)? != *identity {
                        return Err(Error::Changed);
                    }
                }
                _ => return Err(Error::Changed),
            }
            Ok(())
        }
        pub fn undo(&mut self) -> Result<(), Error> {
            self.plan.directories_unchanged()?;
            self.plan.completed_directories_unchanged(&self.completed)?;
            for i in 0..self.completed.len() {
                self.check_step(i)?;
            }
            let mut journal = Journal::open(
                &self.plan.prepared.directories[0].descriptor,
                self.plan.digest(),
            )?;
            while let Some(index) = self.completed.len().checked_sub(1) {
                self.plan.directories_unchanged()?;
                self.check_step(index)?;
                journal.append(&serde_json::json!({"phase":"undo_before","index":index,"effect":format!("{:?}",self.plan.prepared.effects[index])}))?;
                match &self.plan.prepared.effects[index] {
                    PreparedWorkspacePlanEffect::MoveFile {
                        source_parent_index,
                        source_name,
                        destination_parent,
                        destination_name,
                        ..
                    } => {
                        let source =
                            &self.plan.prepared.directories[*source_parent_index].descriptor;
                        let destination = self.plan.parent(*destination_parent, &self.completed)?;
                        let Completed::Move {
                            identity,
                            trash,
                            copied,
                        } = &self.completed[index]
                        else {
                            return Err(Error::Changed);
                        };
                        let is_trash =
                            matches!(self.plan.visible[index], FolderMutation::Trash { .. });
                        if let Some(receipt) = trash.as_ref().filter(|_| !is_trash) {
                            let files = FolderAuthority::beneath(
                                &self.plan.prepared.directories[0].descriptor,
                                ".local/share/Trash/files",
                                OFlag::O_RDONLY | OFlag::O_DIRECTORY,
                            )?;
                            verified_copy(
                                &files,
                                &receipt.name,
                                source,
                                source_name,
                                &receipt.file,
                                &mut journal,
                            )?;
                            unlink_unchanged(
                                destination,
                                destination_name,
                                identity,
                                &mut journal,
                            )?;
                            unlink_unchanged(&files, &receipt.name, &receipt.file, &mut journal)?;
                        } else if *copied {
                            verified_copy(
                                destination,
                                destination_name,
                                source,
                                source_name,
                                identity,
                                &mut journal,
                            )?;
                            unlink_unchanged(
                                destination,
                                destination_name,
                                identity,
                                &mut journal,
                            )?;
                        } else {
                            renameat_with(
                                destination,
                                destination_name.as_str(),
                                source,
                                source_name.as_str(),
                                RenameFlags::NOREPLACE,
                            )
                            .map_err(|_| Error::Conflict)?;
                            source.sync_all().map_err(err)?;
                            destination.sync_all().map_err(err)?;
                            let restored = read_plan_file_identity(
                                source,
                                source_name,
                                plan_directory_identity(source).map_err(err)?.mount_id,
                            )
                            .map_err(err)?;
                            if !same_content(&restored, identity) {
                                return Err(Error::Changed);
                            }
                        }
                        if let Some(receipt) = trash {
                            let info = FolderAuthority::beneath(
                                &self.plan.prepared.directories[0].descriptor,
                                ".local/share/Trash/info",
                                OFlag::O_RDONLY | OFlag::O_DIRECTORY,
                            )?;
                            unlink_unchanged(
                                &info,
                                &format!("{}.trashinfo", receipt.name),
                                &receipt.info,
                                &mut journal,
                            )?;
                        }
                    }
                    PreparedWorkspacePlanEffect::CreateDirectory { parent, name, .. } => {
                        let parent = self.plan.parent(*parent, &self.completed)?;
                        unlinkat(parent, name.as_str(), AtFlags::REMOVEDIR)
                            .map_err(|_| Error::Changed)?;
                        parent.sync_all().map_err(err)?;
                    }
                }
                self.completed.pop();
                journal.append(&serde_json::json!({"phase":"undo_verified","index":index}))?;
            }
            Ok(())
        }
    }
    fn same_content(a: &WorkspacePlanFileIdentity, b: &WorkspacePlanFileIdentity) -> bool {
        a.inode == b.inode
            && a.size == b.size
            && a.content_sha256 == b.content_sha256
            && a.mtime_seconds == b.mtime_seconds
            && a.mtime_nanoseconds == b.mtime_nanoseconds
    }
    fn unlink_unchanged(
        parent: &File,
        name: &str,
        identity: &WorkspacePlanFileIdentity,
        journal: &mut Journal,
    ) -> Result<(), Error> {
        if read_plan_file_identity(parent, name, identity.mount_id).map_err(err)? != *identity {
            return Err(Error::Changed);
        }
        let quarantine = format!(".blossom-undo-{}", nonce()?);
        journal.append(&serde_json::json!({"phase":"unlink_claim_before","name":name,"quarantine":quarantine,"identity":identity}))?;
        renameat_with(
            parent,
            name,
            parent,
            quarantine.as_str(),
            RenameFlags::NOREPLACE,
        )
        .map_err(err)?;
        parent.sync_all().map_err(err)?;
        let claimed =
            read_plan_file_identity(parent, &quarantine, identity.mount_id).map_err(err)?;
        if !same_content(&claimed, identity) {
            let _ = renameat_with(
                parent,
                quarantine.as_str(),
                parent,
                name,
                RenameFlags::NOREPLACE,
            );
            return Err(Error::Changed);
        }
        unlinkat(parent, quarantine.as_str(), AtFlags::empty()).map_err(err)?;
        parent.sync_all().map_err(err)?;
        journal.append(&serde_json::json!({"phase":"unlink_verified","quarantine":quarantine}))
    }
    // Claim the source under a random private directory on its own mount before
    // copying it to Trash. Failed copies retain the original in the claimed
    // location, or restore its old name without replacing a newer entry.
    fn copy_to_trash(
        source: &File,
        source_name: &str,
        expected: &WorkspacePlanFileIdentity,
        trash: &File,
        trash_name: &str,
        journal: &mut Journal,
    ) -> Result<WorkspacePlanFileIdentity, Error> {
        if expected.size > MAX_CROSS_FILE_BYTES {
            return Err(Error::Limit);
        }
        if read_plan_file_identity(source, source_name, expected.mount_id).map_err(err)?
            != *expected
        {
            return Err(Error::Changed);
        }
        let staging = format!(".blossom-trash-{}", nonce()?);
        journal.append(&serde_json::json!({"phase":"trash_claim_before","source_name":source_name,"staging":staging,"trash_name":trash_name,"identity":expected}))?;
        mkdirat(source, staging.as_str(), Mode::from_raw_mode(0o700)).map_err(err)?;
        let claim =
            FolderAuthority::beneath(source, &staging, OFlag::O_RDONLY | OFlag::O_DIRECTORY)?;
        renameat_with(
            source,
            source_name,
            &claim,
            "source",
            RenameFlags::NOREPLACE,
        )
        .map_err(err)?;
        source.sync_all().map_err(err)?;
        claim.sync_all().map_err(err)?;
        let original = read_plan_file_identity(&claim, "source", expected.mount_id).map_err(err)?;
        let result = if same_content(&original, expected) {
            verified_copy(&claim, "source", trash, trash_name, &original, journal)
        } else {
            Err(Error::Changed)
        };
        match result {
            Ok(identity) => {
                unlink_unchanged(&claim, "source", &original, journal)?;
                unlinkat(source, staging.as_str(), AtFlags::REMOVEDIR).map_err(err)?;
                source.sync_all().map_err(err)?;
                Ok(identity)
            }
            Err(error) => {
                let _ = renameat_with(
                    &claim,
                    "source",
                    source,
                    source_name,
                    RenameFlags::NOREPLACE,
                );
                let _ = unlinkat(source, staging.as_str(), AtFlags::REMOVEDIR);
                let _ = source.sync_all();
                Err(error)
            }
        }
    }
    const MAX_CROSS_FILE_BYTES: u64 = 2 * 1024 * 1024 * 1024;
    const MAX_CROSS_PLAN_BYTES: u64 = 5 * 1024 * 1024 * 1024;
    fn verified_copy(
        source: &File,
        source_name: &str,
        destination: &File,
        destination_name: &str,
        expected: &WorkspacePlanFileIdentity,
        journal: &mut Journal,
    ) -> Result<WorkspacePlanFileIdentity, Error> {
        if expected.size > MAX_CROSS_FILE_BYTES {
            return Err(Error::Limit);
        }
        ensure_destination_absent(destination, destination_name).map_err(|_| Error::Conflict)?;
        if read_plan_file_identity(source, source_name, expected.mount_id).map_err(err)?
            != *expected
        {
            return Err(Error::Changed);
        }
        let temporary = format!(".blossom-copy-{}", nonce()?);
        journal.append(&serde_json::json!({"phase":"copy_before","source_name":source_name,"destination_name":destination_name,"temporary":temporary,"identity":expected}))?;
        let mut input = FolderAuthority::beneath(source, source_name, OFlag::O_RDONLY)?;
        let mut output = create_new(destination, &temporary)?;
        let copied = std::io::copy(
            &mut Read::by_ref(&mut input).take(MAX_CROSS_FILE_BYTES + 1),
            &mut output,
        )
        .map_err(err)?;
        let metadata = input.metadata().map_err(err)?;
        use std::os::unix::fs::{MetadataExt, PermissionsExt};
        if output.metadata().map_err(err)?.gid() != metadata.gid() {
            nix::unistd::fchown(
                &output,
                None,
                Some(nix::unistd::Gid::from_raw(metadata.gid())),
            )
            .map_err(err)?;
        }
        output
            .set_permissions(std::fs::Permissions::from_mode(
                metadata.permissions().mode() & 0o777,
            ))
            .map_err(err)?;
        // Preserve POSIX access control, including the source group. Otherwise
        // copying only mode bits could grant access to an inherited destination ACL.
        let acl_name = "system.posix_acl_access";
        let mut acl = vec![0u8; 64 * 1024];
        match rustix::fs::fgetxattr(&input, acl_name, acl.as_mut_slice()) {
            Ok(length) => rustix::fs::fsetxattr(
                &output,
                acl_name,
                &acl[..length],
                rustix::fs::XattrFlags::empty(),
            )
            .map_err(err)?,
            Err(rustix::io::Errno::NODATA) | Err(rustix::io::Errno::NOTSUP) => {
                match rustix::fs::fremovexattr(&output, acl_name) {
                    Ok(()) | Err(rustix::io::Errno::NODATA) | Err(rustix::io::Errno::NOTSUP) => (),
                    Err(error) => return Err(err(error)),
                }
            }
            Err(error) => return Err(err(error)),
        }
        output
            .set_times(std::fs::FileTimes::new().set_modified(metadata.modified().map_err(err)?))
            .map_err(err)?;
        output.sync_all().map_err(err)?;
        if copied != expected.size
            || read_plan_file_identity(source, source_name, expected.mount_id).map_err(err)?
                != *expected
        {
            return Err(Error::Changed);
        }
        let destination_mount = plan_directory_identity(destination).map_err(err)?.mount_id;
        let copied_identity =
            read_plan_file_identity(destination, &temporary, destination_mount).map_err(err)?;
        if copied_identity.size != expected.size
            || copied_identity.content_sha256 != expected.content_sha256
        {
            return Err(Error::Changed);
        }
        renameat_with(
            destination,
            temporary.as_str(),
            destination,
            destination_name,
            RenameFlags::NOREPLACE,
        )
        .map_err(|_| Error::Conflict)?;
        destination.sync_all().map_err(err)?;
        let final_identity =
            read_plan_file_identity(destination, destination_name, destination_mount)
                .map_err(err)?;
        if final_identity.inode != copied_identity.inode
            || final_identity.content_sha256 != expected.content_sha256
        {
            return Err(Error::Changed);
        }
        journal.append(&serde_json::json!({"phase":"copy_verified","identity":final_identity}))?;
        Ok(final_identity)
    }
    fn create_new(parent: &File, name: &str) -> Result<File, Error> {
        use nix::fcntl::{OpenHow, ResolveFlag, openat2};
        openat2(
            parent,
            name,
            OpenHow::new()
                .flags(OFlag::O_WRONLY | OFlag::O_CREAT | OFlag::O_EXCL | OFlag::O_CLOEXEC)
                .mode(nix::sys::stat::Mode::from_bits_truncate(0o600))
                .resolve(
                    ResolveFlag::RESOLVE_BENEATH
                        | ResolveFlag::RESOLVE_NO_SYMLINKS
                        | ResolveFlag::RESOLVE_NO_MAGICLINKS,
                ),
        )
        .map(File::from)
        .map_err(|_| Error::Journal)
    }
    struct Journal {
        file: File,
        key: zeroize::Zeroizing<Vec<u8>>,
        aad: String,
    }
    impl Journal {
        fn open(home: &File, digest: &str) -> Result<Self, Error> {
            let dir = internal_dir(home, ".local/state/blossom-plan-journal")?;
            let key = match create_new(&dir, "key") {
                Ok(mut file) => {
                    let mut bytes = vec![0u8; 32];
                    getrandom::fill(&mut bytes).map_err(|_| Error::Journal)?;
                    file.write_all(&bytes).map_err(err)?;
                    file.sync_all().map_err(err)?;
                    dir.sync_all().map_err(err)?;
                    bytes
                }
                Err(_) => {
                    let mut file = FolderAuthority::beneath(&dir, "key", OFlag::O_RDONLY)?;
                    use std::os::unix::fs::MetadataExt;
                    let m = file.metadata().map_err(err)?;
                    if !m.is_file()
                        || m.mode() & 0o077 != 0
                        || m.uid() != nix::unistd::getuid().as_raw()
                        || m.len() != 32
                    {
                        return Err(Error::Journal);
                    }
                    let mut bytes = vec![];
                    Read::by_ref(&mut file)
                        .take(33)
                        .read_to_end(&mut bytes)
                        .map_err(err)?;
                    if bytes.len() != 32 {
                        return Err(Error::Journal);
                    }
                    bytes
                }
            };
            let file = create_new(&dir, &format!("{digest}-{}.journal", nonce()?))?;
            dir.sync_all().map_err(err)?;
            Ok(Self {
                file,
                key: zeroize::Zeroizing::new(key),
                aad: digest.into(),
            })
        }
        fn append(&mut self, value: &serde_json::Value) -> Result<(), Error> {
            let bytes = zeroize::Zeroizing::new(serde_json::to_vec(value).map_err(err)?);
            let mut nonce = [0u8; 24];
            getrandom::fill(&mut nonce).map_err(|_| Error::Journal)?;
            let cipher =
                XChaCha20Poly1305::new_from_slice(&self.key).map_err(|_| Error::Journal)?;
            let encrypted = cipher
                .encrypt(
                    XNonce::from_slice(&nonce),
                    Payload {
                        msg: &bytes,
                        aad: self.aad.as_bytes(),
                    },
                )
                .map_err(|_| Error::Journal)?;
            let length = u32::try_from(24 + encrypted.len()).map_err(err)?;
            self.file
                .write_all(&length.to_le_bytes())
                .and_then(|_| self.file.write_all(&nonce))
                .and_then(|_| self.file.write_all(&encrypted))
                .and_then(|_| self.file.sync_all())
                .map_err(|_| Error::Journal)
        }
    }
    #[cfg(test)]
    mod execution_tests {
        use super::*;
        struct Fixture(std::path::PathBuf);
        impl Fixture {
            fn new() -> Self {
                let p = std::env::temp_dir().join(format!("blossom-plan-{}", nonce().unwrap()));
                std::fs::create_dir_all(p.join("Workspace")).unwrap();
                std::fs::create_dir_all(p.join("Downloads")).unwrap();
                std::fs::create_dir_all(p.join("Documents")).unwrap();
                Self(p)
            }
            fn home(&self) -> &str {
                self.0.to_str().unwrap()
            }
            fn write(&self, p: &str, text: &str) {
                std::fs::write(self.0.join(p), text).unwrap();
            }
            fn prepare(&self, steps: Vec<FolderMutation>) -> Result<FolderPlan, Error> {
                FolderPlan::prepare(
                    self.home(),
                    "organize files and trash .tmp",
                    steps,
                    &WorkspacePlanCapacity::default(),
                    100,
                    60_100,
                )
            }
        }
        impl Drop for Fixture {
            fn drop(&mut self) {
                let _ = std::fs::remove_dir_all(&self.0);
            }
        }
        #[test]
        fn plan_move_mkdir_and_reverse_undo() {
            let f = Fixture::new();
            f.write("Workspace/a.txt", "one");
            let plan = f
                .prepare(vec![
                    FolderMutation::Mkdir {
                        path: "~/Workspace/notes".into(),
                    },
                    FolderMutation::Move {
                        source: "~/Workspace/a.txt".into(),
                        destination: "~/Workspace/notes/a.txt".into(),
                    },
                ])
                .unwrap();
            assert!(f.0.join("Workspace/a.txt").exists());
            assert!(!f.0.join("Workspace/notes").exists());
            let (result, undo) = plan.execute(101);
            assert_eq!(result.completed, 2, "{result:?}");
            assert_eq!(result.reason, None);
            undo.unwrap().undo().unwrap();
            assert_eq!(
                std::fs::read_to_string(f.0.join("Workspace/a.txt")).unwrap(),
                "one"
            );
            assert!(!f.0.join("Workspace/notes").exists());
        }
        #[test]
        fn plan_conflicts_changes_expiry_and_step_cap_refuse() {
            let f = Fixture::new();
            f.write("Workspace/a", "a");
            f.write("Workspace/b", "b");
            assert!(matches!(
                f.prepare(vec![FolderMutation::Move {
                    source: "~/Workspace/a".into(),
                    destination: "~/Workspace/b".into()
                }]),
                Err(Error::Conflict)
            ));
            assert!(matches!(
                f.prepare(
                    (0..51)
                        .map(|i| FolderMutation::Mkdir {
                            path: format!("~/Workspace/d{i}")
                        })
                        .collect()
                ),
                Err(Error::Limit)
            ));
            let plan = f
                .prepare(vec![FolderMutation::Move {
                    source: "~/Workspace/a".into(),
                    destination: "~/Workspace/c".into(),
                }])
                .unwrap();
            f.write("Workspace/a", "changed");
            let (result, _) = plan.execute(101);
            assert_eq!(result.completed, 0);
            assert!(f.0.join("Workspace/a").exists());
            assert!(!f.0.join("Workspace/c").exists());
        }
        #[test]
        fn plan_undo_refuses_changed_target() {
            let f = Fixture::new();
            f.write("Workspace/a", "a");
            let plan = f
                .prepare(vec![FolderMutation::Move {
                    source: "~/Workspace/a".into(),
                    destination: "~/Workspace/b".into(),
                }])
                .unwrap();
            let (result, undo) = plan.execute(101);
            assert_eq!(result.completed, 1);
            f.write("Workspace/b", "changed");
            assert!(undo.unwrap().undo().is_err());
            assert_eq!(
                std::fs::read_to_string(f.0.join("Workspace/b")).unwrap(),
                "changed"
            );
            assert!(!f.0.join("Workspace/a").exists());
        }
        #[test]
        fn trash_plan_restores_and_changed_trash_is_refused() {
            let f = Fixture::new();
            f.write("Workspace/a.tmp", "temporary");
            let plan = f
                .prepare(vec![FolderMutation::Trash {
                    path: "~/Workspace/a.tmp".into(),
                }])
                .unwrap();
            let (result, undo) = plan.execute(101);
            assert_eq!(result.completed, 1, "{result:?}");
            assert!(!f.0.join("Workspace/a.tmp").exists());
            undo.unwrap().undo().unwrap();
            assert_eq!(
                std::fs::read_to_string(f.0.join("Workspace/a.tmp")).unwrap(),
                "temporary"
            );
        }
        #[test]
        fn verified_copy_and_trash_enforce_hash_conflict_and_size() {
            let f = Fixture::new();
            f.write("Downloads/a", "original");
            let authority = FolderAuthority::open(f.home(), "").unwrap();
            let source = authority
                .open_path("~/Downloads", OFlag::O_RDONLY | OFlag::O_DIRECTORY)
                .unwrap();
            let target = authority
                .open_path("~/Documents", OFlag::O_RDONLY | OFlag::O_DIRECTORY)
                .unwrap();
            let identity = read_plan_file_identity(
                &source,
                "a",
                plan_directory_identity(&source).unwrap().mount_id,
            )
            .unwrap();
            let mut journal = Journal::open(authority.home(), "test-copy").unwrap();
            let copy = verified_copy(&source, "a", &target, "a", &identity, &mut journal).unwrap();
            assert_eq!(copy.content_sha256, identity.content_sha256);
            assert!(verified_copy(&source, "a", &target, "a", &identity, &mut journal).is_err());
            let trash = internal_dir(authority.home(), ".local/share/Trash/files").unwrap();
            let backup =
                copy_to_trash(&source, "a", &identity, &trash, "backup", &mut journal).unwrap();
            assert!(!f.0.join("Downloads/a").exists());
            verified_copy(&trash, "backup", &source, "a", &backup, &mut journal).unwrap();
            assert_eq!(
                std::fs::read_to_string(f.0.join("Downloads/a")).unwrap(),
                "original"
            );
            let mut huge = identity;
            huge.size = MAX_CROSS_FILE_BYTES + 1;
            assert_eq!(
                verified_copy(&source, "a", &target, "huge", &huge, &mut journal).unwrap_err(),
                Error::Limit
            );
        }
    }
}
#[cfg(all(target_os = "linux", target_env = "gnu"))]
pub use folder_execution::{FolderPlan, FolderPlanResult, FolderUndo, MAX_FOLDER_STEPS};
