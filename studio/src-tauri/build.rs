fn ensure_linux_context_icon() {
    let manifest_dir = std::path::PathBuf::from(std::env::var_os("CARGO_MANIFEST_DIR").expect("Cargo sets CARGO_MANIFEST_DIR"));
    let icon_path = manifest_dir.join("icons").join("icon.png");
    if icon_path.exists() {
        return;
    }
    std::fs::create_dir_all(manifest_dir.join("icons")).expect("create Tauri icon directory");
    // A tiny valid 32x32 RGBA PNG. Tauri's context generator expects icon.png
    // even when bundling is disabled; keep it generated to avoid binary assets.
    const PNG: &[u8] = &[
        0x89,0x50,0x4e,0x47,0x0d,0x0a,0x1a,0x0a,0x00,0x00,0x00,0x0d,0x49,0x48,0x44,0x52,
        0x00,0x00,0x00,0x20,0x00,0x00,0x00,0x20,0x08,0x06,0x00,0x00,0x00,0x73,0x7a,0x7a,
        0xf4,0x00,0x00,0x00,0x30,0x49,0x44,0x41,0x54,0x78,0x9c,0xed,0xce,0x21,0x01,0x00,
        0x00,0x08,0x03,0x30,0x52,0xd0,0x00,0x47,0xff,0x7a,0x10,0xe3,0x66,0x62,0x7e,0xd5,
        0xb3,0x97,0x54,0x02,0x02,0x02,0x02,0x02,0x02,0x02,0x02,0x02,0x02,0x02,0x02,0x02,
        0x02,0x02,0x02,0x02,0x02,0xe9,0xc0,0x03,0xb0,0x6a,0x98,0x4c,0xac,0x7c,0x9c,0xd3,
        0x00,0x00,0x00,0x00,0x49,0x45,0x4e,0x44,0xae,0x42,0x60,0x82
    ];
    std::fs::write(icon_path, PNG).expect("write generated Tauri context icon");
}

fn ensure_windows_resource_icon() {
    let manifest_dir = std::path::PathBuf::from(std::env::var_os("CARGO_MANIFEST_DIR").expect("Cargo sets CARGO_MANIFEST_DIR"));
    let icon_path = manifest_dir.join("icons").join("icon.ico");
    if icon_path.exists() {
        return;
    }
    std::fs::create_dir_all(manifest_dir.join("icons")).expect("create Tauri icon directory");

    // Generate a small, valid 32x32 32-bit ICO for Windows resource compilation.
    // The simple mark is intentionally generated at build time so the source
    // repository does not need to track a binary asset.
    let width = 32usize;
    let height = 32usize;
    let pixel_bytes = width * height * 4;
    let mask_stride = ((width + 31) / 32) * 4;
    let mask_bytes = mask_stride * height;
    let image_bytes = 40 + pixel_bytes + mask_bytes;
    let mut ico = Vec::with_capacity(22 + image_bytes);

    // ICONDIR
    ico.extend_from_slice(&0u16.to_le_bytes());
    ico.extend_from_slice(&1u16.to_le_bytes());
    ico.extend_from_slice(&1u16.to_le_bytes());

    // ICONDIRENTRY
    ico.push(width as u8);
    ico.push(height as u8);
    ico.push(0);
    ico.push(0);
    ico.extend_from_slice(&1u16.to_le_bytes());
    ico.extend_from_slice(&32u16.to_le_bytes());
    ico.extend_from_slice(&(image_bytes as u32).to_le_bytes());
    ico.extend_from_slice(&22u32.to_le_bytes());

    // BITMAPINFOHEADER: ICO DIB height includes XOR and AND masks.
    ico.extend_from_slice(&40u32.to_le_bytes());
    ico.extend_from_slice(&(width as i32).to_le_bytes());
    ico.extend_from_slice(&((height * 2) as i32).to_le_bytes());
    ico.extend_from_slice(&1u16.to_le_bytes());
    ico.extend_from_slice(&32u16.to_le_bytes());
    ico.extend_from_slice(&0u32.to_le_bytes());
    ico.extend_from_slice(&(pixel_bytes as u32).to_le_bytes());
    ico.extend_from_slice(&0i32.to_le_bytes());
    ico.extend_from_slice(&0i32.to_le_bytes());
    ico.extend_from_slice(&0u32.to_le_bytes());
    ico.extend_from_slice(&0u32.to_le_bytes());

    // Bottom-up BGRA pixels: dark background with a teal U-shaped mark.
    for y in (0..height).rev() {
        for x in 0..width {
            let border = x >= 6 && x <= 10 && y >= 6 && y <= 24
                || x >= 21 && x <= 25 && y >= 6 && y <= 24
                || y >= 20 && y <= 24 && x >= 6 && x <= 25;
            let (b, g, r) = if border { (176u8, 201u8, 69u8) } else { (44u8, 37u8, 22u8) };
            ico.extend_from_slice(&[b, g, r, 255]);
        }
    }
    // Opaque AND mask (all zero bits).
    ico.resize(ico.len() + mask_bytes, 0);
    std::fs::write(icon_path, ico).expect("write generated Tauri Windows icon");
}

fn main() {
    ensure_linux_context_icon();
    ensure_windows_resource_icon();

    cc::Build::new()
        .file("../../reference/c/src/udas_codec.c")
        .include("../../reference/c/src")
        .warnings(true)
        .extra_warnings(true)
        .flag_if_supported("-std=c99")
        .compile("udas_reference_codec");

    println!("cargo:rerun-if-changed=../../reference/c/src/udas_codec.c");
    println!("cargo:rerun-if-changed=../../reference/c/src/udas_codec.h");
    println!("cargo:rerun-if-changed=build.rs");
    tauri_build::build()
}
