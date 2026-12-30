fn main() {
    let out = std::path::PathBuf::from(std::env::var_os("OUT_DIR").unwrap());
    let qemu = std::env::var_os("CARGO_FEATURE_QEMU").is_some();
    let mem: &[u8] = if qemu { include_bytes!("memory-qemu.x") } else { include_bytes!("memory-rp2040.x") };
    std::fs::write(out.join("memory.x"), mem).unwrap();
    println!("cargo:rustc-link-search={}", out.display());
    println!("cargo:rerun-if-changed=build.rs");
}
