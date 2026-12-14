use std::{fs, path::Path};

fn write_default_icon() {
    let icon_path = Path::new("icons/icon.ico");
    if icon_path.exists() {
        return;
    }

    let mut icon = Vec::with_capacity(22 + 40 + (32 * 32 * 4) + (32 * 4));
    icon.extend_from_slice(&[0, 0, 1, 0, 1, 0]);
    icon.extend_from_slice(&[32, 32, 0, 0, 1, 0, 32, 0]);
    let image_size = 40u32 + (32 * 32 * 4) + (32 * 4);
    icon.extend_from_slice(&image_size.to_le_bytes());
    icon.extend_from_slice(&22u32.to_le_bytes());

    icon.extend_from_slice(&40u32.to_le_bytes());
    icon.extend_from_slice(&32i32.to_le_bytes());
    icon.extend_from_slice(&64i32.to_le_bytes());
    icon.extend_from_slice(&1u16.to_le_bytes());
    icon.extend_from_slice(&32u16.to_le_bytes());
    icon.extend_from_slice(&0u32.to_le_bytes());
    icon.extend_from_slice(&(32u32 * 32 * 4).to_le_bytes());
    icon.extend_from_slice(&[0u8; 16]);

    let glyph = [
        [0, 1, 1, 1, 0],
        [1, 0, 0, 0, 0],
        [1, 0, 0, 0, 0],
        [0, 1, 1, 1, 0],
        [0, 0, 0, 0, 1],
        [0, 0, 0, 0, 1],
        [0, 1, 1, 1, 0],
    ];
    for y in (0usize..32).rev() {
        for x in 0usize..32 {
            let gx = x.saturating_sub(8) / 3;
            let gy = y.saturating_sub(5) / 3;
            let white = x >= 8 && x < 23 && y >= 5 && y < 26
                && gy < 7 && gx < 5 && glyph[gy][gx] == 1;
            let (b, g, r) = if white { (255, 255, 255) } else { (155, 75, 36) };
            icon.extend_from_slice(&[b, g, r, 255]);
        }
    }
    icon.extend_from_slice(&[0u8; 32 * 4]);

    fs::create_dir_all("icons").expect("could not create icon directory");
    fs::write(icon_path, icon).expect("could not generate the default SFI Windows icon");
}

fn main() {
    write_default_icon();
    println!("cargo:rerun-if-changed=build.rs");
    tauri_build::build()
}
