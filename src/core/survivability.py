#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
大网网络生存性路由算法
主控制器模块，协调各个子模块的工作
"""

from binhex import REASONABLY_LARGE
from calendar import c
import csv
from re import T
import re
import time
import os
import math
import random
import pickle
from tkinter import NO
from typing import Dict, List, Set, Tuple, Optional
from dataclasses import dataclass
from collections import defaultdict
import heapq
from tqdm import tqdm

from .network import NetworkTopology
from .service import ServiceManager, Service
from .bandwidth import BandwidthManager
from .path import PathCalculator, PathResult


@dataclass
class PerformanceStats:
    """
    性能统计数据结构
    
    记录算法执行过程中的性能指标，包括时间消耗、成功率等。
    用于算法性能分析和优化。
    
    Attributes:
        srlg_id (int): SRLG组ID
        path_calc_time (int): 路径计算次数
        res_assign_time (int): 资源分配次数
        total_consume (float): 总理论时间（秒）
        path_calc_time_cost (float): 路径计算运行时间（秒）
        res_assign_time_cost (float): 资源分配运行时间（秒）
        time_cost (float): 总运行时间（秒）
        total_num (int): 总业务数量
        failed_num (int): 失败业务数量
    """
    srlg_id: int
    path_calc_time: int  # 路径计算时间（次数）
    res_assign_time: int  # 资源分配时间（次数）
    total_consume: float  # 总理论时间（秒）
    path_calc_time_cost: float  # 路径计算运行时间（秒）
    res_assign_time_cost: float  # 资源分配运行时间（秒）
    time_cost: float  # 总运行时间（秒）
    total_num: int  # 总业务数量
    failed_num: int  # 失败业务数量


class SurvivabilityRouter:
    """
    生存性路由器主类
    
    跨SRLG复用算法的核心控制器，协调网络拓扑、业务管理、带宽管理和路径计算等模块。
    实现网络故障情况下的生存性路由策略。
    """
    
    def __init__(self):
        """
        初始化生存性路由器
        
        Attributes:
            topology (NetworkTopology): 网络拓扑管理器
            bandwidth_manager (BandwidthManager): 带宽管理器
            service_manager (ServiceManager): 业务管理器
            path_calculator (PathCalculator): 路径计算器
            performance_stats (List[PerformanceStats]): 性能统计列表
        """
        self.topology = NetworkTopology()
        self.bandwidth_manager = None
        self.service_manager = ServiceManager()
        self.path_calculator = None
        self.performance_stats = []
        
    
    def load_data(self, edges_file: str, services_file: str) -> None:
        """
        加载网络数据
        
        Args:
            edges_file (str): 边数据文件路径（CSV格式）
            services_file (str): 业务数据文件路径（CSV格式）
            
        Raises:
            FileNotFoundError: 当文件不存在时
            ValueError: 当文件格式不正确时
            
        Note:
            - 自动初始化带宽管理器和路径计算器
            - 设置模块间的相互引用
            - 计算每个业务的拥塞成本
        """
        self.topology.load_edges(edges_file)
        self.service_manager.load_services(services_file)

        # 初始化带宽管理器和路径计算器
        self.bandwidth_manager = BandwidthManager(self.topology)
        self.path_calculator = PathCalculator(self.topology, self.bandwidth_manager)

        # 设置相互引用
        self.bandwidth_manager.set_path_calculator(self.path_calculator)

        # 计算每个业务的拥塞成本
        for service in self.service_manager.services:
            service.congestion_cost = service.calculate_congestion_cost(self.path_calculator)
        

    def initialize_network(self, visualize: bool = False, network_name: str = "网络"):
        """
        初始化网络状态

        Args:
            visualize: 是否可视化网络结构
            network_name: 网络名称，用于图表标题
        """
        self.topology.reset_bandwidth_usage()
        self.performance_stats.clear()

        # 可视化网络结构
        if visualize:
            print("正在生成网络拓扑可视化...")
            title = f"{network_name} - 网络拓扑结构"

            # 创建保存路径：网络数据集目录下的result文件夹
            data_dir = f"大网生存性路由算法数据集/{network_name}"
            result_dir = f"results/result/{network_name}"
            os.makedirs(result_dir, exist_ok=True)

            save_path = os.path.join(result_dir, f"network_topology_{network_name}.png")
            self.topology.visualize_network(title=title, show_bandwidth=False, services=self.service_manager.services, save_path=save_path)
    
    def reset_network_state(self):
        """重置网络状态"""
        self.topology.reset_bandwidth_usage()
    
    def allocate_initial_bandwidth(self):
        """分配初始带宽"""
        success_count = 0
        for i, service in enumerate(self.service_manager.services, 1):
            if service.edge_ids is None:
                service.edge_ids = [int(x) for x in service.hops.split('|')]
            
            # 为初始路径分配带宽（初始分配不需要考虑原始路径共享）
            success, reason, sub_res_assign_time, allocated_edges = self.bandwidth_manager.allocate_bandwidth_for_service(service, path=service.edge_ids, original_edges=None)
            if success:
                success_count += 1
            else:
                print(f"  业务 {service.id} 初始带宽分配失败")
        
        print(f"  初始带宽分配完成: {success_count}/{len(self.service_manager.services)} 成功")
    
    def run_baseline_algorithm(self, algorithm_type: str = "cross-srlg reuse", path_reuse_mode: str = "basic", result_dir: str = None, example_name: str = None) -> List[PathResult]:
        
        
        """
        运行基线算法
        
        Args:
            algorithm_type: 算法类型（外部输入）
                - "cross-srlg reuse": 跨SRLG复用算法
            path_reuse_mode: 路径复用模式
                - "basic": 基础复用模式
        """

        all_results = []
        
        # 获取所有SRLG ID
        srlg_ids = sorted(self.topology.srlg_groups.keys())
        print(f"  开始处理 {len(srlg_ids)} 个SRLG...")
        print(f"  算法类型: {algorithm_type}")

        # 预计算所有业务的原始路径成本
        print("  开始预计算业务原始路径成本...")
        self.service_manager.precalculate_path_costs(self.path_calculator)

        # 先尝试加载启发式距离信息
        print("  尝试加载启发式距离信息...")
        start_heuristic_time = time.time()

        # 获取SRLG受影响业务信息
        srlg_affected_services, affected_destinations = self._get_srlg_affected_services(result_dir, example_name, srlg_ids)

        # 尝试加载启发式距离信息，如果加载失败或信息不完整，再计算
        if not self.path_calculator.load_heuristic_distances(result_dir, example_name):
            print("  启发式距离信息加载失败，需要重新计算...")
            # 计算启发式距离信息
            print(f"  开始计算启发式距离信息，涉及 {len(affected_destinations)} 个终点...")
            self.path_calculator.compute_heuristic_distances(affected_destinations, result_dir, example_name)
        else:
            print("  启发式距离信息加载成功")

        end_heuristic_time = time.time()
        print(f"  启发式距离处理完成，耗时: {end_heuristic_time - start_heuristic_time:.2f} 秒")

        # 用于存储已计算的路径候选列表，按成本排序
        cached_paths = {}  # {(src, dst, hops): [(path, cost, edge_set), ...]}
        # 其中 edge_set 是路径中边的集合，用于快速故障检查
        
        # 开始处理SRLG故障
        start_time = time.time()

        # 在循环前保存一次初始网络状态，避免重复保存
        print("  保存初始网络状态...")
        initial_network_state = self.topology.save_network_state()

        # 处理SRLG故障
        for i, srlg_id in enumerate(srlg_ids, 1):
            print(f"  [{i}/{len(srlg_ids)}] 处理SRLG {srlg_id}")

            print(f"  [{i}/{len(srlg_ids)}] 处理SRLG {srlg_id}")

 
            # 处理SRLG故障
            print(f"  处理SRLG {srlg_id}: 影响 {len(srlg_affected_services.get(srlg_id, []))} 个业务")
            results, modified_edges = self.process_srlg_failure(srlg_id, algorithm_type, path_reuse_mode, cached_paths, srlg_affected_services.get(srlg_id, []))
            all_results.extend(results)

            # 恢复初始带宽分配状态，确保下一个SRLG处理时不受影响
            if modified_edges:
                initial_network_state['modified_edges'] = modified_edges
            self.topology.restore_network_state(initial_network_state)
            # if srlg_id ==40:
            #     print(aa)
        end_time = time.time()
        print(f"  基线算法执行完成，共处理 {len(all_results)} 个结果，总时间: {end_time - start_time:.2f} 秒")

        # 保存缓存的路径池
        if result_dir and example_name:
            self._save_cached_paths(cached_paths, result_dir, example_name)
        
        return all_results, end_time - start_time

    def _get_srlg_affected_services(self, result_dir: str, example_name: str, srlg_ids: List[int]) -> Tuple[Dict[int, List], Set[int]]:
        """
        获取或计算SRLG受影响业务信息

        Args:
            result_dir: 结果目录路径
            example_name: 网络名称
            srlg_ids: SRLG ID列表

        Returns:
            Tuple[Dict[int, List], Set[int]]: (SRLG到受影响业务的映射, 所有受影响终点的集合)
        """
        # 尝试加载SRLG受影响业务信息
        print("  尝试加载SRLG受影响业务信息...")
        srlg_affected_services = self.service_manager.load_srlg_affected_services(result_dir, example_name)

        if srlg_affected_services is None:
            # 如果加载失败，重新预计算
            print("  SRLG受影响业务信息加载失败，开始预计算...")
            srlg_affected_services = {}
            affected_destinations = set()

            with tqdm(total=len(srlg_ids), desc="预计算受影响业务", unit="个SRLG",
                     bar_format='{l_bar}{bar}| {n_fmt}/{total_fmt} [{elapsed}<{remaining}, {rate_fmt}]') as pbar:
                for srlg_id in srlg_ids:
                    pbar.set_description(f"处理SRLG {srlg_id}")
                    affected_services = self.topology.get_affected_services(srlg_id, self.service_manager.services)
                    srlg_affected_services[srlg_id] = affected_services

                    # 收集所有终点用于启发式距离计算
                    for service in affected_services:
                        affected_destinations.add(service.dst)
                    pbar.update(1)
                    pbar.set_postfix({'已找到终点数': len(affected_destinations)})

            # 保存预计算结果
            self.service_manager.save_srlg_affected_services(srlg_affected_services, result_dir, example_name)
        else:
            # 如果加载成功，重新收集终点
            print("  SRLG受影响业务信息加载成功")
            affected_destinations = set()
            for affected_services in srlg_affected_services.values():
                for service in affected_services:
                    affected_destinations.add(service.dst)

        return srlg_affected_services, affected_destinations

    def process_srlg_failure(self, srlg_id: int,  algorithm_type: str, path_reuse_mode: str, cached_paths: Dict[Tuple[int, int, str], List[Tuple[List[int], float, Set[int]]]], affected_services: List[Service] = None) -> Tuple[List[PathResult], Set[int]]:
        """
        迭代式处理SRLG故障：同一起终点的业务搜索完路径后立即分配资源并更新网络状态
        
        Args:
            srlg_id: SRLG ID
            algorithm_type: 算法类型
                - "cross-srlg reuse": 跨SRLG复用算法
            path_reuse_mode: 路径复用模式
                - "basic": 基础复用模式
            cached_paths: 缓存的路径信息
            affected_services: 预计算的受影响业务列表（可选，如果为None则重新计算）
        Returns:
            Tuple[List[PathResult], int, int]: (结果列表, 路径计算时间, 资源分配时间)
        """

        # 获取受影响的业务（如果未提供预计算的结果）
        if affected_services is None:
            affected_services = self.topology.get_affected_services(srlg_id, self.service_manager.services)
        if not affected_services:
            return [], set()      
        print(f"  处理SRLG {srlg_id}: 影响 {len(affected_services)} 个业务")

        # 记录故障边
        failed_edges = self.topology.srlg_groups.get(srlg_id, set())

        # 记录修改的边，用于恢复网络状态
        modified_edges = set()

        if algorithm_type == "cross-srlg reuse":
            # 单个路径算法
            results, path_calc_time, res_assign_time, path_calc_time_cost, res_assign_time_cost, time_cost, modified_edges = self.process_iterative_single_path(
                srlg_id, affected_services, failed_edges, path_reuse_mode, cached_paths
            )
        else:
            raise ValueError(f"不支持的算法类型: {algorithm_type}")
        
        # 计算总数量和失败数量
        total_num = len(affected_services)
        failed_num = sum(1 for r in results if not r.success)
        
        # 记录性能统计
        self.performance_stats.append(PerformanceStats(
            srlg_id=srlg_id,
            path_calc_time=path_calc_time,
            res_assign_time=res_assign_time,
            total_consume=(path_calc_time * 10 + res_assign_time * 0.25)/1000,
            path_calc_time_cost=path_calc_time_cost,
            res_assign_time_cost=res_assign_time_cost,
            time_cost=time_cost,
            total_num=total_num,
            failed_num=failed_num
        ))

        print(f"  处理SRLG {srlg_id} 完成: {len(results)} 个业务, {path_calc_time} 次路径计算, {res_assign_time} 次资源分配")
        return results, modified_edges
    
    def process_iterative_single_path(self, srlg_id: int, affected_services: List[Service], 
                                      failed_edges: Set[int], path_reuse_mode: str, cached_paths: Dict[Tuple[int, int, str], List[Tuple[List[int], float, Set[int]]]]) -> Tuple[List[PathResult], int, int, float, float, float, Set[int]]:
        """
        路径图算法

        Args:
            srlg_id: SRLG ID
            affected_services: 受影响的业务列表
            failed_edges: 故障边集合
            original_paths: 原始路径信息
        
        Returns:
            Tuple[List[PathResult], int, int]: (结果列表, 路径计算时间, 资源分配时间)
        """

        results = []
        path_calc_time = 0
        res_assign_time = 0
        path_calc_time_cost = 0
        res_assign_time_cost = 0
        time_cost = 0

        if path_reuse_mode == "basic":
            # 基础复用模式：使用批量分配优化
            results, path_calc_time, res_assign_time, path_calc_time_cost, res_assign_time_cost, time_cost, modified_edges = self.process_iterative_single_path_basic_reuse(
                srlg_id, affected_services, failed_edges, cached_paths
            )
        else:
            raise ValueError(f"不支持的路径复用模式: {path_reuse_mode}")

        return results, path_calc_time, res_assign_time, path_calc_time_cost, res_assign_time_cost, time_cost, modified_edges

    def process_iterative_single_path_basic_reuse(self, srlg_id: int, affected_services: List[Service],
                                                  failed_edges: Set[int], cached_paths: Dict[Tuple[int, int, str], List[Tuple[List[int], float, Set[int]]]]) -> Tuple[List[PathResult], int, int, float, float, float, Set[int]]:
        
        """
        跨SRLG复用算法：使用批量分配优化

        Args:
            srlg_id: SRLG ID
            affected_services: 受影响的业务列表
            failed_edges: 故障边集合
            cached_paths: 缓存的路径信息
        
        Returns:
            Tuple[List[PathResult], int, int, float, float, float, Set[int]]: (结果列表, 路径计算时间, 资源分配时间, 路径计算耗时, 资源分配耗时, 总耗时, 修改的边集合)
            - results: 结果列表
            - path_calc_time: 路径计算时间
            - res_assign_time: 资源分配时间
            - path_calc_time_cost: 路径计算耗时
            - res_assign_time_cost: 资源分配耗时
            - time_cost: 总耗时
            - modified_edges: 修改的边集合
        """

        results = []
        path_calc_time = 0
        res_assign_time = 0
        path_calc_time_cost = 0
        res_assign_time_cost = 0
        time_cost = 0
        modified_edges = set()

        time_start = time.time()

        # 受影响业务排序：优先处理特殊权重业务，然后按带宽、源节点、ID排序
        # 排序键：(是否为正常权重, 带宽, 源节点, ID)
        # 特殊权重业务 (distance_weight != reuse_weight) 排在前面 (False < True)
        # sorted_services = sorted(affected_services, key=lambda s: (
        #     s.distance_weight==s.reuse_weight,  # False(特殊权重)排在True(正常权重)前面
        #     s.bw, s.src, s.id))
        sorted_services = sorted(affected_services, key=lambda s: (s.bw, s.src, s.id))  # 按带宽、源节点、ID排序
        
        # 本SRLG内已出现过的 (src,dst,hops) 键，用于判断是否首次遇到
        seen_keys = set()
        #本SRLG内缓存的路径,只进行带宽检查，直接复用
        srlg_cached_paths = {}
        
        for service in sorted_services:
            # print(service.id)

            cache_key = (service.src, service.dst, service.hops)       

            # 使用预计算的原始路径成本作为基准
            original_cost = service.original_path_cost
            
            # 统计单业务路径计算耗时（累加到 path_calc_time_cost）
            sub_path_calc_time_cost = time.time()
            suitable_path = None
            path = None
            check_if = False

            # 检查cache_key是否存在于srlg_cached_paths中
            if cache_key in srlg_cached_paths:
                cached_path, _, _ = srlg_cached_paths[cache_key]
                # 3. 带宽分配检查（网络状态检查，与成本无关）
                success, reason = self.bandwidth_manager.check_bandwidth_for_path(service, cached_path, service.edge_ids)
                if success:
                    suitable_path = cached_path
                    path=suitable_path
                
            if path is None:
                if cache_key in cached_paths:
                    # 从缓存池中复用路径
                    heuristic_cost = None
                    is_first_encounter = cache_key not in seen_keys
                    if is_first_encounter:
                        heuristic_cost = self.path_calculator.get_heuristic_cost(service.dst, service.src)
                        seen_keys.add(cache_key)
                        check_if = True
                        
                    # 统一的路径选择逻辑（缓存池按成本从小到大排序）
                    for i, (cached_path, cached_cost, edge_set) in enumerate(cached_paths[cache_key]):
                        
                        # 1. 快速判定是否与当前SRLG故障边相交（路径属性检查）
                        intersection = edge_set & failed_edges
                        if intersection:
                            continue
    
                        # if service.distance_weight != service.reuse_weight and cache_key not in special_weight_cached_paths:
                        #     special_weight_cached_paths[cache_key] = cached_path
                        #     continue
                        
                        if service.distance_weight != service.reuse_weight and len(cached_paths[cache_key])<4:
                            continue

                        # 3. 带宽分配检查（网络状态检查，与成本无关）
                        success, reason = self.bandwidth_manager.check_bandwidth_for_path(service, cached_path, service.edge_ids)
                        if not success:
                            continue
                                
                        suitable_path = cached_path
                        path_calc_time += 0  # 复用路径，不增加计算时间
                        break
                    
                    # 是否有可用路径
                    if suitable_path:
                        path = suitable_path
                    else:
                        # 缓存无可复用路径 → 重新计算最短路径
                        path_result = self.path_calculator.find_shortest_path(
                                    service.src, service.dst, service, failed_edges, service.edge_ids, congestion_cost=False, same_weight=True)
                        path_calc_time += 1

                        if path_result is not None:
                            path, path_cost = path_result
                            
                            # 记录边集合，便于后续快速做故障相交判断
                            edge_set = set(path)
                            # 确保cache_key在srlg_cached_paths中存在
                            srlg_cached_paths[cache_key]=(path, path_cost, edge_set)

                            # 检查路径是否已存在，避免重复添加
                            existing_paths = [existing_path for existing_path, _, _ in cached_paths[cache_key]]
                            
                            # 只有路径不存在时才添加
                            if path not in existing_paths:
                                cached_paths[cache_key].append((path, path_cost, edge_set)) 
                                # 仅保留成本最优的前5条候选
                                if len(cached_paths[cache_key]) > 10:
                                    cached_paths[cache_key].sort(key=lambda x: x[1])
                                    cached_paths[cache_key] = cached_paths[cache_key][:10]
                                elif len(cached_paths[cache_key]) > 1:
                                    cached_paths[cache_key].sort(key=lambda x: x[1])
                        else:
                            path = None

                else:
                    # 首次出现该 (src, dst, hops) 组合：计算最短路径并初始化缓存
                    path_result = self.path_calculator.find_shortest_path(
                                service.src, service.dst, service, failed_edges, service.edge_ids, congestion_cost=False, same_weight=True)
                    path_calc_time += 1

                    if path_result is not None:
                        path, path_cost = path_result

                        # 初始化该键的候选列表（携带边集合以便快速故障检查）
                        edge_set = set(path)
                        srlg_cached_paths[cache_key] = (path, path_cost, edge_set)
                        
                        cached_paths[cache_key] = [(path, path_cost, edge_set)]

                        # 标记该键在本SRLG已处理过
                        seen_keys.add(cache_key)
                    else:
                        path = None

            path_calc_time_cost += time.time() - sub_path_calc_time_cost

            # 带宽分配与结果构建
            final_cost = 0.0
            sub_res_assign_time_cost = time.time()
            if path is not None:
                success, reason, sub_res_assign_time, allocated_edges = self.bandwidth_manager.allocate_bandwidth_for_service(service, path, service.edge_ids, check_if)
                res_assign_time += sub_res_assign_time

                if success:
                    # 记录被修改的边，便于外层按"增量"方式恢复网络状态
                    modified_edges.update(allocated_edges)

                    # 计算最终路径代价（此处不考虑拥塞成本）
                    final_cost = self.path_calculator.calculate_path_cost(
                        path, service, service.edge_ids, congestion_cost=False, same_weight=False)
                    # print(final_cost,service.id)
                    # print(path)
                    result = PathResult(
                        service_id=service.id,
                        srlg_id=srlg_id,
                        original_hops=service.hops,
                        recovery_hops='|'.join(map(str, path)),
                        original_cost=original_cost,
                        recovery_cost=final_cost,
                        success=True,
                    )
                    results.append(result)
                    
                else:
                    # 带宽分配失败
                    result = PathResult(
                        service_id=service.id,
                        srlg_id=srlg_id,
                        original_hops=service.hops,
                        recovery_hops="",
                        original_cost=original_cost,
                        recovery_cost=final_cost,
                        success=False,
                        failure_reason=f"带宽分配失败: {reason}"
                    )
                    results.append(result)
            else:
                # 未找到可用路径
                result = PathResult(
                    service_id=service.id,
                    srlg_id=srlg_id,
                    original_hops=service.hops,
                    recovery_hops="",
                    original_cost=original_cost,
                    recovery_cost=final_cost,
                    success=False,
                    failure_reason="未找到可用路径"
                )
                results.append(result)
            
            res_assign_time_cost += time.time() - sub_res_assign_time_cost

        # 总耗时
        time_cost = time.time() - time_start
        
        return results, path_calc_time, res_assign_time, path_calc_time_cost, res_assign_time_cost, time_cost, modified_edges
        
         
    def save_results(self, results: List[PathResult], output_file: str):
        """保存结果到CSV文件"""
        # 按SRLG ID升序和业务ID升序排序
        def get_sort_key(result):
            return (result.srlg_id, result.service_id)
        
        # 排序结果
        sorted_results = sorted(results, key=get_sort_key)
        
        with open(output_file, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(['srlg_id', 'service_id', 'hops', 'cost'])
            
            for result in sorted_results:
                # 根据您的要求：hops保留新的恢复路径，失败时为空；cost保留新的恢复路径代价，失败时为2147483647
                hops = result.recovery_hops if result.success else ""
                cost = result.recovery_cost if result.success else 2147483647
                
                writer.writerow([
                    result.srlg_id,
                    result.service_id,
                    hops,
                    cost,
                ])
        print(f"  结果已保存到: {output_file}")
    
    def save_performance_stats(self, output_file: str):
        """保存性能统计到CSV文件"""
        with open(output_file, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow([
                'srlg_id', 'path_calc_time', 'res_assign_time', 'total_consume',
                'path_calc_time_cost', 'res_assign_time_cost', 'time_cost',
                'total_num', 'failed_num'
            ])
            
            for stats in self.performance_stats:
                writer.writerow([
                    stats.srlg_id,
                    stats.path_calc_time,
                    stats.res_assign_time,
                    f"{stats.total_consume:.5f}",
                    stats.path_calc_time_cost,
                    stats.res_assign_time_cost,
                    stats.time_cost,
                    stats.total_num,
                    stats.failed_num
                ])
        print(f"  性能统计已保存到: {output_file}")



    def save_time_stats(self, output_file: str, total_time_cost: float, srlg_time_cost: float):
        """保存成功率相关信息到TXT文件"""
        if not total_time_cost or not srlg_time_cost:
            print("  警告: 没有结果数据，无法保存运行时间")
            return
        
        # 写入文件
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write("=== 总算法运行时间 ===\n\n")
            f.write(f"总算法运行时间: {total_time_cost:.2f} 秒\n")
            f.write(f"SRLG算法运行时间: {srlg_time_cost:.2f} 秒\n")
            
        
        print(f"  总算法运行时间已保存到: {output_file}")

    def save_failure_analysis_report(self, results: List[PathResult], output_file: str):
        """保存详细的失败原因分析报告"""
        if not results:
            print("  警告: 没有结果数据，无法保存失败分析报告")
            return
        
        failed_results = [r for r in results if not r.success]
        if not failed_results:
            print("  没有失败案例，无需生成失败分析报告")
            return
        
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write("=== 大网网络生存性路由算法 - 业务失败原因分析报告 ===\n\n")
            
            # 总体失败统计
            f.write("1. 总体失败统计\n")
            f.write("-" * 50 + "\n")
            f.write(f"总处理数: {len(results)}\n")
            f.write(f"成功数: {len(results) - len(failed_results)}\n")
            f.write(f"失败数: {len(failed_results)}\n")
            f.write(f"总体成功率: {(len(results) - len(failed_results)) / len(results) * 100:.2f}%\n\n")
            
            # 按失败原因分组统计
            f.write("2. 按失败原因分组统计\n")
            f.write("-" * 50 + "\n")
            failure_reason_stats = {}
            for result in failed_results:
                reason = result.failure_reason if result.failure_reason else "未知原因"
                if reason not in failure_reason_stats:
                    failure_reason_stats[reason] = {'count': 0, 'services': set(), 'srlg_ids': set()}
                failure_reason_stats[reason]['count'] += 1
                failure_reason_stats[reason]['services'].add(result.service_id)
                failure_reason_stats[reason]['srlg_ids'].add(result.srlg_id)
            
            for reason, stats in sorted(failure_reason_stats.items(), key=lambda x: x[1]['count'], reverse=True):
                percentage = stats['count'] / len(failed_results) * 100
                f.write(f"失败原因: {reason}\n")
                f.write(f"  失败数量: {stats['count']} 个 ({percentage:.1f}%)\n")
                f.write(f"  涉及业务数: {len(stats['services'])} 个\n")
                f.write(f"  涉及SRLG数: {len(stats['srlg_ids'])} 个\n")
                f.write(f"  业务ID列表: {sorted(list(stats['services']))[:20]}{'...' if len(stats['services']) > 20 else ''}\n")
                f.write(f"  SRLG ID列表: {sorted(list(stats['srlg_ids']))[:10]}{'...' if len(stats['srlg_ids']) > 10 else ''}\n\n")
            
            # 按SRLG分组失败分析
            f.write("3. 按SRLG分组失败分析\n")
            f.write("-" * 50 + "\n")
            srlg_failure_stats = {}
            for result in failed_results:
                if result.srlg_id not in srlg_failure_stats:
                    srlg_failure_stats[result.srlg_id] = {'count': 0, 'services': set(), 'reasons': {}}
                srlg_failure_stats[result.srlg_id]['count'] += 1
                srlg_failure_stats[result.srlg_id]['services'].add(result.service_id)
                reason = result.failure_reason if result.failure_reason else "未知原因"
                if reason not in srlg_failure_stats[result.srlg_id]['reasons']:
                    srlg_failure_stats[result.srlg_id]['reasons'][reason] = 0
                srlg_failure_stats[result.srlg_id]['reasons'][reason] += 1
            
            for srlg_id in sorted(srlg_failure_stats.keys()):
                stats = srlg_failure_stats[srlg_id]
                f.write(f"SRLG {srlg_id}:\n")
                f.write(f"  失败数量: {stats['count']} 个\n")
                f.write(f"  涉及业务: {sorted(list(stats['services']))}\n")
                f.write(f"  失败原因分布:\n")
                for reason, count in sorted(stats['reasons'].items(), key=lambda x: x[1], reverse=True):
                    percentage = count / stats['count'] * 100
                    f.write(f"    {reason}: {count} 个 ({percentage:.1f}%)\n")
                f.write("\n")
            
            # 按业务分组失败分析
            f.write("4. 按业务分组失败分析\n")
            f.write("-" * 50 + "\n")
            service_failure_stats = {}
            for result in failed_results:
                if result.service_id not in service_failure_stats:
                    service_failure_stats[result.service_id] = {'count': 0, 'srlg_ids': set(), 'reasons': {}}
                service_failure_stats[result.service_id]['count'] += 1
                service_failure_stats[result.service_id]['srlg_ids'].add(result.srlg_id)
                reason = result.failure_reason if result.failure_reason else "未知原因"
                if reason not in service_failure_stats[result.service_id]['reasons']:
                    service_failure_stats[result.service_id]['reasons'][reason] = 0
                service_failure_stats[result.service_id]['reasons'][reason] += 1
            
            # 只显示失败次数较多的业务
            high_failure_services = {sid: stats for sid, stats in service_failure_stats.items() if stats['count'] >= 2}
            if high_failure_services:
                f.write(f"失败次数≥2的业务 (共{len(high_failure_services)}个):\n")
                for service_id in sorted(high_failure_services.keys()):
                    stats = high_failure_services[service_id]
                    f.write(f"业务 {service_id}:\n")
                    f.write(f"  失败次数: {stats['count']} 次\n")
                    f.write(f"  涉及SRLG: {sorted(list(stats['srlg_ids']))}\n")
                    f.write(f"  失败原因分布:\n")
                    for reason, count in sorted(stats['reasons'].items(), key=lambda x: x[1], reverse=True):
                        percentage = count / stats['count'] * 100
                        f.write(f"    {reason}: {count} 次 ({percentage:.1f}%)\n")
                    f.write("\n")
            else:
                f.write("没有业务失败次数≥2\n\n")
            
            # 改进建议
            f.write("5. 改进建议\n")
            f.write("-" * 50 + "\n")
            
            # 根据失败原因给出改进建议
            if "路径搜索失败" in failure_reason_stats:
                f.write("• 路径搜索失败较多，建议:\n")
                f.write("  - 优化路径搜索算法，增加备选路径数量\n")
                f.write("  - 考虑使用分段路径复用策略\n")
                f.write("  - 增加网络拓扑的连通性\n\n")
            
            if "资源分配失败" in failure_reason_stats:
                f.write("• 资源分配失败较多，建议:\n")
                f.write("  - 优化资源分配策略，考虑优先级排序\n")
                f.write("  - 增加网络带宽容量\n")
                f.write("  - 实现更智能的带宽预留机制\n\n")
            
            if "重新搜索失败" in failure_reason_stats:
                f.write("• 重新搜索失败较多，建议:\n")
                f.write("  - 改进候选路径生成策略\n")
                f.write("  - 考虑当前网络状态的实时更新\n")
                f.write("  - 优化路径可行性检查机制\n\n")
            
            if "迭代处理失败" in failure_reason_stats:
                f.write("• 迭代处理失败较多，建议:\n")
                f.write("  - 优化迭代式处理策略\n")
                f.write("  - 改进虚拟业务合并机制\n")
                f.write("  - 考虑更灵活的资源配置方案\n\n")
        
        print(f"  失败原因分析报告已保存到: {output_file}")

    def get_performance_summary(self):
        """获取性能时间统计摘要"""
        if not self.performance_stats:
            return {
                'sum_path_calc_time': 0,
                'min_path_calc_time': 0,
                'max_path_calc_time': 0,
                'sum_res_assign_time': 0,
                'min_res_assign_time': 0,
                'max_res_assign_time': 0,
                'sum_total_time': 0,
                'min_total_time': 0,
                'max_total_time': 0,
                'total_srlg_count': 0,
                'sum_path_calc_time_cost': 0,
                'min_path_calc_time_cost': 0,
                'max_path_calc_time_cost': 0,
                'sum_res_assign_time_cost': 0,
                'min_res_assign_time_cost': 0,
                'max_res_assign_time_cost': 0,
                'sum_time_cost': 0,
            }
        
        path_calc_times = [stats.path_calc_time for stats in self.performance_stats]
        res_assign_times = [stats.res_assign_time for stats in self.performance_stats]
        total_times = [stats.total_consume for stats in self.performance_stats]
        path_calc_time_costs = [stats.path_calc_time_cost for stats in self.performance_stats]
        res_assign_time_costs = [stats.res_assign_time_cost for stats in self.performance_stats]
        time_costs = [stats.time_cost for stats in self.performance_stats]
        srlg_count = len(self.performance_stats)
        
        return {
            'sum_path_calc_time': sum(path_calc_times),  # 总次数
            'min_path_calc_time': min(path_calc_times),  # 最小次数
            'max_path_calc_time': max(path_calc_times),  # 最大次数
            'sum_res_assign_time': sum(res_assign_times),  # 总次数
            'min_res_assign_time': min(res_assign_times),  # 最小次数
            'max_res_assign_time': max(res_assign_times),  # 最大次数
            'sum_total_time': sum(total_times),  # 题目秒
            'min_total_time': min(total_times),  # 题目秒
            'max_total_time': max(total_times),  # 题目秒
            'total_srlg_count': srlg_count,
            'sum_path_calc_time_cost': sum(path_calc_time_costs),  #路径运行时间
            'min_path_calc_time_cost': min(path_calc_time_costs),  #路径运行时间
            'max_path_calc_time_cost': max(path_calc_time_costs),  #路径运行时间
            'sum_res_assign_time_cost': sum(res_assign_time_costs),  #资源分配运行时间
            'min_res_assign_time_cost': min(res_assign_time_costs),  #资源分配运行时间
            'max_res_assign_time_cost': max(res_assign_time_costs),  #资源分配运行时间
            'sum_time_cost': sum(time_costs),  #总运行时间
        }

    def get_success_rate_summary(self, results: List[PathResult]):
        """获取成功率统计摘要"""
        if not results:
            return {
                'total_count': 0,
                'success_count': 0,
                'failure_count': 0,
                'success_rate': 0
            }
        
        total_count = len(results)
        success_count = sum(1 for r in results if r.success)
        failure_count = total_count - success_count
        success_rate = success_count / total_count * 100 if total_count > 0 else 0
        
        return {
            'total_count': total_count,
            'success_count': success_count,
            'failure_count': failure_count,
            'success_rate': success_rate
        }

    def get_resource_utilization_summary(self, results: List[PathResult]):
        """获取资源使用率统计摘要"""
        if not results:
            return {
                'overall_utilization_rate': 0,
                'high_load_edges': 0,
                'medium_load_edges': 0,
                'low_load_edges': 0,
                'unused_edges': 0,
                'total_edges': 0
            }
        
        # 计算全网总带宽
        total_network_bandwidth = sum(edge.bw for edge in self.topology.edges.values())
        print(f"\n=== 资源使用率计算过程检查 ===")
        print(f"全网总带宽: {total_network_bandwidth}")
        print(f"总结果数: {len(results)}")
        
        # 按业务分组结果
        service_results = {}
        for result in results:
            if result.service_id not in service_results:
                service_results[result.service_id] = []
            service_results[result.service_id].append(result)
        
        print(f"涉及的业务数: {len(service_results)}")
        
        # 初始化边使用情况统计
        edge_usage = {}
        for edge_id, edge in self.topology.edges.items():
            edge_usage[edge_id] = {
                'capacity': edge.bw,
                'used_bandwidth': 0,
                'service_count': 0
            }
        
        # 计算每个业务的资源消耗（按照公式：Σ((业务原始路径边数 + 业务重路由后路径新增边数) * 业务带宽)）
        total_resource_consumption = 0
        
        for service_id, service_result_list in service_results.items():
            # 获取业务信息
            service = None
            for s in self.service_manager.services:
                if s.id == service_id:
                    service = s
                    break
            
            if service is None:
                continue
            
            # 计算原始路径边数
            original_edge_count = len(service.edge_ids) if service.edge_ids else 0
            
            # 计算该业务在所有故障场景下的平均新增边数
            total_additional_edges = 0
            success_count = 0
            
            for result in service_result_list:
                if result.success:
                    success_count += 1
                    # 解析恢复路径边数
                    recovery_edge_ids = []
                    if result.recovery_hops:
                        try:
                            recovery_edge_ids = [int(x.strip()) for x in result.recovery_hops.split('|') if x.strip()]
                        except ValueError:
                            pass
                    
                    # 计算新增边数：重路由路径中不在原始路径中的边数
                    original_edge_set = set(service.edge_ids) if service.edge_ids else set()
                    recovery_edge_set = set(recovery_edge_ids)
                    additional_edges = len(recovery_edge_set - original_edge_set)
                    
                    total_additional_edges += additional_edges
            
            # 计算平均新增边数（只考虑成功的场景）
            avg_additional_edges = total_additional_edges / success_count if success_count > 0 else 0
            
            # 按照公式计算该业务的资源消耗：(业务原始路径边数 + 业务重路由后路径新增边数) * 业务带宽
            service_resource_consumption = (original_edge_count + avg_additional_edges) * service.bw
            total_resource_consumption += service_resource_consumption
            
            # 计算边使用情况：原始路径 + 恢复路径的带宽占用
            # 注意：如果恢复路径和原始路径有相同路段，则共享该路段的带宽（不重复计算）
            
            # 获取最佳恢复路径
            best_result = None
            for result in service_result_list:
                if result.success:
                    best_result = result
                    break
            
            # 确定最终使用的路径（原始路径 + 恢复路径，去重）
            final_path_edges = set()
            
            # 1. 添加原始路径的边（故障后仍然占用，不释放）
            if service.edge_ids:
                final_path_edges.update(service.edge_ids)
            
            # 2. 添加恢复路径的边（与原始路径共享的边不会重复计算）
            if best_result and best_result.success and best_result.recovery_hops:
                try:
                    recovery_edges = [int(x.strip()) for x in best_result.recovery_hops.split('|') if x.strip()]
                    final_path_edges.update(recovery_edges)
                except ValueError:
                    pass
            
            # 3. 为最终路径的每条边分配带宽（共享路段只计算一次）
            for edge_id in final_path_edges:
                if edge_id in edge_usage:
                    edge_usage[edge_id]['used_bandwidth'] += service.bw
                    edge_usage[edge_id]['service_count'] += 1
        
        # 按照公式计算重路由后资源使用率：Σ((业务原始路径边数 + 业务重路由后路径新增边数) * 业务带宽) / 全网边的总带宽
        overall_utilization_rate = (total_resource_consumption / total_network_bandwidth * 100) if total_network_bandwidth > 0 else 0
        
        print(f"总资源消耗: {total_resource_consumption}")
        print(f"全网总带宽: {total_network_bandwidth}")
        print(f"重路由后资源使用率: {overall_utilization_rate:.4f}%")
        
        # 统计边的使用情况
        high_load_edges = 0
        medium_load_edges = 0
        low_load_edges = 0
        unused_edges = 0
        
        for edge_info in edge_usage.values():
            utilization = (edge_info['used_bandwidth'] / edge_info['capacity'] * 100) if edge_info['capacity'] > 0 else 0
            
            if utilization > 80:
                high_load_edges += 1
            elif utilization > 50:
                medium_load_edges += 1
            elif utilization > 0:
                low_load_edges += 1
            else:
                unused_edges += 1
        
        return {
            'overall_utilization_rate': overall_utilization_rate,
            'high_load_edges': high_load_edges,
            'medium_load_edges': medium_load_edges,
            'low_load_edges': low_load_edges,
            'unused_edges': unused_edges,
            'total_edges': len(edge_usage),
            'total_resource_consumption': total_resource_consumption
        }
    
    def _save_cached_paths(self, cached_paths: Dict, result_dir: str, example_name: str):
        """
        保存缓存的路径池到文件
        
        Args:
            cached_paths: 缓存的路径池 {(src, dst, hops): [(path, cost, edge_set), ...]}
            result_dir: 结果目录路径
            example_name: 网络名称
        """
        if not cached_paths:
            print("  没有缓存路径需要保存")
            return
        
        # 确保结果目录存在
        os.makedirs(result_dir, exist_ok=True)
        
        # 保存为pickle格式
        pickle_file = os.path.join(result_dir, f"cached_paths_{example_name}.pkl")
        with open(pickle_file, 'wb') as f:
            pickle.dump(cached_paths, f)
        
        print(f"  缓存路径池已保存到: {pickle_file} (共 {len(cached_paths)} 个键)")
    
    def _load_cached_paths(self, result_dir: str, example_name: str) -> Optional[Dict]:
        """
        从文件加载缓存的路径池
        
        Args:
            result_dir: 结果目录路径
            example_name: 网络名称
            
        Returns:
            Dict or None: 缓存的路径池，如果加载失败返回None
        """
        pickle_file = os.path.join(result_dir, f"cached_paths_{example_name}.pkl")
        
        if not os.path.exists(pickle_file):
            print(f"  找不到缓存路径文件: {pickle_file}")
            return None
        
        try:
            with open(pickle_file, 'rb') as f:
                cached_paths = pickle.load(f)
            print(f"  成功加载缓存路径池 (共 {len(cached_paths)} 个键)")
            return cached_paths
        except Exception as e:
            print(f"  加载缓存路径池失败: {e}")
            return None
 
 


