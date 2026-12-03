# RQ4 experiments

All runs use transferred function identities from the [obfuscated dataset](../../ReCall%20Dataset/javascript-obfuscator-dataset/README.md). The paired evaluation covers 35 repositories and 51,609 source–bundle pairs.

| Run | Inputs and decisions | Output |
|---|---|---|
| Paired simulation | Original and obfuscated code, identical transferred ground truth, oracle validation | [Repository scores](../results/javascript-obfuscator-35/repositories.csv) |
| POG threshold sensitivity | Obfuscated code at thresholds 1 and 10, oracle validation | [Repository scores](../results/javascript-obfuscator-35/minFeatures-1/repositories.csv) |
| Mellum on RTX 4090 | Obfuscated code, threshold 1, real Mellum2.1-12B-A2.5B validation | [Run protocol](../results/javascript-obfuscator-35-mellum-min1-4090/PROTOCOL.md) and [cohort driver](../results/javascript-obfuscator-35-mellum-min1-4090/run.py) |

For the Mellum run, copy the scripts and configuration from the protocol directory to the GPU working directory. Supply the runtime used by the experiment (compare its sources to `runtime.sha256`), its Node dependencies, the RQ1 packages and the two verified model files. Under `data/`, retain the dataset index and each subject's original `manifest.json`, `bundles/` and `relations.json` at their released relative paths. The driver verifies checksums before use and opens the transferred labels after reaching a fixed point. The [main guide](../README.md#rq4--obfuscated-javascript) gives scoring and aggregation commands.
