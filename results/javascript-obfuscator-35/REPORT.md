# ReCall recovery after JavaScript obfuscation

The paired simulation covers 35 repositories and 636 reviewed bundle captures. The obfuscator maps independently link 51,609 of 58,128 original function pairs (88.79%). The remaining 6,519 have unresolved transfer and are excluded from both arms.

| Metric | Original | Obfuscated |
|---|---:|---:|
| Correct pairs | 46,361 | 19,758 |
| Recovery on paired ground truth | 89.83% | 38.28% |
| Assessed predictions | 46,496 | 19,803 |
| Precision on assessed targets | 99.71% | 99.77% |
| Unassessed predictions | 10,673 | 1,279 |
| Initial POG candidate matches | 8,611 | 245 |
| Simulated validation calls | 40,847 | 40,768 |

Obfuscation changed pooled recovery by -51.55 percentage points. Recovery fell in 34 repositories, stayed equal in 1, and rose in 0.

In 5 repositories the obfuscated bundle produced zero initial POG matches. Recovery returned zero correct pairs in all 5. Together they account for 2,948 paired labels and 2,303 correct recoveries in the original arm.

## Method and scope

Each released runtime asset was obfuscated separately using javascript-obfuscator 4.1.1, the default browser preset, and seed 42. Both arms use the same aligned library source inventories and isolated source graphs from the prior 35-repository experiment. The original arm uses its prepared bundle inventories and graphs. The obfuscated arm extracts fresh inventories, resolves modules, builds the bundled function graph, and computes anchors from the transformed code. Both arms rerun recovery to a fixed point with source-first exploration, radius one, role matching, AST checks, top-three embedding ranking, and one bundled match per source.

The model qwen3-embedding:0.6b ranks candidates. An exact ground-truth oracle substitutes for the validation model and can accept only assessed pairs. POG and AST decisions remain automatic. Precision counts predictions on assessed targets. The same restricted oracle is used in both arms, including during exploration. These results characterize simulated validation on traceable functions for one preset and seed. Application behavior after obfuscation was not tested.

ReCall implementation digest: `ecf21c324d236d2f947948a4774e943f9351fd6104c633889336d95aef7bd7f3`. Embedding digest: `ac6da0dfba84a81fdbfbaf330198c33cd77c4cdfc53e8bc50eb581914a15621d`. Generator and simulation ran with Node.js v24.15.0.

## Repository results

| Repository | Original pairs | Paired | Original recovery | Obfuscated recovery |
|---|---:|---:|---:|---:|
| bun/RockwellShah--filekey | 480 | 445 | 98.88% | 38.88% |
| bun/micahkepe--jsongrep | 1,208 | 1,134 | 99.47% | 78.92% |
| esbuild/mattlewis92--angular-calendar | 37 | 34 | 58.82% | 0.00% |
| esbuild/primefaces--primeng | 251 | 235 | 55.74% | 0.00% |
| esbuild/primefaces--sakai-ng | 1,309 | 1,200 | 93.75% | 14.75% |
| esbuild/sissbruecker--linkding | 911 | 725 | 99.86% | 93.38% |
| esbuild/swimlane--ngx-charts | 2,364 | 2,092 | 95.94% | 19.60% |
| esbuild/swimlane--ngx-datatable | 336 | 290 | 85.52% | 0.00% |
| parcel/parcel-bundler--website | 452 | 360 | 78.89% | 0.00% |
| parcel/tensorflow--tfjs | 2,428 | 2,029 | 79.84% | 0.00% |
| rollup/daybrush--scenejs | 124 | 115 | 83.48% | 0.87% |
| rollup/omnibrain--svguitar | 851 | 786 | 96.95% | 90.20% |
| rollup/vega--vega-lite | 87 | 83 | 100.00% | 100.00% |
| turbopack/CalCom--cal.com | 1,620 | 1,451 | 76.09% | 15.71% |
| turbopack/CapSoftware--Cap | 1,375 | 1,279 | 76.08% | 50.12% |
| turbopack/DayuanJiang--next-ai-draw-io | 1,193 | 1,098 | 85.06% | 61.38% |
| turbopack/colinhacks--zod | 1,970 | 1,817 | 83.16% | 29.88% |
| turbopack/shadcn-ui--ui | 1,651 | 1,414 | 72.14% | 13.58% |
| turbopack/umami-software--umami | 796 | 711 | 67.93% | 3.38% |
| vite/CorentinTh--it-tools | 2,681 | 2,362 | 92.97% | 17.32% |
| vite/DavidHDev--react-bits | 881 | 819 | 91.09% | 69.60% |
| vite/LibreChat-AI--LibreChat | 2,188 | 2,007 | 82.11% | 29.70% |
| vite/Lissy93--dashy | 2,063 | 1,832 | 98.36% | 9.06% |
| vite/drawdb-io--drawdb | 6,206 | 5,068 | 92.03% | 65.77% |
| vite/excalidraw--excalidraw | 809 | 743 | 99.19% | 82.91% |
| vite/hoppscotch--hoppscotch | 3,244 | 2,945 | 75.89% | 35.69% |
| vite/immich-app--immich | 1,558 | 1,374 | 96.87% | 68.41% |
| webpack/PanJiaChen--vue-element-admin | 5,578 | 4,915 | 98.29% | 59.33% |
| webpack/akveo--ngx-admin | 5,838 | 5,402 | 96.39% | 22.29% |
| webpack/bailicangdu--vue2-elm | 492 | 484 | 99.59% | 83.88% |
| webpack/dair-ai--Prompt-Engineering-Guide | 1,427 | 1,102 | 89.11% | 35.93% |
| webpack/dokploy--dokploy | 780 | 673 | 91.68% | 75.19% |
| webpack/freeCodeCamp--freeCodeCamp | 852 | 812 | 85.84% | 49.63% |
| webpack/supabase--supabase | 1,358 | 1,305 | 88.51% | 44.90% |
| webpack/swagger-api--swagger-ui | 2,730 | 2,468 | 94.73% | 9.44% |

## Reproduction

Generate and verify the sibling dataset first. With the historical aligned inputs and the local Ollama embedding model available, run each subject through both arms from this directory, then aggregate.

```sh
python3 -c "import json; print('\n'.join(s['subject'] for s in json.load(open('../../../ReCall Dataset/javascript-obfuscator-dataset/index.json'))['subjects']))" |
  while IFS= read -r subject; do
    for arm in original obfuscated; do node --max-old-space-size=16000 run.mjs "$subject" "$arm" || exit 1; done
  done
python3 report.py
```
