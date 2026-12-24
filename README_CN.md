<div align="center">

<img src="assets/logo.png" alt="CSPR" width="340">

### Fast Survivable Routing with Cross-SRLG Path Reuse in Large-Scale Optical Communication Networks

<p>
  <img src="assets/seu.png" alt="Southeast University" height="56">
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <img src="assets/jiangnan.png" alt="Jiangnan University" height="82">
</p>

**Dongyue Cun¹ · Ziyuan Gu¹ · Yunyang Shi² · Zhiyuan Liu¹**

<sub>¹ 东南大学　　 ² 江南大学</sub>

![JOCN accepted](https://img.shields.io/badge/JOCN-Accepted-16836b)
![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-3572ad)
![8 networks](https://img.shields.io/badge/Datasets-8_networks-5864af)

[English](README.md) · **中文**

<p><a href="#算法框架">算法框架</a> &nbsp;·&nbsp; <a href="#快速开始">快速开始</a> &nbsp;·&nbsp; <a href="#数据集">数据集</a> &nbsp;·&nbsp; <a href="#实验结果">实验结果</a> &nbsp;·&nbsp; <a href="#引用方式">引用方式</a></p>

</div>

**CSPR（跨 SRLG 路径复用）** 用于加快光传送网的业务恢复。当不同共享风险链路组（SRLG）故障场景中出现相同的寻路请求时，CSPR 先检查缓存中的候选路径，必要时再重新寻路。

在 8 个网络上，CSPR 相对采用基本复用的顺序恢复算法（SR-BR）取得了 **1.2–3.1 倍**的实测加速，两者报告的业务恢复成功率相同。

<p align="center">
  <img src="assets/CSPR.gif" alt="两个独立的 SRLG 故障场景。第二个场景验证并复用第一个场景找到的路径。" width="864">
  <br>
  <sub>两个 SRLG 故障场景，只需一次寻路。采用示例拓扑。 · <a href="assets/CSPR.mp4">MP4</a></sub>
</p>

## 算法框架

<p align="center">
  <a href="assets/framework.png"><img src="assets/framework.png" alt="图 1　CSPR 业务恢复流程（点击查看原图）" width="864"></a>
  <br>
  <sub>图 1　CSPR 业务恢复流程（点击查看原图）</sub>
</p>

- **路径复用。** 本地缓存用于同一场景内的路径复用，全局缓存支持跨场景共享候选路径。
- **逐业务检查。** 多条业务可共享链路遍历过程，带宽检查和资源预留仍逐条进行。
- **增量更新。** 链路故障或带宽变化后，仅重新评估受影响或可能从中受益的业务。

## 快速开始

```bash
git clone https://github.com/dongdongyue/CSPR.git
cd CSPR
python -m pip install -r requirements.txt
python main.py
```

建议先选择 Ex1（`example1`）和跨 SRLG 路径复用算法，再与仓库中的 <a href="./results/example1">Ex1 示例结果</a>对照。

<details>
<summary>运行增量恢复示例</summary>

先生成初始路由结果，再运行下列命令，在交互菜单中选择链路故障、带宽缩容或扩容。

```bash
python incremental_recovery_example.py
```

</details>

## 数据集

<table>
 <tr>
  <th>
   网络
  </th>
  <th>
   来源
  </th>
  <th>
   最大节点数
  </th>
 </tr>
 <tr>
  <td>
   Ex1–Ex5
  </td>
  <td>
   真实省级网络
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
   合成压力测试网络
  </td>
  <td>
   10,000
  </td>
 </tr>
</table>


每个网络包含 `edges.csv` 和 `services.csv`。请保留原有的<a href="./大网生存性路由算法数据集">数据集目录名</a>，以便脚本定位文件。

运行合成网络实验前，请先解压对应的数据集。

<details>
<summary>输入文件与输出目录</summary>

- 基线对比 — `result_1.csv`, `perfStatis_1.csv`
- 路由结果 — `results/result/<network_name>/`
- 增量恢复 — `results/incremental_recovery/`
- 分析脚本 — [result_analysis.py](result_analysis.py), [result_group_analysis.py](result_group_analysis.py), [result_output.py](result_output.py)

</details>

## 实验结果

<table>
 <tr>
  <th>
   实验
  </th>
  <th>
   加速比
  </th>
  <th>
   比较方式
  </th>
 </tr>
 <tr>
  <td>
   SRLG 故障恢复
  </td>
  <td>
   1.2–3.1×
  </td>
  <td>
   相对 SR-BR 的实测值
  </td>
 </tr>
 <tr>
  <td>
   单链路故障
  </td>
  <td>
   5.3×
  </td>
  <td rowspan="3">
   相对初始缓存为空、跨事件保留缓存的基线的估算值
  </td>
 </tr>
 <tr>
  <td>
   带宽缩容
  </td>
  <td>
   5.0×
  </td>
 </tr>
 <tr>
  <td>
   带宽扩容
  </td>
  <td>
   13.5×
  </td>
 </tr>
</table>


## 引用方式

D. Cun, Z. Gu, Y. Shi, and Z. Liu, “Fast Survivable Routing with Cross-SRLG Path Reuse in Large-Scale Optical Communication Networks,” <em>Journal of Optical Communications and Networking</em>, accepted for publication.
