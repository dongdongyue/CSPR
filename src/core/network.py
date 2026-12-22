#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
网络拓扑管理模块
包含边数据结构和网络拓扑管理类
"""

import csv
import time
import os
import math
from typing import Dict, List, Set, Tuple, Optional
from dataclasses import dataclass
from collections import defaultdict
import heapq

# 可视化相关导入
try:
    import networkx as nx
    import matplotlib.pyplot as plt
    import matplotlib.patches as patches
    # 设置matplotlib支持中文
    plt.rcParams['font.sans-serif'] = ['SimHei', 'Arial Unicode MS', 'DejaVu Sans']
    plt.rcParams['axes.unicode_minus'] = False
    VISUALIZATION_AVAILABLE = True
except ImportError:
    VISUALIZATION_AVAILABLE = False

from .service import Service


@dataclass
class Edge:
    """
    网络边数据结构
    
    表示网络中的一条边，包含边的属性和状态信息。
    
    Attributes:
        id (int): 边的唯一标识符
        src (int): 源节点ID
        dst (int): 目标节点ID  
        bw (int): 边的带宽容量
        srlg (int): 共享风险链路组(SRLG)标识符，用于故障模拟
        distance (int): 边的距离/权重
        used_bw (int): 当前已使用的带宽
        service_bandwidths (Dict[int, int]): 每个业务占用的带宽映射 {service_id: bandwidth}
    """
    id: int
    src: int
    dst: int
    bw: int  # 带宽容量
    srlg: int  # 风险SRLG ID
    distance: int  # 边距离
    used_bw: int = 0  # 已使用带宽
    service_bandwidths: Dict[int, int] = None  # 每个业务占用的带宽 {service_id: bandwidth}


    
    def __post_init__(self):
        if self.service_bandwidths is None:
            self.service_bandwidths = {}


class NetworkTopology:
    """
    网络拓扑管理类
    
    负责管理网络拓扑结构，包括边的存储、邻接表构建、SRLG分组等功能。
    支持网络可视化、故障模拟和路径计算。
    """
    
    def __init__(self):
        """
        初始化网络拓扑
        
        Attributes:
            edges (Dict[int, Edge]): 边ID到边对象的映射
            adjacency (Dict[int, List[Tuple[int, int]]]): 邻接表，节点到邻居节点和边ID的映射
            srlg_groups (Dict[int, Set[int]]): SRLG组到边ID集合的映射
            initial_network_state (Dict): 网络初始状态保存
        """
        self.edges: Dict[int, Edge] = {}
        self.adjacency: Dict[int, List[Tuple[int, int]]] = defaultdict(list)  # node -> [(neighbor, edge_id)]
        self.srlg_groups: Dict[int, Set[int]] = defaultdict(set)  # srlg_id -> set of edge_ids
        self.initial_network_state: Dict = {}

    def load_edges(self, file_path: str) -> None:
        """
        从CSV文件加载边数据
        
        Args:
            file_path (str): CSV文件路径，文件格式应包含列：id, src, dst, bw, srlg, distance
            
        Raises:
            FileNotFoundError: 当文件不存在时
            ValueError: 当CSV格式不正确时
            
        Note:
            - 自动构建无向图的邻接表
            - 自动构建SRLG分组
            - 打印加载统计信息
        """
        edge_count = 0
        with open(file_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                edge = Edge(
                    id=int(row['id']),
                    src=int(row['src']),
                    dst=int(row['dst']),
                    bw=int(row['bw']),
                    srlg=int(row['srlg']),
                    distance=int(row['distance'])
                )
                self.edges[edge.id] = edge
                
                # 构建邻接表（无向图）
                self.adjacency[edge.src].append((edge.dst, edge.id))
                self.adjacency[edge.dst].append((edge.src, edge.id))
                
                # 构建SRLG分组
                self.srlg_groups[edge.srlg].add(edge.id)
                edge_count += 1
        
        print(f"  加载了 {edge_count} 条边，{len(self.srlg_groups)} 个SRLG组，{len(self.adjacency)} 个节点")
    
    def get_edge(self, edge_id: int) -> Optional[Edge]:
        """
        获取指定边
        
        Args:
            edge_id (int): 边的ID
            
        Returns:
            Optional[Edge]: 边对象，如果不存在则返回None
        """
        return self.edges.get(edge_id)
    
    def get_affected_services(self, srlg_id: int, services: List[Service]) -> List[Service]:
        """
        获取受SRLG故障影响的业务
        
        Args:
            srlg_id (int): SRLG组ID
            services (List[Service]): 业务列表
            
        Returns:
            List[Service]: 受影响的业务列表
            
        Note:
            - 检查业务路径是否经过故障SRLG组中的任何边
            - 自动解析业务的edge_ids（如果未解析）
        """
        affected_edges = self.srlg_groups.get(srlg_id, set())
        if not affected_edges:
            return []
        
        affected_services = []
        
        for service in services:
            if service.edge_ids is None:
                service.edge_ids = [int(x) for x in service.hops.split('|')]
            
            # 检查业务路径是否经过故障边
            for edge_id in service.edge_ids:
                if edge_id in affected_edges:
                    affected_services.append(service)
                    break  # 找到一条故障边就可以确定该业务受影响
        
        return affected_services
        
    def save_network_state(self) -> Dict:
        """
        保存当前网络状态
        
        Returns:
            Dict: 包含网络状态的字典，包括：
                - edge_states: 每条边的状态信息
                - total_used_bandwidth: 总使用带宽
                
        Note:
            用于故障恢复和状态回滚
        """
        network_state = {
            'edge_states': {},
            'total_used_bandwidth': 0
        }
        
        for edge_id, edge in self.edges.items():
            network_state['edge_states'][edge_id] = {
                'used_bw': edge.used_bw,
                'bw': edge.bw,  # 保存总带宽
                'service_bandwidths': edge.service_bandwidths.copy()
            }
            network_state['total_used_bandwidth'] += edge.used_bw
        
        return network_state
    
    def restore_network_state(self, network_state: Dict):
        """恢复网络状态 - 支持增量恢复"""
        # 获取要恢复的边集合
        edges_to_restore = network_state.get('modified_edges')
        if edges_to_restore is None:
            # 降级到全量恢复
            edges_to_restore = network_state['edge_states'].keys()

        # 只恢复被修改的边
        for edge_id in edges_to_restore:
            if edge_id in network_state['edge_states']:
                edge = self.edges.get(edge_id)
                if edge:
                    edge_state = network_state['edge_states'][edge_id]
                    edge.used_bw = edge_state['used_bw']
                    # 恢复总带宽（如果保存了的话）
                    if 'bw' in edge_state:
                        edge.bw = edge_state['bw']
                    # 优化：只有在字典不同时才拷贝
                    if edge.service_bandwidths != edge_state['service_bandwidths']:
                        edge.service_bandwidths = edge_state['service_bandwidths'].copy()

    def reset_bandwidth_usage(self):
        """重置所有边的带宽使用情况"""
        for edge in self.edges.values():
            edge.used_bw = 0
            edge.service_bandwidths.clear()  # 重置服务占用带宽
        print("    🔄 已重置所有边的带宽使用情况")
    
    def export_topology(self, output_file: str):
        """导出网络拓扑到CSV文件"""
        with open(output_file, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow([
                'id', 'src', 'dst', 'bw', 'srlg', 'distance', 'used_bw'
            ])
            
            for edge in self.edges.values():
                writer.writerow([
                    edge.id, edge.src, edge.dst, edge.bw,
                    edge.srlg, edge.distance, edge.used_bw
                ])
        
        print(f"  网络拓扑已导出到: {output_file}")

    def visualize_network(self, title: str = "网络拓扑", show_bandwidth: bool = False, save_path: Optional[str] = None, services: Optional[List] = None):
        """
        可视化网络拓扑

        Args:
            title: 图表标题
            show_bandwidth: 是否显示带宽使用情况
            save_path: 保存图片路径，如果为None则显示图片
            services: 业务列表，用于标识起点和终点
        """
        if not VISUALIZATION_AVAILABLE:
            print("  ⚠️  网络可视化功能不可用，请安装可选依赖: pip install networkx matplotlib")
            return

        if not self.edges:
            print("  ⚠️  网络中没有边数据，无法可视化")
            return

        # 收集业务起点和终点
        service_endpoints = set()
        if services:
            for service in services:
                service_endpoints.add(service.src)
                service_endpoints.add(service.dst)

        # 创建NetworkX图
        G = nx.Graph()

        # 添加节点
        nodes = set()
        for edge in self.edges.values():
            nodes.add(edge.src)
            nodes.add(edge.dst)
        G.add_nodes_from(nodes)

        # 添加边
        edge_labels = {}
        for edge in self.edges.values():
            G.add_edge(edge.src, edge.dst, id=edge.id, bw=edge.bw, used_bw=edge.used_bw,
                      srlg=edge.srlg, distance=edge.distance)

        # 设置图形布局
        pos = nx.spring_layout(G, seed=42)  # 使用固定种子保证布局一致

        # 创建图形
        plt.figure(figsize=(12, 8))
        plt.title(title, fontsize=16, pad=20, fontweight='bold')

        # 绘制节点 - 业务起点终点用绿色，其他用浅蓝色
        node_colors = []
        for node in G.nodes():
            if node in service_endpoints:
                node_colors.append('lightgreen')  # 业务端点用绿色
            else:
                node_colors.append('blue')   # 其他节点用蓝色

        nx.draw_networkx_nodes(G, pos, node_color=node_colors, node_size=10,
                              edgecolors='black', linewidths=0.5)

        # 绘制边 - 根据连接关系设置颜色和宽度
        edge_colors = []
        edge_widths = []

        # 收集被业务使用的边
        used_edges = set()
        if services:
            for service in services:
                if service.edge_ids:
                    used_edges.update(service.edge_ids)

        for edge in self.edges.values():
            # 简化分类：只区分普通路段和SRLG影响的路段
            if edge.id in used_edges:
                edge_colors.append('red')  # SRLG影响的路段（被业务使用）
            else:
                edge_colors.append('black')  # 普通路段

            # 根据带宽使用率设置边宽度（减小宽度范围）
            if edge.bw > 0:
                usage_ratio = edge.used_bw / edge.bw
                width = 1 + usage_ratio * 2  # 宽度范围：1-3，更细的线条
            else:
                width = 1
            edge_widths.append(width)

        nx.draw_networkx_edges(G, pos, edge_color=edge_colors, width=edge_widths, alpha=0.8)

        # 不绘制节点标签，只用颜色区分
        # 绘制边标签
        nx.draw_networkx_edge_labels(G, pos, edge_labels, font_size=9, bbox=dict(boxstyle="round,pad=0.3", facecolor="white", alpha=0.9))

        # 创建图例
        legend_elements = [
            patches.Patch(color='blue', label='普通节点'),
            patches.Patch(color='lightgreen', label='业务端点'),
            plt.Line2D([0], [0], color='black', linewidth=2, label='普通路段'),
            plt.Line2D([0], [0], color='red', linewidth=2, label='SRLG影响路段')
        ]

        plt.legend(handles=legend_elements, loc='upper right', bbox_to_anchor=(1.2, 1), fontsize=10)

        # 添加统计信息
        stats_text = f"节点数: {len(G.nodes())}\n边数: {len(G.edges())}\nSRLG组数: {len(self.srlg_groups)}"
        plt.text(0.02, 0.98, stats_text, transform=plt.gca().transAxes,
                fontsize=10, verticalalignment='top',
                bbox=dict(boxstyle="round,pad=0.3", facecolor="lightyellow", alpha=0.8))

        plt.axis('off')
        plt.tight_layout()

        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
            print(f"  📊 网络拓扑图已保存到: {save_path}")
        else:
            plt.show()

        plt.close()



