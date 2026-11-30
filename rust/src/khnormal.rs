// Copyright (c) 2021-2024, SIL Global.
// Licensed under MIT license: https://opensource.org/licenses/MIT

use std::borrow::Cow;
use std::sync::LazyLock;

use pyo3::prelude::*;
use pyo3::types::{PyString, PyStringMethods};
use regex::Regex;

#[derive(Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
enum Category {
    Other,
    Base,
    Robat,
    Coeng,
    Shifter,
    Zwnj,
    VowelPre,
    VowelBelow,
    VowelAbove,
    VowelPost,
    Modifier,
    FinalModifier,
    FinalCoeng,
}

fn category(c: char) -> Category {
    match c {
        '\u{1780}'..='\u{17a2}' | '\u{17a5}'..='\u{17b3}' => Category::Base,
        '\u{17cc}' => Category::Robat,
        '\u{17d2}' => Category::Coeng,
        '\u{17c9}'..='\u{17ca}' => Category::Shifter,
        '\u{200c}' => Category::Zwnj,
        '\u{17be}'..='\u{17c5}' => Category::VowelPre,
        '\u{17bb}'..='\u{17bd}' => Category::VowelBelow,
        '\u{17b7}'..='\u{17ba}' => Category::VowelAbove,
        '\u{17b6}' => Category::VowelPost,
        '\u{17c6}' | '\u{17cb}' | '\u{17cd}'..='\u{17d1}' | '\u{17d3}' | '\u{17dd}' => {
            Category::Modifier
        }
        '\u{17c7}'..='\u{17c8}' => Category::FinalModifier,
        '\u{200d}' => Category::FinalCoeng,
        _ => Category::Other,
    }
}

const COENG: char = '\u{17d2}';
const ZWJ: char = '\u{200d}';

static MARK_FINAL_COENG: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"([\u17B6-\u17C5]\u17D2)").unwrap());
static EXTRA_COENG_MARKS: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"(\u200D?\u17D2)[\u17D2\u200C\u200D]+").unwrap());
static COMPOUND_VOWEL_II: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"\u17C1([\u17BB-\u17BD]?)\u17B8").unwrap());
static COMPOUND_VOWEL_AA: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"\u17C1([\u17BB-\u17BD]?)\u17B6").unwrap());
static COENG_RO_ORDER: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"(\u17D2\u179A)(\u17D2[\u1780-\u17B3])").unwrap());

const BASE: &str = r"[\u1780-\u17A2\u17A5-\u17B3\u25CC]";
const NON_RO: &str = r"[\u1780-\u1799\u179B-\u17A2\u17A5-\u17B3]";
const NON_BA: &str = r"[\u1780-\u1793\u1795-\u17A2\u17A5-\u17B3]";
const SERIES_1: &str =
    r"[\u1780-\u1783\u1785-\u1788\u178A-\u178D\u178F-\u1792\u1795-\u1797\u179E-\u17A0\u17A2]";
const SERIES_2: &str = r"[\u1784\u1780\u178E\u1793\u1794\u1798-\u179D\u17A1\u17A3-\u17B3]";
const ABOVE_OR_SAMYOK: &str = r"[\u17B7-\u17BA\u17BE\u17BF\u17DD]|\u17B6\u17C6|\u17D0";

// The Python lookahead is consumed and reinserted. Its first character is
// always a vowel or modifier, so the suffix cannot start another match.
static STRONG_SHIFTER: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(&format!(
        r"(?x)((?:
              {SERIES_1}\u17CC?(?:\u17D2{NON_BA}(?:\u17D2{NON_BA})?)?
            | {NON_BA}\u17CC?(?:\u17D2{SERIES_1}(?:\u17D2{NON_BA})?|\u17D2{NON_BA}\u17D2{SERIES_1})
        )[\u17C1-\u17C5]?)\u17BB({ABOVE_OR_SAMYOK})"
    ))
    .unwrap()
});
static WEAK_SHIFTER: LazyLock<Regex> = LazyLock::new(|| {
    let coeng = format!(r"(?:(?:\u17D2{NON_RO})?\u17D2{BASE})");
    Regex::new(&format!(
        r"(?x)((?:
              {SERIES_2}\u17CC?(?:\u17D2{SERIES_2}(?:\u17D2{SERIES_2})?)?
            | \u1794\u17CC?(?:{coeng}(?:{coeng})?)?
            | {BASE}\u17CC?(?:\u17D2{NON_RO}\u17D2\u1794|\u17D2\u1794(?:\u17D2{BASE}))
        )[\u17C1-\u17C5]?)\u17BB({ABOVE_OR_SAMYOK})"
    ))
    .unwrap()
});

fn replace_pattern(text: &mut String, pattern: &Regex, replacement: &str) {
    if let Cow::Owned(new) = pattern.replace_all(text, replacement) {
        *text = new;
    }
}

fn normalize_syllable(text: &mut String, fold_coeng_da: bool) {
    if text.contains(COENG) {
        replace_pattern(text, &EXTRA_COENG_MARKS, "$1");
    }
    if text.contains("\u{17be}\u{17b6}") {
        *text = text.replace("\u{17be}\u{17b6}", "\u{17c4}\u{17b8}");
    }
    if text.contains('\u{17c1}') {
        replace_pattern(text, &COMPOUND_VOWEL_II, "\u{17be}$1");
        replace_pattern(text, &COMPOUND_VOWEL_AA, "\u{17c4}$1");
    }
    if text.contains('\u{17bb}') {
        if text.contains("\u{17be}\u{17bb}") {
            *text = text.replace("\u{17be}\u{17bb}", "\u{17bb}\u{17be}");
        }
        replace_pattern(text, &STRONG_SHIFTER, "$1\u{17ca}$2");
        replace_pattern(text, &WEAK_SHIFTER, "$1\u{17c9}$2");
    }
    if text.contains("\u{17d2}\u{179a}") {
        replace_pattern(text, &COENG_RO_ORDER, "$2$1");
    }
    if fold_coeng_da && text.contains("\u{17d2}\u{178a}") {
        *text = text.replace("\u{17d2}\u{178a}", "\u{17d2}\u{178f}");
    }
}

fn normalize_khmer<'a>(text: &'a str, lang: &str, fold_coeng_da: bool) -> Cow<'a, str> {
    let text = if lang == "xhm" {
        MARK_FINAL_COENG.replace_all(text, "\u{200d}$1")
    } else {
        Cow::Borrowed(text)
    };
    if !text.chars().any(|c| category(c) == Category::Base) {
        return text;
    }
    let fold_coeng_da = fold_coeng_da && lang == "km";

    let mut chars = Vec::new();
    let mut previous = ('\0', Category::Other);
    for c in text.chars() {
        let mut kind = category(c);
        if matches!(previous.0, ZWJ | COENG) && matches!(kind, Category::Base | Category::Coeng) {
            kind = previous.1;
        }
        previous = (c, kind);
        chars.push(previous);
    }

    let mut normalized = String::with_capacity(text.len());
    let mut syllable = String::new();
    let mut start = 0;
    while start < chars.len() {
        let (c, kind) = chars[start];
        let mut end = start + 1;
        if kind == Category::Base {
            while end < chars.len() && chars[end].1 > Category::Base {
                end += 1;
            }
        }
        if end == start + 1 {
            normalized.push(c);
        } else {
            let marks = &mut chars[start + 1..end];
            marks.sort_by_key(|&(_, kind)| kind);
            syllable.clear();
            syllable.push(c);
            syllable.extend(marks.iter().map(|&(char, _)| char));
            normalize_syllable(&mut syllable, fold_coeng_da);
            normalized.push_str(&syllable);
        }
        start = end;
    }
    Cow::Owned(normalized)
}

#[pyfunction]
pub(crate) fn normalize_khmer_rust<'py>(
    text: &Bound<'py, PyString>,
    lang: &str,
    fold_coeng_da: bool,
) -> PyResult<Bound<'py, PyString>> {
    match normalize_khmer(text.to_str()?, lang, fold_coeng_da) {
        Cow::Borrowed(_) => Ok(text.clone()),
        Cow::Owned(normalized) => Ok(PyString::new(text.py(), &normalized)),
    }
}
