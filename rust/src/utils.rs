//! Shared utilities for the ocr-foundry Rust acceleration backend.
//!
//! Image helpers, border estimation, kernel normalisation, and text span splitting.

use numpy::ndarray::ArrayView2;
use rayon::prelude::*;

#[derive(Debug, Clone, PartialEq, Eq, Hash)]
pub enum Script {
    Khmer,
    English,
    Other,
}

pub struct TextSpan {
    pub text: String,
    pub script: Script,
}

/// Split text into contiguous script spans.
pub fn split_text_into_spans(text: &str) -> Vec<TextSpan> {
    if text.is_empty() {
        return vec![];
    }

    fn char_script(c: char) -> Script {
        let cp = c as u32;
        if (0x1780..=0x17FF).contains(&cp) || (0x19E0..=0x19FF).contains(&cp) {
            Script::Khmer
        } else if (0x41..=0x5A).contains(&cp)
            || (0x61..=0x7A).contains(&cp)
            || (0x30..=0x39).contains(&cp)
        {
            Script::English
        } else {
            Script::Other
        }
    }

    let mut spans: Vec<TextSpan> = Vec::new();
    let mut chars = text.chars();
    let first = chars.next().unwrap();
    let mut cur_script = char_script(first);
    let mut cur_buf = String::from(first);

    for ch in chars {
        let s = char_script(ch);
        if matches!(s, Script::Other) || s == cur_script {
            cur_buf.push(ch);
        } else {
            spans.push(TextSpan {
                text: cur_buf,
                script: cur_script,
            });
            cur_script = s;
            cur_buf = String::from(ch);
        }
    }
    spans.push(TextSpan {
        text: cur_buf,
        script: cur_script,
    });

    spans
}
// ── Background estimation ────────────────────────────────────────────────

/// Estimate the background colour from image border pixels (median of edges).
pub fn estimate_bg_gray(img: ArrayView2<'_, u8>) -> u8 {
    let h = img.nrows();
    let w = img.ncols();
    if h == 0 || w == 0 {
        return 255;
    }

    let mut samples: Vec<u8> = Vec::with_capacity((h + w) * 2);
    // Top and bottom rows
    for &pixel in img.row(0).iter() {
        samples.push(pixel);
    }
    for &pixel in img.row(h.saturating_sub(1)).iter() {
        samples.push(pixel);
    }
    // Left and right columns (excluding corners already sampled)
    for row in 1..h.saturating_sub(1) {
        samples.push(img[(row, 0)]);
        samples.push(img[(row, w.saturating_sub(1))]);
    }

    samples.sort_unstable();
    let mid = samples.len() / 2;
    if samples.len().is_multiple_of(2) {
        ((samples[mid - 1] as u16 + samples[mid] as u16) / 2) as u8
    } else {
        samples[mid]
    }
}

// ── Kernel normalisation ──────────────────────────────────────────────────

/// Normalise an odd kernel size to the nearest odd value >= `minimum`.
pub fn normalize_odd_kernel_limit(value: i32, minimum: i32) -> u32 {
    let limit = value.max(minimum) as u32;
    if limit.is_multiple_of(2) {
        limit + 1
    } else {
        limit
    }
}

// ── Clamp helpers ─────────────────────────────────────────────────────────

#[inline]
pub fn clamp_f32_to_u8(v: f32) -> u8 {
    if v <= 0.0 {
        0
    } else if v >= 255.0 {
        255
    } else {
        v as u8
    }
}

// ── Downscale helper ──────────────────────────────────────────────────────

/// Downscale an 8-bit grayscale image using box (area) filtering.
/// Returns a new buffer of `(new_h, new_w)`.
pub fn downscale_gray(img: &[u8], w: usize, h: usize, new_w: usize, new_h: usize) -> Vec<u8> {
    let mut out = vec![0u8; new_w * new_h];
    let x_ratio = w as f64 / new_w as f64;
    let y_ratio = h as f64 / new_h as f64;

    out.par_chunks_mut(new_w).enumerate().for_each(|(dy, row)| {
        let y_start = (dy as f64 * y_ratio) as usize;
        let y_end = ((dy + 1) as f64 * y_ratio).ceil() as usize;
        let y_end = y_end.min(h);

        for (dx, pixel) in row.iter_mut().enumerate() {
            let x_start = (dx as f64 * x_ratio) as usize;
            let x_end = ((dx + 1) as f64 * x_ratio).ceil() as usize;
            let x_end = x_end.min(w);

            let mut sum: u32 = 0;
            let mut count: u32 = 0;
            for py in y_start..y_end {
                for px in x_start..x_end {
                    sum += img[py * w + px] as u32;
                    count += 1;
                }
            }
            *pixel = sum.checked_div(count).unwrap_or(0) as u8;
        }
    });
    out
}
