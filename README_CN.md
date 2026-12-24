<div align="center">

<img src="assets/logo.png" alt="CSPR" width="310">

### Fast Survivable Routing with Cross-SRLG Path Reuse<br> in Large-Scale Optical Communication Networks

<img src="assets/schools-zh.png" alt="Southeast University · Jiangnan University" width="750">

**Dongyue Cun¹ · Ziyuan Gu¹ · Yunyang Shi² · Zhiyuan Liu¹**

[![JOCN Accepted](https://img.shields.io/badge/JOCN-Accepted-00846F)](#引用方式)
[![Python 3.10](https://img.shields.io/badge/Python-3.10-1564CE?logo=python&logoColor=white)](#快速开始)
[![8 networks](https://img.shields.io/badge/Datasets-8_networks-7044CB)](#数据集)

[English](README.md) &nbsp; / &nbsp; **中文**

<p><a href="#算法框架">算法框架</a> &nbsp; · &nbsp; <a href="#实验结果">实验结果</a> &nbsp; · &nbsp; <a href="#快速开始">快速开始</a> &nbsp; · &nbsp; <a href="#实验复现">实验复现</a> &nbsp; · &nbsp; <a href="#数据集">数据集</a> &nbsp; · &nbsp; <a href="#引用方式">引用方式</a></p>

</div>

**CSPR** 在不同的共享风险链路组（SRLG）故障场景之间复用候选路径。复用前，算法会检查路径是否避开故障链路，并逐条核对业务带宽需求。

<p align="center">
  <img src="assets/CSPR-zh.gif" alt="两个 SRLG 故障场景，一次寻路" width="900">
  <br>
  <sub>两个 SRLG 故障场景，一次寻路 · 示例拓扑 · <a href="assets/CSPR-zh.mp4">MP4</a> · <a href="assets/poster-zh.png">静态图</a></sub>
</p>

## 算法框架

![算法框架](assets/flow-zh.png)

- **路径复用。** 本地缓存用于同一场景内的路径复用，全局缓存支持跨场景共享候选路径。
- **逐业务检查。** 多条业务可共享链路遍历过程，带宽检查和资源预留仍逐条进行。
- **增量更新。** 链路故障或带宽变化后，仅重新评估受影响或可能从中受益的业务。

[查看论文图 1 中的完整恢复流程](assets/framework.png)

## 实验结果

在八个网络中，CSPR 相对采用基本复用的顺序恢复算法（SR-BR）取得了 **1.2–3.1 倍**的实测加速。两种方法在各网络上报告的恢复成功率相同（表 IV）。

![各网络实测加速比](assets/chart-zh.png)

增量更新实验的基线从空缓存开始，跨事件保留路径。表 VIII 给出以下**估算加速比**。

| 单链路故障 | 带宽缩容 | 带宽扩容 |
| :---: | :---: | :---: |
| **5.3×** | **5.0×** | **13.5×** |

## 快速开始

请在 Python 3.10 环境中运行以下命令。

```bash
git clone https://github.com/dongdongyue/CSPR.git
cd CSPR
python -m pip install -r requirements.txt
python main.py
```

建议先选择 Ex1（`example1`）和跨 SRLG 路径复用算法，再与仓库中的 <a href="./results/example1">Ex1 示例结果</a>对照。

## 实验复现

论文实验采用 Python 3.10.17，在 AMD Ryzen 9 8945HX 处理器上单线程运行。

| 参数 | 取值 |
| --- | --- |
| 缓存填充阈值（K） | 3 |
| 全局缓存容量（M） | 每个键最多 10 条路径 |
| 每次路径搜索的估算耗时 | 10 ms |
| 每次链路级资源操作的估算耗时 | 0.25 ms |
| 增量实验随机种子 | 22 |

请先运行静态恢复实验，生成初始路径和缓存。根据交互菜单选择网络及实验场景。

```bash
# 静态恢复
python main.py
# 增量恢复
python incremental_recovery_example.py
# 分组统计
python result_group_analysis.py
```

单链路故障、带宽缩容 50% 和带宽扩容 100% 三种场景分别运行。每次选择恢复策略 `1,2` 和分组方式 `4`，输入 `100` 组、每组 `5` 个 SRLG。每组仅改变一条链路。

公开代码在 Ex1 上的部分路径搜索次数与论文表 IV 和表 VIII 有差异。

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

## 引用方式

D. Cun, Z. Gu, Y. Shi, and Z. Liu, “Fast Survivable Routing with Cross-SRLG Path Reuse in Large-Scale Optical Communication Networks,” <em>Journal of Optical Communications and Networking</em>, accepted for publication.

## 致谢

本研究得到国家自然科学基金（72471057、T2525020、72631003）和江苏省研究生科研与实践创新计划（5021002410）资助。
