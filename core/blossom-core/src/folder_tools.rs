//! Bounded, descriptor-rooted observation of the seven user-visible roots.
use serde::{Deserialize, Serialize};

pub const ROOT_NAMES: [&str; 7] = [
    "Workspace",
    "Documents",
    "Downloads",
    "Desktop",
    "Pictures",
    "Music",
    "Videos",
];
/// The two code-owned state roots are never model-visible path roots.
pub const INTERNAL_ROOTS: [&str; 2] = [".local/share/Trash", ".local/state/blossom-plan-journal"];
pub const AUTHORITY_ROOT_COUNT: usize = ROOT_NAMES.len() + INTERNAL_ROOTS.len();
pub type RootSnapshot = [Option<(u64, u64)>; AUTHORITY_ROOT_COUNT];
#[derive(Clone)]
pub struct FolderRootGuard(
    std::sync::Arc<dyn Fn() -> Result<RootSnapshot, FolderError> + Send + Sync>,
);
impl std::fmt::Debug for FolderRootGuard {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str("FolderRootGuard")
    }
}
impl FolderRootGuard {
    pub fn new(
        snapshot: impl Fn() -> Result<RootSnapshot, FolderError> + Send + Sync + 'static,
    ) -> Self {
        Self(std::sync::Arc::new(snapshot))
    }
}
pub fn authority_roots() -> impl Iterator<Item = &'static str> {
    ROOT_NAMES.into_iter().chain(INTERNAL_ROOTS)
}
pub const MAX_LIST: usize = 200;
pub const MAX_SEARCH: usize = 100;
pub const MAX_DEPTH: usize = 5;
pub const MAX_ENTRIES: usize = 5_000;
pub const MAX_TEXT_BYTES: usize = 64 * 1024;

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct FolderRead {
    pub path: String,
    #[serde(default)]
    pub limit: Option<usize>,
    #[serde(default)]
    pub name_glob: Option<String>,
    #[serde(default)]
    pub extension: Option<String>,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum FolderError {
    Unsupported,
    OutsideRoots,
    InvalidPath,
    HiddenNotNamed,
    Unavailable,
    NotRegular,
    Binary,
    TooLarge,
    Limit,
    Changed,
    Conflict,
    CrossMount,
    Journal,
    PlanChanged,
}
impl FolderError {
    pub fn message(self) -> &'static str {
        match self {
            Self::Unavailable => "The file or folder could not be safely accessed.",
            Self::Journal => "The recovery journal could not be written; the plan stopped.",
            Self::InvalidPath => "That path or file query is invalid.",
            Self::OutsideRoots => "That path is outside the seven permitted folders.",
            Self::HiddenNotNamed => "Name the hidden file or folder explicitly in your request.",
            Self::NotRegular => {
                "Only regular files are supported; folders and special files are refused."
            }
            Self::Binary => "Only UTF-8 text files can be read.",
            Self::TooLarge => "The text file exceeds 64 KiB.",
            Self::Limit => "The request exceeds its file, depth or step limit; split it.",
            Self::Conflict => "A destination already exists; nothing will be overwritten.",
            Self::Changed | Self::PlanChanged => {
                "A file or folder changed; refusing this operation."
            }
            Self::CrossMount => "Moves across mounted filesystems are not supported.",
            _ => "The bounded file operation failed closed.",
        }
    }
}
#[derive(Clone, Debug, Serialize)]
pub struct FolderEntry {
    pub path: String,
    pub name: String,
    pub kind: &'static str,
    pub size: u64,
    pub modified: i64,
}
#[derive(Debug, Serialize)]
pub struct FolderObservation {
    pub entries: Vec<FolderEntry>,
    pub scanned: usize,
    pub truncated: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub text: Option<String>,
}

/// Only the original user input may opt into a hidden component. Tool output cannot.
pub fn visible_path(home: &str, path: &str, original_request: &str) -> Result<String, FolderError> {
    let path = path
        .strip_prefix("~/")
        .or_else(|| path.strip_prefix(&format!("{home}/")))
        .unwrap_or(path);
    if path.starts_with('/') || path.is_empty() || path.len() > 1024 {
        return Err(FolderError::OutsideRoots);
    }
    let components: Vec<_> = path.split('/').collect();
    if !ROOT_NAMES.contains(&components[0]) {
        return Err(FolderError::OutsideRoots);
    }
    for component in &components {
        if component.is_empty()
            || *component == "."
            || *component == ".."
            || component.len() > 255
            || component.chars().any(|c| {
                c.is_control() || matches!(c, '\u{202a}'..='\u{202e}' | '\u{2066}'..='\u{2069}')
            })
        {
            return Err(FolderError::InvalidPath);
        }
        if component.starts_with('.')
            && !original_request
                .split(|c: char| !(c.is_alphanumeric() || matches!(c, '.' | '_' | '-')))
                .any(|word| word == *component)
        {
            return Err(FolderError::HiddenNotNamed);
        }
    }
    Ok(path.to_owned())
}

#[cfg(all(target_os = "linux", target_env = "gnu"))]
mod native {
    use super::*;
    use nix::fcntl::{OFlag, OpenHow, ResolveFlag, open, openat2};
    use nix::sys::stat::Mode;
    use std::fs::File;
    use std::io::Read;
    use std::os::unix::fs::MetadataExt;

    pub struct FolderAuthority {
        home_path: String,
        home: File,
        original_request: String,
        guard: Option<FolderRootGuard>,
    }
    impl FolderAuthority {
        pub fn open(home: &str, original_request: &str) -> Result<Self, FolderError> {
            let slash = File::from(
                open(
                    "/",
                    OFlag::O_RDONLY | OFlag::O_DIRECTORY | OFlag::O_CLOEXEC,
                    Mode::empty(),
                )
                .map_err(|_| FolderError::Unavailable)?,
            );
            let relative = home
                .strip_prefix('/')
                .filter(|p| !p.is_empty())
                .ok_or(FolderError::OutsideRoots)?;
            let fd = Self::beneath(&slash, relative, OFlag::O_RDONLY | OFlag::O_DIRECTORY)?;
            Ok(Self {
                home_path: home.into(),
                home: fd,
                original_request: original_request.into(),
                guard: None,
            })
        }
        pub fn with_guard(mut self, guard: Option<FolderRootGuard>) -> Self {
            self.guard = guard;
            self
        }
        pub(crate) fn verify_roots<'a>(
            &self,
            roots: impl IntoIterator<Item = &'a str>,
        ) -> Result<(), FolderError> {
            let Some(guard) = &self.guard else {
                return Ok(());
            };
            let snapshot = (guard.0)()?;
            for root in roots {
                let index = authority_roots()
                    .position(|p| p == root)
                    .ok_or(FolderError::OutsideRoots)?;
                let expected = snapshot[index].ok_or(FolderError::Changed)?;
                let file = Self::beneath(&self.home, root, OFlag::O_RDONLY | OFlag::O_DIRECTORY)?;
                let metadata = file.metadata().map_err(|_| FolderError::Unavailable)?;
                if (metadata.dev(), metadata.ino()) != expected {
                    return Err(FolderError::Changed);
                }
            }
            Ok(())
        }
        pub(crate) fn beneath(
            parent: &File,
            relative: &str,
            flags: OFlag,
        ) -> Result<File, FolderError> {
            let how = OpenHow::new()
                .flags(
                    flags
                        | OFlag::O_CLOEXEC
                        | if flags.contains(OFlag::O_PATH) {
                            OFlag::empty()
                        } else {
                            OFlag::O_NONBLOCK
                        },
                )
                .resolve(
                    ResolveFlag::RESOLVE_BENEATH
                        | ResolveFlag::RESOLVE_NO_SYMLINKS
                        | ResolveFlag::RESOLVE_NO_MAGICLINKS,
                );
            openat2(parent, relative, how)
                .map(File::from)
                .map_err(|_| FolderError::Unavailable)
        }
        pub fn normalize(&self, path: &str) -> Result<String, FolderError> {
            visible_path(&self.home_path, path, &self.original_request)
        }
        pub fn home_path(&self) -> &str {
            &self.home_path
        }
        pub(crate) fn home(&self) -> &File {
            &self.home
        }
        pub fn open_path(&self, path: &str, flags: OFlag) -> Result<File, FolderError> {
            let path = self.normalize(path)?;
            let (root, relative) = path.split_once('/').unwrap_or((&path, "."));
            let root = Self::beneath(&self.home, root, OFlag::O_RDONLY | OFlag::O_DIRECTORY)?;
            Self::beneath(&root, relative, flags)
        }
        /// Discover a bounded, immediate folder set. Expansion grants no authority:
        /// the existing descriptor plan resolver prepares every resulting step.
        pub fn expand(&self, query: &CoarseFolderCall) -> Result<Vec<FolderMutation>, FolderError> {
            let folder = match query {
                CoarseFolderCall::Organize { folder, .. }
                | CoarseFolderCall::TrashMatching { folder, .. } => folder,
                CoarseFolderCall::MoveMatching { from, .. } => from,
            };
            let folder = match query {
                CoarseFolderCall::MoveMatching { pattern, .. } => {
                    normalize_matching_source(folder, pattern)?
                }
                _ => folder.clone(),
            };
            let folder = self.normalize(&folder)?;
            let observation = self.observe(
                "files.list",
                &FolderRead {
                    path: folder.clone(),
                    limit: Some(MAX_LIST),
                    name_glob: None,
                    extension: None,
                },
            )?;
            if observation.truncated {
                return Err(FolderError::Limit);
            }
            let mut steps = Vec::new();
            for entry in observation.entries.into_iter().filter(|e| e.kind == "file") {
                let destination = match query {
                    CoarseFolderCall::Organize { by, .. } => {
                        let group = match by.as_str() {
                            "type" => extension_group(&entry.name),
                            "date" => month_group(entry.modified),
                            _ => return Err(FolderError::InvalidPath),
                        };
                        Some(format!("{folder}/{group}/{}", entry.name))
                    }
                    CoarseFolderCall::MoveMatching { pattern, to, .. } => {
                        if !matches_pattern(pattern, &entry.name)? {
                            continue;
                        }
                        Some(format!("{}/{}", self.normalize(to)?, entry.name))
                    }
                    CoarseFolderCall::TrashMatching { pattern, .. } => {
                        if !matches_pattern(pattern, &entry.name)? {
                            continue;
                        }
                        None
                    }
                };
                if let Some(destination) = destination {
                    if destination == entry.path {
                        continue;
                    }
                    let parent = destination
                        .rsplit_once('/')
                        .ok_or(FolderError::InvalidPath)?
                        .0;
                    self.add_missing_directories(parent, &mut steps)?;
                    if self.open_path(&destination, OFlag::O_PATH).is_ok() {
                        return Err(FolderError::Conflict);
                    }
                    steps.push(FolderMutation::Move {
                        source: entry.path,
                        destination,
                    });
                } else {
                    steps.push(FolderMutation::Trash { path: entry.path });
                }
                if steps.len() > 50 {
                    return Err(FolderError::Limit);
                }
            }
            Ok(steps)
        }
        fn add_missing_directories(
            &self,
            path: &str,
            steps: &mut Vec<FolderMutation>,
        ) -> Result<(), FolderError> {
            let path = self.normalize(path)?;
            self.verify_roots([path.split('/').next().ok_or(FolderError::InvalidPath)?])?;
            let mut partial = String::new();
            for component in path.split('/') {
                if !partial.is_empty() {
                    partial.push('/');
                }
                partial.push_str(component);
                if let Ok(file) = self.open_path(&partial, OFlag::O_PATH) {
                    if !file
                        .metadata()
                        .map_err(|_| FolderError::Unavailable)?
                        .is_dir()
                    {
                        return Err(FolderError::Conflict);
                    }
                } else {
                    let step = FolderMutation::Mkdir {
                        path: partial.clone(),
                    };
                    if !steps.contains(&step) {
                        steps.push(step);
                    }
                }
                if steps.len() > 50 {
                    return Err(FolderError::Limit);
                }
            }
            Ok(())
        }
        fn names(file: &File, remaining: usize) -> Result<(Vec<String>, usize, bool), FolderError> {
            let mut dir = nix::dir::Dir::from_fd(
                file.try_clone()
                    .map_err(|_| FolderError::Unavailable)?
                    .into(),
            )
            .map_err(|_| FolderError::Unavailable)?;
            let mut names = Vec::new();
            let mut scanned = 0;
            let mut truncated = false;
            for entry in dir.iter() {
                let entry = entry.map_err(|_| FolderError::Unavailable)?;
                if entry.file_name().to_bytes() == b"." || entry.file_name().to_bytes() == b".." {
                    continue;
                }
                if scanned == remaining {
                    truncated = true;
                    break;
                }
                let Some(name) = entry.file_name().to_str().ok() else {
                    scanned += 1;
                    truncated = true;
                    continue;
                };
                if name != "." && name != ".." {
                    if scanned == remaining {
                        truncated = true;
                        break;
                    }
                    scanned += 1;
                    names.push(name.to_owned());
                }
            }
            names.sort();
            Ok((names, scanned, truncated))
        }
        pub fn observe(
            &self,
            tool: &str,
            query: &FolderRead,
        ) -> Result<FolderObservation, FolderError> {
            let path = self.normalize(&query.path)?;
            let root = path.split('/').next().ok_or(FolderError::InvalidPath)?;
            self.verify_roots([root])?;
            let result = self.observe_inner(tool, query);
            if result.is_ok() {
                self.verify_roots([root])?;
            }
            result
        }
        fn observe_inner(
            &self,
            tool: &str,
            query: &FolderRead,
        ) -> Result<FolderObservation, FolderError> {
            if !matches!(
                tool,
                "files.list" | "files.search" | "files.read" | "files.usage"
            ) {
                return Err(FolderError::Unsupported);
            }
            if tool == "files.read" {
                return self.read_text(query);
            }
            let maximum = if tool == "files.list" {
                MAX_LIST
            } else if tool == "files.usage" {
                20
            } else {
                MAX_SEARCH
            };
            let limit = query.limit.unwrap_or(maximum);
            if limit == 0 || limit > maximum {
                return Err(FolderError::Limit);
            }
            if tool == "files.search" && (query.name_glob.is_some() == query.extension.is_some()) {
                return Err(FolderError::InvalidPath);
            }
            if query.name_glob.as_ref().is_some_and(|p| {
                p.is_empty() || p.len() > 128 || p.contains('/') || p.contains('\0')
            }) || query.extension.as_ref().is_some_and(|p| {
                p.is_empty()
                    || p.len() > 32
                    || p.contains('/')
                    || p.contains('*')
                    || p.contains('\0')
            }) {
                return Err(FolderError::InvalidPath);
            }
            let root = self.normalize(&query.path)?;
            let mut result = FolderObservation {
                entries: Vec::new(),
                scanned: 0,
                truncated: false,
                text: None,
            };
            self.walk(&root, 0, tool, query, &mut result)?;
            if tool == "files.usage" {
                result
                    .entries
                    .sort_by(|a, b| b.size.cmp(&a.size).then(a.path.cmp(&b.path)));
            } else {
                result.entries.sort_by(|a, b| a.path.cmp(&b.path));
            }
            if result.entries.len() > limit {
                result.truncated = true;
                result.entries.truncate(limit);
            }
            Ok(result)
        }
        fn walk(
            &self,
            path: &str,
            depth: usize,
            tool: &str,
            query: &FolderRead,
            out: &mut FolderObservation,
        ) -> Result<u64, FolderError> {
            let dir = self.open_path(path, OFlag::O_RDONLY | OFlag::O_DIRECTORY)?;
            let mut total = 0u64;
            let (names, scanned, truncated) =
                Self::names(&dir, MAX_ENTRIES.saturating_sub(out.scanned))?;
            out.scanned += scanned;
            out.truncated |= truncated;
            for name in names {
                let child = format!("{path}/{name}");
                if let Err(reason) = self.normalize(&child) {
                    if reason != FolderError::HiddenNotNamed {
                        out.truncated = true;
                    }
                    continue;
                }
                let Ok(fd) = Self::beneath(&dir, &name, OFlag::O_PATH) else {
                    continue;
                };
                let m = fd.metadata().map_err(|_| FolderError::Unavailable)?;
                if !m.is_file() && !m.is_dir() {
                    continue;
                }
                if m.is_file() && m.nlink() != 1 {
                    continue;
                }
                let mut size = if m.is_file() { m.len() } else { 0 };
                if m.is_dir() && tool != "files.list" {
                    if depth + 1 < MAX_DEPTH && out.scanned < MAX_ENTRIES {
                        size = self.walk(&child, depth + 1, tool, query, out)?;
                    } else {
                        out.truncated = true;
                    }
                }
                total = total.saturating_add(size);
                let matched = tool != "files.search"
                    || query.name_glob.as_ref().is_some_and(|p| glob(p, &name))
                    || query.extension.as_ref().is_some_and(|e| {
                        name.rsplit_once('.').is_some_and(|(_, suffix)| {
                            suffix.eq_ignore_ascii_case(e.trim_start_matches('.'))
                        })
                    });
                if matched {
                    out.entries.push(FolderEntry {
                        path: format!("~/{child}"),
                        name,
                        kind: if m.is_dir() { "directory" } else { "file" },
                        size,
                        modified: m.mtime(),
                    });
                }
            }
            let current = self.open_path(path, OFlag::O_RDONLY | OFlag::O_DIRECTORY)?;
            if current.metadata().map_err(|_| FolderError::Changed)?.ino()
                != dir.metadata().map_err(|_| FolderError::Changed)?.ino()
            {
                return Err(FolderError::Changed);
            }
            Ok(total)
        }
        fn read_text(&self, query: &FolderRead) -> Result<FolderObservation, FolderError> {
            let mut file = self.open_path(&query.path, OFlag::O_RDONLY)?;
            let before = file.metadata().map_err(|_| FolderError::Unavailable)?;
            if !before.is_file() || before.nlink() != 1 {
                return Err(FolderError::NotRegular);
            }
            if before.len() > MAX_TEXT_BYTES as u64 {
                return Err(FolderError::TooLarge);
            }
            let mut bytes = Vec::new();
            file.by_ref()
                .take((MAX_TEXT_BYTES + 1) as u64)
                .read_to_end(&mut bytes)
                .map_err(|_| FolderError::Unavailable)?;
            let after = file.metadata().map_err(|_| FolderError::Unavailable)?;
            if before.ino() != after.ino()
                || before.len() != after.len()
                || before.mtime_nsec() != after.mtime_nsec()
                || before.mtime() != after.mtime()
                || before.ctime_nsec() != after.ctime_nsec()
                || before.ctime() != after.ctime()
            {
                return Err(FolderError::Changed);
            }
            if bytes.len() > MAX_TEXT_BYTES {
                return Err(FolderError::TooLarge);
            }
            let current = self.open_path(&query.path, OFlag::O_PATH)?;
            let current = current.metadata().map_err(|_| FolderError::Changed)?;
            if (current.dev(), current.ino()) != (after.dev(), after.ino()) {
                return Err(FolderError::Changed);
            }
            if bytes.len() as u64 != after.len() {
                return Err(FolderError::Changed);
            }
            let text = String::from_utf8(bytes).map_err(|_| FolderError::Binary)?;
            if text
                .chars()
                .any(|c| c.is_control() && !matches!(c, '\n' | '\r' | '\t'))
            {
                return Err(FolderError::Binary);
            }
            Ok(FolderObservation {
                entries: vec![],
                scanned: 1,
                truncated: false,
                text: Some(text),
            })
        }
    }
    fn extension_group(name: &str) -> String {
        match name.rsplit_once('.') {
            Some((base, ext))
                if !base.is_empty()
                    && !ext.is_empty()
                    && ext.len() <= 32
                    && ext.bytes().all(|b| b.is_ascii_alphanumeric()) =>
            {
                ext.to_ascii_uppercase()
            }
            _ => "Other".into(),
        }
    }
    fn month_group(seconds: i64) -> String {
        // Gregorian civil date from UTC days since Unix epoch, independent of locale.
        let z = seconds.div_euclid(86400) + 719468;
        let era = z.div_euclid(146097);
        let doe = z - era * 146097;
        let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
        let y = yoe + era * 400;
        let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
        let mp = (5 * doy + 2) / 153;
        let m = mp + if mp < 10 { 3 } else { -9 };
        let y = y + i64::from(m <= 2);
        if !(0..=9999).contains(&y) {
            return "Other".into();
        }
        format!("{y:04}-{m:02}")
    }
    fn matches_pattern(pattern: &str, name: &str) -> Result<bool, FolderError> {
        if pattern.is_empty()
            || pattern.len() > 128
            || pattern.contains('/')
            || pattern.chars().any(char::is_control)
        {
            return Err(FolderError::InvalidPath);
        }
        let pattern = normalize_pattern(pattern)?;
        let lower = name.to_lowercase();
        let ext = lower.rsplit_once('.').map(|(_, e)| e).unwrap_or("");
        Ok(match pattern.as_str() {
            "screenshots" => lower.starts_with("screenshot") || lower.starts_with("screen shot"),
            "images" => matches!(
                ext,
                "png" | "jpg" | "jpeg" | "gif" | "webp" | "heic" | "tiff" | "bmp" | "avif"
            ),
            "pdfs" => ext == "pdf",
            "videos" => matches!(ext, "mp4" | "mkv" | "mov" | "webm" | "avi" | "m4v"),
            _ => glob(&pattern, name),
        })
    }
    fn glob(pattern: &str, name: &str) -> bool {
        // Bounded wildcard matching; no regex engine or recursive backtracking.
        let (p, n) = (
            pattern.chars().collect::<Vec<_>>(),
            name.chars().collect::<Vec<_>>(),
        );
        let (mut i, mut j, mut star, mut retry) = (0, 0, None, 0);
        while j < n.len() {
            if i < p.len() && (p[i] == '?' || p[i] == n[j]) {
                i += 1;
                j += 1;
            } else if i < p.len() && p[i] == '*' {
                star = Some(i);
                i += 1;
                retry = j;
            } else if let Some(s) = star {
                retry += 1;
                j = retry;
                i = s + 1;
            } else {
                return false;
            }
        }
        while i < p.len() && p[i] == '*' {
            i += 1;
        }
        i == p.len()
    }
}
#[cfg(all(target_os = "linux", target_env = "gnu"))]
pub use native::FolderAuthority;

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case", deny_unknown_fields)]
pub enum FolderMutation {
    Move { source: String, destination: String },
    Rename { source: String, destination: String },
    Mkdir { path: String },
    Trash { path: String },
}
impl FolderMutation {
    pub fn tool_name(&self) -> &'static str {
        match self {
            Self::Move { .. } => "files.move",
            Self::Rename { .. } => "files.rename",
            Self::Mkdir { .. } => "files.mkdir",
            Self::Trash { .. } => "files.trash",
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case", deny_unknown_fields)]
pub enum FolderCall {
    Read { tool: String, query: FolderRead },
    Mutation { step: FolderMutation },
    Coarse { query: CoarseFolderCall },
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "operation", rename_all = "snake_case", deny_unknown_fields)]
pub enum CoarseFolderCall {
    Organize {
        folder: String,
        by: String,
    },
    MoveMatching {
        from: String,
        pattern: String,
        to: String,
    },
    TrashMatching {
        folder: String,
        pattern: String,
    },
}

/// Closed root selection, with no shell, tilde expansion or arbitrary home access.
pub fn parse_model_path(value: &str) -> Result<String, FolderError> {
    let value = value.find("~/").map(|at| &value[at + 2..]).unwrap_or(value);
    let value = value.strip_prefix("/home/blossom/").unwrap_or(value);
    let value = if let Some((root, rest)) = value.split_once('/') {
        if root.eq_ignore_ascii_case("Workspace")
            && ROOT_NAMES.iter().any(|r| {
                !r.eq_ignore_ascii_case("Workspace")
                    && r.eq_ignore_ascii_case(rest.split('/').next().unwrap_or(""))
            })
        {
            rest
        } else {
            value
        }
    } else {
        value
    };
    if value.is_empty()
        || value.len() > 1024
        || value.contains('\\')
        || value.chars().any(char::is_control)
    {
        return Err(FolderError::InvalidPath);
    }
    let (root, relative) = value.split_once('/').unwrap_or((value, ""));
    let root = ROOT_NAMES
        .iter()
        .find(|r| r.eq_ignore_ascii_case(root))
        .ok_or(FolderError::OutsideRoots)?;
    if value.contains('/')
        && (relative.is_empty()
            || relative
                .split('/')
                .any(|c| c.is_empty() || matches!(c, "." | "..") || c.len() > 255))
    {
        return Err(FolderError::InvalidPath);
    }
    Ok(if relative.is_empty() {
        (*root).into()
    } else {
        format!("{root}/{relative}")
    })
}
pub fn normalize_matching_source(from: &str, pattern: &str) -> Result<String, FolderError> {
    let from = parse_model_path(from)?;
    Ok(match from.rsplit_once('/') {
        Some((parent, last))
            if last.eq_ignore_ascii_case(pattern)
                && pattern.bytes().all(|c| c.is_ascii_alphanumeric()) =>
        {
            parent.into()
        }
        _ => from,
    })
}
pub fn model_path_schema() -> serde_json::Value {
    serde_json::json!({"type":"string","minLength":1,"maxLength":1024,"description":format!("Root/relative path. Roots: {}. Root alone means that folder, e.g. Downloads; Documents/notes.txt names a file. No other root or dot-dot components.",ROOT_NAMES.join(", "))})
}
pub fn normalize_pattern(pattern: &str) -> Result<String, FolderError> {
    if pattern.is_empty()
        || pattern.len() > 128
        || pattern.contains('/')
        || pattern.chars().any(char::is_control)
    {
        return Err(FolderError::InvalidPath);
    }
    let extension = pattern
        .strip_prefix("*.")
        .or_else(|| pattern.strip_prefix('.'))
        .unwrap_or(pattern);
    if !matches!(pattern, "screenshots" | "images" | "pdfs" | "videos")
        && !extension.is_empty()
        && extension.len() <= 32
        && extension.bytes().all(|b| b.is_ascii_alphanumeric())
    {
        return Ok(format!("*.{}", extension.to_ascii_lowercase()));
    }
    Ok(pattern.into())
}
impl FolderObservation {
    pub fn model_value(&self) -> Result<serde_json::Value, FolderError> {
        let mut value = serde_json::to_value(self).map_err(|_| FolderError::Unavailable)?;
        if let Some(entries) = value["entries"].as_array_mut() {
            for entry in entries {
                let path = entry["path"].as_str().ok_or(FolderError::InvalidPath)?;
                entry["path"] = serde_json::Value::String(parse_model_path(path)?);
            }
        }
        Ok(value)
    }
}
pub fn model_schema(name: &str) -> serde_json::Value {
    use serde_json::json;
    let path = model_path_schema();
    let (properties, required) = match name {
        "files.organize" => (
            json!({"folder":path,"by":{"type":"string","enum":["type","date"]}}),
            json!(["folder", "by"]),
        ),
        "files.move_matching" => (
            json!({"from":path,"pattern":{"type":"string","minLength":1,"maxLength":128},"to":path}),
            json!(["from", "pattern", "to"]),
        ),
        "files.trash_matching" => (
            json!({"folder":path,"pattern":{"type":"string","minLength":1,"maxLength":128}}),
            json!(["folder", "pattern"]),
        ),
        "files.list" => (
            json!({"path":path,"limit":{"type":"integer","minimum":1,"maximum":200}}),
            json!(["path"]),
        ),
        "files.search" => (
            json!({"root":path,"name_glob":{"type":"string","minLength":1,"maxLength":255},"extension":{"type":"string","minLength":1,"maxLength":32},"limit":{"type":"integer","minimum":1,"maximum":100}}),
            json!(["root"]),
        ),
        "files.read" | "files.usage" | "files.mkdir" | "files.trash" => {
            (json!({"path":path}), json!(["path"]))
        }
        "files.move" | "files.rename" => (
            json!({"source":path,"destination":path}),
            json!(["source", "destination"]),
        ),
        _ => return json!({}),
    };
    json!({"type":"object","properties":properties,"required":required,"additionalProperties":false})
}
pub fn parse_model_call(name: &str, value: &serde_json::Value) -> Result<FolderCall, FolderError> {
    use serde_json::{Map, Value};
    let object = value.as_object().ok_or(FolderError::InvalidPath)?;
    let schema = model_schema(name);
    let allowed = schema["properties"]
        .as_object()
        .ok_or(FolderError::InvalidPath)?;
    if object.keys().any(|key| !allowed.contains_key(key)) {
        return Err(FolderError::InvalidPath);
    }
    let text = |key: &str| -> Result<String, FolderError> {
        object
            .get(key)
            .and_then(Value::as_str)
            .filter(|s| !s.is_empty() && s.len() <= 1024 && !s.contains('\0'))
            .map(str::to_owned)
            .ok_or(FolderError::InvalidPath)
    };
    let model_path = |key: &str| -> Result<String, FolderError> { parse_model_path(&text(key)?) };
    let coarse = match name {
        "files.organize" => {
            let by = text("by")?;
            if !matches!(by.as_str(), "type" | "date") {
                return Err(FolderError::InvalidPath);
            }
            Some(CoarseFolderCall::Organize {
                folder: model_path("folder")?,
                by,
            })
        }
        "files.move_matching" => Some(CoarseFolderCall::MoveMatching {
            from: model_path("from")?,
            pattern: normalize_pattern(&text("pattern")?)?,
            to: model_path("to")?,
        }),
        "files.trash_matching" => Some(CoarseFolderCall::TrashMatching {
            folder: model_path("folder")?,
            pattern: normalize_pattern(&text("pattern")?)?,
        }),
        _ => None,
    };
    if let Some(query) = coarse {
        return Ok(FolderCall::Coarse { query });
    }
    let step = match name {
        "files.move" => Some(FolderMutation::Move {
            source: model_path("source")?,
            destination: model_path("destination")?,
        }),
        "files.rename" => {
            let source = model_path("source")?;
            let destination = model_path("destination")?;

            Some(FolderMutation::Rename {
                source,
                destination,
            })
        }
        "files.mkdir" => Some(FolderMutation::Mkdir {
            path: model_path("path")?,
        }),
        "files.trash" => Some(FolderMutation::Trash {
            path: model_path("path")?,
        }),
        _ => None,
    };
    if let Some(step) = step {
        return Ok(FolderCall::Mutation { step });
    }
    let mut object: Map<String, Value> = object.clone();
    let path = model_path(if name == "files.search" {
        "root"
    } else {
        "path"
    })?;
    object.remove("root");
    object.insert("path".into(), Value::String(path));
    let query: FolderRead =
        serde_json::from_value(Value::Object(object)).map_err(|_| FolderError::InvalidPath)?;
    if query.path.is_empty() || query.path.len() > 1024 {
        return Err(FolderError::InvalidPath);
    }
    match name {
        "files.list" if query.limit.is_none_or(|n| n > 0 && n <= MAX_LIST) => {}
        "files.search"
            if query.limit.is_none_or(|n| n > 0 && n <= MAX_SEARCH)
                && (query.name_glob.is_some() != query.extension.is_some()) => {}
        "files.read" | "files.usage" => {}
        _ => return Err(FolderError::Limit),
    }
    Ok(FolderCall::Read {
        tool: name.into(),
        query,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    #[cfg(all(target_os = "linux", target_env = "gnu"))]
    #[test]
    fn coarse_expansion_is_complete_bounded_and_has_no_effects() {
        use std::fs;
        let root = std::env::temp_dir().join(format!(
            "blossom-coarse-{}-{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        fs::create_dir_all(root.join("Downloads")).unwrap();
        fs::create_dir_all(root.join("Pictures")).unwrap();
        for name in ["a.pdf", "b.png", "a.tmp", "b.tmp", ".secret"] {
            fs::write(root.join("Downloads").join(name), "data").unwrap();
        }
        let a = FolderAuthority::open(root.to_str().unwrap(), "organize Downloads").unwrap();
        let plan = a
            .expand(&CoarseFolderCall::Organize {
                folder: "~/Downloads".into(),
                by: "type".into(),
            })
            .unwrap();
        assert_eq!(
            plan.iter()
                .filter(|s| matches!(s, FolderMutation::Move { .. }))
                .count(),
            4
        );
        assert!(root.join("Downloads/a.pdf").exists());
        assert!(!root.join("Downloads/PDF").exists());
        let trash = a
            .expand(&CoarseFolderCall::TrashMatching {
                folder: "~/Downloads".into(),
                pattern: "*.tmp".into(),
            })
            .unwrap();
        assert_eq!(trash.len(), 2);
        assert!(
            a.expand(&CoarseFolderCall::MoveMatching {
                from: "~/Downloads".into(),
                pattern: "screenshots".into(),
                to: "~/Pictures".into()
            })
            .unwrap()
            .is_empty()
        );
        fs::create_dir_all(root.join("Downloads/PDF")).unwrap();
        fs::write(root.join("Downloads/PDF/a.pdf"), "existing").unwrap();
        assert_eq!(
            a.expand(&CoarseFolderCall::Organize {
                folder: "~/Downloads".into(),
                by: "type".into()
            })
            .unwrap_err(),
            FolderError::Conflict
        );
        assert!(
            a.expand(&CoarseFolderCall::Organize {
                folder: "/etc".into(),
                by: "type".into()
            })
            .is_err()
        );
        fs::remove_file(root.join("Downloads/PDF/a.pdf")).unwrap();
        for n in 0..51 {
            fs::write(root.join(format!("Downloads/{n}.txt")), "x").unwrap();
        }
        assert_eq!(
            a.expand(&CoarseFolderCall::Organize {
                folder: "~/Downloads".into(),
                by: "date".into()
            })
            .unwrap_err(),
            FolderError::Limit
        );
        fs::remove_dir_all(root).unwrap();
    }
    #[test]
    fn recorded_model_path_errors_normalize_before_plan_preparation() {
        assert_eq!(
            parse_model_path("Workspace/~/Documents/notes.txt").unwrap(),
            "Documents/notes.txt"
        );
        assert_eq!(
            parse_model_path("Workspace/Documents/Invoices").unwrap(),
            "Documents/Invoices"
        );
        assert_eq!(
            normalize_matching_source("Desktop/screenshots", "screenshots").unwrap(),
            "Desktop"
        );
        assert_eq!(
            normalize_matching_source("Desktop/screenshots", "*.png").unwrap(),
            "Desktop/screenshots"
        );
        assert!(parse_model_path("Workspace/~/Secrets/a").is_err());
        assert!(parse_model_path("Workspace/Documents/../a").is_err());
    }
    #[test]
    fn string_model_paths_and_patterns_are_closed() {
        for path in [
            "Documents/notes.txt",
            "documents/notes.txt",
            "~/DOCUMENTS/notes.txt",
            "/home/blossom/Documents/notes.txt",
        ] {
            assert_eq!(parse_model_path(path).unwrap(), "Documents/notes.txt");
        }
        assert_eq!(parse_model_path("downloads").unwrap(), "Downloads");
        for path in [
            "/etc/shadow",
            "/home/other/Documents/a",
            "Secrets/a",
            "../Documents/a",
            "Documents/../a",
            "Documents//a",
            "Documents/",
        ] {
            assert!(parse_model_path(path).is_err(), "{path}");
        }
        assert!(
            parse_model_call(
                "files.read",
                &serde_json::json!({"path":{"root":"Documents","path":"notes.txt"}})
            )
            .is_err()
        );
        assert!(
            matches!(parse_model_call("files.read",&serde_json::json!({"path":"documents/notes.txt"})).unwrap(),FolderCall::Read{query,..} if query.path=="Documents/notes.txt")
        );
        for pattern in [".tmp", "tmp", "*.tmp"] {
            assert_eq!(normalize_pattern(pattern).unwrap(), "*.tmp");
        }
        assert_eq!(normalize_pattern("note.txt").unwrap(), "note.txt");
        assert!(normalize_pattern("../*").is_err());
        let o = FolderObservation {
            entries: vec![FolderEntry {
                path: "~/Documents/notes.txt".into(),
                name: "notes.txt".into(),
                kind: "file",
                size: 3,
                modified: 0,
            }],
            scanned: 1,
            truncated: false,
            text: None,
        };
        assert_eq!(
            o.model_value().unwrap()["entries"][0]["path"],
            "Documents/notes.txt"
        );
    }
    #[test]
    fn root_boundary_and_hidden_names_are_closed() {
        for path in [
            "/etc/passwd",
            "../Documents/a",
            "~/Documents/../secret",
            "~/Documents//a",
            "~/Secrets/a",
            "~/Documents/.ssh/key",
        ] {
            assert!(
                visible_path("/home/blossom", path, "read notes").is_err(),
                "{path}"
            );
        }
        assert_eq!(
            visible_path(
                "/home/blossom",
                "/home/blossom/Documents/notes.txt",
                "read notes"
            )
            .unwrap(),
            "Documents/notes.txt"
        );
        assert!(visible_path("/home/blossom", "~/Workspace/.tmp", "trash .tmp").is_ok());
    }
    #[test]
    fn schemas_enforce_limits_and_closed_arguments() {
        assert!(
            parse_model_call(
                "files.list",
                &serde_json::json!({"path":"~/Downloads","limit":201})
            )
            .is_err()
        );
        assert!(
            parse_model_call(
                "files.search",
                &serde_json::json!({"root":"~/Documents","extension":"pdf","limit":101})
            )
            .is_err()
        );
        assert!(
            parse_model_call(
                "files.search",
                &serde_json::json!({"root":"~/Documents","extension":"pdf","name_glob":"*"})
            )
            .is_err()
        );
        assert!(parse_model_call("files.move",&serde_json::json!({"source":"~/Downloads/a","destination":"~/Documents/a","command":"rm"})).is_err());
    }
    #[cfg(all(target_os = "linux", target_env = "gnu"))]
    #[test]
    fn host_root_guard_rejects_a_different_bound_directory() {
        use std::os::unix::fs::MetadataExt;
        let home = std::env::temp_dir().join(format!("blossom-root-guard-{}", std::process::id()));
        std::fs::create_dir_all(home.join("Documents")).unwrap();
        std::fs::write(home.join("Documents/marker"), "must not be disclosed").unwrap();
        let file = std::fs::metadata(home.join("Documents")).unwrap();
        let dev = file.dev();
        let ino = file.ino();
        let guard = FolderRootGuard::new(move || {
            let mut roots = [None; AUTHORITY_ROOT_COUNT];
            roots[1] = Some((dev, ino + 1));
            Ok(roots)
        });
        let authority = FolderAuthority::open(home.to_str().unwrap(), "list Documents")
            .unwrap()
            .with_guard(Some(guard));
        let query = FolderRead {
            path: "~/Documents".into(),
            limit: None,
            name_glob: None,
            extension: None,
        };
        assert_eq!(
            authority.observe("files.list", &query).unwrap_err(),
            FolderError::Changed
        );
        std::fs::remove_dir_all(home).unwrap();
    }

    #[cfg(all(target_os = "linux", target_env = "gnu"))]
    #[test]
    fn linux_reads_refuse_symlinks_special_binary_and_oversize() {
        use std::{fs, os::unix::fs::symlink};
        let root = std::env::temp_dir().join(format!(
            "blossom-folder-read-{}-{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        fs::create_dir_all(root.join("Downloads")).unwrap();
        fs::write(root.join("Downloads/note.txt"), "hello").unwrap();
        fs::write(root.join("Downloads/binary"), [0u8, 1, 2]).unwrap();
        fs::write(root.join("Downloads/large"), vec![b'x'; MAX_TEXT_BYTES + 1]).unwrap();
        symlink("/etc", root.join("Downloads/escape")).unwrap();
        let authority = FolderAuthority::open(root.to_str().unwrap(), "read notes").unwrap();
        let read = |path: &str| FolderRead {
            path: path.into(),
            limit: None,
            name_glob: None,
            extension: None,
        };
        assert_eq!(
            authority
                .observe("files.read", &read("~/Downloads/note.txt"))
                .unwrap()
                .text
                .as_deref(),
            Some("hello")
        );
        assert_eq!(
            authority
                .observe("files.read", &read("~/Downloads/binary"))
                .unwrap_err(),
            FolderError::Binary
        );
        assert_eq!(
            authority
                .observe("files.read", &read("~/Downloads/large"))
                .unwrap_err(),
            FolderError::TooLarge
        );
        assert!(
            authority
                .observe("files.read", &read("~/Downloads/escape/passwd"))
                .is_err()
        );
        fs::remove_dir_all(root).unwrap();
    }
}
