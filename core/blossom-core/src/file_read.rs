use serde::Serialize;
#[cfg(target_os = "linux")]
use sha2::{Digest, Sha256};
use std::fmt;

pub const MAX_SELECTED_PATH_BYTES: usize = 4096;
pub const MAX_FILE_CONTENT_BYTES: usize = 64 * 1024;

#[derive(Clone, Debug, PartialEq, Eq, Hash, Serialize)]
pub struct FileIdentity {
    pub device: u64,
    pub inode: u64,
    pub size: u64,
    pub modified_seconds: i64,
    pub modified_nanoseconds: i64,
    pub changed_seconds: i64,
    pub changed_nanoseconds: i64,
}

impl FileIdentity {
    pub fn is_valid(&self) -> bool {
        self.device > 0
            && self.inode > 0
            && self.size <= MAX_FILE_CONTENT_BYTES as u64
            && (0..1_000_000_000).contains(&self.modified_nanoseconds)
            && (0..1_000_000_000).contains(&self.changed_nanoseconds)
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Hash, Serialize)]
pub struct FileSelection {
    pub absolute_path: String,
    pub identity: FileIdentity,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
pub struct FileContent {
    pub selection: FileSelection,
    pub content: String,
    pub source_bytes: usize,
    pub source_sha256: String,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum FileReadError {
    UnsupportedPlatform,
    InvalidPath,
    OpenFailed,
    NotRegularFile,
    FileTooLarge,
    IdentityChanged,
    ReadFailed,
    InvalidUtf8,
    InvalidPreviewText,
}

impl fmt::Display for FileReadError {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        formatter.write_str(match self {
            Self::UnsupportedPlatform => "exact-file reads require Linux openat2",
            Self::InvalidPath => "the selected file path is not exact and absolute",
            Self::OpenFailed => "the selected file could not be opened without symlinks",
            Self::NotRegularFile => "the selected resource is not a regular file",
            Self::FileTooLarge => "the selected file exceeds the content bound",
            Self::IdentityChanged => "the selected file identity changed",
            Self::ReadFailed => "the selected file could not be read",
            Self::InvalidPreviewText => "the file contains unsupported display controls",
            Self::InvalidUtf8 => "the selected file is not valid UTF-8 text",
        })
    }
}

impl std::error::Error for FileReadError {}

pub trait FileContentProvider {
    fn selection(&self) -> &FileSelection;
    fn read_selected_file(
        &mut self,
        expected: &FileSelection,
    ) -> Result<FileContent, FileReadError>;
}

#[derive(Clone, Debug)]
pub struct UnavailableFileContentProvider {
    selection: FileSelection,
}

impl Default for UnavailableFileContentProvider {
    fn default() -> Self {
        Self::new(FileSelection {
            absolute_path: "/unavailable".into(),
            identity: FileIdentity {
                device: 0,
                inode: 0,
                size: 0,
                modified_seconds: 0,
                modified_nanoseconds: 0,
                changed_seconds: 0,
                changed_nanoseconds: 0,
            },
        })
    }
}

impl UnavailableFileContentProvider {
    pub fn new(selection: FileSelection) -> Self {
        Self { selection }
    }
}

impl FileContentProvider for UnavailableFileContentProvider {
    fn selection(&self) -> &FileSelection {
        &self.selection
    }
    fn read_selected_file(&mut self, _: &FileSelection) -> Result<FileContent, FileReadError> {
        Err(FileReadError::UnsupportedPlatform)
    }
}

pub fn validate_selected_path(path: &str) -> Result<(), FileReadError> {
    if path.is_empty()
        || path.len() > MAX_SELECTED_PATH_BYTES
        || !path.starts_with('/')
        || path == "/"
        || path.ends_with('/')
        || path.contains('\0')
        || path.chars().any(char::is_control)
    {
        return Err(FileReadError::InvalidPath);
    }
    if path
        .split('/')
        .skip(1)
        .any(|component| component.is_empty() || component == "." || component == "..")
    {
        return Err(FileReadError::InvalidPath);
    }
    Ok(())
}

#[cfg(target_os = "linux")]
#[derive(Debug)]
pub struct Openat2FileReader {
    selection: FileSelection,
    file: std::fs::File,
}

#[cfg(not(target_os = "linux"))]
#[derive(Clone, Copy, Debug, Default)]
pub struct Openat2FileReader;

#[cfg(not(target_os = "linux"))]
impl Openat2FileReader {
    pub fn select(_: &str) -> Result<Self, FileReadError> {
        Err(FileReadError::UnsupportedPlatform)
    }
}

#[cfg(not(target_os = "linux"))]
impl FileContentProvider for Openat2FileReader {
    fn selection(&self) -> &FileSelection {
        panic!("Linux-only reader cannot be constructed")
    }
    fn read_selected_file(&mut self, _: &FileSelection) -> Result<FileContent, FileReadError> {
        Err(FileReadError::UnsupportedPlatform)
    }
}

#[cfg(target_os = "linux")]
impl Openat2FileReader {
    pub fn select(path: &str) -> Result<Self, FileReadError> {
        use nix::fcntl::{OFlag, OpenHow, ResolveFlag, open, openat2};
        use nix::sys::stat::Mode;
        use std::fs::File;

        validate_selected_path(path)?;
        let root = open(
            "/",
            OFlag::O_RDONLY | OFlag::O_DIRECTORY | OFlag::O_CLOEXEC,
            Mode::empty(),
        )
        .map_err(|_| FileReadError::OpenFailed)?;
        let relative = path.strip_prefix('/').ok_or(FileReadError::InvalidPath)?;
        let how = OpenHow::new()
            .flags(OFlag::O_RDONLY | OFlag::O_CLOEXEC | OFlag::O_NOCTTY | OFlag::O_NONBLOCK)
            .resolve(
                ResolveFlag::RESOLVE_BENEATH
                    | ResolveFlag::RESOLVE_NO_SYMLINKS
                    | ResolveFlag::RESOLVE_NO_MAGICLINKS,
            );
        let descriptor = openat2(&root, relative, how).map_err(|_| FileReadError::OpenFailed)?;
        Self::from_open_file(path, File::from(descriptor))
    }

    fn from_open_file(path: &str, file: std::fs::File) -> Result<Self, FileReadError> {
        let identity = identity_from_file(&file)?;
        if identity.size > MAX_FILE_CONTENT_BYTES as u64 {
            return Err(FileReadError::FileTooLarge);
        }
        Ok(Self {
            selection: FileSelection {
                absolute_path: path.into(),
                identity,
            },
            file,
        })
    }
}

#[cfg(target_os = "linux")]
impl FileContentProvider for Openat2FileReader {
    fn selection(&self) -> &FileSelection {
        &self.selection
    }

    fn read_selected_file(
        &mut self,
        expected: &FileSelection,
    ) -> Result<FileContent, FileReadError> {
        use std::io::{Read, Seek, SeekFrom};
        if expected != &self.selection || identity_from_file(&self.file)? != expected.identity {
            return Err(FileReadError::IdentityChanged);
        }
        self.file
            .seek(SeekFrom::Start(0))
            .map_err(|_| FileReadError::ReadFailed)?;
        let mut bytes = Vec::new();
        self.file
            .by_ref()
            .take((MAX_FILE_CONTENT_BYTES + 1) as u64)
            .read_to_end(&mut bytes)
            .map_err(|_| FileReadError::ReadFailed)?;
        if bytes.len() > MAX_FILE_CONTENT_BYTES {
            return Err(FileReadError::FileTooLarge);
        }
        if identity_from_file(&self.file)? != expected.identity {
            return Err(FileReadError::IdentityChanged);
        }
        let content = String::from_utf8(bytes.clone()).map_err(|_| FileReadError::InvalidUtf8)?;
        Ok(FileContent {
            selection: expected.clone(),
            content,
            source_bytes: bytes.len(),
            source_sha256: digest(&bytes),
        })
    }
}

#[cfg(target_os = "linux")]
fn identity_from_file(file: &std::fs::File) -> Result<FileIdentity, FileReadError> {
    use std::os::unix::fs::{FileTypeExt, MetadataExt};
    let metadata = file.metadata().map_err(|_| FileReadError::ReadFailed)?;
    let kind = metadata.file_type();
    if !kind.is_file()
        || kind.is_fifo()
        || kind.is_socket()
        || kind.is_block_device()
        || kind.is_char_device()
    {
        return Err(FileReadError::NotRegularFile);
    }
    Ok(FileIdentity {
        device: metadata.dev(),
        inode: metadata.ino(),
        size: metadata.size(),
        modified_seconds: metadata.mtime(),
        modified_nanoseconds: metadata.mtime_nsec(),
        changed_seconds: metadata.ctime(),
        changed_nanoseconds: metadata.ctime_nsec(),
    })
}

#[cfg(target_os = "linux")]
fn digest(bytes: &[u8]) -> String {
    let hash = Sha256::digest(bytes);
    hash.iter().map(|byte| format!("{byte:02x}")).collect()
}

/// Read-only launcher preview. Querying resolves a single name and retains metadata only.
pub const MAX_WORKSPACE_PREVIEW_BYTES: usize = 8 * 1024;

pub fn workspace_text_name(name: &str) -> bool {
    let bytes = name.as_bytes();
    bytes.len() <= 128
        && bytes.first().is_some_and(u8::is_ascii_alphanumeric)
        && bytes
            .iter()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, b' ' | b'.' | b'_' | b'-'))
        && (name.ends_with(".txt") || name.ends_with(".md"))
}

#[cfg(target_os = "linux")]
pub struct WorkspaceTextRoot {
    path: String,
    directory: std::fs::File,
}

#[cfg(target_os = "linux")]
impl WorkspaceTextRoot {
    pub fn open(path: &str) -> Result<Self, FileReadError> {
        Ok(Self {
            path: path.into(),
            directory: Self::directory_at(path)?,
        })
    }

    fn directory_at(path: &str) -> Result<std::fs::File, FileReadError> {
        use nix::fcntl::{OFlag, OpenHow, ResolveFlag, openat2};
        validate_selected_path(path)?;
        let root = std::fs::File::open("/").map_err(|_| FileReadError::OpenFailed)?;
        let how = OpenHow::new()
            .flags(OFlag::O_PATH | OFlag::O_DIRECTORY | OFlag::O_CLOEXEC)
            .resolve(
                ResolveFlag::RESOLVE_BENEATH
                    | ResolveFlag::RESOLVE_NO_SYMLINKS
                    | ResolveFlag::RESOLVE_NO_MAGICLINKS,
            );
        openat2(&root, &path[1..], how)
            .map(std::fs::File::from)
            .map_err(|_| FileReadError::OpenFailed)
    }

    fn checked_entry(&self, name: &str) -> Result<(std::fs::File, FileIdentity), FileReadError> {
        use nix::fcntl::{OFlag, OpenHow, ResolveFlag, openat2};
        use std::os::unix::fs::MetadataExt;
        if !workspace_text_name(name) {
            return Err(FileReadError::InvalidPath);
        }
        let current = Self::directory_at(&self.path)?
            .metadata()
            .map_err(|_| FileReadError::OpenFailed)?;
        let held = self
            .directory
            .metadata()
            .map_err(|_| FileReadError::OpenFailed)?;
        if (current.dev(), current.ino()) != (held.dev(), held.ino()) {
            return Err(FileReadError::IdentityChanged);
        }
        // O_PATH examines the entry without opening a device/FIFO for reading.
        let how = OpenHow::new()
            .flags(OFlag::O_PATH | OFlag::O_CLOEXEC)
            .resolve(
                ResolveFlag::RESOLVE_BENEATH
                    | ResolveFlag::RESOLVE_NO_SYMLINKS
                    | ResolveFlag::RESOLVE_NO_MAGICLINKS
                    | ResolveFlag::RESOLVE_NO_XDEV,
            );
        let file = openat2(&self.directory, name, how)
            .map(std::fs::File::from)
            .map_err(|_| FileReadError::OpenFailed)?;
        let identity = identity_from_file(&file)?;
        let metadata = file.metadata().map_err(|_| FileReadError::ReadFailed)?;
        if metadata.nlink() != 1 || metadata.mode() & 0o111 != 0 {
            return Err(FileReadError::NotRegularFile);
        }
        if identity.size > MAX_WORKSPACE_PREVIEW_BYTES as u64 {
            return Err(FileReadError::FileTooLarge);
        }
        Ok((file, identity))
    }

    pub fn select_reader(&self, name: &str) -> Result<Openat2FileReader, FileReadError> {
        use std::os::fd::AsRawFd;
        let (entry, identity) = self.checked_entry(name)?;
        let file = std::fs::File::open(format!("/proc/self/fd/{}", entry.as_raw_fd()))
            .map_err(|_| FileReadError::OpenFailed)?;
        let reader = Openat2FileReader::from_open_file(&format!("{}/{}", self.path, name), file)?;
        if reader.selection().identity != identity {
            return Err(FileReadError::IdentityChanged);
        }
        Ok(reader)
    }

    pub fn identify(&self, name: &str) -> Result<FileIdentity, FileReadError> {
        self.checked_entry(name).map(|(_, identity)| identity)
    }

    pub fn preview(&self, name: &str, expected: &FileIdentity) -> Result<String, FileReadError> {
        use std::os::fd::AsRawFd;
        let (entry, identity) = self.checked_entry(name)?;
        if identity != *expected {
            return Err(FileReadError::IdentityChanged);
        }
        // Reopen only our verified, still-held O_PATH descriptor. Reading the name
        // again here could open a substitute device between metadata and open.
        let file = std::fs::File::open(format!("/proc/self/fd/{}", entry.as_raw_fd()))
            .map_err(|_| FileReadError::OpenFailed)?;
        let mut reader =
            Openat2FileReader::from_open_file(&format!("{}/{}", self.path, name), file)?;
        let selection = reader.selection().clone();
        if selection.identity != *expected {
            return Err(FileReadError::IdentityChanged);
        }
        let content = reader.read_selected_file(&selection)?.content;
        if content.len() > MAX_WORKSPACE_PREVIEW_BYTES || self.identify(name)? != *expected {
            return Err(FileReadError::IdentityChanged);
        }
        if content.chars().any(|c| {
            (c.is_control() && !matches!(c, '\n' | '\t'))
                || crate::workspace_create::unsafe_display_character(c)
                || matches!(
                    c,
                    '\u{00ad}' | '\u{2028}' | '\u{2029}' | '\u{e0000}'..='\u{e007f}'
                )
        }) {
            return Err(FileReadError::InvalidPreviewText);
        }
        Ok(content)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[cfg(target_os = "linux")]
    #[test]
    fn model_workspace_reader_never_follows_paths_links_or_changed_identity() {
        use std::os::unix::fs::symlink;
        let root = std::env::temp_dir().join(format!("blossom-model-read-{}", std::process::id()));
        std::fs::create_dir(&root).unwrap();
        std::fs::write(root.join("notes.txt"), "bounded workspace text").unwrap();
        let authority = WorkspaceTextRoot::open(root.to_str().unwrap()).unwrap();
        for name in [
            "../outside.txt",
            "/etc/passwd",
            "sub/notes.txt",
            ".secret.txt",
        ] {
            assert!(authority.select_reader(name).is_err());
        }
        symlink("/etc/passwd", root.join("escape.txt")).unwrap();
        assert!(authority.select_reader("escape.txt").is_err());
        std::fs::hard_link(root.join("notes.txt"), root.join("alias.txt")).unwrap();
        assert!(authority.select_reader("alias.txt").is_err());
        std::fs::remove_file(root.join("alias.txt")).unwrap();
        let mut reader = authority.select_reader("notes.txt").unwrap();
        let selected = reader.selection().clone();
        std::fs::write(root.join("notes.txt"), "changed after preparation").unwrap();
        assert_eq!(
            reader.read_selected_file(&selected),
            Err(FileReadError::IdentityChanged)
        );
        std::fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn accepts_only_exact_absolute_paths() {
        assert_eq!(validate_selected_path("/home/user/note.txt"), Ok(()));
        for invalid in [
            "",
            "/",
            "relative",
            "/tmp/../secret",
            "/tmp/./file",
            "/tmp//file",
            "/tmp/file/",
            "/tmp/bad\nname",
        ] {
            assert_eq!(
                validate_selected_path(invalid),
                Err(FileReadError::InvalidPath),
                "{invalid:?}"
            );
        }
    }

    #[cfg(target_os = "linux")]
    mod linux {
        use super::*;
        use std::fs::{self, File};
        use std::io::Write;
        use std::os::unix::fs::symlink;
        use std::path::PathBuf;

        struct Root(PathBuf);
        impl Root {
            fn new(label: &str) -> Self {
                let path = std::env::temp_dir().join(format!(
                    "blossom-file-read-{label}-{}-{}",
                    std::process::id(),
                    std::time::SystemTime::now()
                        .duration_since(std::time::UNIX_EPOCH)
                        .expect("clock")
                        .as_nanos()
                ));
                fs::create_dir(&path).expect("fixture root");
                Self(path)
            }
            fn child(&self, name: &str) -> PathBuf {
                self.0.join(name)
            }
        }
        impl Drop for Root {
            fn drop(&mut self) {
                let _ = fs::remove_dir_all(&self.0);
            }
        }

        #[test]
        fn workspace_preview_binds_both_names_to_regular_single_link_files() {
            use std::os::unix::fs::PermissionsExt;
            let parent = Root::new("text");
            let workspace = parent.child("Workspace");
            fs::create_dir(&workspace).unwrap();
            let directory = WorkspaceTextRoot::open(workspace.to_str().unwrap()).unwrap();
            let path = workspace.join("notes.txt");
            let body = "<b>literal</b>\n[link](file:///etc/passwd)\t🌸";
            fs::write(&path, body).unwrap();
            let expected = directory.identify("notes.txt").unwrap();
            assert_eq!(directory.preview("notes.txt", &expected).unwrap(), body);
            fs::rename(&path, workspace.join("old.txt")).unwrap();
            fs::write(&path, body).unwrap();
            assert_eq!(
                directory.preview("notes.txt", &expected),
                Err(FileReadError::IdentityChanged)
            );
            let before_write = directory.identify("notes.txt").unwrap();
            fs::write(&path, "updated").unwrap();
            assert_eq!(
                directory.preview("notes.txt", &before_write),
                Err(FileReadError::IdentityChanged)
            );
            fs::hard_link(&path, workspace.join("other.md")).unwrap();
            assert!(directory.identify("notes.txt").is_err());
            fs::remove_file(workspace.join("other.md")).unwrap();
            fs::set_permissions(&path, fs::Permissions::from_mode(0o755)).unwrap();
            assert!(directory.identify("notes.txt").is_err());
            symlink(&path, workspace.join("link.txt")).unwrap();
            assert!(directory.identify("link.txt").is_err());
            nix::unistd::mkfifo(&workspace.join("fifo.txt"), nix::sys::stat::Mode::S_IRUSR)
                .unwrap();
            assert!(directory.identify("fifo.txt").is_err());
            fs::rename(&workspace, parent.child("moved")).unwrap();
            fs::create_dir(&workspace).unwrap();
            fs::write(&path, body).unwrap();
            assert_eq!(
                directory.identify("notes.txt"),
                Err(FileReadError::IdentityChanged)
            );
        }

        #[test]
        fn workspace_preview_rejects_unbounded_names_bytes_and_display_controls() {
            let root = Root::new("text-limits");
            let directory = WorkspaceTextRoot::open(root.0.to_str().unwrap()).unwrap();
            for name in [
                "../file.txt",
                "sub/x.txt",
                ".hidden.txt",
                "app.desktop",
                "https://host/n.txt",
                "file\n.txt",
            ] {
                assert!(!workspace_text_name(name));
            }
            assert!(!workspace_text_name(&format!("{}.txt", "a".repeat(125))));
            let path = root.child("note.md");
            for bytes in [
                b"a\0b".as_slice(),
                &[0xff],
                "\u{202e}x".as_bytes(),
                "\u{2066}".as_bytes(),
                b"\x1b[2J",
                b"\r",
            ] {
                fs::write(&path, bytes).unwrap();
                let id = directory.identify("note.md").unwrap();
                assert!(directory.preview("note.md", &id).is_err());
            }
            let maximum = "\n".repeat(MAX_WORKSPACE_PREVIEW_BYTES);
            fs::write(&path, &maximum).unwrap();
            let id = directory.identify("note.md").unwrap();
            assert_eq!(directory.preview("note.md", &id).unwrap(), maximum);
            fs::write(&path, vec![b'a'; MAX_WORKSPACE_PREVIEW_BYTES + 1]).unwrap();
            assert_eq!(
                directory.identify("note.md"),
                Err(FileReadError::FileTooLarge)
            );
        }

        #[test]
        fn reads_exact_utf8_from_retained_descriptor_after_path_replacement() {
            let root = Root::new("replacement");
            let path = root.child("selected.txt");
            fs::write(&path, "approved content").expect("selected file");
            let mut reader =
                Openat2FileReader::select(path.to_str().expect("path")).expect("selection");
            let selection = reader.selection().clone();
            fs::rename(&path, root.child("moved.txt")).expect("replace path");
            fs::write(&path, "attacker content").expect("replacement");
            match reader.read_selected_file(&selection) {
                Ok(result) => assert_eq!(result.content, "approved content"),
                Err(error) => assert_eq!(error, FileReadError::IdentityChanged),
            }
        }

        #[test]
        fn rejects_final_and_intermediate_symlinks() {
            let root = Root::new("symlinks");
            let real = root.child("real");
            fs::create_dir(&real).expect("real directory");
            fs::write(real.join("file.txt"), "secret").expect("real file");
            symlink(real.join("file.txt"), root.child("final.txt")).expect("final symlink");
            symlink(&real, root.child("linked-dir")).expect("directory symlink");
            assert!(matches!(
                Openat2FileReader::select(root.child("final.txt").to_str().expect("path")),
                Err(FileReadError::OpenFailed)
            ));
            assert!(matches!(
                Openat2FileReader::select(
                    root.child("linked-dir/file.txt").to_str().expect("path")
                ),
                Err(FileReadError::OpenFailed)
            ));
        }

        #[test]
        fn rejects_special_oversized_invalid_utf8_and_mutated_files() {
            let root = Root::new("invalid");
            let fifo = root.child("pipe");
            nix::unistd::mkfifo(&fifo, nix::sys::stat::Mode::S_IRUSR).expect("FIFO");
            assert!(matches!(
                Openat2FileReader::select(fifo.to_str().expect("path")),
                Err(FileReadError::NotRegularFile)
            ));

            let large = root.child("large.txt");
            fs::write(&large, vec![b'a'; MAX_FILE_CONTENT_BYTES + 1]).expect("large file");
            assert!(matches!(
                Openat2FileReader::select(large.to_str().expect("path")),
                Err(FileReadError::FileTooLarge)
            ));

            let binary = root.child("binary.txt");
            fs::write(&binary, [0xff, 0xfe]).expect("binary");
            let mut binary_reader = Openat2FileReader::select(binary.to_str().expect("path"))
                .expect("binary selection");
            let binary_selection = binary_reader.selection().clone();
            assert_eq!(
                binary_reader.read_selected_file(&binary_selection),
                Err(FileReadError::InvalidUtf8)
            );

            let mutable = root.child("mutable.txt");
            fs::write(&mutable, "before").expect("mutable");
            let mut reader =
                Openat2FileReader::select(mutable.to_str().expect("path")).expect("selection");
            let selection = reader.selection().clone();
            File::options()
                .write(true)
                .truncate(true)
                .open(&mutable)
                .expect("open mutable")
                .write_all(b"changed value")
                .expect("mutate");
            assert_eq!(
                reader.read_selected_file(&selection),
                Err(FileReadError::IdentityChanged)
            );
        }
    }
}
