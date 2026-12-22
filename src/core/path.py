#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
大网网络生存性路由算法
模块化实现，包含带宽分配、路径计算、资源管理等核心功能
"""

import csv
from sre_parse import FLAGS
import time
import os
import math
import json
import pickle
from typing import Dict, List, Set, Tuple, Optional
from dataclasses import dataclass
from collections import defaultdict
import heapq
from tqdm import tqdm
from .network import NetworkTopology
# 延迟导入以避免循环依赖
# from .bandwidth import BandwidthManager
from .service import Service


@dataclass
class PathResult:
    """
    路径计算结果数据结构
    
    存储路径计算的结果信息，包括原始路径、恢复路径、成本等。
    用于算法结果记录和性能分析。
    
    Attributes:
        service_id (int): 业务ID
        srlg_id (int): SRLG组ID
        original_hops (str): 原始路径边集合字符串
        recovery_hops (str): 恢复路径边集合字符串
        original_cost (float): 原始路径代价
        recovery_cost (float): 恢复路径代价
        success (bool): 是否成功找到恢复路径
        failure_reason (str): 失败原因描述
    """
    service_id: int
    srlg_id: int
    original_hops: str  # 原始路径
    recovery_hops: str  # 恢复路径
    original_cost: float  # 原始路径代价
    recovery_cost: float  # 恢复路径代价
    success: bool = True  # 是否成功
    failure_reason: str = ""  # 失败原因



class PathCalculator:
    """
    路径计算器
    
    负责网络路径的计算和管理，支持A*算法、路径图构建、启发式搜索等功能。
    实现跨SRLG复用算法的核心路径计算逻辑。
    """
    
    def __init__(self, topology: NetworkTopology, bandwidth_manager=None):
        """
        初始化路径计算器
        
        Args:
            topology (NetworkTopology): 网络拓扑实例
            bandwidth_manager: 带宽管理器实例（可选）
            
        Attributes:
            topology (NetworkTopology): 网络拓扑引用
            bandwidth_manager: 带宽管理器引用
            precomputed_paths (Dict): 预计算路径缓存 {(src, dst): [path_list]}
            max_paths_per_pair (int): 每个起终点对最多预计算的路径数
            path_graphs (Dict): 静态路径图 {(src, dst): path_graph}
            srlg_path_graphs (Dict): SRLG动态路径图 {srlg_id: {(src, dst): path_graph}}
            srlg_affected_services (Dict): SRLG影响的业务 {srlg_id: [service_list]}
            heuristic_distances (Dict): 启发式距离信息 {dst_node: {node: distance}}
        """
        self.topology = topology
        self.bandwidth_manager = bandwidth_manager
        
        # 路径图相关属性
        self.precomputed_paths = {}  # {(src, dst): [path_list]}
        self.max_paths_per_pair = 3 # 每个起终点对最多预计算的路径数
        
        # 静态路径图
        self.path_graphs = {}  # {(src, dst): path_graph}

        # SRLG动态路径图
        self.srlg_path_graphs = {}  # {srlg_id: {(src, dst): path_graph}}
        self.srlg_affected_services = {}  # {srlg_id: [service_list]}
        
        # 启发式信息存储
        self.heuristic_distances = {}  # {dst_node: {node: distance}} - 从终点到各节点的距离
 
    def compute_heuristic_distances(self, affected_destinations: Set[int], result_dir: str = None, example_name: str = None):
        """
        计算启发式距离信息，支持从文件加载或计算后保存
        
        Args:
            affected_destinations: 受SRLG故障影响的业务终点集合
            result_dir: 结果目录路径（可选）
            example_name: 网络名称（可选）
        """
        print(f"  开始计算启发式距离信息，涉及 {len(affected_destinations)} 个终点...")
        
        # 如果提供了结果目录和网络名称，尝试从文件加载
        if result_dir and example_name:
            print('  尝试从文件加载启发式距离信息...')
            if self.load_heuristic_distances(result_dir, example_name):
                # 检查是否需要计算缺失的终点
                missing_destinations = affected_destinations - set(self.heuristic_distances.keys())
                if missing_destinations:
                    print(f"  发现 {len(missing_destinations)} 个新的终点需要计算启发式距离")
                    # 只计算缺失的终点
                    self._compute_missing_heuristic_distances(missing_destinations, result_dir, example_name)
                else:
                    print(f"  所有需要的启发式距离信息已从文件加载")
                    return
            else:
                # 文件加载失败，需要重新计算
                print(f"  文件加载失败，将重新计算所有启发式距离信息")
        
        # 计算启发式距离信息
        total_destinations = len(affected_destinations)
        print(f"    需要计算 {total_destinations} 个终点的启发式距离...")
        
        with tqdm(total=total_destinations, desc="计算启发式距离", unit="个终点", 
                 bar_format='{l_bar}{bar}| {n_fmt}/{total_fmt} [{elapsed}<{remaining}, {rate_fmt}]') as pbar:
            for i, dst in enumerate(affected_destinations, 1):
                if dst not in self.heuristic_distances:
                    self.heuristic_distances[dst] = {}
                
                pbar.set_description(f"计算终点 {dst}")
                start_time = time.time()
                # 使用Dijkstra算法计算从dst到所有其他节点的最短距离
                distances = self._dijkstra_distance_only(dst)
                end_time = time.time()
                self.heuristic_distances[dst] = distances
                
                # 更新进度条
                pbar.update(1)
                pbar.set_postfix({
                    '耗时': f'{end_time - start_time:.2f}s',
                    '距离数': len(distances)
                })
        
        # 如果提供了结果目录和网络名称，保存启发式距离信息
        if result_dir and example_name:
            self.save_heuristic_distances(result_dir, example_name)
            
        print(f"  启发式距离信息计算完成")
    
    def _compute_missing_heuristic_distances(self, missing_destinations: Set[int], result_dir: str, example_name: str):
        """
        计算缺失的启发式距离信息
        
        Args:
            missing_destinations: 缺失的终点集合
            result_dir: 结果目录路径
            example_name: 网络名称
        """
        total_destinations = len(missing_destinations)
        print(f"    需要计算 {total_destinations} 个缺失终点的启发式距离...")
        
        with tqdm(total=total_destinations, desc="计算缺失的启发式距离", unit="个终点", 
                 bar_format='{l_bar}{bar}| {n_fmt}/{total_fmt} [{elapsed}<{remaining}, {rate_fmt}]') as pbar:
            for dst in missing_destinations:
                if dst not in self.heuristic_distances:
                    self.heuristic_distances[dst] = {}
                
                pbar.set_description(f"计算终点 {dst}")
                start_time = time.time()
                # 使用Dijkstra算法计算从dst到所有其他节点的最短距离
                distances = self._dijkstra_distance_only(dst)
                end_time = time.time()
                self.heuristic_distances[dst] = distances
                
                # 更新进度条
                pbar.update(1)
                pbar.set_postfix({
                    '耗时': f'{end_time - start_time:.2f}s',
                    '距离数': len(distances)
                })
        
        # 保存更新后的启发式距离信息
        self.save_heuristic_distances(result_dir, example_name)
        print(f"  缺失的启发式距离信息计算完成")
    
    def save_heuristic_distances(self, result_dir: str, example_name: str):
        """
        保存启发式距离信息到pkl文件

        Args:
            result_dir: 结果目录路径
            example_name: 网络名称
        """
        if not self.heuristic_distances:
            print("  没有启发式距离信息需要保存")
            return

        # 确保结果目录存在
        os.makedirs(result_dir, exist_ok=True)

        # 只保存为pickle格式（空间效率更高）
        pickle_file = os.path.join(result_dir, f"heuristic_distances_{example_name}.pkl")
        with open(pickle_file, 'wb') as f:
            pickle.dump(self.heuristic_distances, f)

        print(f"  启发式距离信息已保存到: {pickle_file}")
    
    def load_heuristic_distances(self, result_dir: str, example_name: str) -> bool:
        """
        从文件加载启发式距离信息
        
        Args:
            result_dir: 结果目录路径
            example_name: 网络名称
            
        Returns:
            bool: 是否成功加载
        """
        # 只尝试加载pickle文件
        pickle_file = os.path.join(result_dir, f"heuristic_distances_{example_name}.pkl")
        if os.path.exists(pickle_file):
            try:
                with open(pickle_file, 'rb') as f:
                    self.heuristic_distances = pickle.load(f)
                print(f"  从pkl文件加载启发式距离信息: {pickle_file}")
                return True
            except Exception as e:
                print(f"  加载pkl文件失败: {e}")
                return False
        else:
            print(f"  未找到启发式距离信息文件: {pickle_file}，将重新计算")
            return False
    
    def get_heuristic_cost(self, dst: int, src: int) -> Optional[int]:
        """
        获取从dst到src的启发式距离信息
        
        Args:
            dst: 终点
            src: 起点
            
        Returns:
            Optional[int]: 启发式距离，如果不存在则返回None
        """
        if dst in self.heuristic_distances and src in self.heuristic_distances[dst]:
            return self.heuristic_distances[dst][src]
        return None
    
    def _dijkstra_distance_only(self, src: int) -> Dict[int, int]:
        """
        使用Dijkstra算法计算从src到所有其他节点的最短距离（仅考虑distance成本）
        
        Args:
            src: 起始节点
            
        Returns:
            Dict[int, int]: {dst_node: distance}
        """
        distances = {src: 0}
        pq = [(0, src)]
        visited = set()
        
        while pq:
            current_dist, current_node = heapq.heappop(pq)
            
            if current_node in visited:
                continue
            visited.add(current_node)
            
            for neighbor, edge_id in self.topology.adjacency[current_node]:
                if neighbor in visited:
                    continue
                
                edge = self.topology.get_edge(edge_id)
                if not edge:
                    continue
                
                new_dist = current_dist + edge.distance
                if neighbor not in distances or new_dist < distances[neighbor]:
                    distances[neighbor] = new_dist
                    heapq.heappush(pq, (new_dist, neighbor))
        
        return distances
        
    def _convert_to_directed_path(self, edge_path: List[int], src: int, dst: int) -> List[int]:
        """将无向路径转换为有向路径（从src到dst的方向）"""
        if not edge_path:
            return []
        
        directed_path = []
        current_node = src
        
        for edge_id in edge_path:
            edge = self.topology.get_edge(edge_id)
            if edge is None:
                continue
            
            # 确定下一个节点（保持从src到dst的方向）
            if edge.src == current_node:
                next_node = edge.dst
            elif edge.dst == current_node:
                next_node = edge.src
            else:
                # 如果当前节点不在边的端点中，跳过这条边
                continue
            
            directed_path.append(edge_id)
            current_node = next_node
            
            # 如果到达目标节点，结束
            if current_node == dst:
                break
        
        return directed_path

    def find_shortest_path(self, src: int, dst: int, service: Service,
                       failed_edges: Set[int], original_edges: List[int] = None,
                       congestion_cost: bool = False, same_weight: bool = True) -> Optional[Tuple[List[int], int]]:
        """
        使用A*算法找最短路径
        """
        if src == dst:
            return [], 0

        # 启发式函数：使用预计算的距离信息
        def heuristic(node: int) -> int:
            # if dst in self.heuristic_distances and node in self.heuristic_distances[dst]:
            #     return self.heuristic_distances[dst][node]
            return 0

        # 优先队列：(f_score, current_node, path, g_score)
        pq = [(heuristic(src), src, [], 0)]
        visited = set()
        g_scores = {src: 0}
        
        while pq:
            f_score, current_node, current_path, g_score = heapq.heappop(pq)

            # 如果当前节点已经访问过，跳过
            if current_node in visited:
                continue
            visited.add(current_node)

            if current_node == dst:
                return self._convert_to_directed_path(current_path, src, dst), g_score

            # 遍历邻居
            for neighbor, edge_id in self.topology.adjacency[current_node]:
                if neighbor in visited:
                    continue
                    
                if edge_id in failed_edges:
                    continue

                edge = self.topology.get_edge(edge_id)
                if not edge:
                    continue
                    
                # 检查带宽约束（考虑共享带宽）
                required_bw = service.bw
                
                # 如果这条边在原始路径中且业务已经在使用，可以完全共享，不需要额外带宽
                if original_edges and edge_id in original_edges and service.id in edge.service_bandwidths:
                    required_bw = 0
                
                if edge.used_bw + required_bw > edge.bw:
                    continue

                # 计算边代价
                edge_cost = self.calculate_path_cost([edge_id], service, original_edges, congestion_cost=congestion_cost, same_weight=same_weight)
                
                if edge_cost == float('inf'):
                    continue

                new_g_score = g_score + edge_cost
                if neighbor not in g_scores or new_g_score < g_scores[neighbor]:
                    g_scores[neighbor] = new_g_score
                    f_neighbor = new_g_score + heuristic(neighbor)
                    heapq.heappush(pq, (f_neighbor, neighbor, current_path + [edge_id], new_g_score))

        return None   

    def calculate_path_cost(self, edge_ids: List[int], service: Service, original_edges: List[int] = None, 
                            congestion_cost: bool = False, same_weight: bool = True) -> float:
        """
        优化路径代价计算
        """
        if not edge_ids:
            return float('inf')
        total_cost = 0

        original_edges_set = set(original_edges) if original_edges else set()
        
        for edge_id in edge_ids:
            edge = self.topology.get_edge(edge_id)
            if edge is None:
                return float('inf')
            
            # 基础距离成本
            distance_cost = edge.distance
            
            # 重用成本：如果边在原始路径中，使用重用成本
            reuse_cost = 10000.0 if edge_id in original_edges_set else 0.0
            # 拥塞成本
            if congestion_cost:
                congestion_cost_value = float(edge.used_bw / edge.bw * service.congestion_cost) if edge.bw > 0 else 0
            else:
                congestion_cost_value = 0

            # 计算边代价 - 优化成本计算
            if same_weight:
                edge_cost = (distance_cost       
                             + reuse_cost  
                             + congestion_cost_value)  
            else:
                edge_cost = (service.distance_weight * distance_cost       
                             + service.reuse_weight * reuse_cost 
                             + congestion_cost_value) 

            total_cost += edge_cost

        # 保留两位小数
        return round(total_cost, 2)

  


