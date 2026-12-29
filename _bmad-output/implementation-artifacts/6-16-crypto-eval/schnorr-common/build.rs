fn main() {
    let out = std::path::PathBuf::from(std::env::var_os("OUT_DIR").unwrap());
    let bench = std::env::var_os("CARGO_FEATURE_BENCH").is_some();
    let mem: &[u8] = if bench { include_bytes!("memory_qemu.x") } else { include_bytes!("memory_rp2040.x") };
    std::fs::write(out.join("memory.x"), mem).unwrap();
    println!("cargo:rustc-link-search={}", out.display());
    println!("cargo:rerun-if-changed=../common/memory_qemu.x");
    println!("cargo:rerun-if-changed=../common/memory_rp2040.x");
}
