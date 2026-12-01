# keepsrt

Retime an external SRT file to match the clips you kept in LosslessCut.

配信アーカイブの待機画面や休憩を切ったあとで、元の字幕を使いたいときのCLIです。元動画のSRTと保持区間のCSVを読むと、編集後の字幕を作れます。動画ファイルやFFmpegは不要です。

## 30秒で試す

以下はソースのルート、または配布ZIPを展開したフォルダで実行します。最初のコマンドで完成尺、字幕件数、先頭3件を確認できます。

```sh
python keepsrt.py examples/recording.srt examples/keep.csv
python keepsrt.py examples/recording.srt examples/keep.csv -o edited.srt
```

サンプルは元動画の `0–3` 秒と `7–11` 秒をつないだ7秒の動画を想定しています。

| 元の時刻 | 字幕の内容 | 編集後の時刻 |
| --- | --- | --- |
| 0.5–1.5秒 | 配信を始めます。 | 0.5–1.5秒 |
| 2–8秒 | 音声を確認しています。 | 2–3秒、3–4秒の2件 |
| 4–5.5秒 | 休憩中 | カット区間内のため0件 |
| 9–10.5秒 | それでは本編へ。 | 5–6.5秒 |

出力を同梱の正解例と見比べられます。[完成例](examples/expected.srt)

## 自分の動画で使う

1. LosslessCut から、最終的に**残す区間**を秒数形式の CSV で書き出します。各行の先頭2列は元動画上の開始秒・終了秒です。手書きの CSV も使用できます。
2. 結合後に並ぶ順番で行を並べます。区間を反復する編集では、同じ行をもう一度指定します。
3. 元動画の SRT を指定し、プレビューの完成尺を編集後の動画と照合します。`-o` に新しいファイル名を指定すると UTF-8 の SRT を保存します。

```csv
,3,Opening
4,,Break marker
7,11,"Demo, part two"
```

- CSV はヘッダーなし、UTF-8（BOM 可）、カンマ区切りです。空の開始は0秒、空の終了はマーカーとして扱います。ラベルと追加列は時刻に影響しません。[LosslessCut の CSV 仕様](https://github.com/mifi/lossless-cut/blob/master/docs/index.md#csv-files)
- SRT は UTF-8（BOM 可）が既定です。`--encoding cp932` または `--encoding utf-16` を指定できます。複数行の字幕、装飾タグ、時刻行の位置指定を維持し、字幕番号は振り直します。
- 各保持区間は開始を含み、終了を含みません。字幕が複数の区間にまたがる場合は区間ごとに出力します。時間は十進秒を正確に足し上げ、SRTへの変換時にだけミリ秒へ四捨五入します。丸めて長さが0になる断片は省きます。
- キーフレームへの丸めなどで実際のカット位置がずれる場合があります。字幕を正確に合わせるには、実際に書き出した区間の境界を CSV に指定してください。倍速やトランジションを含む編集は対象外です。[LosslessCut のカット精度](https://github.com/mifi/lossless-cut/blob/master/docs/features.md)
- 出力は新規ファイル限定です。終了コードは成功が `0`、ファイル・データエラーが `1`、引数エラーが `2` です。

## English quick reference

Run the two commands above to preview and save. Supply a headerless UTF-8 CSV of **kept** intervals in playback order, using decimal seconds. A blank start means zero. A blank end marks a point and contributes no time. Each intersection of a subtitle and a kept interval becomes one output cue. Use the actual cut boundaries for keyframe-snapped exports. Existing files are protected.

## 実行環境と開発

Python 3.9 以降。Windows で `python` が見つからない場合は `py`、macOS / Linux では `python3` を使用してください。ZIP 版は展開先でそのまま動きます。ソース版をコマンドとして使う場合は、仮想環境を有効にして `python -m pip install .` を実行します。

```sh
python -m unittest discover -s tests -v
python tools/build_release.py
```

`dist/` にサンプル付きの配布 ZIP と SHA-256 が生成されます。ライセンスおよび無保証の条件は [MIT License](LICENSE) に記載しています。
