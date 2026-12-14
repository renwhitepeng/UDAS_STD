fn main() {
    cc::Build::new()
        .file("../../reference/c/src/udas_codec.c")
        .include("../../reference/c/src")
        .warnings(true)
        .extra_warnings(true)
        .flag_if_supported("-std=c99")
        .compile("udas_reference_codec");

    println!("cargo:rerun-if-changed=../../reference/c/src/udas_codec.c");
    println!("cargo:rerun-if-changed=../../reference/c/src/udas_codec.h");
    tauri_build::build()
}
