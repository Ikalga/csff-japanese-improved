#!/usr/bin/env python3
"""
表記揺れを統一するツール。

Usage:
    python tools/unify_translations.py [--untranslated-only] <csv_file>

Arguments:
    csv_file : 対象の翻訳 CSV ファイル (例: Jp.csv)

Options:
    --untranslated-only : 未訳キーを含むグループだけを表示し、
                          入力した訳を標準で未訳キーだけに適用する。

動作:
    英語訳が同じで日本語訳が異なるキーのグループを順に表示し、
    統一する訳語を選択または入力すると翻訳ファイルを上書き更新する。
    Enter のみでスキップ、Ctrl+C で中断できる。

入力形式:
    2        : 2番の訳を適用
    高い     : 入力した訳を適用
    u2       : 2番の訳を未訳キーだけに適用
    u 高い   : 入力した訳を未訳キーだけに適用
    a2       : 2番の訳を全キーに適用
    a 高い   : 入力した訳を全キーに適用
    接頭辞なしの場合の適用範囲は、通常は全キー、--untranslated-only 指定時は未訳キーのみ。
"""

import argparse
import csv
import re
import sys
from collections import defaultdict

from utils import read_csv

# 適用範囲を指定する接頭辞。"u2" / "u 高い" / "a2" / "a 高い" の形式を受け付ける。
_SCOPE_PATTERN = re.compile(r"^([ua])(?:(\d+)|\s+(.+))$")


def find_inconsistencies(entries: dict) -> list[tuple[str, dict]]:
    """
    英語訳が同じで日本語訳が異なるグループを返す。
    Returns:
        [(english, {japanese: [key, ...]}), ...]  日本語訳の種類が多い順
    """
    by_english: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    for key, (english, japanese) in entries.items():
        by_english[english][japanese].append(key)

    result = [
        (english, dict(jp_map))
        for english, jp_map in by_english.items()
        if len(jp_map) > 1
    ]
    # 日本語訳の種類が多い順に並べる
    result.sort(key=lambda x: len(x[1]), reverse=True)
    return result


def parse_input(
    raw: str, options: list[str], default_untranslated_only: bool
) -> tuple[str, bool] | None:
    """
    入力文字列を解釈し、(訳語, 未訳キーのみに適用するか) を返す。
    スキップすべき入力 (空・範囲外の番号など) の場合は None を返す。

    Args:
        raw: strip 済みの入力文字列
        options: 選択肢の日本語訳リスト (表示順)
        default_untranslated_only: 接頭辞がない場合の適用範囲
    """
    if not raw:
        return None

    untranslated_only = default_untranslated_only
    number: str | None = None
    text: str | None = None

    m = _SCOPE_PATTERN.match(raw)
    if m:
        untranslated_only = m.group(1) == "u"
        number, text = m.group(2), m.group(3)
    elif raw in ("u", "a"):
        print("  [WARN] 接頭辞の後に番号または訳を指定してください。スキップします。")
        return None
    elif raw.isdigit():
        number = raw
    else:
        text = raw

    if number is not None:
        n = int(number)
        if not 1 <= n <= len(options):
            print(f"  [WARN] 1〜{len(options)} の番号を入力してください。スキップします。")
            return None
        return options[n - 1], untranslated_only

    return text.strip(), untranslated_only


def prompt_choice(
    english: str,
    jp_map: dict[str, list],
    index: int,
    total: int,
    default_untranslated_only: bool = False,
) -> tuple[str, bool] | None:
    """
    ユーザーに訳語を選択または入力させ、(訳語, 未訳キーのみに適用するか) を返す。
    スキップの場合は None を返す。
    """
    print(f"\n[{index}/{total}] 英語: {english!r}")
    options = list(jp_map.items())
    for i, (jp, keys) in enumerate(options, 1):
        label = repr(jp) if jp else '""  (未訳)'
        print(f"  {i}. {label}")
        for key in keys:
            print(f"       - {key}")

    print()
    if default_untranslated_only:
        print("番号を選択 / 新たな訳を直接入力 (未訳キーのみに適用) / Enter でスキップ")
        print("  全キーに適用する場合は先頭に a を付ける (例: a2 / a 高い)")
    else:
        print("番号を選択 / 新たな訳を直接入力 / Enter でスキップ")
        print("  未訳キーのみに適用する場合は先頭に u を付ける (例: u2 / u 高い)")
    try:
        raw = input("> ").strip()
    except EOFError:
        return None

    return parse_input(raw, [jp for jp, _ in options], default_untranslated_only)


def apply_choice(
    entries: dict, jp_map: dict[str, list], chosen: str, untranslated_only: bool
) -> int:
    """
    グループ内のキーを chosen で書き換え、実際に値が変わったキー数を返す。
    untranslated_only が True の場合は未訳 (空文字) のキーだけを書き換える。
    """
    changed = 0
    for jp, keys in jp_map.items():
        if untranslated_only and jp != "":
            continue
        if jp == chosen:
            continue
        for key in keys:
            en, _ = entries[key]
            entries[key] = (en, chosen)
            changed += 1
    return changed


def write_csv(filepath: str, entries: dict, order: list) -> None:
    with open(filepath, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        for key in order:
            english, japanese = entries[key]
            writer.writerow([key, english, japanese])


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="表記揺れを統一するツール",
        epilog=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("csv_file", help="対象の翻訳 CSV ファイル (例: Jp.csv)")
    parser.add_argument(
        "--untranslated-only",
        action="store_true",
        help="未訳キーを含むグループだけを表示し、標準で未訳キーだけに適用する",
    )
    return parser.parse_args(argv)


def main():
    args = parse_args(sys.argv[1:])
    filepath = args.csv_file
    untranslated_mode = args.untranslated_only

    entries, order = read_csv(filepath)
    inconsistencies = find_inconsistencies(entries)
    if untranslated_mode:
        inconsistencies = [
            (english, jp_map) for english, jp_map in inconsistencies if "" in jp_map
        ]

    if not inconsistencies:
        if untranslated_mode:
            print("未訳を含む表記揺れは見つかりませんでした。")
        else:
            print("表記揺れは見つかりませんでした。")
        return

    total = len(inconsistencies)
    if untranslated_mode:
        print(f"未訳を含む表記揺れが {total} 件見つかりました。")
    else:
        print(f"表記揺れが {total} 件見つかりました。")

    updated = 0
    try:
        for i, (english, jp_map) in enumerate(inconsistencies, 1):
            result = prompt_choice(english, jp_map, i, total, untranslated_mode)
            if result is None:
                continue
            chosen, untranslated_only = result

            if untranslated_only and "" not in jp_map:
                print("  [WARN] このグループに未訳キーはありません。スキップします。")
                continue
            if untranslated_only and chosen == "":
                print("  [WARN] 未訳キーに未訳を適用しても変化しません。スキップします。")
                continue

            if apply_choice(entries, jp_map, chosen, untranslated_only) > 0:
                updated += 1
    except KeyboardInterrupt:
        print("\n\n中断しました。")

    if updated > 0:
        write_csv(filepath, entries, order)
        print(f"\n{updated} 件を更新し、{filepath} を保存しました。")
    else:
        print("\n変更はありませんでした。")


if __name__ == "__main__":
    main()
