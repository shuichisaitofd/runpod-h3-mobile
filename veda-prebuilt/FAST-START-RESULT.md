# 使い捨てPodの起動準備改善（2026-12-15 JST）

毎回Terminateする。Network Volumeを作らず、固定の保存費用を追加しない。GPU検証や新Pod起動は実施しない。

- 実装: https://github.com/shuichisaitofd/runpod-h3-mobile/pull/11
- イメージビルド: https://github.com/shuichisaitofd/runpod-h3-mobile/actions/runs/49489110792
- b3の次回起動先切り替え: https://github.com/shuichisaitofd/h3-studio-next/pull/4

Qwenを含む共通モデルは、もともと実行時に8分割の取得処理へ差し替えられていた。1接続との初期説明は誤り。今回追加したのは、共通モデルを同時に最大2ファイルへ制限する処理と、必須モデルの取得が終わってから追加LoRAを自動取得する順序制御。

AIO v4を含む33本の自動取得は継続する。Extreme Realismは手動取得。ユーザーが明示的に取得したLoRAは必須モデルの待機を飛ばす。

ローカル検証: 取得スケジューラー8件、既存Veda準備3件、b3 UI17件が成功。実際のGPUでの短縮量は未測定。

今回観測したコンテナ開始前の約7分36秒のイメージ取得・展開を、この変更でなくせるわけではない。全LoRA取得完了が従来より遅くなる可能性もあり、利用するLoRAが未取得の時はその完了も必要。

次回通常利用時に、Pod作成→コンテナ開始→Veda準備完了→必須モデル完了→利用するLoRA完了を分けて測る。新規の検証GPUは不要。古いc88418dイメージは削除・上書きせず、比較・戻し先として保持する。

ビルド成功・公開済み：
- イメージ: ghcr.io/shuichisaitofd/runpod-h3-mobile:h3-b3-fast-start-12194426cdda9d50742cdcb2d5f4a760971c944f
- digest: sha256:da6786c25408c8f83f6e62197dbd227e41cf5c9af4b5e9329291de4a45cb2607
- 圧縮サイズ: 約4.937GB
- b3 main: 4ce5a82d64fabd99d298d87ac04d1aa038db9853
- Pages公開処理: https://github.com/shuichisaitofd/h3-studio-next/actions/runs/49490033736
- mainへの反映後のUIテストも成功。現在のPodは変更せず、新規作成だけに適用。

最終確認：Pages公開成功。公開中のb3/runpod.jsとb3/index.htmlはHTTP200で新しいイメージ指定・キャッシュキーを確認。selector PR #4はMERGED。
