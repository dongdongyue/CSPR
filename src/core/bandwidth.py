#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
带宽管理模块
包含带宽分配和管理功能
"""

from typing import Dict, List, Set, Tuple, Optional
from .network import NetworkTopology
from .service import Service
# 延迟导入以避免循环依赖
# from .path import PathResult

class BandwidthManager:
    """
    带宽管理器
    
    负责网络带宽资源的管理和分配，支持带宽共享、约束检查和资源分配。
    实现跨SRLG复用算法的带宽管理策略。
    """
    
    def __init__(self, topology: NetworkTopology):
        """
        初始化带宽管理器
        
        Args:
            topology (NetworkTopology): 网络拓扑实例
            
        Attributes:
            topology (NetworkTopology): 网络拓扑引用
            path_calculator: 路径计算器引用（延迟设置）
        """
        self.topology = topology
        self.path_calculator = None  # 将在外部设置
    
    def set_path_calculator(self, path_calculator) -> None:
        """
        设置路径计算器引用
        
        Args:
            path_calculator: 路径计算器实例，用于路径成本计算
            
        Note:
            延迟设置以避免循环依赖
        """
        self.path_calculator = path_calculator
    
    def check_bandwidth_for_path(self, service: Service, candidate_path: List[int], original_edges: List[int] = None) -> Tuple[bool, str]:
        """
        仅校验给定候选路径是否有足够带宽（不修改任何状态）
        
        Args:
            service (Service): 业务对象
            candidate_path (List[int]): 候选路径的边ID列表
            original_edges (List[int], optional): 原始路径的边ID列表
            
        Returns:
            Tuple[bool, str]: (是否成功, 错误信息)
            
        Note:
            按共享规则计算所需增量带宽：
            - 在原始路径上的边必须完全共享（业务已在该边上）且不分配新带宽
            - 非原始路径边需要新增 service.bw
        """
        original_edges_set = set(original_edges) if original_edges else set()

        for edge_id in candidate_path:
            edge = self.topology.get_edge(edge_id)
            if edge is None:
                return False,"边不存在",

            required_bw = service.bw

            if edge_id in original_edges_set:
                # 必须完全共享，且业务必须已经在该边上
                if service.id in edge.service_bandwidths:
                    required_bw = 0
                else:
                    return False,"边在原始路径中但业务未使用，不允许分配新带宽",
            print
            if edge.used_bw + required_bw > edge.bw:
                return False,"边带宽不足",

        return True,"成功",


    def allocate_bandwidth_for_service(self, service: Service, path: List[int], original_edges: List[int] = None, check_shared: bool = True) -> Tuple[bool, str, List[int]]:
        """
        为业务分配带宽（考虑共享约束）
        original_edges: 原始路径的边ID列表，用于共享带宽计算
        
        业务约束：
        1. 新路径可以共享自己原始路径上的带宽
        2. 新老路径共edge边时要求必须共享且共享时需要完全共享一份带宽，不允许部分共享
        3. 不同业务的路径之间，不允许共享
        4. 每条边上经过的所有业务路径占用业务带宽之和（共享仅算一份带宽占用），不允许超过边的带宽约束
        5. 业务重路由后，原始路径占用的带宽资源不会被释放，依然保留占用
        6. 支持带宽合并校验：同起终点同路径合并、不同业务相同链路合并
        """
        if original_edges is None:
            original_edges = []

        original_edges_set = set(original_edges) if original_edges else set()
        sub_res_assign_time = 0
        
        # 检查路径上所有边是否有足够带宽
        # if True:
        if check_shared:
            for edge_id in path:
                edge = self.topology.get_edge(edge_id)
                if edge is None:
                    return False, f"边 {edge_id} 不存在", sub_res_assign_time, []
                
                # 计算实际需要的额外带宽
                required_bw = service.bw
                
                # 如果这条边在原始路径中，必须完全共享原始带宽，不允许分配新带宽
                if edge_id in original_edges_set:
                    if service.id in edge.service_bandwidths:
                        # 业务已经在使用这条边，可以完全共享
                        required_bw = 0
                    else:
                        # 边在原始路径中但业务未使用，不允许分配新带宽（强制完全共享）
                        return False, f"边 {edge_id} 需要完全共享原始带宽，但业务未使用该边", sub_res_assign_time, []
                
                # 检查带宽约束
                if edge.used_bw + required_bw > edge.bw:
                    return False, f"边 {edge_id} 带宽不足 (需要: {required_bw}, 可用: {edge.bw - edge.used_bw}, 总带宽: {edge.bw})", sub_res_assign_time, []
        
                sub_res_assign_time =len(path)
        
        # 分配带宽（考虑共享）
        allocated_edges = []
        try:
            for edge_id in path:
                edge = self.topology.get_edge(edge_id)
                
                # 分配新带宽的情况：
                # 1. 这条边不在原始路径中，需要分配新带宽
                # 2. 这条边在原始路径中且业务已经在使用，不需要分配新带宽（完全共享）
                if edge_id not in original_edges_set:
                    # 不在原始路径中，分配新带宽
                    edge.used_bw += service.bw
                    edge.service_bandwidths[service.id] = service.bw
                    allocated_edges.append(edge_id)
                elif service.id in edge.service_bandwidths:
                    # 在原始路径中且业务已使用，完全共享，不分配新带宽
                    pass
                else:
                    # 这种情况不应该发生，因为在检查阶段已经返回False
                    return False, f"业务 {service.id} 在边 {edge_id} 上需要完全共享但业务未使用该边", sub_res_assign_time, allocated_edges
            
            return True, "成功", sub_res_assign_time, allocated_edges
            
        except Exception as e:
            # 回滚已分配的带宽
            for edge_id in allocated_edges:
                edge = self.topology.get_edge(edge_id)
                if edge is not None and service.id in edge.service_bandwidths:
                    edge.used_bw = max(0, edge.used_bw - service.bw)
                    del edge.service_bandwidths[service.id]
                    
            return False, f"带宽分配异常: {e}", sub_res_assign_time, allocated_edges
 
 
   



