fn main() {
    match blossom_core::system_profile::refresh() {
        Ok(changed) => println!(
            "System profile {}",
            if changed { "updated" } else { "unchanged" }
        ),
        Err(error) => {
            eprintln!("System profile: {error}");
            std::process::exit(1);
        }
    }
}
