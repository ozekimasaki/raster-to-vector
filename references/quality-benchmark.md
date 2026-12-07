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

`--merge-colors 0` を付けると変更前とバイト同一の SVG になる。他オプションは既定（`--tolerance 0.5 --despeckle 0`）。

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
