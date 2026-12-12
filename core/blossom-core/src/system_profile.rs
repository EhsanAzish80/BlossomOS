//! First-boot facts, never live resource readings or runtime authority.
use crate::{MemorySummaryProvider, OsIdentityProvider, StorageSummaryProvider};
use serde::{Deserialize, Serialize};
use std::{
    collections::BTreeSet,
    fs::{self, OpenOptions},
    io::{Read, Write},
    os::unix::fs::{MetadataExt, OpenOptionsExt, PermissionsExt},
    path::Path,
};

pub const PROFILE_PATH: &str = "/var/lib/blossom/system-profile.json";
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Hardware {
    pub arch: String,
    pub cpu_model: String,
    pub physical_cores: Option<usize>,
    pub ram_bytes: u64,
    pub disk_total_bytes: u64,
    pub disk_free_bytes: u64,
    pub gpu: Vec<String>,
}
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct SystemFacts {
    pub os_version: String,
    pub desktop: String,
    pub package_manager: String,
    pub timezone: String,
    pub locale: String,
    pub allowed_roots: Vec<String>,
}
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct SystemProfile {
    pub version: u16,
    pub hardware: Hardware,
    pub system: SystemFacts,
    pub recommended_threads: usize,
    pub recommended_profile: String,
}
impl SystemProfile {
    pub fn needs_rewrite(&self, next: &Self) -> bool {
        let mut before = self.hardware.clone();
        before.disk_free_bytes = next.hardware.disk_free_bytes;
        before != next.hardware || self.system.os_version != next.system.os_version
    }
    pub fn chat_summary(&self) -> String {
        fn clean(s: &str) -> String {
            s.chars().filter(|c| !c.is_control()).take(160).collect()
        }
        format!(
            "Installation snapshot (not live): {} / {}, GNOME, pacman.\nHardware snapshot: {} physical cores, {} MiB RAM; timezone {}, locale {}.\nAllowed roots: {}. Free resources must come from live tools; recommendations are not active settings.",
            clean(&self.system.os_version),
            clean(&self.hardware.arch),
            self.hardware
                .physical_cores
                .map_or("unknown".into(), |n| n.to_string()),
            self.hardware.ram_bytes / 1048576,
            clean(&self.system.timezone),
            clean(&self.system.locale),
            self.system
                .allowed_roots
                .iter()
                .map(|r| clean(r))
                .collect::<Vec<_>>()
                .join(", ")
        )
    }
}
fn text(path: impl AsRef<Path>) -> String {
    fs::read_to_string(path)
        .unwrap_or_default()
        .trim()
        .chars()
        .take(4096)
        .collect()
}
pub fn collect() -> Result<SystemProfile, String> {
    let os = crate::OsReleaseReader::default()
        .read_os_identity()
        .map_err(|e| e.to_string())?;
    let ram = crate::ProcMeminfoReader::default()
        .read_memory_summary()
        .map_err(|e| e.to_string())?;
    let disk = crate::RootStorageReader
        .read_storage_summary()
        .map_err(|e| e.to_string())?;
    let mut cores = BTreeSet::new();
    if let Ok(entries) = fs::read_dir("/sys/devices/system/cpu") {
        for entry in entries.flatten().take(8192) {
            let name = entry.file_name().to_string_lossy().into_owned();
            if name
                .strip_prefix("cpu")
                .is_some_and(|s| !s.is_empty() && s.bytes().all(|b| b.is_ascii_digit()))
            {
                let topology = entry.path().join("topology");
                let package = text(topology.join("physical_package_id"));
                let core = text(topology.join("core_id"));
                if package.parse::<u32>().is_ok() && core.parse::<u32>().is_ok() {
                    cores.insert((package, core));
                }
            }
        }
    }
    let physical_cores = (!cores.is_empty()).then_some(cores.len());
    let cpuinfo = text("/proc/cpuinfo");
    let cpu_model = cpuinfo
        .lines()
        .find_map(|line| {
            let (key, value) = line.split_once(':')?;
            matches!(key.trim(), "model name" | "Hardware" | "Processor")
                .then(|| value.trim().to_owned())
        })
        .unwrap_or_else(|| "unknown".into());
    let mut gpu = BTreeSet::new();
    if let Ok(entries) = fs::read_dir("/sys/class/drm") {
        for entry in entries.flatten().take(256) {
            let name = entry.file_name().to_string_lossy().into_owned();
            if name
                .strip_prefix("card")
                .is_some_and(|s| !s.is_empty() && s.bytes().all(|b| b.is_ascii_digit()))
            {
                let device = entry.path().join("device");
                let vendor = text(device.join("vendor"));
                let id = text(device.join("device"));
                if !vendor.is_empty() && !id.is_empty() {
                    gpu.insert(format!("{vendor}:{id}"));
                } else if let Ok(driver) = fs::read_link(device.join("driver")) {
                    if let Some(name) = driver.file_name() {
                        gpu.insert(name.to_string_lossy().into_owned());
                    }
                }
            }
        }
    }
    let timezone = fs::read_link("/etc/localtime")
        .ok()
        .and_then(|p| {
            p.to_string_lossy()
                .split("zoneinfo/")
                .nth(1)
                .map(str::to_owned)
        })
        .or_else(|| {
            let configured = text("/etc/timezone");
            if !configured.is_empty() {
                return Some(configured);
            }
            fs::read("/etc/localtime")
                .ok()
                .zip(fs::read("/usr/share/zoneinfo/UTC").ok())
                .filter(|(a, b)| a == b)
                .map(|_| "UTC".into())
        })
        .unwrap_or_else(|| "unknown".into());
    let locale = text("/etc/locale.conf")
        .lines()
        .find_map(|l| {
            l.strip_prefix("LANG=")
                .map(|v| v.trim_matches('"').to_owned())
        })
        .unwrap_or_else(|| "unknown".into());
    let os_version = format!(
        "{} {} {}",
        os.id.unwrap_or_default(),
        os.version_id.unwrap_or_default(),
        os.build_id.unwrap_or_default()
    );
    let current_profile = crate::model_runtime::production_provider_profile(
        crate::model_runtime::GatewayProfile::LlamaCppCpuV1,
    )
    .ok()
    .flatten()
    .map(|p| format!("{}; ctx=8192", p.manifest().logical_model()))
    .unwrap_or_else(|| "current packaged profile (unavailable)".into());
    Ok(SystemProfile {
        version: 1,
        hardware: Hardware {
            arch: std::env::consts::ARCH.into(),
            cpu_model,
            physical_cores,
            ram_bytes: ram.total_bytes,
            disk_total_bytes: disk.total_bytes,
            disk_free_bytes: disk.available_bytes,
            gpu: gpu.into_iter().collect(),
        },
        system: SystemFacts {
            os_version,
            desktop: "GNOME".into(),
            package_manager: "pacman".into(),
            timezone,
            locale,
            allowed_roots: crate::folder_tools::ROOT_NAMES
                .iter()
                .map(|r| format!("~/{r}"))
                .collect(),
        },
        recommended_threads: physical_cores.unwrap_or(1),
        recommended_profile: if ram.total_bytes < 8 * 1024 * 1024 * 1024 {
            "qwen3-1.7b:q4_k_m; ctx=4096".into()
        } else {
            current_profile
        },
    })
}
pub fn read(path: &Path) -> Result<SystemProfile, String> {
    let mut file = OpenOptions::new()
        .read(true)
        .custom_flags(libc::O_NOFOLLOW | libc::O_NONBLOCK)
        .open(path)
        .map_err(|e| e.to_string())?;
    let m = file.metadata().map_err(|e| e.to_string())?;
    if !m.is_file() || m.uid() != 0 || m.mode() & 0o022 != 0 || m.len() > 16384 {
        return Err("unsafe system profile".into());
    }
    let mut bytes = Vec::new();
    (&mut file)
        .take(16385)
        .read_to_end(&mut bytes)
        .map_err(|e| e.to_string())?;
    let value: SystemProfile = serde_json::from_slice(&bytes).map_err(|e| e.to_string())?;
    if value.version != 1 || value.recommended_threads == 0 || value.recommended_threads > 8192 {
        return Err("invalid system profile version/cores".into());
    }
    Ok(value)
}
pub fn refresh() -> Result<bool, String> {
    if nix::unistd::Uid::effective().as_raw() != 0 {
        return Err("root required".into());
    }
    let next = collect()?;
    let path = Path::new(PROFILE_PATH);
    if path.exists() && !read(path)?.needs_rewrite(&next) {
        return Ok(false);
    }
    let parent = path.parent().ok_or("missing parent")?;
    fs::create_dir_all(parent).map_err(|e| e.to_string())?;
    let m = fs::symlink_metadata(parent).map_err(|e| e.to_string())?;
    if !m.is_dir() || m.uid() != 0 || m.mode() & 0o022 != 0 {
        return Err("unsafe profile directory".into());
    }
    let temp = parent.join(format!(".system-profile.{}.tmp", std::process::id()));
    let result = (|| {
        let mut file = OpenOptions::new()
            .write(true)
            .create_new(true)
            .mode(0o644)
            .open(&temp)
            .map_err(|e| e.to_string())?;
        file.set_permissions(fs::Permissions::from_mode(0o644))
            .map_err(|e| e.to_string())?;
        file.write_all(&serde_json::to_vec_pretty(&next).map_err(|e| e.to_string())?)
            .map_err(|e| e.to_string())?;
        file.sync_all().map_err(|e| e.to_string())?;
        fs::rename(&temp, path).map_err(|e| e.to_string())?;
        fs::File::open(parent)
            .and_then(|f| f.sync_all())
            .map_err(|e| e.to_string())?;
        Ok(true)
    })();
    if result.is_err() {
        let _ = fs::remove_file(temp);
    }
    result
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn profile_parsing_and_rewrite_only_on_hardware_or_os_change() {
        let profile = SystemProfile {
            version: 1,
            hardware: Hardware {
                arch: "aarch64".into(),
                cpu_model: "test".into(),
                physical_cores: Some(4),
                ram_bytes: 12 << 30,
                disk_total_bytes: 100,
                disk_free_bytes: 50,
                gpu: vec![],
            },
            system: SystemFacts {
                os_version: "test 1".into(),
                desktop: "GNOME".into(),
                package_manager: "pacman".into(),
                timezone: "UTC".into(),
                locale: "en_US.UTF-8".into(),
                allowed_roots: vec!["~/Workspace".into()],
            },
            recommended_threads: 4,
            recommended_profile: "current packaged profile".into(),
        };
        let parsed: SystemProfile =
            serde_json::from_slice(&serde_json::to_vec(&profile).unwrap()).unwrap();
        assert_eq!(parsed, profile);
        let mut next = parsed.clone();
        next.hardware.disk_free_bytes = 12;
        next.system.locale = "other".into();
        assert!(!profile.needs_rewrite(&next));
        next.hardware.ram_bytes += 1;
        assert!(profile.needs_rewrite(&next));
        next = parsed.clone();
        next.system.os_version = "test 2".into();
        assert!(profile.needs_rewrite(&next));
        assert!(serde_json::from_str::<SystemProfile>("{}").is_err());
    }
}
