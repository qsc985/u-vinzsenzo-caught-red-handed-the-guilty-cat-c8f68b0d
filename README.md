# Caught Red-Handed: The Guilty Cat

[![make.fun · u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d](https://make.fun/badge/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d.svg)](https://make.fun/bounty/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d?utm_source=github&utm_medium=readme&utm_campaign=u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d) [![rank](https://make.fun/badge/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d/qsc985/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d/rank.svg)](https://make.fun/bounty/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d) [![reward](https://make.fun/badge/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d/qsc985/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d/reward.svg)](https://make.fun/bounty/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d?utm_source=github&utm_medium=readme&utm_campaign=u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d)

An orange tabby sits bolt upright beside a freshly knocked-over mug of
coffee, one paw still frozen mid-swat with coffee dripping off it, ears in
full airplane mode, huge eyes slid as far away from the mug as they will go.
The puddle, the splash, and the coffee paw-print trail all point one way.
The cat's official statement, delivered in a speech bubble: "IT WAS LIKE
THAT WHEN I GOT HERE."

## How it works

`main.py` is pure Python standard library — no Pillow, no system fonts.
It hand-rolls a small raster canvas (ellipses, scanline polygons, thick
Catmull-Rom strokes, organic puddle blobs, and a tiny stroke-letter font
for the speech bubble), renders the scene at 2x, box-downsamples it to
1024x1024 for anti-aliasing, and writes the PNG with its own encoder
(`zlib` + `struct`).

## Run

```sh
python3 main.py            # writes /output/entry.png
MAKEFUN_OUTPUT_DIR=. python3 main.py   # or pick your own output dir
```

Output: one 1024x1024 PNG, well under 1 MiB, in about two seconds.
