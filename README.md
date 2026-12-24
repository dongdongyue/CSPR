<div align="center">

<img src="assets/logo.png" alt="CSPR" width="340">

### Fast Survivable Routing with Cross-SRLG Path Reuse in Large-Scale Optical Communication Networks

<p>
  <img src="assets/seu.png" alt="Southeast University" height="56">
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <img src="assets/jiangnan.png" alt="Jiangnan University" height="82">
</p>

**Dongyue Cun¹ · Ziyuan Gu¹ · Yunyang Shi² · Zhiyuan Liu¹**

<sub>¹ Southeast University　　 ² Jiangnan University</sub>

![JOCN accepted](https://img.shields.io/badge/JOCN-Accepted-16836b)
![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-3572ad)
![8 networks](https://img.shields.io/badge/Datasets-8_networks-5864af)

**English** · [中文](README_CN.md)

<p><a href="#how-it-works">How It Works</a> &nbsp;·&nbsp; <a href="#quick-start">Quick Start</a> &nbsp;·&nbsp; <a href="#datasets">Datasets</a> &nbsp;·&nbsp; <a href="#results">Results</a> &nbsp;·&nbsp; <a href="#citation">Citation</a></p>

</div>

**CSPR (Cross-SRLG Path Reuse)** speeds up service restoration in optical transport networks. When different shared-risk link group (SRLG) failures trigger the same routing request, CSPR checks a cached path before searching for a new one.

Across eight networks, CSPR ran **1.2–3.1× faster** than sequential restoration with basic reuse (SR-BR), with the same reported restoration success rates.

<p align="center">
  <img src="assets/CSPR.gif" alt="Two SRLG failures in separate scenarios. CSPR validates and reuses the first detour in the second scenario." width="864">
  <br>
  <sub>Two SRLG scenarios, one path search. Illustrative topology. · <a href="assets/CSPR.mp4">MP4</a></sub>
</p>

## How It Works

<p align="center">
  <a href="assets/framework.png"><img src="assets/framework.png" alt="Fig. 1. CSPR restoration pipeline. Click to enlarge." width="864"></a>
  <br>
  <sub>Fig. 1. CSPR restoration pipeline. Click to enlarge.</sub>
</p>

- **Reuse paths.** A local cache serves the current failure scenario. A global cache shares candidate paths across scenarios.
- **Check each service.** CSPR shares link traversals but checks bandwidth and reserves capacity separately for each service.
- **Update selectively.** After a link failure or a capacity change, CSPR revisits services that are affected or could benefit from the change.

## Quick Start

```bash
git clone https://github.com/dongdongyue/CSPR.git
cd CSPR
python -m pip install -r requirements.txt
python main.py
```

Start with Ex1 (`example1`) and select cross-SRLG reuse. Compare your output with the <a href="./results/example1">Ex1 example results</a>.

<details>
<summary>Run the incremental recovery example</summary>

Generate the initial routing outputs first. Then choose a link failure, bandwidth reduction, or bandwidth expansion in the interactive menu.

```bash
python incremental_recovery_example.py
```

</details>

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

## Results

<table>
 <tr>
  <th>
   Experiment
  </th>
  <th>
   Speedup
  </th>
  <th>
   Comparison
  </th>
 </tr>
 <tr>
  <td>
   SRLG restoration
  </td>
  <td>
   <b>
    1.2–3.1×
   </b>
  </td>
  <td>
   Measured against SR-BR
  </td>
 </tr>
 <tr>
  <td>
   Single-link failure
  </td>
  <td>
   5.3×
  </td>
  <td rowspan="3">
   Estimated against a baseline that starts with an empty path cache and retains paths across events
  </td>
 </tr>
 <tr>
  <td>
   Bandwidth reduction
  </td>
  <td>
   5.0×
  </td>
 </tr>
 <tr>
  <td>
   Bandwidth expansion
  </td>
  <td>
   13.5×
  </td>
 </tr>
</table>


## Citation

D. Cun, Z. Gu, Y. Shi, and Z. Liu, “Fast Survivable Routing with Cross-SRLG Path Reuse in Large-Scale Optical Communication Networks,” <em>Journal of Optical Communications and Networking</em>, accepted for publication.
