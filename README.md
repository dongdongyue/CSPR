<div align="center">

<img src="assets/logo.png" alt="CSPR" width="310">

### Fast Survivable Routing with Cross-SRLG Path Reuse<br> in Large-Scale Optical Communication Networks

<img src="assets/schools-en.png" alt="Southeast University · Jiangnan University" width="750">

**Dongyue Cun¹ · Ziyuan Gu¹ · Yunyang Shi² · Zhiyuan Liu¹**

[![JOCN Accepted](https://img.shields.io/badge/JOCN-Accepted-00846F)](#citation)
[![Python 3.10](https://img.shields.io/badge/Python-3.10-1564CE?logo=python&logoColor=white)](#quick-start)
[![8 networks](https://img.shields.io/badge/Datasets-8_networks-7044CB)](#datasets)

**English** &nbsp; / &nbsp; [中文](README_CN.md)

<p><a href="#how-it-works">How It Works</a> &nbsp; · &nbsp; <a href="#results">Results</a> &nbsp; · &nbsp; <a href="#quick-start">Quick Start</a> &nbsp; · &nbsp; <a href="#reproducibility">Reproducibility</a> &nbsp; · &nbsp; <a href="#datasets">Datasets</a> &nbsp; · &nbsp; <a href="#citation">Citation</a></p>

</div>

When different shared-risk link group (SRLG) failures trigger the same routing request, **CSPR checks the previous detour before searching again**. The path must avoid failed links and have enough free bandwidth for the service.

<p align="center">
  <img src="assets/CSPR.gif" alt="Two SRLG scenarios, one path search" width="900">
  <br>
  <sub>Two SRLG scenarios, one path search · Illustrative network · <a href="assets/CSPR.mp4">MP4</a> · <a href="assets/poster.png">Still image</a></sub>
</p>

## How It Works

![How It Works](assets/flow-en.png)

- **Reuse paths.** A local cache serves the current failure scenario. A global cache shares candidate paths across scenarios.
- **Check each service.** CSPR shares link traversals but checks bandwidth and reserves capacity separately for each service.
- **Update selectively.** After a link failure or a capacity change, CSPR revisits services that are affected or could benefit from the change.

[See the full restoration pipeline in Fig. 1](assets/framework.png)

## Results

Across eight networks, CSPR ran **1.2–3.1× faster** than sequential restoration with basic reuse (SR-BR). Both methods reported the same restoration success rate on each network (Table IV).

![Measured speedups by dataset](assets/chart-en.png)

For incremental updates, Table VIII reports **estimated** speedups over a baseline that starts with an empty path cache and retains paths across events.

| Single-link failure | Bandwidth reduction | Bandwidth expansion |
| :---: | :---: | :---: |
| **5.3×** | **5.0×** | **13.5×** |

## Quick Start

Run the following commands in a Python 3.10 environment.

```bash
git clone https://github.com/dongdongyue/CSPR.git
cd CSPR
python -m pip install -r requirements.txt
python main.py
```

Start with Ex1 (`example1`) and select cross-SRLG reuse. Compare your output with the <a href="./results/example1">Ex1 example results</a>.

## Reproducibility

The paper used Python 3.10.17 on an AMD Ryzen 9 8945HX with a single thread.

| Parameter | Value |
| --- | --- |
| Cache-filling threshold (K) | 3 |
| Global cache capacity (M) | 10 paths per key |
| Estimated cost per path search | 10 ms |
| Estimated cost per link-level resource operation | 0.25 ms |
| Random seed for incremental experiments | 22 |

Run static restoration first to generate the initial paths and cache. Use the interactive menus to select the network and scenario.

```bash
# Static restoration
python main.py
# Incremental restoration
python incremental_recovery_example.py
# Grouped analysis
python result_group_analysis.py
```

For each scenario (single-link failure, 50% bandwidth reduction, or 100% bandwidth expansion), select modes `1,2` and group option `4`. Enter `100` groups and `5` SRLGs per group. Each group changes one link.

Some Ex1 path-search counts from the public code differ from Tables IV and VIII.

## Datasets

<table>
 <tr>
  <th>
   Networks
  </th>
  <th>
   Source
  </th>
  <th>
   Max. nodes
  </th>
 </tr>
 <tr>
  <td>
   Ex1–Ex5
  </td>
  <td>
   Empirical provincial networks
  </td>
  <td>
   2,092
  </td>
 </tr>
 <tr>
  <td>
   Bf, Bg1, Bg2
  </td>
  <td>
   Synthetic stress tests
  </td>
  <td>
   10,000
  </td>
 </tr>
</table>

Each network includes `edges.csv` and `services.csv`. Keep the original <a href="./大网生存性路由算法数据集">dataset directory</a> name so the scripts can locate the files.

Extract the synthetic network archives before running those experiments.

<details>
<summary>Input files and output locations</summary>

- Baseline comparison — `result_1.csv`, `perfStatis_1.csv`
- Routing results — `results/result/<network_name>/`
- Incremental recovery — `results/incremental_recovery/`
- Analysis scripts — [result_analysis.py](result_analysis.py), [result_group_analysis.py](result_group_analysis.py), [result_output.py](result_output.py)

</details>

## Citation

D. Cun, Z. Gu, Y. Shi, and Z. Liu, “Fast Survivable Routing with Cross-SRLG Path Reuse in Large-Scale Optical Communication Networks,” <em>Journal of Optical Communications and Networking</em>, accepted for publication.

## Acknowledgments

This work was supported by the National Natural Science Foundation of China (Grants 72471057, T2525020, and 72631003) and the Postgraduate Research Practice Innovation Program of Jiangsu Province (Grant 5021002410).
