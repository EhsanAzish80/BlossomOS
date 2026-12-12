use crate::file_read::{MAX_FILE_CONTENT_BYTES, MAX_SELECTED_PATH_BYTES, validate_selected_path};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::fmt;

pub const WORKSPACE_FILE_MODE: u32 = 0o600;
pub const MAX_MODEL_WORKSPACE_CONTENT_BYTES: usize = 4096;
pub const MODEL_WORKSPACE_NAME_PATTERN: &str = "^[a-z0-9][a-z0-9._-]{0,63}$";

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ModelWorkspaceCreateProposal {
    pub name: String,
    pub content: String,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ModelWorkspaceProposalError {
    InvalidName,
    InvalidContent,
    ResolutionFailed,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum DirectWorkspaceCreateParse {
    NoMatch,
    Invalid(ModelWorkspaceProposalError),
    Valid(ModelWorkspaceCreateProposal),
}

fn safe_model_name(name: &str) -> bool {
    !name.is_empty()
        && name.len() <= 255
        && !name.starts_with('.')
        && !name.ends_with([' ', '.'])
        && name.chars().all(|c| {
            !unsafe_display_character(c)
                && (c.is_alphanumeric() || matches!(c, ' ' | '.' | '_' | '-' | '(' | ')'))
        })
}

pub(crate) fn unsafe_display_character(character: char) -> bool {
    character == '\0'
        || character == '\u{001b}'
        || matches!(
            character,
            '\u{061c}'
                | '\u{200b}'..='\u{200f}'
                | '\u{202a}'..='\u{202e}'
                | '\u{2060}'..='\u{206f}'
                | '\u{feff}'
        )
}

pub fn validate_model_workspace_proposal(
    proposal: &ModelWorkspaceCreateProposal,
) -> Result<(), ModelWorkspaceProposalError> {
    if validate_relative_destination(&proposal.name).is_err() {
        return Err(ModelWorkspaceProposalError::InvalidName);
    }
    if proposal.content.len() > MAX_MODEL_WORKSPACE_CONTENT_BYTES
        || proposal.content.chars().any(unsafe_display_character)
    {
        return Err(ModelWorkspaceProposalError::InvalidContent);
    }
    Ok(())
}

/// Resolves the deliberately narrow, common create-file command without model
/// inference. Everything returned here still passes through the normal trusted
/// resolver, policy, approval, execution, and verification path.
pub fn parse_obvious_workspace_create(prompt: &str) -> DirectWorkspaceCreateParse {
    let prompt = prompt.trim_start();
    // Keep this v1 recognizer deliberately exact. Prompts outside this literal
    // command form continue through the measured model qualification path.
    let Some(body) = prompt.strip_prefix("create ") else {
        return DirectWorkspaceCreateParse::NoMatch;
    };
    let separator = " containing ";
    let Some(separator_index) = body.find(separator) else {
        return DirectWorkspaceCreateParse::NoMatch;
    };
    let original_body = &prompt["create ".len()..];
    let mut name = original_body[..separator_index].trim();
    let content = original_body[separator_index + separator.len()..].trim();

    for prefix in [
        "a text file called ",
        "a text file named ",
        "a file called ",
        "a file named ",
        "a file ",
        "file ",
    ] {
        if name.to_ascii_lowercase().starts_with(prefix) {
            name = name[prefix.len()..].trim();
            break;
        }
    }
    name = name.trim_matches('`');
    if content.is_empty() {
        return DirectWorkspaceCreateParse::Invalid(ModelWorkspaceProposalError::InvalidContent);
    }
    let proposal = ModelWorkspaceCreateProposal {
        name: name.into(),
        content: content.into(),
    };
    match validate_model_workspace_proposal(&proposal) {
        Ok(()) => DirectWorkspaceCreateParse::Valid(proposal),
        Err(error) => DirectWorkspaceCreateParse::Invalid(error),
    }
}

/// Parse a model/user destination through the same seven-root path contract.
/// Relative basenames default to Workspace; every parent must already exist.
pub fn parse_create_path(value: &str) -> Result<(String, String), &'static str> {
    let path = if value.contains('/') {
        crate::folder_tools::parse_model_path(value)
    } else {
        crate::folder_tools::parse_model_path(&format!("Workspace/{value}"))
    }.map_err(|_| "Use a path inside Workspace, Documents, Downloads, Desktop, Pictures, Music or Videos. Nothing was done.")?;
    let (root, relative) = path
        .split_once('/')
        .ok_or("Please include a filename. Nothing was done.")?;
    validate_relative_destination(relative)
        .map_err(|_| "That filename is unsafe or exceeds 255 bytes. Nothing was done.")?;
    let mut relative = relative.to_owned();
    if !relative.rsplit('/').next().unwrap_or("").contains('.') {
        relative.push_str(".txt");
    }
    validate_relative_destination(&relative).map_err(
        |_| "The filename including its .txt extension exceeds 255 bytes. Nothing was done.",
    )?;
    Ok((root.to_owned(), relative))
}

fn quoted_spans(text: &str) -> Result<Vec<(usize, usize, &str)>, ModelWorkspaceProposalError> {
    let mut spans = Vec::new();
    let mut open = None;
    for (at, c) in text.char_indices() {
        if text[..at].bytes().rev().take_while(|b| *b == b'\\').count() % 2 == 1 {
            continue;
        }
        if let Some((close, start, content_start)) = open {
            if c == close {
                spans.push((start, at + c.len_utf8(), &text[content_start..at]));
                open = None;
            }
        } else if matches!(c, '"' | '`' | '“')
            || (c == '\'' && (at == 0 || text[..at].ends_with(char::is_whitespace)))
        {
            open = Some((if c == '“' { '”' } else { c }, at, at + c.len_utf8()));
        }
    }
    if open.is_some() {
        return Err(ModelWorkspaceProposalError::InvalidContent);
    }
    Ok(spans)
}

// Keep exact payload bytes. Only syntax outside the selected payload is routing input.
fn explicit_payload(
    text: &str,
) -> Result<Option<(String, String, String)>, ModelWorkspaceProposalError> {
    let quotes = quoted_spans(text)?;
    let lower = text.to_ascii_lowercase();
    let delimiter = [
        " containing ",
        " with the text ",
        " that says ",
        " saying ",
        " with ",
    ]
    .into_iter()
    .flat_map(|d| lower.match_indices(d).map(move |(at, _)| (at, d)))
    .filter(|(at, _)| !quotes.iter().any(|(a, b, _)| a < at && at < b))
    .min_by_key(|(at, d)| (*at, std::cmp::Reverse(d.len())));
    if let Some((at, d)) = delimiter {
        let start = at + d.len();
        if let Some((_, end, value)) = quotes.iter().find(|(a, _, _)| *a >= start) {
            return Ok(Some((
                text[..at].into(),
                text[*end..].into(),
                (*value).into(),
            )));
        }
        return Ok(Some((
            text[..at].into(),
            String::new(),
            text[start..].trim().into(),
        )));
    }
    if quotes.len() > 1 {
        return Err(ModelWorkspaceProposalError::InvalidContent);
    }
    Ok(quotes
        .first()
        .map(|(start, end, value)| (text[..*start].into(), text[*end..].into(), (*value).into())))
}

fn take_location(text: &str) -> Result<Option<(String, Option<String>)>, &'static str> {
    let words: Vec<_> = text.split_whitespace().collect();
    let mut keep = vec![true; words.len()];
    let mut root: Option<String> = None;
    for i in 0..words.len() {
        if !["on", "in", "to"].contains(&words[i].to_ascii_lowercase().as_str()) {
            continue;
        }
        let j = i
            + 1
            + usize::from(
                words
                    .get(i + 1)
                    .is_some_and(|w| w.eq_ignore_ascii_case("my")),
            );
        let Some(word) = words.get(j) else {
            continue;
        };
        let word = word.trim_end_matches([',', '.']);
        if let Some(found) = crate::folder_tools::ROOT_NAMES
            .iter()
            .find(|r| r.eq_ignore_ascii_case(word))
        {
            if root.as_ref().is_some_and(|r| r != found) {
                return Ok(None);
            }
            root = Some((*found).into());
            for item in &mut keep[i..=j] {
                *item = false;
            }
        }
    }
    // Remove routing spans without rebuilding the filename: repeated spaces are meaningful.
    let mut result = text.to_owned();
    let mut offset = 0;
    let mut remove = Vec::new();
    for (i, word) in words.iter().enumerate() {
        let at = offset + text[offset..].find(word).expect("split word exists");
        if !keep[i] {
            remove.push((at, at + word.len()));
        }
        offset = at + word.len();
    }
    for (a, b) in remove.into_iter().rev() {
        result.replace_range(a..b, "");
    }
    Ok(Some((result, root)))
}

/// A conservative positive parser; uncertainty falls through to the model.
pub fn parse_direct_folder_create(
    prompt: &str,
) -> Result<Option<(String, ModelWorkspaceCreateProposal)>, &'static str> {
    let Some((head, tail, content)) = explicit_payload(prompt).ok().flatten() else {
        return Ok(None);
    };
    // Only a location phrase may follow a quoted payload. Do not absorb extra prose into its name.
    if !tail.trim().is_empty() {
        let Some((rest, root)) = take_location(&tail)? else {
            return Ok(None);
        };
        if root.is_none() || !rest.trim().is_empty() {
            return Ok(None);
        }
    }
    let header = if tail.is_empty() {
        head
    } else {
        format!("{head} {tail}")
    };
    let Some((without_location, location)) = take_location(&header)? else {
        return Ok(None);
    };
    let mut name = without_location.trim();
    for prefix in ["can you ", "could you ", "please "] {
        if name.to_ascii_lowercase().starts_with(prefix) {
            name = name[prefix.len()..].trim_start();
        }
    }
    let Some((verb, rest)) = name.split_once(char::is_whitespace) else {
        return Ok(None);
    };
    if !["create", "creat", "crate", "make", "new", "write"]
        .contains(&verb.to_ascii_lowercase().as_str())
    {
        return Ok(None);
    }
    name = rest.trim();
    for prefix in [
        "a text file ",
        "a txt file ",
        "a file ",
        "a note ",
        "text file ",
        "txt file ",
        "file ",
        "note ",
    ] {
        if name.to_ascii_lowercase().starts_with(prefix) {
            name = name[prefix.len()..].trim_start();
            break;
        }
    }
    for prefix in ["called ", "named "] {
        if name.to_ascii_lowercase().starts_with(prefix) {
            name = name[prefix.len()..].trim_start();
            break;
        }
    }
    name = name.trim_matches('`');
    if name.split('/').any(|p| p == "..") || name.starts_with('/') || name.contains('\\') {
        return Err("Path escapes and outside-root paths are not allowed. Nothing was done.");
    }
    if name.is_empty()
        || [
            "a file",
            "a note",
            "a text file",
            "a txt file",
            "file",
            "note",
        ]
        .contains(&name.to_ascii_lowercase().as_str())
    {
        return Err(
            "Please give the file a name, for example: create hello.txt containing hello world. Nothing was done.",
        );
    }
    let filenames = name
        .split_whitespace()
        .filter(|word| {
            word.rsplit_once('.')
                .is_some_and(|(a, b)| !a.is_empty() && !b.is_empty())
        })
        .count();
    if filenames > 1 {
        return Ok(None);
    }
    if location.is_none()
        && !name.contains('/')
        && quoted_spans(prompt).is_ok_and(|q| q.is_empty())
        && take_location(&content)?.is_some_and(|(_, root)| root.is_some())
    {
        return Ok(None); // an unquoted suffix could be payload or routing, so do not guess
    }
    let candidate = if name.contains('/') {
        name.to_owned()
    } else {
        format!("{}/{name}", location.as_deref().unwrap_or("Workspace"))
    };
    let (root, mut relative) = parse_create_path(&candidate)?;
    if location.as_ref().is_some_and(|l| *l != root) {
        return Ok(None);
    }
    if !relative.rsplit('/').next().unwrap_or("").contains('.') {
        relative.push_str(".txt");
    }
    let proposal = ModelWorkspaceCreateProposal {
        name: relative,
        content,
    };
    validate_model_workspace_proposal(&proposal)
        .map_err(|_| "The filename or content is unsafe or too long. Nothing was done.")?;
    Ok(Some((root, proposal)))
}

/// User-supplied text wins even when the model selected a different payload.
pub fn apply_explicit_create_content(
    prompt: &str,
    mut proposal: ModelWorkspaceCreateProposal,
) -> Result<ModelWorkspaceCreateProposal, ModelWorkspaceProposalError> {
    if let Some((_, _, content)) = explicit_payload(prompt)? {
        if content.is_empty() {
            return Err(ModelWorkspaceProposalError::InvalidContent);
        }
        proposal.content = content;
    }
    validate_model_workspace_proposal(&proposal)?;
    Ok(proposal)
}

pub fn model_workspace_proposal_schema() -> serde_json::Value {
    serde_json::json!({
        "type": "object",
        "additionalProperties": false,
        "required": ["name", "content"],
        "properties": {
            "name": {"type": "string", "pattern": MODEL_WORKSPACE_NAME_PATTERN, "maxLength": 64},
            "content": {"type": "string", "maxLength": MAX_MODEL_WORKSPACE_CONTENT_BYTES}
        }
    })
}

pub fn model_workspace_proposal_schema_bytes() -> Vec<u8> {
    serde_json::to_vec(&model_workspace_proposal_schema())
        .expect("closed workspace proposal schema must serialize")
}

pub fn model_workspace_constraint_digests() -> (String, String) {
    (
        digest(&model_workspace_proposal_schema_bytes()),
        digest(model_workspace_proposal_grammar().as_bytes()),
    )
}

pub fn model_workspace_proposal_grammar() -> String {
    format!(
        concat!(
            "root ::= proposal\n",
            "proposal ::= \"{{\\\"name\\\":\\\"\" name \"\\\",\\\"content\\\":\\\"\" content \"\\\"}}\"\n",
            "name ::= [a-z0-9] [a-z0-9._-]{{0,63}}\n",
            "content ::= content-char{{0,{}}}\n",
            "content-char ::= [ -!#-Z\\[\\]-~] | \"\\\\\\\"\" | \"\\\\\\\\\" | \"\\\\n\"\n"
        ),
        MAX_MODEL_WORKSPACE_CONTENT_BYTES
    )
}

#[cfg(all(target_os = "linux", target_env = "gnu"))]
pub fn resolve_model_workspace_proposal(
    session_workspace_root: &str,
    proposal: &ModelWorkspaceCreateProposal,
) -> Result<AtomicWorkspaceFileCreator, ModelWorkspaceProposalError> {
    validate_model_workspace_proposal(proposal)?;
    AtomicWorkspaceFileCreator::select(session_workspace_root, &proposal.name, &proposal.content)
        .map_err(|_| ModelWorkspaceProposalError::ResolutionFailed)
}

#[cfg(not(all(target_os = "linux", target_env = "gnu")))]
pub fn resolve_model_workspace_proposal(
    _: &str,
    proposal: &ModelWorkspaceCreateProposal,
) -> Result<AtomicWorkspaceFileCreator, ModelWorkspaceProposalError> {
    validate_model_workspace_proposal(proposal)?;
    Err(ModelWorkspaceProposalError::ResolutionFailed)
}

#[derive(Clone, Debug, PartialEq, Eq, Hash, Serialize)]
pub struct DirectoryIdentity {
    pub device: u64,
    pub inode: u64,
}

impl DirectoryIdentity {
    pub fn is_valid(&self) -> bool {
        self.device > 0 && self.inode > 0
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Hash, Serialize)]
pub struct WorkspaceCreateSelection {
    pub workspace_root: String,
    pub root_identity: DirectoryIdentity,
    pub parent_identity: DirectoryIdentity,
    pub relative_destination: String,
    pub content: String,
    pub content_sha256: String,
    pub mode: u32,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum WorkspaceCreateState {
    DurableCreated,
    PublishedDurabilityUncertain,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
pub struct WorkspaceFileCreated {
    pub workspace_root: String,
    pub relative_destination: String,
    pub root_identity: DirectoryIdentity,
    pub parent_identity: DirectoryIdentity,
    pub created_device: u64,
    pub created_inode: u64,
    pub source_bytes: usize,
    pub source_sha256: String,
    pub mode: u32,
    pub state: WorkspaceCreateState,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum WorkspaceCreateError {
    UnsupportedPlatform,
    InvalidWorkspaceRoot,
    InvalidDestination,
    InvalidContent,
    SelectionFailed,
    DestinationExists,
    IdentityChanged,
    UnnamedCreateFailed,
    WriteFailed,
    VerificationFailed,
    PublishConflict,
    PublishFailed,
}

impl fmt::Display for WorkspaceCreateError {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        formatter.write_str(match self {
            Self::UnsupportedPlatform => {
                "workspace creation requires Linux openat2 and O_TMPFILE publication"
            }
            Self::InvalidWorkspaceRoot => "workspace root is not an exact absolute path",
            Self::InvalidDestination => "destination is not an exact relative file path",
            Self::InvalidContent => "content or its digest is invalid",
            Self::SelectionFailed => "workspace or parent selection failed",
            Self::DestinationExists => "the destination already exists",
            Self::IdentityChanged => "the retained workspace identity changed",
            Self::UnnamedCreateFailed => "the private unnamed file could not be created",
            Self::WriteFailed => "the private unnamed file could not be written durably",
            Self::VerificationFailed => "unnamed file verification failed",
            Self::PublishConflict => "the destination appeared before atomic publication",
            Self::PublishFailed => "atomic no-replace publication failed",
        })
    }
}

impl std::error::Error for WorkspaceCreateError {}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
pub enum WorkspaceUndoError {
    PlanRefused {
        remaining: usize,
        reason: crate::folder_tools::FolderError,
    },
    Unavailable,
    Changed,
    WorkspaceChanged,
    Io,
    RecoveryRequired,
}
impl fmt::Display for WorkspaceUndoError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        if let Self::PlanRefused { remaining, reason } = self {
            return write!(
                f,
                "Undo stopped with {remaining} steps remaining: {} Nothing was forced.",
                reason.message()
            );
        }
        f.write_str(match self {
            Self::PlanRefused{..}=>unreachable!(),
            Self::Unavailable => "No create is available to undo in this session.",
            Self::Changed => "Undo refused: the created file was changed or replaced.",
            Self::WorkspaceChanged => "Undo refused: the workspace or destination folder changed.",
            Self::Io => "Undo could not safely access the file. Nothing was forced.",
            Self::RecoveryRequired => "Undo stopped: a file is preserved under .blossom-undo-* in its destination folder; the original name was not overwritten.",
        })
    }
}

pub trait WorkspaceCreateProvider {
    fn undo_created_file(&mut self, _: &WorkspaceFileCreated) -> Result<(), WorkspaceUndoError> {
        Err(WorkspaceUndoError::Unavailable)
    }
    fn selection(&self) -> &WorkspaceCreateSelection;
    fn create_selected_file(
        &mut self,
        expected: &WorkspaceCreateSelection,
    ) -> Result<WorkspaceFileCreated, WorkspaceCreateError>;
}

#[derive(Clone, Debug)]
pub struct UnavailableWorkspaceCreateProvider {
    selection: WorkspaceCreateSelection,
}

impl Default for UnavailableWorkspaceCreateProvider {
    fn default() -> Self {
        Self {
            selection: WorkspaceCreateSelection {
                workspace_root: "/unavailable".into(),
                root_identity: DirectoryIdentity {
                    device: 1,
                    inode: 1,
                },
                parent_identity: DirectoryIdentity {
                    device: 1,
                    inode: 1,
                },
                relative_destination: "unavailable".into(),
                content: String::new(),
                content_sha256: digest(&[]),
                mode: WORKSPACE_FILE_MODE,
            },
        }
    }
}

impl WorkspaceCreateProvider for UnavailableWorkspaceCreateProvider {
    fn selection(&self) -> &WorkspaceCreateSelection {
        &self.selection
    }
    fn create_selected_file(
        &mut self,
        _: &WorkspaceCreateSelection,
    ) -> Result<WorkspaceFileCreated, WorkspaceCreateError> {
        Err(WorkspaceCreateError::UnsupportedPlatform)
    }
}

pub fn validate_relative_destination(path: &str) -> Result<(), WorkspaceCreateError> {
    if path.is_empty()
        || path.len() > MAX_SELECTED_PATH_BYTES
        || path.starts_with('/')
        || path.ends_with('/')
        || path.contains('\\')
        || path
            .chars()
            .any(|c| c.is_control() || unsafe_display_character(c))
        || !path.rsplit('/').next().is_some_and(safe_model_name)
        || path
            .split('/')
            .any(|part| part.is_empty() || part == "." || part == ".." || part.len() > 255)
    {
        return Err(WorkspaceCreateError::InvalidDestination);
    }
    Ok(())
}

pub fn validate_workspace_selection(
    selection: &WorkspaceCreateSelection,
) -> Result<(), WorkspaceCreateError> {
    validate_selected_path(&selection.workspace_root)
        .map_err(|_| WorkspaceCreateError::InvalidWorkspaceRoot)?;
    validate_relative_destination(&selection.relative_destination)?;
    if !selection.root_identity.is_valid()
        || !selection.parent_identity.is_valid()
        || selection.root_identity.device != selection.parent_identity.device
        || selection.content.len() > MAX_FILE_CONTENT_BYTES
        || selection.mode != WORKSPACE_FILE_MODE
        || selection.content_sha256 != digest(selection.content.as_bytes())
    {
        return Err(WorkspaceCreateError::InvalidContent);
    }
    Ok(())
}

#[cfg(all(target_os = "linux", target_env = "gnu"))]
#[derive(Debug)]
pub struct AtomicWorkspaceFileCreator {
    selection: WorkspaceCreateSelection,
    root: std::fs::File,
    parent: std::fs::File,
    created_file: Option<std::fs::File>,
    created_metadata: Option<Box<std::fs::Metadata>>,
}

#[cfg(not(all(target_os = "linux", target_env = "gnu")))]
#[derive(Clone, Copy, Debug, Default)]
pub struct AtomicWorkspaceFileCreator;

#[cfg(not(all(target_os = "linux", target_env = "gnu")))]
impl AtomicWorkspaceFileCreator {
    pub fn select(_: &str, _: &str, _: &str) -> Result<Self, WorkspaceCreateError> {
        Err(WorkspaceCreateError::UnsupportedPlatform)
    }
}

#[cfg(not(all(target_os = "linux", target_env = "gnu")))]
impl WorkspaceCreateProvider for AtomicWorkspaceFileCreator {
    fn selection(&self) -> &WorkspaceCreateSelection {
        panic!("Linux GNU-only provider cannot be constructed")
    }
    fn create_selected_file(
        &mut self,
        _: &WorkspaceCreateSelection,
    ) -> Result<WorkspaceFileCreated, WorkspaceCreateError> {
        Err(WorkspaceCreateError::UnsupportedPlatform)
    }
}

#[cfg(all(target_os = "linux", target_env = "gnu"))]
impl AtomicWorkspaceFileCreator {
    pub fn select(
        root_path: &str,
        destination: &str,
        content: &str,
    ) -> Result<Self, WorkspaceCreateError> {
        use nix::errno::Errno;
        use nix::fcntl::{OFlag, OpenHow, ResolveFlag, open, openat2};
        use nix::sys::stat::Mode;
        use std::fs::File;

        validate_selected_path(root_path)
            .map_err(|_| WorkspaceCreateError::InvalidWorkspaceRoot)?;
        validate_relative_destination(destination)?;
        if content.len() > MAX_FILE_CONTENT_BYTES {
            return Err(WorkspaceCreateError::InvalidContent);
        }
        let slash_root = open(
            "/",
            OFlag::O_RDONLY | OFlag::O_DIRECTORY | OFlag::O_CLOEXEC,
            Mode::empty(),
        )
        .map_err(|_| WorkspaceCreateError::SelectionFailed)?;
        let root_relative = root_path
            .strip_prefix('/')
            .ok_or(WorkspaceCreateError::InvalidWorkspaceRoot)?;
        let directory_how = OpenHow::new()
            .flags(OFlag::O_RDONLY | OFlag::O_DIRECTORY | OFlag::O_CLOEXEC)
            .resolve(
                ResolveFlag::RESOLVE_BENEATH
                    | ResolveFlag::RESOLVE_NO_SYMLINKS
                    | ResolveFlag::RESOLVE_NO_MAGICLINKS,
            );
        let root = File::from(
            openat2(&slash_root, root_relative, directory_how)
                .map_err(|_| WorkspaceCreateError::SelectionFailed)?,
        );
        let root_identity = directory_identity(&root)?;
        let (parent_path, final_name) = destination.rsplit_once('/').unwrap_or(("", destination));
        let parent = if parent_path.is_empty() {
            root.try_clone()
                .map_err(|_| WorkspaceCreateError::SelectionFailed)?
        } else {
            let parent_how = OpenHow::new()
                .flags(OFlag::O_RDONLY | OFlag::O_DIRECTORY | OFlag::O_CLOEXEC)
                .resolve(
                    ResolveFlag::RESOLVE_BENEATH
                        | ResolveFlag::RESOLVE_NO_SYMLINKS
                        | ResolveFlag::RESOLVE_NO_MAGICLINKS
                        | ResolveFlag::RESOLVE_NO_XDEV,
                );
            File::from(
                openat2(&root, parent_path, parent_how)
                    .map_err(|_| WorkspaceCreateError::SelectionFailed)?,
            )
        };
        let parent_identity = directory_identity(&parent)?;
        if parent_identity.device != root_identity.device {
            return Err(WorkspaceCreateError::SelectionFailed);
        }
        let probe_how = OpenHow::new()
            .flags(OFlag::O_RDONLY | OFlag::O_CLOEXEC | OFlag::O_NONBLOCK)
            .resolve(
                ResolveFlag::RESOLVE_BENEATH
                    | ResolveFlag::RESOLVE_NO_SYMLINKS
                    | ResolveFlag::RESOLVE_NO_MAGICLINKS
                    | ResolveFlag::RESOLVE_NO_XDEV,
            );
        match openat2(&parent, final_name, probe_how) {
            Ok(_) => return Err(WorkspaceCreateError::DestinationExists),
            Err(Errno::ENOENT) => {}
            Err(_) => return Err(WorkspaceCreateError::SelectionFailed),
        }
        let selection = WorkspaceCreateSelection {
            workspace_root: root_path.into(),
            root_identity,
            parent_identity,
            relative_destination: destination.into(),
            content: content.into(),
            content_sha256: digest(content.as_bytes()),
            mode: WORKSPACE_FILE_MODE,
        };
        Ok(Self {
            selection,
            root,
            parent,
            created_file: None,
            created_metadata: None,
        })
    }

    fn create_with_directory_sync(
        &mut self,
        expected: &WorkspaceCreateSelection,
        sync_directory: bool,
    ) -> Result<WorkspaceFileCreated, WorkspaceCreateError> {
        use nix::errno::Errno;
        use nix::fcntl::{AtFlags, OFlag, openat};
        use nix::sys::stat::{Mode, fchmod};
        use nix::unistd::{fsync, linkat};
        use std::fs::File;
        use std::io::{Read, Seek, SeekFrom, Write};

        if expected != &self.selection
            || validate_workspace_selection(expected).is_err()
            || directory_identity(&self.root)? != expected.root_identity
            || directory_identity(&self.parent)? != expected.parent_identity
        {
            return Err(WorkspaceCreateError::IdentityChanged);
        }
        // Re-resolve nested parents at execution, rather than following a folder
        // descriptor whose approved path may have been renamed after preview.
        let parent_path = expected
            .relative_destination
            .rsplit_once('/')
            .map_or(".", |(p, _)| p);
        let how = nix::fcntl::OpenHow::new()
            .flags(OFlag::O_RDONLY | OFlag::O_DIRECTORY | OFlag::O_CLOEXEC)
            .resolve(
                nix::fcntl::ResolveFlag::RESOLVE_BENEATH
                    | nix::fcntl::ResolveFlag::RESOLVE_NO_SYMLINKS
                    | nix::fcntl::ResolveFlag::RESOLVE_NO_MAGICLINKS
                    | nix::fcntl::ResolveFlag::RESOLVE_NO_XDEV,
            );
        let current_parent = File::from(
            nix::fcntl::openat2(&self.root, parent_path, how)
                .map_err(|_| WorkspaceCreateError::IdentityChanged)?,
        );
        if directory_identity(&current_parent)? != expected.parent_identity {
            return Err(WorkspaceCreateError::IdentityChanged);
        }
        let final_name = expected
            .relative_destination
            .rsplit('/')
            .next()
            .ok_or(WorkspaceCreateError::InvalidDestination)?;
        let mut temp = File::from(
            openat(
                &self.parent,
                ".",
                OFlag::O_RDWR | OFlag::O_TMPFILE | OFlag::O_CLOEXEC,
                Mode::S_IRUSR | Mode::S_IWUSR,
            )
            .map_err(|_| WorkspaceCreateError::UnnamedCreateFailed)?,
        );
        let prepublish = (|| -> Result<(u64, u64), WorkspaceCreateError> {
            fchmod(&temp, Mode::S_IRUSR | Mode::S_IWUSR)
                .map_err(|_| WorkspaceCreateError::WriteFailed)?;
            temp.write_all(expected.content.as_bytes())
                .map_err(|_| WorkspaceCreateError::WriteFailed)?;
            fsync(&temp).map_err(|_| WorkspaceCreateError::WriteFailed)?;
            temp.seek(SeekFrom::Start(0))
                .map_err(|_| WorkspaceCreateError::VerificationFailed)?;
            let mut bytes = Vec::new();
            Read::by_ref(&mut temp)
                .take((MAX_FILE_CONTENT_BYTES + 1) as u64)
                .read_to_end(&mut bytes)
                .map_err(|_| WorkspaceCreateError::VerificationFailed)?;
            let metadata = temp
                .metadata()
                .map_err(|_| WorkspaceCreateError::VerificationFailed)?;
            use std::os::unix::fs::{MetadataExt, PermissionsExt};
            if !metadata.file_type().is_file()
                || bytes.len() > MAX_FILE_CONTENT_BYTES
                || bytes != expected.content.as_bytes()
                || digest(&bytes) != expected.content_sha256
                || metadata.permissions().mode() & 0o777 != WORKSPACE_FILE_MODE
            {
                return Err(WorkspaceCreateError::VerificationFailed);
            }
            Ok((metadata.dev(), metadata.ino()))
        })();
        let (created_device, created_inode) = prepublish?;
        match linkat(&temp, "", &self.parent, final_name, AtFlags::AT_EMPTY_PATH) {
            Ok(()) => {}
            Err(error) => {
                return Err(if error == Errno::EEXIST {
                    WorkspaceCreateError::PublishConflict
                } else {
                    WorkspaceCreateError::PublishFailed
                });
            }
        }
        let state = if sync_directory && fsync(&self.parent).is_ok() {
            WorkspaceCreateState::DurableCreated
        } else {
            WorkspaceCreateState::PublishedDurabilityUncertain
        };
        self.created_metadata = temp.metadata().ok().map(Box::new);
        self.created_file = Some(temp);
        Ok(WorkspaceFileCreated {
            workspace_root: expected.workspace_root.clone(),
            relative_destination: expected.relative_destination.clone(),
            root_identity: expected.root_identity.clone(),
            parent_identity: expected.parent_identity.clone(),
            created_device,
            created_inode,
            source_bytes: expected.content.len(),
            source_sha256: expected.content_sha256.clone(),
            mode: WORKSPACE_FILE_MODE,
            state,
        })
    }
}

#[cfg(all(target_os = "linux", target_env = "gnu"))]
impl WorkspaceCreateProvider for AtomicWorkspaceFileCreator {
    fn undo_created_file(
        &mut self,
        receipt: &WorkspaceFileCreated,
    ) -> Result<(), WorkspaceUndoError> {
        use nix::fcntl::{OFlag, OpenHow, RenameFlags, ResolveFlag, open, openat2, renameat2};
        use nix::sys::stat::Mode;
        use nix::unistd::{UnlinkatFlags, fsync, unlinkat};
        use std::io::{Read, Seek, SeekFrom};
        use std::os::unix::fs::MetadataExt;
        let changed = WorkspaceUndoError::Changed;
        let io = WorkspaceUndoError::Io;
        let original = self
            .created_metadata
            .as_ref()
            .ok_or(WorkspaceUndoError::Unavailable)?;
        let file = self
            .created_file
            .as_mut()
            .ok_or(WorkspaceUndoError::Unavailable)?;
        let how = OpenHow::new()
            .flags(OFlag::O_RDONLY | OFlag::O_DIRECTORY | OFlag::O_CLOEXEC)
            .resolve(
                ResolveFlag::RESOLVE_BENEATH
                    | ResolveFlag::RESOLVE_NO_SYMLINKS
                    | ResolveFlag::RESOLVE_NO_MAGICLINKS,
            );
        let slash = open(
            "/",
            OFlag::O_RDONLY | OFlag::O_DIRECTORY | OFlag::O_CLOEXEC,
            Mode::empty(),
        )
        .map_err(|_| io)?;
        let root = std::fs::File::from(
            openat2(
                &slash,
                self.selection.workspace_root.trim_start_matches('/'),
                how,
            )
            .map_err(|_| WorkspaceUndoError::WorkspaceChanged)?,
        );
        if directory_identity(&root).ok().as_ref() != Some(&receipt.root_identity) {
            return Err(WorkspaceUndoError::WorkspaceChanged);
        }
        let (parent_path, name) = self
            .selection
            .relative_destination
            .rsplit_once('/')
            .unwrap_or((".", &self.selection.relative_destination));
        let parent = std::fs::File::from(
            openat2(&root, parent_path, how).map_err(|_| WorkspaceUndoError::WorkspaceChanged)?,
        );
        if directory_identity(&parent).ok().as_ref() != Some(&receipt.parent_identity) {
            return Err(WorkspaceUndoError::WorkspaceChanged);
        }
        let same = |m: &std::fs::Metadata| {
            m.is_file()
                && m.nlink() == 1
                && m.dev() == receipt.created_device
                && m.ino() == receipt.created_inode
                && m.len() == receipt.source_bytes as u64
                && m.mtime() == original.mtime()
                && m.mtime_nsec() == original.mtime_nsec()
        };
        let read_matches = |f: &mut std::fs::File| -> Result<bool, WorkspaceUndoError> {
            let before = f.metadata().map_err(|_| io)?;
            f.seek(SeekFrom::Start(0)).map_err(|_| io)?;
            let mut bytes = Vec::new();
            Read::by_ref(f)
                .take((MAX_FILE_CONTENT_BYTES + 1) as u64)
                .read_to_end(&mut bytes)
                .map_err(|_| io)?;
            let after = f.metadata().map_err(|_| io)?;
            Ok(same(&before)
                && same(&after)
                && before.ctime() == after.ctime()
                && before.ctime_nsec() == after.ctime_nsec()
                && digest(&bytes) == receipt.source_sha256)
        };
        if !read_matches(file)?
            || file.metadata().map_err(|_| io)?.ctime() != original.ctime()
            || file.metadata().map_err(|_| io)?.ctime_nsec() != original.ctime_nsec()
        {
            return Err(changed);
        }
        let file_how = OpenHow::new()
            .flags(OFlag::O_RDONLY | OFlag::O_NONBLOCK | OFlag::O_CLOEXEC)
            .resolve(
                ResolveFlag::RESOLVE_BENEATH
                    | ResolveFlag::RESOLVE_NO_SYMLINKS
                    | ResolveFlag::RESOLVE_NO_MAGICLINKS,
            );
        let named = std::fs::File::from(openat2(&parent, name, file_how).map_err(|_| changed)?);
        if !same(&named.metadata().map_err(|_| io)?) {
            return Err(changed);
        }
        let mut random = [0u8; 16];
        getrandom::fill(&mut random).map_err(|_| io)?;
        let stage = format!(
            ".blossom-undo-{}",
            random
                .iter()
                .map(|b| format!("{b:02x}"))
                .collect::<String>()
        );
        // Never unlink the caller-visible path after a check: isolate first,
        // then revalidate the moved entry and retained inode before deletion.
        renameat2(
            &parent,
            name,
            &parent,
            stage.as_str(),
            RenameFlags::RENAME_NOREPLACE,
        )
        .map_err(|_| io)?;
        let verified = (|| {
            let staged = std::fs::File::from(
                openat2(&parent, stage.as_str(), file_how).map_err(|_| changed)?,
            );
            if !same(&staged.metadata().map_err(|_| io)?) || !read_matches(file)? {
                return Err(changed);
            }
            unlinkat(&parent, stage.as_str(), UnlinkatFlags::NoRemoveDir).map_err(|_| io)
        })();
        if let Err(error) = verified {
            if renameat2(
                &parent,
                stage.as_str(),
                &parent,
                name,
                RenameFlags::RENAME_NOREPLACE,
            )
            .is_err()
            {
                return Err(WorkspaceUndoError::RecoveryRequired);
            }
            return Err(error);
        }
        let _ = fsync(&parent);
        self.created_file = None;
        self.created_metadata = None;
        Ok(())
    }

    fn selection(&self) -> &WorkspaceCreateSelection {
        &self.selection
    }
    fn create_selected_file(
        &mut self,
        expected: &WorkspaceCreateSelection,
    ) -> Result<WorkspaceFileCreated, WorkspaceCreateError> {
        self.create_with_directory_sync(expected, true)
    }
}

#[cfg(all(target_os = "linux", target_env = "gnu"))]
fn directory_identity(file: &std::fs::File) -> Result<DirectoryIdentity, WorkspaceCreateError> {
    use std::os::unix::fs::MetadataExt;
    let metadata = file
        .metadata()
        .map_err(|_| WorkspaceCreateError::SelectionFailed)?;
    if !metadata.file_type().is_dir() {
        return Err(WorkspaceCreateError::SelectionFailed);
    }
    Ok(DirectoryIdentity {
        device: metadata.dev(),
        inode: metadata.ino(),
    })
}

pub fn digest(bytes: &[u8]) -> String {
    Sha256::digest(bytes)
        .iter()
        .map(|byte| format!("{byte:02x}"))
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn explicit_user_content_overrides_model_content() {
        let proposal = || ModelWorkspaceCreateProposal {
            name: "note.txt".into(),
            content: "invented".into(),
        };
        for (prompt, wanted) in [
            ("make note.txt containing exact text", "exact text"),
            (
                "write note.txt with the text hello containing world",
                "hello containing world",
            ),
            ("write note.txt with the text \"hello\"", "hello"),
            ("write \"hello\" into note.txt", "hello"),
        ] {
            assert_eq!(
                apply_explicit_create_content(prompt, proposal())
                    .unwrap()
                    .content,
                wanted
            );
        }
        assert_eq!(
            apply_explicit_create_content(
                "Write \"containing another containing word\" into quote.txt.",
                proposal()
            )
            .unwrap()
            .content,
            "containing another containing word"
        );
        assert_eq!(
            apply_explicit_create_content("make a note", proposal())
                .unwrap()
                .content,
            "invented"
        );
        assert!(apply_explicit_create_content("make note.txt containing ", proposal()).is_err());
        assert!(apply_explicit_create_content("write \"one\" or \"two\"", proposal()).is_err());
    }
    #[test]
    fn obvious_create_request_is_resolved_without_swapping_name_and_content() {
        assert_eq!(
            parse_obvious_workspace_create(
                "create manual-proof.txt containing clean image password approval works"
            ),
            DirectWorkspaceCreateParse::Valid(ModelWorkspaceCreateProposal {
                name: "manual-proof.txt".into(),
                content: "clean image password approval works".into(),
            })
        );
        assert_eq!(
            parse_obvious_workspace_create("create a text file called note.txt containing hello"),
            DirectWorkspaceCreateParse::Valid(ModelWorkspaceCreateProposal {
                name: "note.txt".into(),
                content: "hello".into(),
            })
        );
        assert_eq!(
            parse_obvious_workspace_create(
                "create note.txt containing this content contains containing twice"
            ),
            DirectWorkspaceCreateParse::Valid(ModelWorkspaceCreateProposal {
                name: "note.txt".into(),
                content: "this content contains containing twice".into(),
            })
        );
    }

    #[test]
    fn obvious_create_request_falls_back_when_not_exactly_safe() {
        for prompt in [
            "summarize this document",
            "Create qualification-note.txt containing exactly: Blossom qualification passed.",
            "create note.txt",
        ] {
            assert_eq!(
                parse_obvious_workspace_create(prompt),
                DirectWorkspaceCreateParse::NoMatch
            );
        }
        assert_eq!(
            parse_obvious_workspace_create("create ../escape containing no"),
            DirectWorkspaceCreateParse::Invalid(ModelWorkspaceProposalError::InvalidName)
        );
        assert_eq!(
            parse_obvious_workspace_create("create .hidden containing no"),
            DirectWorkspaceCreateParse::Invalid(ModelWorkspaceProposalError::InvalidName)
        );
        assert_eq!(
            parse_obvious_workspace_create("create note.txt containing "),
            DirectWorkspaceCreateParse::Invalid(ModelWorkspaceProposalError::InvalidContent)
        );
    }

    #[test]
    fn validates_exact_relative_destinations_and_bound_selection() {
        assert_eq!(validate_relative_destination("docs/note.txt"), Ok(()));
        for invalid in [
            "",
            "/absolute",
            "../escape",
            "a/../b",
            "a//b",
            "a/./b",
            "file/",
            "bad\nname",
        ] {
            assert_eq!(
                validate_relative_destination(invalid),
                Err(WorkspaceCreateError::InvalidDestination)
            );
        }
    }

    #[test]
    fn model_workspace_proposal_is_a_safe_relative_path_with_visible_content() {
        let valid = ModelWorkspaceCreateProposal {
            name: "agent-note_1.txt".into(),
            content: "bounded printable content\n".into(),
        };
        assert_eq!(validate_model_workspace_proposal(&valid), Ok(()));
        let invalid_names = vec![
            "".to_string(),
            "../x".into(),
            "/x".into(),
            ".hidden".into(),
            "bad\\name".into(),
            "name.".into(),
            "name ".into(),
            "bad:name".into(),
            "a".repeat(256),
        ];
        for name in invalid_names {
            let proposal = ModelWorkspaceCreateProposal {
                name,
                content: "safe".into(),
            };
            assert_eq!(
                validate_model_workspace_proposal(&proposal),
                Err(ModelWorkspaceProposalError::InvalidName)
            );
        }
        for content in [
            "nul\0byte",
            "escape\u{1b}[2J",
            "bidi\u{202e}txt",
            "zero\u{200b}width",
        ] {
            let proposal = ModelWorkspaceCreateProposal {
                name: "note.txt".into(),
                content: content.into(),
            };
            assert_eq!(
                validate_model_workspace_proposal(&proposal),
                Err(ModelWorkspaceProposalError::InvalidContent)
            );
        }
        let oversized = ModelWorkspaceCreateProposal {
            name: "note.txt".into(),
            content: "x".repeat(MAX_MODEL_WORKSPACE_CONTENT_BYTES + 1),
        };
        assert_eq!(
            validate_model_workspace_proposal(&oversized),
            Err(ModelWorkspaceProposalError::InvalidContent)
        );

        let escaped_bidi: ModelWorkspaceCreateProposal =
            serde_json::from_str(r#"{"name":"note.txt","content":"hidden\u202eexe"}"#)
                .expect("valid JSON decodes the escape");
        assert_eq!(
            validate_model_workspace_proposal(&escaped_bidi),
            Err(ModelWorkspaceProposalError::InvalidContent)
        );
    }

    #[test]
    fn proposal_grammar_is_a_single_object_subset_of_the_validator() {
        let grammar = model_workspace_proposal_grammar();
        assert!(grammar.starts_with("root ::= proposal\n"));
        assert!(!grammar.contains("\\\\u"));
        assert!(grammar.contains("content-char{0,4096}"));
        assert_eq!(
            model_workspace_proposal_schema()["properties"]["name"]["pattern"],
            MODEL_WORKSPACE_NAME_PATTERN
        );
        for (name, content) in [
            ("a", ""),
            ("note.txt", "printable ASCII"),
            ("agent_1.md", "line one\nline two"),
            ("x-2", "quotes \" and slash \\"),
        ] {
            assert_eq!(
                validate_model_workspace_proposal(&ModelWorkspaceCreateProposal {
                    name: name.into(),
                    content: content.into(),
                }),
                Ok(())
            );
        }
    }

    #[cfg(all(target_os = "linux", target_env = "gnu"))]
    mod linux {
        use super::*;
        use std::fs;
        use std::os::unix::fs::{PermissionsExt, symlink};
        use std::path::PathBuf;

        struct Root(PathBuf);
        impl Root {
            fn new(label: &str) -> Self {
                let path = std::env::temp_dir().join(format!(
                    "blossom-workspace-{label}-{}-{}",
                    std::process::id(),
                    std::time::SystemTime::now()
                        .duration_since(std::time::UNIX_EPOCH)
                        .expect("clock")
                        .as_nanos()
                ));
                fs::create_dir(&path).expect("root");
                Self(path)
            }
            fn path(&self) -> &str {
                self.0.to_str().expect("path")
            }
        }
        impl Drop for Root {
            fn drop(&mut self) {
                let _ = fs::remove_dir_all(&self.0);
            }
        }

        #[test]
        fn creates_verified_private_file_and_never_overwrites_existing_destination() {
            let root = Root::new("create");
            fs::create_dir(root.0.join("docs")).expect("parent");
            let mut creator =
                AtomicWorkspaceFileCreator::select(root.path(), "docs/new.txt", "hello")
                    .expect("selection");
            let selection = creator.selection().clone();
            let result = creator.create_selected_file(&selection).expect("create");
            assert_eq!(result.state, WorkspaceCreateState::DurableCreated);
            assert_eq!(
                fs::read_to_string(root.0.join("docs/new.txt")).expect("content"),
                "hello"
            );
            assert_eq!(
                fs::metadata(root.0.join("docs/new.txt"))
                    .expect("metadata")
                    .permissions()
                    .mode()
                    & 0o777,
                0o600
            );
            assert_eq!(
                AtomicWorkspaceFileCreator::select(root.path(), "docs/new.txt", "replacement")
                    .unwrap_err(),
                WorkspaceCreateError::DestinationExists
            );
            assert_eq!(
                fs::read_to_string(root.0.join("docs/new.txt")).expect("unchanged"),
                "hello"
            );
        }

        #[test]
        fn destination_race_fails_without_overwrite_and_cleans_private_temp() {
            let root = Root::new("race");
            fs::create_dir(root.0.join("docs")).expect("parent");
            let mut creator =
                AtomicWorkspaceFileCreator::select(root.path(), "docs/new.txt", "approved")
                    .expect("selection");
            let selection = creator.selection().clone();
            fs::write(root.0.join("docs/new.txt"), "raced-in").expect("race");
            assert_eq!(
                creator.create_selected_file(&selection),
                Err(WorkspaceCreateError::PublishConflict)
            );
            assert_eq!(
                fs::read_to_string(root.0.join("docs/new.txt")).expect("raced file"),
                "raced-in"
            );
            assert!(
                fs::read_dir(root.0.join("docs"))
                    .expect("entries")
                    .all(|entry| !entry
                        .expect("entry")
                        .file_name()
                        .to_string_lossy()
                        .starts_with(".blossom-tmp-"))
            );
        }

        #[test]
        fn rejects_root_parent_and_final_symlinks() {
            let root = Root::new("symlinks");
            let real = root.0.join("real");
            fs::create_dir(&real).expect("real");
            fs::create_dir(real.join("parent")).expect("parent");
            symlink(&real, root.0.join("root-link")).expect("root link");
            assert!(
                AtomicWorkspaceFileCreator::select(
                    root.0.join("root-link").to_str().expect("path"),
                    "new.txt",
                    "x"
                )
                .is_err()
            );
            symlink(real.join("parent"), real.join("parent-link")).expect("parent link");
            assert!(
                AtomicWorkspaceFileCreator::select(
                    real.to_str().expect("path"),
                    "parent-link/new.txt",
                    "x"
                )
                .is_err()
            );
            symlink("missing", real.join("new.txt")).expect("final link");
            assert!(
                AtomicWorkspaceFileCreator::select(real.to_str().expect("path"), "new.txt", "x")
                    .is_err()
            );
        }

        #[test]
        fn unnamed_publication_creates_no_visible_temporary_path() {
            let root = Root::new("unnamed");
            let mut creator =
                AtomicWorkspaceFileCreator::select(root.path(), "new.txt", "x").expect("selection");
            let selection = creator.selection().clone();
            creator.create_selected_file(&selection).expect("create");
            let names = fs::read_dir(&root.0)
                .expect("directory")
                .map(|entry| {
                    entry
                        .expect("entry")
                        .file_name()
                        .to_string_lossy()
                        .into_owned()
                })
                .collect::<Vec<_>>();
            assert_eq!(names, vec!["new.txt"]);
        }

        #[test]
        fn retained_parent_cannot_be_redirected_and_uncertain_durability_is_explicit() {
            let root = Root::new("retained");
            fs::create_dir(root.0.join("parent")).expect("parent");
            let mut creator =
                AtomicWorkspaceFileCreator::select(root.path(), "parent/new.txt", "approved")
                    .expect("selection");
            let selection = creator.selection().clone();
            fs::rename(root.0.join("parent"), root.0.join("moved-parent"))
                .expect("move selected parent");
            fs::create_dir(root.0.join("parent")).expect("replacement parent");
            assert_eq!(
                creator.create_with_directory_sync(&selection, false),
                Err(WorkspaceCreateError::IdentityChanged)
            );
            assert!(!root.0.join("moved-parent/new.txt").exists());
            assert!(!root.0.join("parent/new.txt").exists());
            // Keep the independent post-publication durability uncertainty check.
            let mut stable =
                AtomicWorkspaceFileCreator::select(root.path(), "parent/new.txt", "approved")
                    .unwrap();
            let selection = stable.selection().clone();
            let result = stable
                .create_with_directory_sync(&selection, false)
                .expect("published result");
            assert_eq!(
                result.state,
                WorkspaceCreateState::PublishedDurabilityUncertain
            );
            assert_eq!(
                fs::read_to_string(root.0.join("parent/new.txt")).unwrap(),
                "approved"
            );
        }
    }
}

#[cfg(test)]
mod direct_folder_create_tests {
    use super::*;
    #[test]
    fn explicit_root_create_keeps_name_and_content_and_refuses_escapes() {
        for root in crate::folder_tools::ROOT_NAMES {
            let prompt = format!("Create {root}/hello.txt containing hello world");
            let (selected, p) = parse_direct_folder_create(&prompt).unwrap().unwrap();
            assert_eq!(selected, root);
            assert_eq!(p.name, "hello.txt");
            assert_eq!(p.content, "hello world");
        }
        let (root, p) = parse_direct_folder_create(
            "can you create Desktop/hello.txt containing \"hello world\"",
        )
        .unwrap()
        .unwrap();
        assert_eq!(root, "Desktop");
        assert_eq!(p.content, "hello world");
        for bad in [
            "create /etc/hello.txt containing x",
            "create Desktop/../hello.txt containing x",
            "can you create a txt file on desktop containing \"hello world\"",
        ] {
            assert!(parse_direct_folder_create(bad).is_err(), "{bad}");
        }
        assert_eq!(
            parse_direct_folder_create("how much free space?").unwrap(),
            None
        );
    }
}

#[cfg(test)]
mod forgiving_create_tests {
    use super::*;
    #[test]
    fn everyday_phrasings_preserve_exact_names_and_payloads() {
        let cases = [
            (
                "creat txt.md on desktop containing \"hello world\"",
                "Desktop",
                "txt.md",
                "hello world",
            ),
            (
                "make a note called Shopping List on my desktop with milk, eggs",
                "Desktop",
                "Shopping List.txt",
                "milk, eggs",
            ),
            (
                "new file todo in Documents that says call mom",
                "Documents",
                "todo.txt",
                "call mom",
            ),
            (
                "crate Report (1).txt in my Documents saying “hello world”",
                "Documents",
                "Report (1).txt",
                "hello world",
            ),
            (
                "write a text file Meeting Notes to my Downloads with the text hello",
                "Downloads",
                "Meeting Notes.txt",
                "hello",
            ),
            (
                "create Workspace/note.txt with the text hello",
                "Workspace",
                "note.txt",
                "hello",
            ),
            (
                "new a file Music/list.txt saying hi",
                "Music",
                "list.txt",
                "hi",
            ),
            (
                "make Pictures/旅行.txt containing hello",
                "Pictures",
                "旅行.txt",
                "hello",
            ),
            (
                "please create Résumé.txt on Desktop containing hi",
                "Desktop",
                "Résumé.txt",
                "hi",
            ),
            (
                "on my Desktop create hello.txt \"hello world\"",
                "Desktop",
                "hello.txt",
                "hello world",
            ),
            (
                "creat hello.txt 'hello world' on Desktop",
                "Desktop",
                "hello.txt",
                "hello world",
            ),
            (
                "create hello.txt in Music containing hi",
                "Music",
                "hello.txt",
                "hi",
            ),
            (
                "new file todo in Videos saying hi",
                "Videos",
                "todo.txt",
                "hi",
            ),
            (
                "make a file Привет.txt on Desktop with hi",
                "Desktop",
                "Привет.txt",
                "hi",
            ),
            (
                "write Documents/Notes/Shopping List.txt containing hi",
                "Documents",
                "Notes/Shopping List.txt",
                "hi",
            ),
            (
                "create Workspace/note.txt containing I work on Desktop",
                "Workspace",
                "note.txt",
                "I work on Desktop",
            ),
        ];
        let (root, defaulted) = parse_direct_folder_create("write Daily Note with the text hello")
            .unwrap()
            .unwrap();
        assert_eq!(
            (
                root.as_str(),
                defaulted.name.as_str(),
                defaulted.content.as_str()
            ),
            ("Workspace", "Daily Note.txt", "hello")
        );
        for (request, root, name, content) in cases {
            let (selected, p) = parse_direct_folder_create(request)
                .unwrap_or_else(|e| panic!("{request}: {e}"))
                .unwrap_or_else(|| panic!("did not parse {request}"));
            assert_eq!(
                (selected.as_str(), p.name.as_str(), p.content.as_str()),
                (root, name, content),
                "{request}"
            );
        }
        for request in [
            "create a.txt and b.txt containing hi",
            "create note.txt on Desktop in Documents with hi",
        ] {
            assert!(parse_direct_folder_create(request).unwrap().is_none());
        }
        for request in [
            "creat ../bad.txt containing x",
            "new /etc/shadow with x",
            "make Desktop/.hidden containing x",
        ] {
            assert!(parse_direct_folder_create(request).is_err(), "{request}");
        }
    }
    #[test]
    fn human_names_have_byte_and_display_boundaries() {
        for name in [
            "Shopping List.txt",
            "Résumé (2).txt",
            "گزارش.txt",
            "旅行.txt",
            "UPPER.TXT",
            "-note.txt",
            "a  b.txt",
        ] {
            assert!(safe_model_name(name), "{name}");
        }
        for name in [
            ".hidden",
            ".",
            "..",
            "bad/name",
            "bad\\name",
            "name.",
            "name ",
            "a\u{202e}b.txt",
            "a\n.txt",
            "bad:colon.txt",
        ] {
            assert!(!safe_model_name(name), "{name:?}");
        }
        assert!(safe_model_name(&"a".repeat(255)));
        assert!(!safe_model_name(&"a".repeat(256)));
        assert!(safe_model_name(&"é".repeat(127)));
        assert!(!safe_model_name(&"é".repeat(128)));
        let original = ModelWorkspaceCreateProposal {
            name: "Shopping List.txt".into(),
            content: "model guessed".into(),
        };
        assert_eq!(
            apply_explicit_create_content(
                "make Shopping List on Desktop with milk, eggs",
                original
            )
            .unwrap()
            .content,
            "milk, eggs"
        );
    }
}

#[cfg(all(test, target_os = "linux", target_env = "gnu"))]
mod human_create_disk_tests {
    use super::*;
    #[test]
    fn exact_human_names_conflicts_nested_parent_changes_and_undo() {
        let root = std::env::temp_dir().join(format!(
            "blossom-human-create-{}-{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        std::fs::create_dir_all(root.join("Notes")).unwrap();
        for name in ["Shopping List.txt", "旅行 (1).txt", "Notes/Résumé.txt"] {
            let mut provider =
                AtomicWorkspaceFileCreator::select(root.to_str().unwrap(), name, "milk, eggs")
                    .unwrap();
            let expected = provider.selection().clone();
            assert!(!root.join(name).exists());
            let receipt = provider.create_selected_file(&expected).unwrap();
            assert_eq!(
                std::fs::read_to_string(root.join(name)).unwrap(),
                "milk, eggs"
            );
            assert!(
                AtomicWorkspaceFileCreator::select(root.to_str().unwrap(), name, "overwrite")
                    .is_err()
            );
            provider.undo_created_file(&receipt).unwrap();
            assert!(!root.join(name).exists());
        }
        let mut provider =
            AtomicWorkspaceFileCreator::select(root.to_str().unwrap(), "Notes/name.txt", "hi")
                .unwrap();
        let expected = provider.selection().clone();
        std::fs::rename(root.join("Notes"), root.join("Old")).unwrap();
        std::fs::create_dir(root.join("Notes")).unwrap();
        assert!(provider.create_selected_file(&expected).is_err());
        assert!(!root.join("Old/name.txt").exists());
        assert!(!root.join("Notes/name.txt").exists());
        std::fs::remove_dir_all(root).unwrap();
    }
}
