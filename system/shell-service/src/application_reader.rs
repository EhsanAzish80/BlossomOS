//! Fixed, read-only transport for per-user desktop entries and root identities. The broker hides
//! home directories. The separate reader sends bytes, never paths to open or
//! file descriptors, across this boundary.
use blossom_core::command_bar::resolve_executable;
use blossom_core::{
    ApplicationOrigin, LocalApplication, MAX_DESKTOP_ENTRIES, MAX_DESKTOP_ENTRY_BYTES,
    parse_desktop_entry,
};
use nix::fcntl::{OFlag, OpenHow, ResolveFlag, open, openat2};
use nix::sys::socket::{getsockopt, sockopt::PeerCredentials};
use nix::sys::stat::Mode;
use nix::unistd::{User, geteuid};
use std::fs::File;
use std::io::{self, Read, Write};
use std::os::fd::{AsFd, AsRawFd};
use std::os::unix::fs::MetadataExt;
use std::os::unix::net::UnixStream;
use std::path::{Path, PathBuf};
use std::thread;
use std::time::{Duration, Instant};

const SOCKET: &str = "/run/blossom-applications/reader.sock";
const WATCH: u8 = 1;
const READ: u8 = 2;
const ROOTS: u8 = 3;

fn invalid() -> io::Error {
    io::Error::new(
        io::ErrorKind::InvalidData,
        "invalid application catalogue frame",
    )
}
fn u16_from(input: &mut impl Read) -> io::Result<usize> {
    let mut b = [0; 2];
    input.read_exact(&mut b)?;
    Ok(u16::from_be_bytes(b) as usize)
}
fn valid_id(name: &str) -> bool {
    name.ends_with(".desktop")
        && name.len() > 8
        && name.len() <= 255
        && !name.contains('/')
        && !name.chars().any(char::is_control)
}
fn name_from(input: &mut impl Read) -> io::Result<String> {
    let size = u16_from(input)?;
    if !(1..=255).contains(&size) {
        return Err(invalid());
    }
    let mut name = vec![0; size];
    input.read_exact(&mut name)?;
    let name = String::from_utf8(name).map_err(|_| invalid())?;
    if !valid_id(&name) {
        return Err(invalid());
    }
    Ok(name)
}
fn write_name(output: &mut impl Write, name: &str) -> io::Result<()> {
    if !valid_id(name) {
        return Err(invalid());
    }
    output.write_all(&(name.len() as u16).to_be_bytes())?;
    output.write_all(name.as_bytes())
}
fn read_bytes(input: &mut impl Read) -> io::Result<Vec<u8>> {
    let mut len = [0; 4];
    input.read_exact(&mut len)?;
    let len = u32::from_be_bytes(len) as usize;
    if len as u64 > MAX_DESKTOP_ENTRY_BYTES {
        return Err(invalid());
    }
    let mut bytes = vec![0; len];
    input.read_exact(&mut bytes)?;
    Ok(bytes)
}
fn write_bytes(output: &mut impl Write, bytes: &[u8]) -> io::Result<()> {
    output.write_all(&(bytes.len() as u32).to_be_bytes())?;
    output.write_all(bytes)
}
fn write_identity(output: &mut impl Write, (dev, ino): (u64, u64)) -> io::Result<()> {
    output.write_all(&dev.to_be_bytes())?;
    output.write_all(&ino.to_be_bytes())
}
fn read_identity(input: &mut impl Read) -> io::Result<(u64, u64)> {
    let mut dev = [0; 8];
    let mut ino = [0; 8];
    input.read_exact(&mut dev)?;
    input.read_exact(&mut ino)?;
    Ok((u64::from_be_bytes(dev), u64::from_be_bytes(ino)))
}
fn confined_how(flags: OFlag) -> OpenHow {
    OpenHow::new().flags(flags | OFlag::O_CLOEXEC).resolve(
        ResolveFlag::RESOLVE_BENEATH
            | ResolveFlag::RESOLVE_NO_SYMLINKS
            | ResolveFlag::RESOLVE_NO_MAGICLINKS,
    )
}
fn open_directory(path: &Path) -> io::Result<File> {
    let root = open(
        "/",
        OFlag::O_RDONLY | OFlag::O_DIRECTORY | OFlag::O_CLOEXEC,
        Mode::empty(),
    )?;
    Ok(openat2(
        &root,
        path.strip_prefix("/").map_err(|_| invalid())?,
        confined_how(OFlag::O_RDONLY | OFlag::O_DIRECTORY),
    )?
    .into())
}
fn identity(directory: &File) -> io::Result<(u64, u64)> {
    let m = directory.metadata()?;
    Ok((m.dev(), m.ino()))
}
fn entry(directory: &File, name: &str) -> io::Result<Vec<u8>> {
    if !valid_id(name) {
        return Err(invalid());
    }
    let file = File::from(openat2(
        directory,
        name,
        confined_how(OFlag::O_RDONLY | OFlag::O_NONBLOCK),
    )?);
    let m = file.metadata()?;
    if !m.is_file() || m.nlink() != 1 || m.len() > MAX_DESKTOP_ENTRY_BYTES {
        return Err(invalid());
    }
    let mut bytes = Vec::new();
    file.take(MAX_DESKTOP_ENTRY_BYTES + 1)
        .read_to_end(&mut bytes)?;
    if bytes.len() as u64 > MAX_DESKTOP_ENTRY_BYTES {
        return Err(invalid());
    }
    Ok(bytes)
}
fn list(output: &mut impl Write, directory: Option<&File>) -> io::Result<()> {
    let Some(directory) = directory else {
        write_identity(output, (0, 0))?;
        return output.write_all(&0u16.to_be_bytes());
    };
    let (dev, ino) = identity(directory)?;
    let path = format!("/proc/self/fd/{}", directory.as_raw_fd());
    let mut names = std::fs::read_dir(path)?
        .take(MAX_DESKTOP_ENTRIES)
        .filter_map(Result::ok)
        .filter_map(|e| e.file_name().into_string().ok())
        .filter(|id| valid_id(id))
        .collect::<Vec<_>>();
    names.sort_unstable();
    write_identity(output, (dev, ino))?;
    output.write_all(&(names.len() as u16).to_be_bytes())?;
    for name in names {
        write_name(output, &name)?;
        write_bytes(output, &entry(directory, &name).unwrap_or_default())?;
    }
    Ok(())
}
fn watch(path: &Path, output: &mut impl Write) -> io::Result<()> {
    use nix::sys::inotify::{AddWatchFlags as F, InitFlags, Inotify};
    let mut pinned = None;
    let mut watcher = None;
    let mut last = None;
    loop {
        let current = open_directory(path).ok();
        let id = current.as_ref().and_then(|f| identity(f).ok());
        let changed = id != pinned;
        if changed {
            pinned = id;
            watcher = current.as_ref().and_then(|dir| {
                let i = Inotify::init(InitFlags::IN_NONBLOCK | InitFlags::IN_CLOEXEC).ok()?;
                let anchor = PathBuf::from(format!("/proc/self/fd/{}", dir.as_raw_fd()));
                i.add_watch(
                    anchor.as_path(),
                    F::IN_CREATE | F::IN_DELETE | F::IN_MOVE | F::IN_CLOSE_WRITE | F::IN_ATTRIB,
                )
                .ok()?;
                Some(i)
            });
        }
        let event = watcher.as_ref().is_some_and(|i| match i.read_events() {
            Ok(events) => !events.is_empty(),
            Err(nix::errno::Errno::EAGAIN) => false,
            Err(_) => true,
        });
        if changed || event || last.is_none_or(|t: Instant| t.elapsed() >= Duration::from_secs(30))
        {
            list(output, current.as_ref())?;
            output.flush()?;
            last = Some(Instant::now());
        }
        thread::sleep(Duration::from_millis(500));
    }
}

fn require_peer(socket: &impl AsFd, expected_uid: u32) -> io::Result<()> {
    if getsockopt(socket, PeerCredentials)?.uid() != expected_uid {
        return Err(invalid());
    }
    Ok(())
}

fn configure_reader_socket(input: &impl AsFd, output: &impl AsFd) -> io::Result<()> {
    use nix::sys::socket::{
        setsockopt,
        sockopt::{ReceiveTimeout, SendTimeout},
    };
    use nix::sys::time::{TimeVal, TimeValLike};
    setsockopt(input, ReceiveTimeout, &TimeVal::seconds(2))?;
    setsockopt(output, SendTimeout, &TimeVal::seconds(2))?;
    Ok(())
}

/// systemd supplies the connected stream on stdin/stdout. Authenticate the
/// client and derive the only directory from the service's effective UID.
pub fn serve() -> io::Result<()> {
    let stdin = io::stdin();
    let stdout = io::stdout();
    let uid = geteuid();
    if uid.is_root() {
        return Err(invalid());
    }
    require_peer(&stdin, uid.as_raw())?;
    configure_reader_socket(&stdin, &stdout)?;
    let account = User::from_uid(uid)?.ok_or_else(invalid)?;
    let path = account.dir.join(".local/share/applications");
    let mut input = stdin.lock();
    let mut output = io::BufWriter::new(stdout.lock());
    serve_request(&path, &account.dir, &mut input, &mut output)
}

fn serve_request(
    path: &Path,
    home: &Path,
    mut input: impl Read,
    output: &mut impl Write,
) -> io::Result<()> {
    let mut op = [0];
    if input.read(&mut op)? == 0 {
        return Ok(());
    }
    match op[0] {
        ROOTS => {
            output.write_all(&[blossom_core::folder_tools::AUTHORITY_ROOT_COUNT as u8])?;
            for relative in blossom_core::folder_tools::authority_roots() {
                match open_directory(&home.join(relative))
                    .and_then(|directory| identity(&directory))
                {
                    Ok(value) => {
                        output.write_all(&[1])?;
                        write_identity(output, value)?;
                    }
                    Err(_) => {
                        output.write_all(&[0])?;
                        write_identity(output, (0, 0))?;
                    }
                }
            }
            output.flush()
        }
        WATCH => match watch(path, output) {
            // The subscriber owns this stream's lifetime. Its normal exit,
            // e.g. a broker restart, ends an otherwise successful watch.
            Err(error)
                if matches!(
                    error.kind(),
                    io::ErrorKind::BrokenPipe | io::ErrorKind::ConnectionReset
                ) =>
            {
                Ok(())
            }
            result => result,
        },
        READ => {
            let name = name_from(&mut input)?;
            let dir = open_directory(path)?;
            let bytes = entry(&dir, &name)?;
            write_identity(output, identity(&dir)?)?;
            write_bytes(output, &bytes)?;
            output.flush()
        }
        _ => Err(invalid()),
    }
}
fn connect(timeout: Duration) -> io::Result<UnixStream> {
    use nix::sys::socket::{AddressFamily, SockFlag, SockType, UnixAddr, connect, socket};
    // A saturated AF_UNIX backlog returns EAGAIN immediately. A blocking
    // connect here could stall broker activation before I/O timeouts apply.
    let fd = socket(
        AddressFamily::Unix,
        SockType::Stream,
        SockFlag::SOCK_NONBLOCK | SockFlag::SOCK_CLOEXEC,
        None,
    )?;
    connect(fd.as_raw_fd(), &UnixAddr::new(SOCKET)?)?;
    let socket = UnixStream::from(fd);
    socket.set_nonblocking(false)?;
    // systemd is the root-owned listener; callers cannot substitute a socket
    // because both the containing directory and its parent belong to root.
    require_peer(&socket, 0)?;
    socket.set_read_timeout(Some(timeout))?;
    socket.set_write_timeout(Some(Duration::from_secs(2)))?;
    Ok(socket)
}
/// Metadata only, from the existing root-owned socket and the reader's
/// unmasked, read-only home. No caller-supplied path or file bytes cross here.
pub fn folder_roots() -> io::Result<blossom_core::folder_tools::RootSnapshot> {
    let mut socket = connect(Duration::from_secs(2))?;
    socket.write_all(&[ROOTS])?;
    decode_folder_roots(&mut io::BufReader::new(socket))
}
fn decode_folder_roots(
    input: &mut impl Read,
) -> io::Result<blossom_core::folder_tools::RootSnapshot> {
    let mut count = [0u8];
    input.read_exact(&mut count)?;
    if count[0] as usize != blossom_core::folder_tools::AUTHORITY_ROOT_COUNT {
        return Err(invalid());
    }
    let mut roots = [None; blossom_core::folder_tools::AUTHORITY_ROOT_COUNT];
    for root in &mut roots {
        let mut status = [0u8];
        input.read_exact(&mut status)?;
        let id = read_identity(input)?;
        *root = match status[0] {
            0 if id == (0, 0) => None,
            1 if id.1 != 0 => Some(id),
            _ => return Err(invalid()),
        };
    }
    Ok(roots)
}

pub fn reread(name: &str, approved_directory: (u64, u64)) -> io::Result<Vec<u8>> {
    let mut socket = connect(Duration::from_secs(2))?;
    socket.write_all(&[READ])?;
    write_name(&mut socket, name)?;
    let mut input = io::BufReader::new(socket);
    if read_identity(&mut input)? != approved_directory {
        return Err(invalid());
    }
    read_bytes(&mut input)
}

pub fn monitor(locale: &str, mut publish: impl FnMut(Vec<LocalApplication>)) {
    loop {
        let _ = watch_snapshots(locale, &mut publish);
        publish(Vec::new());
        thread::sleep(Duration::from_secs(2));
    }
}
fn watch_snapshots(
    locale: &str,
    publish: &mut impl FnMut(Vec<LocalApplication>),
) -> io::Result<()> {
    let mut socket = connect(Duration::from_secs(45))?;
    socket.write_all(&[WATCH])?;
    let mut input = io::BufReader::new(socket);
    loop {
        let directory = read_identity(&mut input)?;
        let count = u16_from(&mut input)?;
        if count > MAX_DESKTOP_ENTRIES {
            return Err(invalid());
        }
        let mut apps = Vec::new();
        for _ in 0..count {
            let id = name_from(&mut input)?;
            let bytes = read_bytes(&mut input)?;
            // A stable provenance label used internally, never opened as a path.
            let label = Path::new("/user-applications").join(&id);
            if let Ok(app) = parse_desktop_entry(
                &id,
                &label,
                &bytes,
                ApplicationOrigin::UserInstalled,
                locale,
                "Blossom",
                |program| resolve_executable(program, "/usr/local/bin:/usr/bin"),
            ) {
                apps.push(app.in_directory(directory));
            }
        }
        publish(apps);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::os::unix::fs::symlink;

    #[test]
    fn root_snapshot_is_fixed_metadata_and_refuses_symlink_roots() {
        let home =
            std::env::temp_dir().join(format!("blossom-reader-roots-{}", std::process::id()));
        std::fs::create_dir_all(home.join("Documents")).unwrap();
        std::fs::create_dir_all(home.join("outside")).unwrap();
        symlink(home.join("outside"), home.join("Downloads")).unwrap();
        let mut bytes = Vec::new();
        serve_request(
            &home.join(".local/share/applications"),
            &home,
            &[ROOTS][..],
            &mut bytes,
        )
        .unwrap();
        assert_eq!(
            bytes.len(),
            1 + 17 * blossom_core::folder_tools::AUTHORITY_ROOT_COUNT
        );
        let snapshot = decode_folder_roots(&mut bytes.as_slice()).unwrap();
        assert!(snapshot[1].is_some());
        assert_eq!(snapshot[2], None);
        assert!(decode_folder_roots(&mut [0u8].as_slice()).is_err());
        bytes[1] = 2;
        assert!(decode_folder_roots(&mut bytes.as_slice()).is_err());
        std::fs::remove_dir_all(home).unwrap();
    }

    #[test]
    fn user_reader_confines_paths_bounds_reads_and_observes_directory_replacement() {
        let root =
            std::env::temp_dir().join(format!("blossom-application-reader-{}", std::process::id()));
        std::fs::create_dir(&root).unwrap();
        let apps = root.join("applications");
        std::fs::create_dir(&apps).unwrap();
        let dir = open_directory(&apps).unwrap();
        let outside = root.join("private.txt");
        std::fs::write(&outside, b"private").unwrap();
        std::fs::write(apps.join("good.desktop"), b"good").unwrap();
        symlink(&outside, apps.join("sym.desktop")).unwrap();
        std::fs::hard_link(&outside, apps.join("hard.desktop")).unwrap();
        nix::unistd::mkfifo(&apps.join("pipe.desktop"), Mode::S_IRUSR | Mode::S_IWUSR).unwrap();
        symlink(&apps, root.join("redirect")).unwrap();
        let big = File::create(apps.join("large.desktop")).unwrap();
        big.set_len(MAX_DESKTOP_ENTRY_BYTES + 1).unwrap();
        assert_eq!(entry(&dir, "good.desktop").unwrap(), b"good");
        for invalid in [
            "../private.txt",
            "../private.desktop",
            "sym.desktop",
            "hard.desktop",
            "pipe.desktop",
            "large.desktop",
        ] {
            assert!(entry(&dir, invalid).is_err(), "{invalid}");
        }
        assert!(open_directory(&root.join("redirect")).is_err());
        std::fs::rename(&apps, root.join("old")).unwrap();
        std::fs::create_dir(&apps).unwrap();
        assert_ne!(
            identity(&dir).unwrap(),
            identity(&open_directory(&apps).unwrap()).unwrap()
        );
        let mut frame = Vec::new();
        list(&mut frame, Some(&dir)).unwrap();
        let mut frame = &frame[..];
        assert_eq!(read_identity(&mut frame).unwrap(), identity(&dir).unwrap());
        let count = u16_from(&mut frame).unwrap();
        assert_eq!(count, 5);
        let mut payloads = Vec::new();
        for _ in 0..count {
            name_from(&mut frame).unwrap();
            let b = read_bytes(&mut frame).unwrap();
            if !b.is_empty() {
                payloads.push(b);
            }
        }
        assert_eq!(payloads, [b"good".to_vec()]);
        std::fs::remove_dir_all(root).unwrap();
    }
    #[test]
    fn reader_checks_kernel_peer_identity_and_configures_io_deadlines() {
        use nix::sys::socket::sockopt::{ReceiveTimeout, SendTimeout};
        use nix::sys::time::TimeValLike;
        let (socket, _remote) = UnixStream::pair().unwrap();
        let uid = geteuid().as_raw();
        require_peer(&socket, uid).unwrap();
        assert!(require_peer(&socket, uid.wrapping_add(1)).is_err());
        configure_reader_socket(&socket, &socket).unwrap();
        assert_eq!(
            getsockopt(&socket, ReceiveTimeout)
                .unwrap()
                .num_milliseconds(),
            2000
        );
        assert_eq!(
            getsockopt(&socket, SendTimeout).unwrap().num_milliseconds(),
            2000
        );
    }

    #[test]
    fn watch_peer_shutdown_succeeds_but_other_io_and_incomplete_requests_fail() {
        let unavailable = Path::new("/nonexistent/blossom-application-reader-test");
        let (mut writer, peer) = UnixStream::pair().unwrap();
        drop(peer);
        serve_request(unavailable, unavailable, &[WATCH][..], &mut writer).unwrap();
        serve_request(unavailable, unavailable, io::empty(), &mut writer).unwrap();
        for invalid in [&[0][..], &[READ], &[READ, 0, 4, b'a']] {
            assert!(serve_request(unavailable, unavailable, invalid, &mut io::sink()).is_err());
        }
        struct FailedOutput;
        impl Write for FailedOutput {
            fn write(&mut self, _: &[u8]) -> io::Result<usize> {
                Err(io::Error::from(io::ErrorKind::PermissionDenied))
            }
            fn flush(&mut self) -> io::Result<()> {
                Ok(())
            }
        }
        let error =
            serve_request(unavailable, unavailable, &[WATCH][..], &mut FailedOutput).unwrap_err();
        assert_eq!(error.kind(), io::ErrorKind::PermissionDenied);
    }

    #[test]
    fn reader_rejects_oversize_frames_before_allocating() {
        assert!(read_bytes(&mut &u32::MAX.to_be_bytes()[..]).is_err());
        assert!(name_from(&mut &u16::MAX.to_be_bytes()[..]).is_err());
    }
}
