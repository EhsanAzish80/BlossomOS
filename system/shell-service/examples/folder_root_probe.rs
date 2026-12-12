#[cfg(all(target_os = "linux", target_env = "gnu"))]
fn main() {
    use blossom_core::folder_tools::*;
    let guard = FolderRootGuard::new(|| {
        blossom_shell_service::application_reader::folder_roots()
            .map_err(|_| FolderError::Unavailable)
    });
    let result = FolderAuthority::open("/home/blossom", "list Documents")
        .map(|a| a.with_guard(Some(guard)))
        .and_then(|a| {
            a.observe(
                "files.list",
                &FolderRead {
                    path: "~/Documents".into(),
                    limit: Some(1),
                    name_glob: None,
                    extension: None,
                },
            )
        });
    println!(
        "{}",
        match result {
            Ok(value) => serde_json::json!({"allowed":true,"count":value.entries.len()}),
            Err(error) => serde_json::json!({"allowed":false,"error":error}),
        }
    );
}
#[cfg(not(all(target_os = "linux", target_env = "gnu")))]
fn main() {}
