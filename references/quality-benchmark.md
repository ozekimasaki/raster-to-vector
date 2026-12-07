# 品質ベンチマーク（固定4画像）

`mosaic-draft` の品質を同一条件で比較するための固定入力。**画像はリポジトリに含めない**。以下は入力の身元（寸法・ハッシュ）と再現コマンドだけを記録し、各環境で用意したローカルコピーを使う。

測定器は `r2v-check`（`scripts/r2v-check` / `python -m r2v_check.cli`）と、同じ `compare()` を 0.75 倍で回すローカルハーネス。数値の意味は r2v-check の report を正とする。

## 入力

| 名前 | 由来 | 寸法 / モード | バイト | SHA-256 |
|---|---|---|---|---|
| `astronaut-256` | リポジトリ `examples/inputs/astronaut-256.png`（NASA / scikit-image, public domain） | 256×256 RGB PNG | 115183（blob） | `daf43f9d7b22de47d5ba2779ff8d2d0387cd0723f5148575557a9428bdf8cd92` |
| `glider` | リポジトリ `_assets/glider-clipart.comparison.webp`（3072×3072 RGB WEBP）の左上 1024×1024 セル＝original | 1024×1024 RGBA PNG | 263527 | `f5453e8d8f1ae191b025dfdd69a4a427dc41331f972486d525700a5227e528a7` |
| `maid-chibi-drill-black` | 利用者提供 `メイドちびキャラ_ドリル武器_黒背景.png` | 1254×1254 RGB PNG（アルファ無し、ICC 無し） | 1548033 | `0ec9e60b463f566ee22c40b4f8d967fc9e37307ab0c8cb3fcbff3d28a8b4bd7c` |
| `forest-maid-green-eyes` | 利用者提供 `森のメイド少女_緑瞳.jpg` | 400×400 RGB JPEG（progressive, sRGB ICC） | 38677 | `098fd42568f1c8f3f46e3b8ab20620d0240d62e4112f97feac25941b6ec26883` |

前処理の注意:

- `astronaut-256` は実行前に RGBA PNG へ再保存している（画素は全体で同一、アルファは全域 255）。ステージ版のバイト列は PIL のエンコーダに依存するため、上の表は**リポジトリ blob** のハッシュを示す。
- `glider` は比較パネルから元画像セルを切り出した派生入力。切り出し:

```python
from PIL import Image
im = Image.open('_assets/glider-clipart.comparison.webp')   # 3072x3072
im.crop((0, 0, 1024, 1024)).convert('RGBA').save('glider-original.png')
```

## 生成

```sh
# 変更前（基準）
git worktree add ../wt-base b4d34c6
cd ../wt-base
python scripts/r2v.py mosaic-draft "$IMG" --out out/before --colors 22 --mode polygon

# 変更後（fix/quality-parts 以降。--merge-colors 2 が既定）
cd ../wt
python scripts/r2v.py mosaic-draft "$IMG" --out out/after --colors 22 --mode polygon
```

`--merge-colors 0` は色統合だけを無効にする（統合関数を恒等に差し替えたビルドと `candidate.svg` がバイト同一であることを `tests/test_helpers.py::MergeToggleContract` で固定）。パレット配分の変更後は、b4d34c6 との SVG バイト同一は成り立たない（色が変わるため）。他オプションは既定（`--merge-colors 2 --tolerance 0.5 --despeckle 0`）。

## 検査

```sh
# 4/255 は --max-diff 0.0156862745
mkdir -p out/after/check
PYTHONPATH=scripts python -m r2v_check.cli out/after/candidate.svg --against "$IMG" \
  --renderer chromium --max-diff 0.0156862745 --report out/after/check/r2v-check.json
# pipx/pip で入っている場合は r2v-check ... で同じ
```

0.75 倍は、ソースを LANCZOS で縮小し、SVG を `--scale 0.75` で描画して同じ `compare()` に掛ける（r2v-check 本体は 1.0 固定）。寸法一致が前提。

時間とピークメモリは `/usr/bin/time -l` の `real` と `peak memory footprint`（最大 RSS, バイト）。各3回の中央値。

## 記録済みの測定（b4d34c6 と fix/quality-parts）

構造（`candidate.svg` から直接計数）:

| 入力 | 版 | bytes | paths | subpaths | vertices | 4近傍ラベル成分 | 1px 成分 | 孤立画素率 | 階段/100頂点 |
|---|---|---|---|---|---|---|---|---|---|
| astronaut | before | 451257 | 22 | 5688 | 61489 | 7555 | 4531 | 0.1049 | 23.39 |
| astronaut | after | 422334 | 20 | 5264 | 57802 | 6956 | 4173 | 0.0968 | 23.69 |
| glider | before | 1027279 | 22 | 11914 | 126950 | 15616 | 9910 | 0.0136 | 23.77 |
| glider | after | 780901 | 16 | 9069 | 96487 | 12028 | 8113 | 0.0109 | 26.15 |
| forest | before | 1337675 | 22 | 17585 | 173726 | 23373 | 15477 | 0.1266 | 22.11 |
| forest | after | 1337675 | 22 | 17585 | 173726 | 23373 | 15477 | 0.1266 | 22.11 |
| maid | before | 11998071 | 22 | 125276 | 1437931 | 170945 | 83939 | 0.0819 | 22.87 |
| maid | after | 3770340 | 13 | 42663 | 453407 | 59011 | 41433 | 0.0306 | 26.40 |

- 面積 1px² 未満の輪郭（ゴミパス）は全実行で 0。最小輪郭面積は 1px²（格子由来）。
- ヘアライン（描画後、原画像アルファ 255 の画素でレンダ alpha < 250）: astronaut 2049→2029、glider 2731→1653、forest 3917→3917、maid 54787→11135。アルファ欠損 px²: 374.6→370.8 / 499.3→303.0 / 717.1→717.1 / 10078.7→2030.3。

画素（`compare()`、プレマルチプライド）:

| 入力 | 倍率 | 版 | MAE | max | 4/255 以内率 | alpha deficit |
|---|---|---|---|---|---|---|
| astronaut | 1.0 | before | 0.03235 | 0.3556 | 0.243 | 0.251 |
| astronaut | 1.0 | after | 0.03238 | 0.3556 | 0.244 | 0.251 |
| astronaut | 0.75 | before | 0.06532 | 0.4165 | 0.184 | 0.314 |
| astronaut | 0.75 | after | 0.06532 | 0.4165 | 0.204 | 0.314 |
| glider | 1.0 | before | 0.00621 | 0.3019 | 0.899 | 0.251 |
| glider | 1.0 | after | 0.00630 | 0.3019 | 0.897 | 0.251 |
| glider | 0.75 | before | 0.01446 | 0.3987 | 0.870 | 0.318 |
| glider | 0.75 | after | 0.01236 | 0.3987 | 0.880 | 0.318 |
| forest | 1.0 | before | 0.03174 | 0.3492 | 0.195 | 0.255 |
| forest | 1.0 | after | 0.03174 | 0.3492 | 0.195 | 0.255 |
| forest | 0.75 | before | 0.07827 | 0.4321 | 0.130 | 0.322 |
| forest | 0.75 | after | 0.07827 | 0.4321 | 0.130 | 0.322 |
| maid | 1.0 | before | 0.01474 | 0.5843 | 0.803 | 0.255 |
| maid | 1.0 | after | 0.01475 | 0.5843 | 0.830 | 0.255 |
| maid | 0.75 | before | 0.03570 | 0.5765 | 0.394 | 0.325 |
| maid | 0.75 | after | 0.02407 | 0.5765 | 0.753 | 0.325 |

時間・メモリ（3回中央値）:

| 入力 | before | after |
|---|---|---|
| astronaut | 0.70 s / 99.7 MB | 0.68 s / 94.7 MB |
| glider | 2.28 s / 207.7 MB | 2.19 s / 180.6 MB |
| forest | 1.88 s / 235.3 MB | 1.90 s / 235.0 MB |
| maid | 16.15 s / 1678 MB | 5.97 s / 565 MB |

## r2v-check の判定

`--max-diff 0.0156862745`（4/255）は max 指標に対する全画素ゲートである。4画像とも全条件で不合格（max 0.30–0.58、alpha deficit ≧ 0.25）。これは抗アリasing の縁で max が必ず超えるため、この入力群では達成不能な水準であり、pass 数は before 0/4 → after 0/4 のまま。maid の変更前 SVG は 12.0 MB で r2v-check の 10 MB 上限により検査自体が拒否された（`svg_rejected`）。forest は統合対象が無く、出力は変更前と同一。

`silhouette_iou` は原画像が全画素不透明のため常に 1.0 で、情報を持たない。

## パレット配分の修正（maid の色欠落、fix/quality-parts）

原因（実測）:

- maid の高彩度サンプルは 224,646（stride 7、全サンプルの 26.49%）。色相 12 分割では茶（0–30°）52,564、黄 1,284、teal 2,729、青 2,891。
- 旧配分（`propose` の高彩度分岐、`n_vivid = max(4, min(colors-4, ceil(colors*0.35)))` = 22 色なら 8）は 8 枠すべてを median-cut に渡していた。22 色のうち高彩度 8 枠は `[147,160,149]`（彩度 13）ほか灰・茶 6 色（彩度 53–55）で埋まり、青・黄・teal は最寄り色まで最大チャンネル差 102.1 / 167.8 / 90.8 で灰色へ吸収された。
- 関数は `scripts/r2v_check/images.py` の `propose`（旧 161–177 行付近の分岐）。

修正:

- `_vivid_hue_floor(pixels, max_slots)`: 彩度 48 以上の画素を色相 12 ビンへ分け、画素数×平均彩度で家族を順位付け、上位 `n_vivid//2` 家族の RGB 中央値を 1 枠ずつ確保。残り枠は従来どおり median-cut。`quantizer='stratified_saturation_hue_floor'`、`palette_reserved_hues` に確保数を記録。
- maid は 4 枠確保。青 `[89,149,203]`（原色との最大チャンネル差 0）、黄 `[243,185,26]`（4.5）、teal `[42,112,102]`（0）が残り、ラベル被覆は青 20,052 / 黄 8,281 / teal 19,748 画素。
- 回帰テスト `tests/test_helpers.py::PaletteAllocation`（彩度の高い茶色の塊＋灰＋3 アクセント）。旧配分の最大チャンネル差は 113 / 123 / 66、新配分は 0 / 0 / 0。
- `tests/test_helpers.py::MergeToggleContract`: `--merge-colors 0` は統合関数を恒等に差し替えたビルドと SVG バイト同一、`2` では同一入力の近色 2 ラベルが 1 面へ統合される。

構造（6b9f2f2 → この修正、`candidate.svg` から直接計数）:

| 入力 | paths | subpaths | vertices | 1px 成分 | ≤4px 成分 | bytes |
|---|---|---|---|---|---|---|
| maid | 13 → 14 | 42663 → 37772 | 453407 → 407455 | 41433 → 37493 | 54524 → 48596 | 3770340 → 3401331 |
| forest | 22 → 22 | 17585 → 18880 | 173726 → 181561 | 15477 → 16437 | 21035 → 22416 | 1337675 → 1399375 |
| astronaut | 20 → 20 | 5264 → 5392 | 57802 → 57027 | 4173 → 4349 | 5905 → 6094 | 422334 → 416486 |
| glider | 16 → 17 | 9069 → 9195 | 96487 → 97977 | 8113 → 8157 | 11094 → 11198 | 780901 → 793023 |

- 面積 1px² 未満の輪郭（ゴミパス）は全実行で 0（最小は格子由来の 1px²）。

画素（`harness/check_image.py`）:

- 内側指標: 原画像と描画の両方で alpha == 255 の画素を solid とし、3×3 十字の 1 回侵食（画像外は非 solid）。このマスク上で、プレマルチプライド RGBA の各画素最大偏差が 4/255 以下である率、RGB MAE、アルファ IoU を計算する。IoU はマスクが両方 solid な領域なので実質 1.0 で情報を持たない。
- 「4/255 率（全体）」は従来の全画素指標。max 4/255 ゲート（`r2v-check --max-diff 0.0156862745`）は残したまま併記する。

| 入力 | 倍率 | 版 | 4/255 率（全体） | 内側一致率 | 内側 MAE | 内側 IoU | MAE | max | alpha deficit |
|---|---|---|---|---|---|---|---|---|---|
| maid | 1.0 | pre | 0.830 | 0.8379 | 0.014367 | 1.0 | 0.014753 | 0.5843 | 0.2549 |
| maid | 1.0 | post | 0.852 | 0.8596 | 0.008991 | 1.0 | 0.009476 | 0.3686 | 0.2549 |
| maid | 0.75 | pre | 0.753 | 0.9041 | 0.012480 | 1.0 | 0.024068 | 0.5765 | 0.3255 |
| maid | 0.75 | post | 0.786 | 0.9324 | 0.006446 | 1.0 | 0.017987 | 0.4699 | 0.3255 |
| forest | 1.0 | pre | 0.195 | 0.2043 | 0.029264 | 1.0 | 0.031738 | 0.3492 | 0.2549 |
| forest | 1.0 | post | 0.215 | 0.2255 | 0.028643 | 1.0 | 0.031373 | 0.3789 | 0.2549 |
| forest | 0.75 | pre | 0.130 | 0.2751 | 0.024997 | 1.0 | 0.078275 | 0.4321 | 0.3216 |
| forest | 0.75 | post | 0.143 | 0.3132 | 0.023921 | 1.0 | 0.080444 | 0.4321 | 0.3216 |
| astronaut | 1.0 | pre | 0.244 | 0.2626 | 0.029806 | 1.0 | 0.032384 | 0.3556 | 0.2510 |
| astronaut | 1.0 | post | 0.240 | 0.2566 | 0.030905 | 1.0 | 0.033267 | 0.3329 | 0.2510 |
| astronaut | 0.75 | pre | 0.204 | 0.5431 | 0.015243 | 1.0 | 0.065321 | 0.4165 | 0.3137 |
| astronaut | 0.75 | post | 0.203 | 0.5005 | 0.016676 | 1.0 | 0.062731 | 0.4165 | 0.3137 |
| glider | 1.0 | pre | 0.8974 | 0.8999 | 0.006021 | 1.0 | 0.006296 | 0.3019 | 0.2510 |
| glider | 1.0 | post | 0.8975 | 0.9000 | 0.006024 | 1.0 | 0.006312 | 0.2917 | 0.2510 |
| glider | 0.75 | pre | 0.8799 | 0.9309 | 0.004902 | 1.0 | 0.012357 | 0.3987 | 0.3176 |
| glider | 0.75 | post | 0.8792 | 0.9308 | 0.004910 | 1.0 | 0.012480 | 0.3987 | 0.3176 |

時間・メモリ（3 回中央値、`/usr/bin/time -l` の real と peak memory footprint）:

| 入力 | pre | post |
|---|---|---|
| maid | 5.97 s / 567 MB | 5.42 s / 543 MB |
| forest | 1.90 s / 235 MB | 2.00 s / 244 MB |
| astronaut | 0.68 s / 94 MB | 0.64 s / 96 MB |
| glider | 2.19 s / 180 MB | 2.05 s / 192 MB |

判定:

- max 4/255 ゲートは不変で、4 画像とも不合格（max 0.2917–0.3789、`r2v-check` 終了コード 1）。AA の縁で全画素 max は必ず立つため、この入力群では達成不能な水準。
- 内側一致率は maid +2.2pt（1.0）/ +2.8pt（0.75）、forest +2.1 / +3.8、glider ほぼ不変、astronaut −0.6 / −4.3。astronaut の低下は、高彩度 8 枠のうち上位 4 家族の 3 つ（濃赤・黄土・青）に枠を割いたぶんオレンジの階調が減るため。色欠落を許さない配分の代償であり、0.75 は安定性確認用の倍率。
- 目視では maid の青リボン・黄鈴・teal リボンが復元しており、灰色への吸収は解消した。
