keepsrt 0.1.0

切り出して結合した動画に合わせ、元の外部SRT字幕の時刻を変換します。

Python 3.9 以降を使います。ZIPを展開して、.py ファイルがあるフォルダでターミナルを開いてください。
Windowsで python が見つからない場合は py、macOS / Linuxでは python3 を使用します。
パッケージの追加インストールは不要です。元データのバックアップを保管してから実行してください。

1. サンプルで完成尺、字幕件数、先頭の字幕を確認します。

   python keepsrt.py examples/recording.srt examples/keep.csv

2. 結果を新しいファイルに保存します。

   python keepsrt.py examples/recording.srt examples/keep.csv -o edited.srt

3. edited.srt を字幕として動画プレーヤーに読み込みます。
   サンプルの正解例は examples/expected.srt です。

自分の素材では元のSRTと、残す区間のヘッダーなしCSVを指定します。列は「開始秒,終了秒,ラベル」です。
空の開始は0秒、空の終了はマーカーです。区間はCSVの順番につながります。
カットがキーフレームに丸められた動画では、実際に書き出した境界に合わせてください。
出力はUTF-8です。元のSRTがWindowsの日本語コードの場合は --encoding cp932 を指定します。
既存のファイル名を指定すると保存を中止します。

バージョンは --version で確認できます。使い方の詳細は --help を参照してください。
更新情報は配布元のGitHubリポジトリのReleasesで確認できます。利用条件と無保証の条項は同梱のLICENSEに記載しています。
