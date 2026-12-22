#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
增量恢复模块
实现网络资源变化时的动态恢复策略
"""

import time
import os
from typing import Dict, List, Set, Tuple, Optional
from dataclasses import dataclass
from collections import defaultdict
import heapq

from .network import NetworkTopology
from .service import Service
from .path import PathResult


@dataclass
class ResourceChangeEvent:
    """
    资源变化事件数据结构
    
    Attributes:
        change_type (str): 变化类型 ('link_failure', 'bandwidth_increase', 'bandwidth_decrease')
        affected_edges (Set[int]): 受影响的边ID集合
        affected_srlgs (Set[int]): 受影响的SRLG组ID集合
        bandwidth_delta (Dict[int, int]): 带宽变化量 {edge_id: delta}
        timestamp (float): 事件时间戳
        priority (int): 事件优先级 (1=最高, 3=最低)
    """
    change_type: str
    affected_edges: Set[int]
    affected_srlgs: Set[int]
    bandwidth_delta: Dict[int, int]
    timestamp: float
    priority: int = 1


@dataclass
class RecoveryResult:
    """
    恢复结果数据结构
    
    Attributes:
        event_id (str): 事件ID
        affected_services (List[Service]): 受影响的业务列表
        recovery_strategy (str): 采用的恢复策略
        success_count (int): 成功恢复的业务数量
        failure_count (int): 恢复失败的业务数量
        execution_time (float): 执行时间（秒）
        path_cache_hits (int): 路径缓存命中次数
        incremental_recalculations (int): 增量重算次数
        optimized_service_count (int): 成功优化/迁移的业务数量
        total_cost_reduction (float): 成本降低总量
    """
    event_id: str
    affected_services: List[Service]
    recovery_strategy: str
    success_count: int
    failure_count: int
    execution_time: float
    path_cache_hits: int
    incremental_recalculations: int
    total_path_cost: float = 0.0
    optimized_service_count: int = 0
    total_cost_reduction: float = 0.0


class IncrementalRecoveryManager:
    """
    增量恢复管理器
    
    负责检测网络资源变化，识别受影响的SRLG和业务，并执行相应的恢复策略。
    支持链路故障、带宽增减等不同类型的资源变化处理。
    """
    
    def __init__(
        self,
        topology: NetworkTopology,
        path_calculator,
        bandwidth_manager,
        enable_path_cache: bool = True,
        bandwidth_increase_strategy: str = "path_migration"
    ):
        """
        初始化增量恢复管理器
        
        Args:
            topology (NetworkTopology): 网络拓扑实例
            path_calculator: 路径计算器实例
            bandwidth_manager: 带宽管理器实例
        """
        self.topology = topology
        self.path_calculator = path_calculator
        self.bandwidth_manager = bandwidth_manager
        
        # 事件管理
        self.pending_events: List[ResourceChangeEvent] = []
        self.event_history: List[RecoveryResult] = []
        
        # 缓存管理：格式为 {(src, dst, hops): [(path, cost, edge_set), ...]}
        self.enable_path_cache = enable_path_cache
        self.path_cache: Dict[Tuple[int, int, str], List[Tuple[List[int], float, Set[int]]]] = {}
        self.cache_hit_count = 0
        self.cache_miss_count = 0
        
        # 路径搜索统计
        self.path_search_count = 0  # 总路径搜索次数

        # 带宽增加策略
        valid_strategies = {"path_migration", "path_search"}
        if bandwidth_increase_strategy not in valid_strategies:
            raise ValueError(f"bandwidth_increase_strategy 必须是 {valid_strategies} 之一")
        self.bandwidth_increase_strategy = bandwidth_increase_strategy
        
        # 业务优先级映射
        self.service_priorities: Dict[int, int] = {}  # {service_id: priority}
        
        # 恢复策略配置
        self.recovery_strategies = {
            'link_failure': self._handle_link_failure,
            'bandwidth_increase': self._handle_bandwidth_increase,
            'bandwidth_decrease': self._handle_bandwidth_decrease
        }
    
    def detect_resource_changes(self, previous_state: Dict, current_state: Dict) -> List[ResourceChangeEvent]:
        """
        检测网络资源变化
        
        Args:
            previous_state: 之前的网络状态
            current_state: 当前的网络状态
            
        Returns:
            List[ResourceChangeEvent]: 检测到的资源变化事件列表
        """
        events = []
        
        # 检测链路故障
        previous_edges = set(previous_state.get('edge_states', {}).keys())
        current_edges = set(current_state.get('edge_states', {}).keys())
        failed_edges = previous_edges - current_edges
        
        if failed_edges:
            affected_srlgs = self._get_srlgs_by_edges(failed_edges)
            event = ResourceChangeEvent(
                change_type='link_failure',
                affected_edges=failed_edges,
                affected_srlgs=affected_srlgs,
                bandwidth_delta={},
                timestamp=time.time(),
                priority=1  # 链路故障优先级最高
            )
            events.append(event)
        
        # 检测带宽变化
        bandwidth_changes = self._detect_bandwidth_changes(previous_state, current_state)
        for change_type, affected_edges, bandwidth_delta in bandwidth_changes:
            affected_srlgs = self._get_srlgs_by_edges(affected_edges)
            priority = 2 if change_type == 'bandwidth_decrease' else 3
            
            event = ResourceChangeEvent(
                change_type=change_type,
                affected_edges=affected_edges,
                affected_srlgs=affected_srlgs,
                bandwidth_delta=bandwidth_delta,
                timestamp=time.time(),
                priority=priority
            )
            events.append(event)
        
        return events
    
    def _get_srlgs_by_edges(self, edge_ids: Set[int]) -> Set[int]:
        """
        根据边ID获取相关的SRLG组
        
        Args:
            edge_ids: 边ID集合
            
        Returns:
            Set[int]: SRLG组ID集合
        """
        affected_srlgs = set()
        for edge_id in edge_ids:
            edge = self.topology.get_edge(edge_id)
            if edge:
                affected_srlgs.add(edge.srlg)
        return affected_srlgs
    
    def _detect_bandwidth_changes(self, previous_state: Dict, current_state: Dict) -> List[Tuple[str, Set[int], Dict[int, int]]]:
        """
        检测带宽变化
        
        Args:
            previous_state: 之前的网络状态
            current_state: 当前的网络状态
            
        Returns:
            List[Tuple[str, Set[int], Dict[int, int]]]: 带宽变化列表
        """
        changes = []
        previous_edges = previous_state.get('edge_states', {})
        current_edges = current_state.get('edge_states', {})
        
        bandwidth_increases = set()
        bandwidth_decreases = set()
        bandwidth_delta = {}
        
        # 检查所有边的带宽变化
        all_edges = set(previous_edges.keys()) | set(current_edges.keys())
        
        for edge_id in all_edges:
            prev_bw = previous_edges.get(edge_id, {}).get('used_bw', 0)
            curr_bw = current_edges.get(edge_id, {}).get('used_bw', 0)
            
            if prev_bw != curr_bw:
                delta = curr_bw - prev_bw
                bandwidth_delta[edge_id] = delta
                
                if delta > 0:
                    bandwidth_increases.add(edge_id)
                else:
                    bandwidth_decreases.add(edge_id)
        
        # 生成变化事件
        if bandwidth_increases:
            changes.append(('bandwidth_increase', bandwidth_increases, 
                          {eid: bandwidth_delta[eid] for eid in bandwidth_increases}))
        
        if bandwidth_decreases:
            changes.append(('bandwidth_decrease', bandwidth_decreases, 
                          {eid: bandwidth_delta[eid] for eid in bandwidth_decreases}))
        
        return changes
    
    def process_recovery_events(self, events: List[ResourceChangeEvent], 
                               affected_services: Dict[int, List[Service]]) -> List[RecoveryResult]:
        """
        处理恢复事件
        
        Args:
            events: 资源变化事件列表
            affected_services: 受影响的业务 {srlg_id: [services]}
            
        Returns:
            List[RecoveryResult]: 恢复结果列表
        """
        results = []
        
        # 按优先级排序事件
        sorted_events = sorted(events, key=lambda e: e.priority)
        
        for event in sorted_events:
            start_time = time.time()
            
            # 获取受影响的业务
            affected_services_list = []
            for srlg_id in event.affected_srlgs:
                if srlg_id in affected_services:
                    affected_services_list.extend(affected_services[srlg_id])
            
            print(f"  处理资源变化事件: {event.change_type}, 影响 {len(affected_services_list)} 个业务")
            
            if not affected_services_list:
                print(f"    没有业务受到影响，跳过处理")
                continue
            
            # 执行恢复策略
            strategy_func = self.recovery_strategies.get(event.change_type)
            if strategy_func:
                recovery_result = strategy_func(event, affected_services_list)
                execution_time = time.time() - start_time
                recovery_result.execution_time = execution_time
                results.append(recovery_result)
                # 保存到历史记录
                self.event_history.append(recovery_result)
            else:
                print(f"    未知的恢复策略: {event.change_type}")
                continue
            
            print(f"    恢复完成，耗时: {execution_time:.2f} 秒")
        
        return results
    
    def _handle_link_failure(self, event: ResourceChangeEvent, affected_services: List[Service]) -> RecoveryResult:
        """
        处理链路故障恢复
        
        参考实际计算中的搜索方法，先检查本SRLG内缓存，再检查全局缓存池，最后才重新计算
        
        Args:
            event: 资源变化事件
            affected_services: 受影响的业务列表
            
        Returns:
            RecoveryResult: 恢复结果
        """
        print(f"    执行链路故障恢复策略")
        
        success_count = 0
        failure_count = 0
        path_cache_hits = 0
        incremental_recalculations = 0
        total_path_cost = 0.0
        optimized_service_count = 0
        total_cost_reduction = 0.0
        optimized_service_count = 0
        total_cost_reduction = 0.0
        
        # 按业务优先级排序
        sorted_services = self._sort_services_by_priority(affected_services)
        
        # 本SRLG内缓存的路径，只进行带宽检查直接复用
        srlg_cached_paths = {}
        # 本SRLG内已出现过的 (src,dst,hops) 键
        seen_keys = set()
        
        for service in sorted_services:
            cache_key = (service.src, service.dst, service.hops)
            recovery_path = None
            recovery_cost = None
            
            # 获取业务最原始的路径（用于成本计算）
            original_path = []
            if service.hops:
                original_path = [int(edge_id) for edge_id in service.hops.split('|')]
            
            # 1. 首先检查本SRLG内的缓存路径
            if self.enable_path_cache and cache_key in srlg_cached_paths:
                cached_path, _, _ = srlg_cached_paths[cache_key]
                # 检查带宽是否足够
                success, reason = self.bandwidth_manager.check_bandwidth_for_path(service, cached_path, service.edge_ids)
                if success:
                    recovery_path = cached_path
                    path_cache_hits += 1
            
            # 2. 如果本SRLG缓存未命中，检查全局缓存池
            if recovery_path is None and self.enable_path_cache:
                if cache_key in self.path_cache:
                    is_first_encounter = cache_key not in seen_keys
                    if is_first_encounter:
                        seen_keys.add(cache_key)
                    
                    # 遍历全局缓存中的路径（按成本从小到大排序）
                    print(f"      全局缓存池中的路径数量: {len(self.path_cache[cache_key])}")
                    for cached_path, _, edge_set in self.path_cache[cache_key]:
                        # 快速检查是否与故障边相交
                        intersection = edge_set & event.affected_edges
                        if intersection:
                            continue
                        
                        # 检查带宽是否足够
                        success, reason = self.bandwidth_manager.check_bandwidth_for_path(service, cached_path, service.edge_ids)
                        if success:
                            recovery_path = cached_path
                            path_cache_hits += 1
                            break
                    
                    # 如果有可用路径，更新本SRLG缓存
                    if recovery_path:
                        edge_set = set(recovery_path)
                        # 重新计算当前状态下的路径成本，使用最原始路径作为original_edges
                        current_cost = self.path_calculator.calculate_path_cost(
                            recovery_path, service, original_path, congestion_cost=False
                        )
                        srlg_cached_paths[cache_key] = (recovery_path, current_cost, edge_set)
            
            # 3. 如果全局缓存也未命中，重新计算最短路径
            if recovery_path is None:
                print(f"      业务 {service.id} 缓存未命中，执行增量重算")
                # 只有在真正执行路径计算时才增加搜索次数
                self.path_search_count += 1
                # 使用最原始路径作为original_edges，确保重用成本计算正确
                path_result = self.path_calculator.find_shortest_path(
                    service.src, service.dst, service, event.affected_edges, original_path, 
                    congestion_cost=False, same_weight=True)
                incremental_recalculations += 1
                
                if path_result:
                    recovery_path, path_cost = path_result
                    edge_set = set(recovery_path)
                    
                    # 更新本SRLG缓存
                    if self.enable_path_cache:
                        srlg_cached_paths[cache_key] = (recovery_path, path_cost, edge_set)
                        self._store_path_in_global_cache(cache_key, recovery_path, path_cost)
                else:
                    print(f"      业务 {service.id} 无法找到恢复路径")
                    failure_count += 1
                    continue
            
            # 无论路径来自缓存还是重新计算，都重新计算当前网络状态下的真实成本
            if recovery_path:
                # 使用最原始路径作为original_edges，确保重用成本计算正确
                recovery_cost = self.path_calculator.calculate_path_cost(
                    recovery_path, service, original_path, congestion_cost=False
                )
            
            # 4. 分配带宽
            success, reason = self._allocate_recovery_bandwidth(service, recovery_path)
            if success:
                success_count += 1
                print(f"      业务 {service.id} 恢复成功")
                total_path_cost += recovery_cost
            else:
                # 分配失败，重新搜索可用路径
                print(f"      业务 {service.id} 带宽分配失败 ({reason})，重新搜索可用路径")
                self.path_search_count += 1
                incremental_recalculations += 1
                # 传入故障边集合，确保避开故障边和带宽不足的边
                alternative_path = self._find_alternative_path_with_bandwidth(service, recovery_path, event.affected_edges)
                if alternative_path:
                    # 尝试分配替代路径
                    success2, reason2 = self._allocate_recovery_bandwidth(service, alternative_path)
                    if success2:
                        success_count += 1
                        print(f"      业务 {service.id} 成功切换到替代路径")
                        # 使用最原始路径作为original_edges，确保重用成本计算正确
                        alternative_cost = self.path_calculator.calculate_path_cost(
                            alternative_path, service, original_path, congestion_cost=False
                        )
                        total_path_cost += alternative_cost
                    else:
                        failure_count += 1
                        print(f"      业务 {service.id} 替代路径也分配失败: {reason2}")
                else:
                    failure_count += 1
                    print(f"      业务 {service.id} 无法找到替代路径")
        
        return RecoveryResult(
            event_id=f"link_failure_{int(event.timestamp)}",
            affected_services=affected_services,
            recovery_strategy="link_failure_recovery",
            success_count=success_count,
            failure_count=failure_count,
            execution_time=0.0,  # 将在外部设置
            path_cache_hits=path_cache_hits,
            incremental_recalculations=incremental_recalculations,
            total_path_cost=total_path_cost
        )
    
    def _handle_bandwidth_increase(self, event: ResourceChangeEvent, affected_services: List[Service]) -> RecoveryResult:
        """
        根据配置选择带宽增加处理策略
        """
        if self.bandwidth_increase_strategy == "path_search":
            return self._handle_bandwidth_increase_via_path_search(event, affected_services)
        return self._handle_bandwidth_increase_via_migration(event, affected_services)

    def _handle_bandwidth_increase_via_migration(self, event: ResourceChangeEvent, affected_services: List[Service]) -> RecoveryResult:
        """
        处理带宽增加优化
        
        Args:
            event: 资源变化事件
            affected_services: 受影响的业务列表
            
        Returns:
            RecoveryResult: 恢复结果
        """
        print(f"    执行带宽增加路径迁移策略")
        
        success_count = 0
        failure_count = 0
        path_cache_hits = 0
        incremental_recalculations = 0
        total_path_cost = 0.0
        optimized_service_count = 0
        total_cost_reduction = 0.0
        
        # 按起终点对分组业务
        services_by_pair = defaultdict(list)
        for service in affected_services:
            pair_key = (service.src, service.dst)
            services_by_pair[pair_key].append(service)
        
        print(f"    共 {len(services_by_pair)} 个起终点对需要优化")
        
        # 对每个起终点对进行处理
        for (src, dst), services in services_by_pair.items():
            print(f"    处理起终点对 ({src}, {dst})，共 {len(services)} 个业务")
            
            # 计算每个业务的当前路径成本
            service_paths_costs = []
            for service in services:
                # 获取业务最原始的路径（用于成本比较）
                original_path = []
                if service.hops:
                    original_path = [int(edge_id) for edge_id in service.hops.split('|')]
                
                # 当前路径：如果service.edge_ids为空，使用原始路径
                current_path = service.edge_ids if service.edge_ids else original_path
                
                # 当前路径的成本计算：相对于最原始路径计算成本
                current_cost = 0.0
                if current_path:
                    current_cost = self.path_calculator.calculate_path_cost(
                        current_path, service, original_path, congestion_cost=False, same_weight=True
                    )
                
                service_paths_costs.append((service, current_path, current_cost, original_path))
            
            # 按成本从高到低排序
            service_paths_costs.sort(key=lambda x: x[2], reverse=True)
            
            # 尝试将高成本业务迁移到低成本路径或重新计算最优路径
            for i, (high_cost_service, high_cost_path, high_cost, high_original_path) in enumerate(service_paths_costs):
                best_path = None
                best_cost = high_cost
                best_method = "保持当前路径"
                candidates = []  # 存储候选路径: [(path, cost, method)]
                
                # 策略1: 先尝试重新计算最优路径（会先检查缓存池）
                recalculated_path, used_cache = self._find_optimal_path_with_increased_bandwidth(
                    high_cost_service, event.affected_edges, high_original_path
                )
                # 更新统计信息：只有真正进行路径搜索时才增加计数，使用缓存时不增加
                if used_cache:
                    # 使用缓存，不增加增量重算次数
                    path_cache_hits += 1
                else:
                    # 没有使用缓存，进行了路径搜索，才增加增量重算次数
                    if recalculated_path is not None:  # 找到了路径，说明进行了搜索
                        self.path_search_count += 1
                        incremental_recalculations += 1
                
                if recalculated_path and recalculated_path != high_cost_path:
                    # 检查重新计算的路径是否可用
                    if self._is_path_available(recalculated_path, high_cost_service, event.affected_edges):
                        recalculated_cost = self.path_calculator.calculate_path_cost(
                            recalculated_path, high_cost_service, high_original_path, 
                            congestion_cost=False, same_weight=True
                        )
                        
                        if recalculated_cost < high_cost * 0.95:  # 至少5%的改善
                            candidates.append((recalculated_path, recalculated_cost, "重新计算路径"))
                            print(f"      业务 {high_cost_service.id} 通过重新计算找到候选路径: {high_cost:.2f} -> {recalculated_cost:.2f}")
                
                # 策略2: 尝试迁移到其他业务的更低成本路径
                for j, (low_cost_service, low_cost_path, low_cost, low_original_path) in enumerate(service_paths_costs):
                    if i == j:
                        continue
                    
                    # 重新计算low_cost_path对于high_cost_service的恢复路径成本
                    # 使用high_original_path作为original_edges，确保重用成本计算正确
                    recovery_cost_for_high = self.path_calculator.calculate_path_cost(
                        low_cost_path, high_cost_service, high_original_path, congestion_cost=False, same_weight=True
                    )
                    
                    # 如果恢复路径的成本确实更低
                    if recovery_cost_for_high < high_cost * 0.95:  # 至少5%的改善
                        # 检查低成本路径是否可以为高成本业务所用
                        if self._is_path_available(low_cost_path, high_cost_service, event.affected_edges):
                            candidates.append((low_cost_path, recovery_cost_for_high, f"迁移到业务 {low_cost_service.id} 的路径"))
                            print(f"      业务 {high_cost_service.id} 通过迁移找到候选路径: {high_cost:.2f} -> {recovery_cost_for_high:.2f}")
                
                # 从候选路径中选择成本最低的
                if candidates:
                    # 按成本排序，选择最优的
                    candidates.sort(key=lambda x: x[1])
                    best_path, best_cost, best_method = candidates[0]
                    
                    # 尝试分配最佳路径
                    success, reason = self._allocate_recovery_bandwidth(high_cost_service, best_path)
                    if success:
                        high_cost_service.edge_ids = best_path
                        success_count += 1
                        optimized_service_count += 1
                        total_path_cost += best_cost
                        total_cost_reduction += max(0.0, high_cost - best_cost)
                        print(f"      业务 {high_cost_service.id} 采用 {best_method} (成本: {best_cost:.2f})")
                    else:
                        # 分配失败，尝试下一个候选路径
                        print(f"      业务 {high_cost_service.id} 最佳路径分配失败: {reason}，尝试其他候选路径")
                        allocated = False
                        for path, cost, method in candidates[1:]:
                            success, reason = self._allocate_recovery_bandwidth(high_cost_service, path)
                            if success:
                                high_cost_service.edge_ids = path
                                success_count += 1
                                optimized_service_count += 1
                                total_path_cost += cost
                                total_cost_reduction += max(0.0, high_cost - cost)
                                print(f"      业务 {high_cost_service.id} 采用 {method} (成本: {cost:.2f})")
                                allocated = True
                                break
                        
                        if not allocated:
                            # 所有候选路径都分配失败，保持当前路径
                            success_count += 1
                            total_path_cost += high_cost
                            print(f"      业务 {high_cost_service.id} 所有候选路径分配失败，保持当前路径")
                else:
                    # 如果没有找到候选路径，保持当前路径
                    success_count += 1
                    total_path_cost += high_cost

        print(f"    带宽增加优化统计: 成功迁移 {optimized_service_count} 个业务，累计成本降低 {total_cost_reduction:.2f}")
        
        return RecoveryResult(
            event_id=f"bandwidth_increase_{int(event.timestamp)}",
            affected_services=affected_services,
            recovery_strategy="bandwidth_increase_optimization",
            success_count=success_count,
            failure_count=failure_count,
            execution_time=0.0,
            path_cache_hits=path_cache_hits,
            incremental_recalculations=incremental_recalculations,
            total_path_cost=total_path_cost,
            optimized_service_count=optimized_service_count,
            total_cost_reduction=total_cost_reduction
        )

    def _handle_bandwidth_increase_via_path_search(self, event: ResourceChangeEvent, affected_services: List[Service]) -> RecoveryResult:
        """
        处理带宽增加场景下的路径搜索优化
        """
        print(f"    执行带宽增加路径搜索策略")

        success_count = 0
        failure_count = 0
        path_cache_hits = 0
        incremental_recalculations = 0
        total_path_cost = 0.0
        optimized_service_count = 0
        total_cost_reduction = 0.0

        for service in affected_services:
            # 获取最原始路径
            original_path = []
            if service.hops:
                original_path = [int(edge_id) for edge_id in service.hops.split('|')]

            current_path = service.edge_ids if service.edge_ids else original_path
            current_cost = 0.0
            if current_path:
                current_cost = self.path_calculator.calculate_path_cost(
                    current_path, service, original_path, congestion_cost=False
                )

            chosen_path = current_path
            chosen_cost = current_cost

            # 搜索带宽增加后的最优路径
            # 使用最原始路径（service.hops）作为搜索基准，确保与成本计算一致
            optimal_path, used_cache = self._find_optimal_path_with_increased_bandwidth(service, event.affected_edges, original_path)
            # 更新统计信息：只有真正进行路径搜索时才增加计数，使用缓存时不增加
            if used_cache:
                # 使用缓存，不增加增量重算次数
                path_cache_hits += 1
            else:
                # 没有使用缓存，进行了路径搜索，才增加增量重算次数
                if optimal_path is not None:  # 找到了路径，说明进行了搜索
                    incremental_recalculations += 1
                    self.path_search_count += 1  # 更新类的路径搜索计数

            if optimal_path and optimal_path != current_path:
                success, reason = self._allocate_recovery_bandwidth(service, optimal_path)
                if success:
                    new_cost = self.path_calculator.calculate_path_cost(
                        optimal_path, service, original_path, congestion_cost=False
                    )
                    chosen_path = optimal_path
                    chosen_cost = new_cost
                    service.edge_ids = optimal_path

                    if new_cost + 1e-6 < current_cost:
                        optimized_service_count += 1
                        total_cost_reduction += (current_cost - new_cost)
                    print(f"      业务 {service.id} 通过路径搜索优化成本: {current_cost:.2f} -> {new_cost:.2f}")
                else:
                    print(f"      业务 {service.id} 路径搜索分配失败: {reason}，保持原路径")

            success_count += 1
            total_path_cost += chosen_cost

        print(f"    路径搜索优化统计: 成功优化 {optimized_service_count} 个业务，累计成本降低 {total_cost_reduction:.2f}")

        return RecoveryResult(
            event_id=f"bandwidth_increase_search_{int(event.timestamp)}",
            affected_services=affected_services,
            recovery_strategy="bandwidth_increase_path_search",
            success_count=success_count,
            failure_count=failure_count,
            execution_time=0.0,
            path_cache_hits=path_cache_hits,
            incremental_recalculations=incremental_recalculations,
            total_path_cost=total_path_cost,
            optimized_service_count=optimized_service_count,
            total_cost_reduction=total_cost_reduction
        )
    
    def _handle_bandwidth_decrease(self, event: ResourceChangeEvent, affected_services: List[Service]) -> RecoveryResult:
        """
        处理带宽减少恢复
        
        Args:
            event: 资源变化事件
            affected_services: 受影响的业务列表
            
        Returns:
            RecoveryResult: 恢复结果
        """
        print(f"    执行带宽减少恢复策略")
        
        success_count = 0
        failure_count = 0
        path_cache_hits = 0
        total_path_cost = 0.0
        incremental_recalculations = 0
        
        # 按业务优先级排序
        sorted_services = self._sort_services_by_priority(affected_services)
        
        # 缓存已搜索的替代路径，避免重复搜索相同的 (src, dst, hops) 组合
        alternative_path_cache = {} if self.enable_path_cache else None  # {(src, dst, hops): alternative_path}
        
        for service in sorted_services:
            current_path = service.edge_ids
            
            # 获取业务最原始的路径（用于成本计算）
            original_path = []
            if service.hops:
                original_path = [int(edge_id) for edge_id in service.hops.split('|')]
            
            # 检查当前路径是否仍然满足带宽需求
            if self._is_path_bandwidth_sufficient(service, current_path):
                # 路径仍然可用
                success_count += 1
                # 使用最原始路径作为original_edges，确保重用成本计算正确
                current_cost = self.path_calculator.calculate_path_cost(
                    current_path, service, original_path, congestion_cost=False
                )
                total_path_cost += current_cost
                print(f"      业务 {service.id} 当前路径仍然可用")
            else:
                # 需要寻找新路径
                print(f"      业务 {service.id} 当前路径带宽不足，寻找替代路径")
                
                # 构建缓存键
                cache_key = (service.src, service.dst, service.hops)
                
                alternative_path = None
                alternative_path_cost_hint = None
                
                # 1. 检查事件内缓存
                if self.enable_path_cache and alternative_path_cache is not None and cache_key in alternative_path_cache:
                    alternative_path = alternative_path_cache[cache_key]
                    path_cache_hits += 1
                    print(f"      业务 {service.id} 使用事件级缓存的替代路径")
                # 2. 检查全局缓存池（包括预加载缓存）
                elif self.enable_path_cache and cache_key in self.path_cache:
                    for cached_path, cached_cost, edge_set in sorted(self.path_cache[cache_key], key=lambda x: x[1]):
                        if edge_set & event.affected_edges:
                            continue
                        if not self._is_path_bandwidth_sufficient(service, cached_path):
                            continue
                        alternative_path = list(cached_path)
                        alternative_path_cost_hint = cached_cost
                        alternative_path_cache[cache_key] = alternative_path
                        path_cache_hits += 1
                        print(f"      业务 {service.id} 使用全局缓存路径")
                        break
                
                # 3. 缓存无命中，执行增量重算
                if alternative_path is None:
                    self.path_search_count += 1  # 增加路径搜索次数
                    path_result = self._find_alternative_path(service, event.affected_edges)
                    incremental_recalculations += 1
                    if path_result:
                        alternative_path, alternative_path_cost_hint = path_result
                        if self.enable_path_cache and alternative_path_cache is not None:
                            alternative_path_cache[cache_key] = alternative_path
                        self._store_path_in_global_cache(cache_key, alternative_path, alternative_path_cost_hint)
                
                if alternative_path:
                    # 直接尝试分配新路径带宽（不释放原路径）
                    success, reason = self._allocate_recovery_bandwidth(service, alternative_path)
                    if success:
                        service.edge_ids = alternative_path
                        success_count += 1
                        # 使用最原始路径作为original_edges，确保重用成本计算正确
                        alt_cost = self.path_calculator.calculate_path_cost(
                            alternative_path, service, original_path, congestion_cost=False
                        )
                        if alternative_path_cost_hint is None:
                            alternative_path_cost_hint = alt_cost
                        self._store_path_in_global_cache(cache_key, alternative_path, alternative_path_cost_hint)
                        total_path_cost += alt_cost
                        print(f"      业务 {service.id} 成功切换到替代路径")
                    else:
                        # 分配失败，重新搜索可用路径
                        print(f"      业务 {service.id} 替代路径分配失败 ({reason})，重新搜索可用路径")
                        self.path_search_count += 1
                        incremental_recalculations += 1
                        # 传入受影响的边集合，确保避开带宽不足的边和受影响边
                        second_alternative_path = self._find_alternative_path_with_bandwidth(service, alternative_path, event.affected_edges)
                        if second_alternative_path:
                            # 尝试分配第二条替代路径
                            success2, reason2 = self._allocate_recovery_bandwidth(service, second_alternative_path)
                            if success2:
                                service.edge_ids = second_alternative_path
                                success_count += 1
                                # 使用最原始路径作为original_edges，确保重用成本计算正确
                                second_alt_cost = self.path_calculator.calculate_path_cost(
                                    second_alternative_path, service, original_path, congestion_cost=False
                                )
                                self._store_path_in_global_cache(cache_key, second_alternative_path, second_alt_cost)
                                total_path_cost += second_alt_cost
                                print(f"      业务 {service.id} 成功切换到第二条替代路径")
                            else:
                                failure_count += 1
                                print(f"      业务 {service.id} 第二条替代路径也分配失败: {reason2}")
                        else:
                            failure_count += 1
                            print(f"      业务 {service.id} 无法找到第二条替代路径")
                else:
                    failure_count += 1
                    print(f"      业务 {service.id} 无法找到替代路径")
        
        return RecoveryResult(
            event_id=f"bandwidth_decrease_{int(event.timestamp)}",
            affected_services=affected_services,
            recovery_strategy="bandwidth_decrease_recovery",
            success_count=success_count,
            failure_count=failure_count,
            execution_time=0.0,
            path_cache_hits=path_cache_hits,
            incremental_recalculations=incremental_recalculations,
            total_path_cost=total_path_cost
        )
    
    def _sort_services_by_priority(self, services: List[Service]) -> List[Service]:
        """
        按业务优先级排序
        
        排序规则：
        1. 带宽从大到小
        2. 起点编号从小到大
        3. ID从小到大
        
        Args:
            services: 业务列表
            
        Returns:
            List[Service]: 排序后的业务列表
        """
        def priority_key(service):
            # 按带宽降序，起点升序，ID升序
            return (-service.bw, service.src, service.id)
        
        return sorted(services, key=priority_key)
    
    def _is_path_available(self, path: List[int], service: Service, failed_edges: Set[int]) -> bool:
        """
        检查路径是否可用
        
        Args:
            path: 路径边ID列表
            service: 业务对象
            failed_edges: 故障边集合
            
        Returns:
            bool: 路径是否可用
        """
        if not path:
            return False
        
        for edge_id in path:
            if edge_id in failed_edges:
                return False
            
            edge = self.topology.get_edge(edge_id)
            if not edge:
                return False
            
            # 检查带宽约束
            if edge.used_bw + service.bw > edge.bw:
                return False
        
        return True
    
    def _incremental_path_recalculation(self, service: Service, failed_edges: Set[int], original_path: List[int] = None) -> Optional[Tuple[List[int], float]]:
        """
        增量路径重算
        
        Args:
            service: 业务对象
            failed_edges: 故障边集合
            original_path: 最原始路径（用于成本计算），如果为None则从service.hops解析
            
        Returns:
            Optional[Tuple[List[int], float]]: (路径, 代价) 或 None
        """
        # 如果没有提供原始路径，从service.hops解析
        if original_path is None:
            original_path = []
            if service.hops:
                original_path = [int(edge_id) for edge_id in service.hops.split('|')]
        
        # 使用A*算法寻找新路径，使用最原始路径作为original_edges
        path_result = self.path_calculator.find_shortest_path(
            service.src, service.dst, service, failed_edges, original_path, congestion_cost=False
        )
        
        if path_result:
            path, cost = path_result
            return path, cost
        
        return None
    
    def _allocate_recovery_bandwidth(self, service: Service, path: List[int]) -> Tuple[bool, str]:
        """
        为恢复路径分配带宽
        
        注意：不释放原路径带宽，原始路径占用的带宽资源会保留。
        这是为了支持带宽共享和降低恢复风险。
        
        Args:
            service: 业务对象
            path: 恢复路径
            
        Returns:
            Tuple[bool, str]: (是否分配成功, 失败原因)
        """
        if not path:
            return False, "路径为空"
        
        # 使用带宽管理器的分配方法，确保正确处理共享规则
        # original_edges=service.edge_ids 用于共享带宽计算，原路径带宽不会被释放
        success, reason, sub_res_assign_time, allocated_edges = self.bandwidth_manager.allocate_bandwidth_for_service(
            service, path, original_edges=service.edge_ids, check_shared=True
        )
        
        return success, reason
    
    def _calculate_path_cost(self, path: List[int], service: Service) -> float:
        """
        计算路径代价
        
        Args:
            path: 路径边ID列表
            service: 业务对象
            
        Returns:
            float: 路径代价
        """
        return self.path_calculator.calculate_path_cost(path, service, service.edge_ids, congestion_cost=False)
    
    def _find_optimal_path_with_increased_bandwidth(self, service: Service, affected_edges: Set[int], original_path: List[int] = None) -> Tuple[Optional[List[int]], bool]:
        """
        在带宽增加的情况下寻找最优路径（优先使用缓存池）
        
        Args:
            service: 业务对象
            affected_edges: 受影响的边集合
            original_path: 最原始路径（用于成本计算），如果为None则从service.hops解析
            
        Returns:
            Tuple[Optional[List[int]], bool]: (最优路径或None, 是否使用了缓存)
        """
        # 如果没有提供原始路径，从service.hops解析
        if original_path is None:
            original_path = []
            if service.hops:
                original_path = [int(edge_id) for edge_id in service.hops.split('|')]
        
        # 构建缓存键
        cache_key = (service.src, service.dst, service.hops)
        
        # 策略1: 先检查缓存池（快速路径，使用缓存不算增量重算）
        if self.enable_path_cache and cache_key in self.path_cache:
            # 遍历缓存池中的路径（按成本从小到大排序）
            for cached_path, cached_cost, edge_set in self.path_cache[cache_key]:
                # 检查是否与受影响边相交（带宽增加场景下，affected_edges通常为空，但保留检查逻辑）
                if edge_set & affected_edges:
                    continue
                
                # 检查路径是否可用（带宽是否足够）
                if self._is_path_available(cached_path, service, affected_edges):
                    # 重新计算当前状态下的路径成本，使用最原始路径作为original_edges
                    current_cost = self.path_calculator.calculate_path_cost(
                        cached_path, service, original_path, congestion_cost=False, same_weight=True
                    )
                    print(f"      业务 {service.id} 从缓存池获取路径 (缓存成本: {cached_cost:.2f}, 当前成本: {current_cost:.2f})")
                    return cached_path, True  # 返回路径和缓存命中标志（使用缓存，不算增量重算）
        
        # 策略2: 缓存池未命中，使用A*算法重新计算最优路径（全量重算）
        # 注意：这里执行的是全量重算，不是增量重算
        if self.enable_path_cache:
            print(f"      业务 {service.id} 缓存池未命中，执行全量重算")
        else:
            print(f"      业务 {service.id} 执行全量重算（缓存未启用）")
        
        path_result = self.path_calculator.find_shortest_path(
            service.src, service.dst, service, set(), original_path, congestion_cost=False
        )
        
        if path_result:
            path, path_cost = path_result
            edge_set = set(path)
            
            # 将新计算的路径存入缓存池，供后续使用
            if self.enable_path_cache:
                self._store_path_in_global_cache(cache_key, path, path_cost)
            
            return path, False  # 返回路径和缓存未命中标志（全量重算，算作增量重算）
        
        return None, False
    
    def _is_path_bandwidth_sufficient(self, service: Service, path: List[int]) -> bool:
        """
        检查路径带宽是否充足
        
        Args:
            service: 业务对象
            path: 路径
            
        Returns:
            bool: 带宽是否充足
        """
        for edge_id in path:
            edge = self.topology.get_edge(edge_id)
            if not edge:
                return False
            
            if edge.used_bw + service.bw > edge.bw:
                return False
        
        return True
    
    def _find_alternative_path(self, service: Service, affected_edges: Set[int]) -> Optional[Tuple[List[int], float]]:
        """
        寻找替代路径
        
        Args:
            service: 业务对象
            affected_edges: 受影响的边集合
            
        Returns:
            Optional[Tuple[List[int], float]]: (路径, 成本) 或 None
        """
        path_result = self._incremental_path_recalculation(service, affected_edges)
        if path_result:
            return path_result
        return None
    
    def _store_path_in_global_cache(self, cache_key: Tuple[int, int, str], path: List[int], path_cost: float):
        """
        将路径存入全局缓存池
        
        Args:
            cache_key: 缓存键 (src, dst, hops)
            path: 路径
            path_cost: 路径成本
        """
        if not self.enable_path_cache or not path:
            return
        
        if cache_key not in self.path_cache:
            self.path_cache[cache_key] = []
        
        # 避免重复路径
        existing_paths = [existing_path for existing_path, _, _ in self.path_cache[cache_key]]
        if path in existing_paths:
            return
        
        edge_set = set(path)
        self.path_cache[cache_key].append((list(path), path_cost, edge_set))
        # 仅保留成本最优的前10条
        self.path_cache[cache_key].sort(key=lambda x: x[1])
        if len(self.path_cache[cache_key]) > 10:
            self.path_cache[cache_key] = self.path_cache[cache_key][:10]
    
    def _find_alternative_path_with_bandwidth(self, service: Service, failed_path: List[int], 
                                              failed_edges: Set[int] = None) -> Optional[List[int]]:
        """
        在带宽分配失败时寻找替代路径
        
        此方法会找出导致分配失败的边，然后搜索一条避开这些边的路径
        
        Args:
            service: 业务对象
            failed_path: 分配失败的路径
            failed_edges: 额外的故障边集合（如链路故障恢复时的故障边）
            
        Returns:
            Optional[List[int]]: 替代路径或None
        """
        # 找出带宽不足的边
        bandwidth_insufficient_edges = set()
        for edge_id in failed_path:
            edge = self.topology.get_edge(edge_id)
            if edge and edge.used_bw + service.bw > edge.bw:
                bandwidth_insufficient_edges.add(edge_id)
        
        # 合并所有需要避开的边（带宽不足的边 + 故障边）
        edges_to_avoid = bandwidth_insufficient_edges.copy()
        if failed_edges:
            edges_to_avoid.update(failed_edges)
        
        if not edges_to_avoid:
            # 没有需要避开的边，可能是其他原因，尝试搜索任意替代路径
            edges_to_avoid = set(failed_path)
        
        # 搜索避开这些边的路径
        # 获取业务最原始路径（用于成本计算）
        original_path = []
        if service.hops:
            original_path = [int(edge_id) for edge_id in service.hops.split('|')]
        # 使用最原始路径作为original_edges，确保重用成本计算正确
        path_result = self.path_calculator.find_shortest_path(
            service.src, service.dst, service, edges_to_avoid, original_path, congestion_cost=False
        )
        
        if path_result:
            path, cost = path_result
            return path
        
        return None
    
    def get_recovery_statistics(self) -> Dict:
        """
        获取恢复统计信息
        
        Returns:
            Dict: 统计信息
        """
        total_events = len(self.event_history)
        total_services = sum(len(r.affected_services) for r in self.event_history)
        total_success = sum(r.success_count for r in self.event_history)
        total_failure = sum(r.failure_count for r in self.event_history)
        total_path_cost = sum(r.total_path_cost for r in self.event_history)
        total_optimized = sum(r.optimized_service_count for r in self.event_history)
        total_cost_reduction = sum(r.total_cost_reduction for r in self.event_history)
        
        # 从RecoveryResult中统计缓存命中次数
        total_cache_hits = sum(r.path_cache_hits for r in self.event_history)
        total_recalculations = sum(r.incremental_recalculations for r in self.event_history)
        
        # 路径搜索次数应该等于增量重算次数（每次重算都是一次路径搜索）
        # 如果 self.path_search_count 和 total_recalculations 不一致，使用 total_recalculations
        actual_path_search_count = max(self.path_search_count, total_recalculations)
        
        # 计算缓存命中率：缓存命中次数 / (缓存命中次数 + 路径搜索次数)
        total_path_queries = total_cache_hits + actual_path_search_count
        cache_hit_rate = total_cache_hits / total_path_queries if total_path_queries > 0 else 0
        
        return {
            'total_events': total_events,
            'total_services': total_services,
            'success_rate': total_success / total_services if total_services > 0 else 0,
            'average_path_cost': total_path_cost / total_success if total_success > 0 else 0,
            'total_path_cost': total_path_cost,
            'cache_hit_rate': cache_hit_rate,
            'total_cache_hits': total_cache_hits,
            'total_recalculations': total_recalculations,
            'path_search_count': actual_path_search_count,  # 使用实际路径搜索次数
            'optimized_services': total_optimized,
            'total_cost_reduction': total_cost_reduction,
        }
