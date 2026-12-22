#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
业务管理模块
包含业务数据结构和业务管理器
"""

import csv
import time
import os
import math
import pickle
from typing import Dict, List, Set, Tuple, Optional
from dataclasses import dataclass
from collections import defaultdict
import heapq


@dataclass
class Service:
    """
    业务数据结构
    
    表示网络中的一个业务请求，包含源节点、目标节点、带宽需求等信息。
    支持路径成本计算和拥塞成本评估。
    
    Attributes:
        id (int): 业务唯一标识符
        src (int): 源节点ID
        dst (int): 目标节点ID
        bw (int): 业务带宽需求
        hops (str): 路径边集合字符串，格式: "1|3|5|7|9"
        distance_weight (int): 距离权重参数a
        reuse_weight (int): 重用权重参数b
        edge_ids (List[int]): 解析后的边ID列表
        congestion_cost (float): 拥塞成本
        original_path_cost (float): 原始路径成本（预计算）
        path_length (int): 路径长度（预计算）
    """
    id: int
    src: int
    dst: int
    bw: int  # 业务带宽
    hops: str  # 路径边集合，格式: "1|3|5|7|9"
    distance_weight: int  # 距离权重a
    reuse_weight: int  # 重用权重b
    edge_ids: List[int] = None  # 解析后的边ID列表
    congestion_cost: float = 0  # 拥塞成本
    original_path_cost: float = 0  # 原始路径成本（预计算）
    path_length: int = 0  # 路径长度（预计算）

    def calculate_congestion_cost(self, path_calculator) -> float:
        """
        计算拥塞成本：原始路径总成本 / 路径边数 * 0.01

        Args:
            path_calculator: 路径计算器实例

        Returns:
            float: 计算得到的拥塞成本
        """
        if not self.edge_ids:
            return 0.0

        # 计算原始路径总成本（不考虑拥塞）
        total_cost = path_calculator.calculate_path_cost(
            self.edge_ids, self, original_edges=None, congestion_cost=False
        )

        if total_cost == float('inf') or len(self.edge_ids) == 0:
            return 0.0

        return total_cost


class ServiceManager:
    """
    业务管理器
    
    负责管理所有业务请求，包括业务加载、查询、统计等功能。
    支持从CSV文件加载业务数据，并提供业务查询和统计接口。
    """
    
    def __init__(self):
        """
        初始化业务管理器
        
        Attributes:
            services (List[Service]): 业务列表
        """
        self.services: List[Service] = []
    
    def load_services(self, file_path: str) -> None:
        """
        从CSV文件加载业务数据
        
        Args:
            file_path (str): CSV文件路径，文件格式应包含列：
                id, src, dst, bw, hops, distance_weight, reuse_weight
                
        Raises:
            FileNotFoundError: 当文件不存在时
            ValueError: 当CSV格式不正确时
            
        Note:
            - 自动解析hops字符串为边ID列表
            - 打印加载的业务数量
        """
        service_count = 0
        with open(file_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                # 解析hops字符串为边ID列表
                edge_ids = []
                if row['hops']:
                    edge_ids = [int(edge_id) for edge_id in row['hops'].split('|')]
                
                service = Service(
                    id=int(row['id']),
                    src=int(row['src']),
                    dst=int(row['dst']),
                    bw=int(row['bw']),
                    hops=row['hops'],
                    distance_weight=float(row['distance_weight']),
                    reuse_weight=float(row['reuse_weight']),
                    edge_ids=edge_ids,  # 直接设置解析后的边ID列表
                    congestion_cost=0.0,
                    original_path_cost=0.0,
                    path_length=0
                )
                self.services.append(service)
                service_count += 1
        
        print(f"  加载了 {service_count} 个业务")
    
    def get_services_by_src_dst(self, src: int, dst: int) -> List[Service]:
        """根据起终点获取业务列表"""
        return [service for service in self.services if service.src == src and service.dst == dst]
    
    def precalculate_path_costs(self, path_calculator):
        """预计算所有业务的原始路径成本和路径长度"""
        print(f"  [调试] 开始预计算 {len(self.services)} 个业务的原始路径成本")
        
        for i, service in enumerate(self.services):
            
            if service.edge_ids:
                # 计算原始路径成本（不考虑拥塞）
                original_cost = path_calculator.calculate_path_cost(
                    service.edge_ids, service, original_edges=None, congestion_cost=False
                )
                service.original_path_cost = original_cost if original_cost != float('inf') else 0
                service.path_length = len(service.edge_ids)  # 路径长度 = 边数量
                
            else:
                service.original_path_cost = 0
                service.path_length = 0

        # 预排序业务列表（按带宽从大到小，源节点从小到大，业务ID从小到大）
        self.services.sort(key=lambda s: (-s.bw, s.src, s.id))
        print(f"  已预计算 {len(self.services)} 个业务的原始路径成本和长度，并完成排序")

    def save_srlg_affected_services(self, srlg_affected_services: Dict[int, List], result_dir: str, example_name: str):
        """
        保存SRLG受影响业务信息到pkl文件

        Args:
            srlg_affected_services: SRLG到受影响业务的映射
            result_dir: 结果目录路径
            example_name: 网络名称
        """
        if not srlg_affected_services:
            print("  没有SRLG受影响业务信息需要保存")
            return

        # 确保结果目录存在
        os.makedirs(result_dir, exist_ok=True)

        # 保存为pickle格式
        pickle_file = os.path.join(result_dir, f"srlg_affected_services_{example_name}.pkl")
        with open(pickle_file, 'wb') as f:
            pickle.dump(srlg_affected_services, f)

        print(f"  SRLG受影响业务信息已保存到: {pickle_file}")

    def load_srlg_affected_services(self, result_dir: str, example_name: str) -> Optional[Dict[int, List]]:
        """
        从pkl文件加载SRLG受影响业务信息

        Args:
            result_dir: 结果目录路径
            example_name: 网络名称

        Returns:
            Dict[int, List] or None: SRLG到受影响业务的映射，如果加载失败返回None
        """
        pickle_file = os.path.join(result_dir, f"srlg_affected_services_{example_name}.pkl")
        if os.path.exists(pickle_file):
            try:
                with open(pickle_file, 'rb') as f:
                    srlg_affected_services = pickle.load(f)
                print(f"  从pkl文件加载SRLG受影响业务信息: {pickle_file}")
                return srlg_affected_services
            except Exception as e:
                print(f"  加载SRLG受影响业务信息失败: {e}")
                return None
        else:
            print(f"  未找到SRLG受影响业务信息文件: {pickle_file}")
            return None
