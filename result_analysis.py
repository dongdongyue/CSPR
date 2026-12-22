#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
大网网络生存性路由算法结果比较分析
"""

import sys
import os
import csv
import time
from pathlib import Path
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass

# 添加src目录到Python路径
sys.path.append(os.path.join(os.path.dirname(__file__), 'src'))

from core.survivability import SurvivabilityRouter, PerformanceStats # type: ignore
from core.path import PathResult # type: ignore


@dataclass
class AnalysisResult:
    """分析结果数据结构"""
    name: str
    network_info: Dict
    performance_metrics: Dict
    success_metrics: Dict
    resource_metrics: Dict
    path_quality_metrics: Dict  # 新增：路径优度指标
    business_count_group_metrics: Dict  # 新增：按业务数分组统计指标

class ResultAnalyzer:
    """结果分析器"""
    
    def __init__(self):
        self.router = SurvivabilityRouter()
    
    def load_network_data(self, data_dir: str):
        """加载网络数据"""
        edges_file = os.path.join(data_dir, "edges.csv")
        services_file = os.path.join(data_dir, "services.csv")
        
        if not os.path.exists(edges_file) or not os.path.exists(services_file):
            raise FileNotFoundError(f"找不到数据文件: {data_dir}")
        
        self.router.load_data(edges_file, services_file)
        self.router.initialize_network()
        self.router.allocate_initial_bandwidth()
    
    def load_results_from_files(self, result_file: str, perf_file: str) -> Tuple[List[PathResult], List[PerformanceStats]]:
        """从文件加载结果数据"""
        # 加载结果数据
        results = []
        with open(result_file, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                result = PathResult(
                    service_id=int(row['service_id']),
                    srlg_id=int(row['srlg_id']),
                    original_hops="",  # 原始数据中没有，设为空
                    recovery_hops=row['hops'] if row['hops'] else "",
                    original_cost=0.0,  # 原始数据中没有，设为0.0
                    recovery_cost=float(row['cost']) if row['cost'] != '2147483647' else 2147483647.0,
                    success=bool(row['hops'])  # 有路径表示成功
                )
                results.append(result)
        
        # 计算每个SRLG影响的业务数
        srlg_business_count = {}
        for result in results:
            srlg_id = result.srlg_id
            srlg_business_count[srlg_id] = srlg_business_count.get(srlg_id, 0) + 1

        # 加载性能统计数据
        performance_stats = []
        with open(perf_file, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                srlg_id = int(row['srlg_id'])
                # 检查是否包含新的性能指标列
                has_new_metrics = all(key in row for key in ['path_calc_time_cost', 'res_assign_time_cost', 'time_cost'])

                if has_new_metrics:
                    # 新算法格式，包含所有指标
                    stats = PerformanceStats(
                        srlg_id=srlg_id,
                        path_calc_time=int(row['path_calc_time']),
                        res_assign_time=int(row['res_assign_time']),
                        total_consume=float(row['total_consume']),
                        path_calc_time_cost=float(row['path_calc_time_cost']),
                        res_assign_time_cost=float(row['res_assign_time_cost']),
                        time_cost=float(row['time_cost']),
                        total_num=int(row.get('total_num', srlg_business_count.get(srlg_id, 0))),
                        failed_num=int(row.get('failed_num', 0))
                    )
                else:
                    # 基线算法格式，只有基础指标，新指标设为0
                    stats = PerformanceStats(
                        srlg_id=srlg_id,
                        path_calc_time=int(row['path_calc_time']),
                        res_assign_time=int(row['res_assign_time']),
                        total_consume=float(row['total_consume']),
                        path_calc_time_cost=0.0,  # 基线算法没有这个指标
                        res_assign_time_cost=0.0,  # 基线算法没有这个指标
                        time_cost=0.0,  # 基线算法没有这个指标
                        total_num=srlg_business_count.get(srlg_id, 0),  # 从结果数据中计算业务数
                        failed_num=int(row.get('failed_num', 0))
                    )
                performance_stats.append(stats)
        
        return results, performance_stats
    
    def analyze_path_quality(self, results: List[PathResult]) -> Dict:
        """分析路径优度指标"""
        if not results:
            return {
                'avg_path_length': 0,
                'avg_path_cost': 0,
                'avg_hops_increase': 0,
                'path_efficiency': 0,
                'short_path_ratio': 0,
                'long_path_ratio': 0,
                'cost_distribution': {},
                'length_distribution': {},
                'path_overlap_metrics': {
                    'avg_overlap_ratio': 0,
                    'no_overlap_ratio': 0,
                    'partial_overlap_ratio': 0,
                    'high_overlap_ratio': 0,
                    'total_overlap_edges': 0,
                    'total_recovery_edges': 0
                }
            }
        
        # 按业务分组结果
        service_results = {}
        for result in results:
            if result.service_id not in service_results:
                service_results[result.service_id] = []
            service_results[result.service_id].append(result)
        
        total_path_length = 0
        total_path_cost = 0
        total_hops_increase = 0
        successful_paths = 0
        short_paths = 0  # 路径长度 <= 3
        long_paths = 0   # 路径长度 > 6
        cost_distribution = {'low': 0, 'medium': 0, 'high': 0}  # 低/中/高成本
        length_distribution = {'short': 0, 'medium': 0, 'long': 0}  # 短/中/长路径
        
        # 路径重合度统计
        total_overlap_edges = 0
        total_recovery_edges = 0
        no_overlap_paths = 0
        partial_overlap_paths = 0
        high_overlap_paths = 0
        
        # 分析每个业务的路径质量
        for service_id, service_result_list in service_results.items():
            # 获取业务信息
            service = None
            for s in self.router.service_manager.services:
                if s.id == service_id:
                    service = s
                    break
            
            if service is None:
                continue
            
            # 获取原始路径边集合
            original_edge_set = set(service.edge_ids) if service.edge_ids else set()
            original_length = len(original_edge_set)
            
            # 分析每个故障场景的恢复路径
            for result in service_result_list:
                if result.success and result.recovery_hops:
                    # 解析恢复路径
                    recovery_edge_ids = []
                    try:
                        recovery_edge_ids = [int(x.strip()) for x in result.recovery_hops.split('|') if x.strip()]
                    except ValueError:
                        continue
                    
                    recovery_edge_set = set(recovery_edge_ids)
                    recovery_length = len(recovery_edge_set)
                    recovery_cost = result.recovery_cost if result.recovery_cost != 2147483647 else 0
                    
                    # 计算路径重合度
                    overlap_edges = original_edge_set.intersection(recovery_edge_set)
                    overlap_count = len(overlap_edges)
                    overlap_ratio = overlap_count / recovery_length if recovery_length > 0 else 0
                    
                    # 累计重合度统计
                    total_overlap_edges += overlap_count
                    total_recovery_edges += recovery_length
                    
                    # 重合度分类统计
                    if overlap_ratio == 0:
                        no_overlap_paths += 1
                    elif overlap_ratio <= 0.5:
                        partial_overlap_paths += 1
                    else:
                        high_overlap_paths += 1
                    
                    # 累计统计
                    total_path_length += recovery_length
                    total_path_cost += recovery_cost
                    total_hops_increase += max(0, recovery_length - original_length)
                    successful_paths += 1
                    
                    # 路径长度分布
                    if recovery_length <= 3:
                        short_paths += 1
                        length_distribution['short'] += 1
                    elif recovery_length <= 6:
                        length_distribution['medium'] += 1
                    else:
                        long_paths += 1
                        length_distribution['long'] += 1
                    
                    # 路径成本分布
                    if recovery_cost <= 100:
                        cost_distribution['low'] += 1
                    elif recovery_cost <= 500:
                        cost_distribution['medium'] += 1
                    else:
                        cost_distribution['high'] += 1
        
        # 计算平均值
        avg_path_length = total_path_length / successful_paths if successful_paths > 0 else 0
        avg_path_cost = total_path_cost / successful_paths if successful_paths > 0 else 0
        avg_hops_increase = total_hops_increase / successful_paths if successful_paths > 0 else 0
        
        # 计算路径效率（平均每跳成本）
        path_efficiency = avg_path_cost / avg_path_length if avg_path_length > 0 else 0
        
        # 计算短路径和长路径比例
        short_path_ratio = (short_paths / successful_paths * 100) if successful_paths > 0 else 0
        long_path_ratio = (long_paths / successful_paths * 100) if successful_paths > 0 else 0
        
        # 计算路径重合度指标
        avg_overlap_ratio = total_overlap_edges / total_recovery_edges if total_recovery_edges > 0 else 0
        no_overlap_ratio = (no_overlap_paths / successful_paths * 100) if successful_paths > 0 else 0
        partial_overlap_ratio = (partial_overlap_paths / successful_paths * 100) if successful_paths > 0 else 0
        high_overlap_ratio = (high_overlap_paths / successful_paths * 100) if successful_paths > 0 else 0
        
        return {
            'avg_path_length': avg_path_length,
            'avg_path_cost': avg_path_cost,
            'avg_hops_increase': avg_hops_increase,
            'path_efficiency': path_efficiency,
            'short_path_ratio': short_path_ratio,
            'long_path_ratio': long_path_ratio,
            'cost_distribution': cost_distribution,
            'length_distribution': length_distribution,
            'total_successful_paths': successful_paths,
            'path_overlap_metrics': {
                'avg_overlap_ratio': avg_overlap_ratio,
                'no_overlap_ratio': no_overlap_ratio,
                'partial_overlap_ratio': partial_overlap_ratio,
                'high_overlap_ratio': high_overlap_ratio,
                'total_overlap_edges': total_overlap_edges,
                'total_recovery_edges': total_recovery_edges
            }
        }

    def analyze_business_count_groups(self, performance_stats: List[PerformanceStats]) -> Dict:
        """按业务数分组统计性能指标"""
        # 定义分组区间
        groups = {
            '0-10': {'min': 0, 'max': 10, 'stats': []},
            '10-100': {'min': 10, 'max': 100, 'stats': []},
            '100-1000': {'min': 100, 'max': 1000, 'stats': []},
            '1000+': {'min': 1000, 'max': float('inf'), 'stats': []}
        }

        # 将性能统计按业务数分组
        for stat in performance_stats:
            total_num = stat.total_num
            for group_name, group_info in groups.items():
                if group_info['min'] <= total_num < group_info['max']:
                    group_info['stats'].append(stat)
                    break

        # 计算每个分组的汇总指标
        result = {}
        for group_name, group_info in groups.items():
            stats_list = group_info['stats']
            if not stats_list:
                result[group_name] = {
                    'count': 0,
                    'total_path_calc_time': 0,
                    'total_res_assign_time': 0,
                    'total_time': 0,
                    'total_consume': 0,
                    'total_failed_num': 0,
                    'total_num': 0
                }
                continue

            count = len(stats_list)
            result[group_name] = {
                'count': count,
                'total_path_calc_time': sum(s.path_calc_time for s in stats_list),
                'total_res_assign_time': sum(s.res_assign_time for s in stats_list),
                'total_time': sum(s.path_calc_time*10 + s.res_assign_time*0.25 for s in stats_list)/1000,
                'total_failed_num': sum(s.failed_num for s in stats_list),
                'total_num': sum(s.total_num for s in stats_list)
            }

        return result
    
    def analyze_dataset(self, name: str, data_dir: str, result_file: str, perf_file: str, load_network: bool = True) -> AnalysisResult:
        """分析单个数据集的结果"""
        print(f"\n正在分析数据集: {name}")
        
        # 只在第一次分析时加载网络数据
        if load_network:
            self.load_network_data(data_dir)
        
        # 加载结果数据
        results, performance_stats = self.load_results_from_files(result_file, perf_file)
        
        return self._analyze_with_data(name, data_dir, results, performance_stats)
    
    def analyze_dataset_with_data(self, name: str, data_dir: str, results, performance_stats, load_network: bool = True) -> AnalysisResult:
        """使用已加载的数据分析数据集结果，避免重复加载"""
        print(f"\n正在分析数据集: {name}")
        
        # 只在第一次分析时加载网络数据
        if load_network:
            self.load_network_data(data_dir)
        
        return self._analyze_with_data(name, data_dir, results, performance_stats)
    
    def _analyze_with_data(self, name: str, data_dir: str, results, performance_stats) -> AnalysisResult:
        """使用已加载的数据进行分析的内部方法"""
        # 设置性能统计
        self.router.performance_stats = performance_stats
        
        # 获取网络基础信息
        network_info = self._get_network_info(data_dir)
        
        # 获取性能指标
        performance_metrics = self.router.get_performance_summary()
        
        # 获取成功率指标
        success_metrics = self.router.get_success_rate_summary(results)
        
        # 获取资源使用率指标
        resource_metrics = self.router.get_resource_utilization_summary(results)
        
        # 获取路径优度指标
        path_quality_metrics = self.analyze_path_quality(results)
        
        # 获取按业务数分组统计指标
        business_count_group_metrics = self.analyze_business_count_groups(performance_stats)

        return AnalysisResult(
            name=name,
            network_info=network_info,
            performance_metrics=performance_metrics,
            success_metrics=success_metrics,
            resource_metrics=resource_metrics,
            path_quality_metrics=path_quality_metrics,
            business_count_group_metrics=business_count_group_metrics
        )
    
    def _get_network_info(self, data_dir: str) -> Dict:
        """获取网络基础信息"""
        total_network_bandwidth = sum(edge.bw for edge in self.router.topology.edges.values())
        node_count = len(self.router.topology.adjacency)
        
        return {
            'total_edges': len(self.router.topology.edges),
            'total_bandwidth': total_network_bandwidth,
            'node_count': node_count,
            'total_services': len(self.router.service_manager.services),
            'total_srlg': len(self.router.topology.srlg_groups),
            'data_dir': data_dir
        }
    
    def analyze_srlg_differences(self, baseline_results: List[PathResult], algorithm_results: List[PathResult]) -> Dict:
        """分析SRLG级别的差异，只记录有差别的SRLG"""
        # 按SRLG分组结果
        baseline_by_srlg = {}
        algorithm_by_srlg = {}
        
        for result in baseline_results:
            if result.srlg_id not in baseline_by_srlg:
                baseline_by_srlg[result.srlg_id] = []
            baseline_by_srlg[result.srlg_id].append(result)
        
        for result in algorithm_results:
            if result.srlg_id not in algorithm_by_srlg:
                algorithm_by_srlg[result.srlg_id] = []
            algorithm_by_srlg[result.srlg_id].append(result)
        
        # 找出所有SRLG
        all_srlgs = set(baseline_by_srlg.keys()) | set(algorithm_by_srlg.keys())
        
        differences = {
            'different_srlgs': [],
            'summary': {
                'total_srlgs': len(all_srlgs),
                'different_srlgs_count': 0,
                'baseline_failures': 0,
                'algorithm_failures': 0,
                'improved_srlgs': 0,
                'degraded_srlgs': 0
            }
        }
        
        for srlg_id in sorted(all_srlgs):
            baseline_srlg_results = baseline_by_srlg.get(srlg_id, [])
            algorithm_srlg_results = algorithm_by_srlg.get(srlg_id, [])
            
            # 按业务ID分组
            baseline_by_service = {r.service_id: r for r in baseline_srlg_results}
            algorithm_by_service = {r.service_id: r for r in algorithm_srlg_results}
            
            # 找出所有业务
            all_services = set(baseline_by_service.keys()) | set(algorithm_by_service.keys())
            
            # 检查是否有差异
            has_difference = False
            baseline_failures = []
            algorithm_failures = []
            improved_services = []
            degraded_services = []
            
            for service_id in sorted(all_services):
                baseline_result = baseline_by_service.get(service_id)
                algorithm_result = algorithm_by_service.get(service_id)
                
                baseline_success = baseline_result.success if baseline_result else False
                algorithm_success = algorithm_result.success if algorithm_result else False
                
                # 检查是否有差异
                if baseline_success != algorithm_success:
                    has_difference = True
                    
                    if not baseline_success and algorithm_success:
                        improved_services.append(service_id)
                    elif baseline_success and not algorithm_success:
                        degraded_services.append(service_id)
                    elif not baseline_success and not algorithm_success:
                        # 都失败，但可能有其他差异（如路径长度、成本等）
                        if baseline_result and algorithm_result:
                            if (baseline_result.recovery_cost != algorithm_result.recovery_cost or 
                                baseline_result.recovery_hops != algorithm_result.recovery_hops):
                                has_difference = True
                
                # 记录失败的业务
                if baseline_result and not baseline_result.success:
                    baseline_failures.append(service_id)
                if algorithm_result and not algorithm_result.success:
                    algorithm_failures.append(service_id)
            
            # 如果有差异，记录这个SRLG
            if has_difference:
                srlg_info = {
                    'srlg_id': srlg_id,
                    'baseline_failures': sorted(baseline_failures),
                    'algorithm_failures': sorted(algorithm_failures),
                    'improved_services': sorted(improved_services),
                    'degraded_services': sorted(degraded_services),
                    'baseline_success_count': len([r for r in baseline_srlg_results if r.success]),
                    'algorithm_success_count': len([r for r in algorithm_srlg_results if r.success]),
                    'total_services': len(all_services)
                }
                
                differences['different_srlgs'].append(srlg_info)
                differences['summary']['different_srlgs_count'] += 1
                differences['summary']['baseline_failures'] += len(baseline_failures)
                differences['summary']['algorithm_failures'] += len(algorithm_failures)
                differences['summary']['improved_srlgs'] += 1 if improved_services else 0
                differences['summary']['degraded_srlgs'] += 1 if degraded_services else 0
        
        return differences
    
    def compare_results(self, baseline_result: AnalysisResult, algorithm_result: AnalysisResult):
        """比较两个结果"""
        print(f"\n{'='*80}")
        print(f"结果比较分析")
        print(f"{'='*80}")
        
        # 网络基础信息比较
        print(f"\n--- 网络基础信息比较 ---")
        print(f"{'指标':<20} {'基线算法':<15} {'新算法':<15} {'差异':<15}")
        print(f"{'-'*65}")
        
        baseline_network = baseline_result.network_info
        algorithm_network = algorithm_result.network_info
        
        print(f"{'网络总边数':<20} {baseline_network['total_edges']:<15} {algorithm_network['total_edges']:<15} {'相同':<15}")
        print(f"{'网络总带宽':<20} {baseline_network['total_bandwidth']:<15} {algorithm_network['total_bandwidth']:<15} {'相同':<15}")
        print(f"{'网络节点数':<20} {baseline_network['node_count']:<15} {algorithm_network['node_count']:<15} {'相同':<15}")
        print(f"{'总业务数':<20} {baseline_network['total_services']:<15} {algorithm_network['total_services']:<15} {'相同':<15}")
        print(f"{'总SRLG数':<20} {baseline_network['total_srlg']:<15} {algorithm_network['total_srlg']:<15} {'相同':<15}")
        
        # 性能时间指标比较
        print(f"\n--- 性能时间指标比较 ---")
        print(f"{'指标':<25} {'基线算法':<20} {'新算法':<20} {'改进':<15}")
        print(f"{'-'*80}")
        
        baseline_perf = baseline_result.performance_metrics
        algorithm_perf = algorithm_result.performance_metrics
        
        # 路径计算次数
        baseline_sum = baseline_perf['sum_path_calc_time']
        algorithm_sum = algorithm_perf['sum_path_calc_time']
        path_improvement = ((baseline_sum - algorithm_sum) / baseline_sum * 100) if baseline_sum > 0 else 0
        
        print(f"{'路径计算总次数':<25} {baseline_sum:<20.2f} {algorithm_sum:<20.2f} {path_improvement:<15.2f}%")
        
        # 资源分配次数
        baseline_sum = baseline_perf['sum_res_assign_time']
        algorithm_sum = algorithm_perf['sum_res_assign_time']
        res_improvement = ((baseline_sum - algorithm_sum) / baseline_sum * 100) if baseline_sum > 0 else 0
        
        print(f"{'资源分配总次数':<25} {baseline_sum:<20.2f} {algorithm_sum:<20.2f} {res_improvement:<15.2f}%")
        
        # 总时间
        baseline_sum = baseline_perf['sum_total_time']
        algorithm_sum = algorithm_perf['sum_total_time']
        total_improvement = ((baseline_sum - algorithm_sum) / baseline_sum * 100) if baseline_sum > 0 else 0
        
        print(f"{'总时间(s)':<25} {baseline_sum:<20.4f} {algorithm_sum:<20.4f} {total_improvement:<15.2f}%")
        
                # 按业务数分组统计指标比较
        print(f"\n--- 按业务数分组统计指标比较 ---")
        print(f"{'分组':<12} {'指标':<25} {'基线算法':<15} {'新算法':<15} {'改进(%)':<15}")
        print(f"{'-'*82}")

        baseline_groups = baseline_result.business_count_group_metrics
        algorithm_groups = algorithm_result.business_count_group_metrics

        group_names = ['0-10', '10-100', '100-1000', '1000+']
        metrics_to_compare = [
            ('路径计算总次数', 'total_path_calc_time'),
            ('资源分配总次数', 'total_res_assign_time'),
            ('总时间(s)', 'total_time')
        ]

        for group_name in group_names:
            baseline_group = baseline_groups.get(group_name, {})
            algorithm_group = algorithm_groups.get(group_name, {})

            print(f"\n{group_name}业务数分组:")
            for metric_name, metric_key in metrics_to_compare:
                baseline_val = baseline_group.get(metric_key, 0)
                algorithm_val = algorithm_group.get(metric_key, 0)

                improvement = ((baseline_val - algorithm_val) / baseline_val * 100) if baseline_val > 0 else 0

                if '时间' in metric_name:
                    print(f"{'':<12} {metric_name:<25} {baseline_val:<15.4f} {algorithm_val:<15.4f} {improvement:<15.2f}%")
                else:
                    # 对于次数指标，显示整数值
                    print(f"{'':<12} {metric_name:<25} {int(baseline_val):<15} {int(algorithm_val):<15} {improvement:<15.2f}%")
        
        
        # 新算法特有的性能指标（不进行比较，只显示新算法的值）
        if 'sum_path_calc_time_cost' in algorithm_perf and 'sum_res_assign_time_cost' in algorithm_perf and 'sum_time_cost' in algorithm_perf:
            print(f"\n--- 新算法特有性能指标 ---")
            print(f"{'指标':<30} {'新算法值':<20}")
            print(f"{'-'*50}")
            print(f"{'路径计算运行时间(秒)':<30} {algorithm_perf['sum_path_calc_time_cost']:<20.4f}")
            print(f"{'资源分配运行时间(秒)':<30} {algorithm_perf['sum_res_assign_time_cost']:<20.4f}")
            print(f"{'总运行时间(秒)':<30} {algorithm_perf['sum_time_cost']:<20.4f}")

        # 成功率指标比较
        print(f"\n--- 成功率指标比较 ---")
        print(f"{'指标':<20} {'基线算法':<15} {'新算法':<15} {'改进':<15}")
        print(f"{'-'*65}")
        
        baseline_success = baseline_result.success_metrics
        algorithm_success = algorithm_result.success_metrics
        
        print(f"{'总计算数':<20} {baseline_success['total_count']:<15} {algorithm_success['total_count']:<15} {'相同':<15}")
        print(f"{'成功恢复数':<20} {baseline_success['success_count']:<15} {algorithm_success['success_count']:<15} {algorithm_success['success_count'] - baseline_success['success_count']:<15}")
        print(f"{'失败恢复数':<20} {baseline_success['failure_count']:<15} {algorithm_success['failure_count']:<15} {algorithm_success['failure_count'] - baseline_success['failure_count']:<15}")
        
        baseline_rate = baseline_success['success_rate']
        algorithm_rate = algorithm_success['success_rate']
        rate_improvement = (algorithm_rate - baseline_rate) / baseline_rate * 100 if baseline_rate > 0 else 0
        
        print(f"{'成功率(%)':<20} {baseline_rate:<15.2f} {algorithm_rate:<15.2f} {rate_improvement:<15.2f}%")
        
        # 路径优度指标比较
        print(f"\n--- 路径优度指标比较 ---")
        print(f"{'指标':<25} {'基线算法':<20} {'新算法':<20} {'改进':<15}")
        print(f"{'-'*80}")
        
        baseline_path = baseline_result.path_quality_metrics
        algorithm_path = algorithm_result.path_quality_metrics
        
        # 平均路径长度
        baseline_avg_len = baseline_path['avg_path_length']
        algorithm_avg_len = algorithm_path['avg_path_length']
        len_improvement = ((baseline_avg_len - algorithm_avg_len) / baseline_avg_len * 100) if baseline_avg_len > 0 else 0
        
        print(f"{'平均路径长度(跳数)':<25} {baseline_avg_len:<20.2f} {algorithm_avg_len:<20.2f} {len_improvement:<15.2f}%")
        
        # 平均路径成本
        baseline_avg_cost = baseline_path['avg_path_cost']
        algorithm_avg_cost = algorithm_path['avg_path_cost']
        cost_improvement = ((baseline_avg_cost - algorithm_avg_cost) / baseline_avg_cost * 100) if baseline_avg_cost > 0 else 0
        
        print(f"{'平均路径成本':<25} {baseline_avg_cost:<20.2f} {algorithm_avg_cost:<20.2f} {cost_improvement:<15.2f}%")
        
        # 平均跳数增加
        baseline_hops_inc = baseline_path['avg_hops_increase']
        algorithm_hops_inc = algorithm_path['avg_hops_increase']
        hops_improvement = ((baseline_hops_inc - algorithm_hops_inc) / baseline_hops_inc * 100) if baseline_hops_inc > 0 else 0
        
        print(f"{'平均跳数增加':<25} {baseline_hops_inc:<20.2f} {algorithm_hops_inc:<20.2f} {hops_improvement:<15.2f}%")
        
        # 路径效率
        baseline_efficiency = baseline_path['path_efficiency']
        algorithm_efficiency = algorithm_path['path_efficiency']
        efficiency_improvement = ((algorithm_efficiency - baseline_efficiency) / baseline_efficiency * 100) if baseline_efficiency > 0 else 0
        
        print(f"{'路径效率(成本/跳)':<25} {baseline_efficiency:<20.2f} {algorithm_efficiency:<20.2f} {efficiency_improvement:<15.2f}%")
        
        # 短路径比例
        baseline_short = baseline_path['short_path_ratio']
        algorithm_short = algorithm_path['short_path_ratio']
        short_improvement = algorithm_short - baseline_short
        
        print(f"{'短路径比例(≤3跳)(%)':<25} {baseline_short:<20.2f} {algorithm_short:<20.2f} {short_improvement:<15.2f}%")
        
        # 长路径比例
        baseline_long = baseline_path['long_path_ratio']
        algorithm_long = algorithm_path['long_path_ratio']
        long_improvement = baseline_long - algorithm_long  # 长路径减少是好事
        
        print(f"{'长路径比例(>6跳)(%)':<25} {baseline_long:<20.2f} {algorithm_long:<20.2f} {long_improvement:<15.2f}%")
        
        # 路径重合度分析
        print(f"\n--- 路径重合度分析 ---")
        print(f"{'指标':<25} {'基线算法':<20} {'新算法':<20} {'改进':<15}")
        print(f"{'-'*80}")
        
        baseline_overlap = baseline_path['path_overlap_metrics']
        algorithm_overlap = algorithm_path['path_overlap_metrics']
        
        # 平均重合度
        baseline_avg_overlap = baseline_overlap['avg_overlap_ratio']
        algorithm_avg_overlap = algorithm_overlap['avg_overlap_ratio']
        overlap_improvement = ((baseline_avg_overlap - algorithm_avg_overlap) / baseline_avg_overlap * 100) if baseline_avg_overlap > 0 else 0
        
        print(f"{'平均重合度':<25} {baseline_avg_overlap:<20.4f} {algorithm_avg_overlap:<20.4f} {overlap_improvement:<15.2f}%")
        
        # 无重合路径比例
        baseline_no_overlap = baseline_overlap['no_overlap_ratio']
        algorithm_no_overlap = algorithm_overlap['no_overlap_ratio']
        no_overlap_improvement = algorithm_no_overlap - baseline_no_overlap
        
        print(f"{'无重合路径比例(%)':<25} {baseline_no_overlap:<20.2f} {algorithm_no_overlap:<20.2f} {no_overlap_improvement:<15.2f}%")
        
        # 部分重合路径比例
        baseline_partial = baseline_overlap['partial_overlap_ratio']
        algorithm_partial = algorithm_overlap['partial_overlap_ratio']
        partial_improvement = algorithm_partial - baseline_partial
        
        print(f"{'部分重合路径比例(%)':<25} {baseline_partial:<20.2f} {algorithm_partial:<20.2f} {partial_improvement:<15.2f}%")
        
        # 高重合路径比例
        baseline_high = baseline_overlap['high_overlap_ratio']
        algorithm_high = algorithm_overlap['high_overlap_ratio']
        high_improvement = baseline_high - algorithm_high  # 高重合减少是好事
        
        print(f"{'高重合路径比例(%)':<25} {baseline_high:<20.2f} {algorithm_high:<20.2f} {high_improvement:<15.2f}%")
        
        # 资源使用率指标比较
        print(f"\n--- 资源使用率指标比较 ---")
        print(f"{'指标':<25} {'基线算法':<20} {'新算法':<20} {'改进':<15}")
        print(f"{'-'*80}")
        
        baseline_resource = baseline_result.resource_metrics
        algorithm_resource = algorithm_result.resource_metrics
        
        baseline_util = baseline_resource['overall_utilization_rate']
        algorithm_util = algorithm_resource['overall_utilization_rate']
        util_improvement = (algorithm_util - baseline_util) / baseline_util * 100 if baseline_util > 0 else 0
        
        print(f"{'总体资源使用率(%)':<25} {baseline_util:<20.4f} {algorithm_util:<20.4f} {util_improvement:<15.2f}%")
        
        # 边负载分布比较
        print(f"\n--- 边负载分布比较 ---")
        print(f"{'负载类型':<15} {'基线算法':<15} {'新算法':<15} {'差异':<15}")
        print(f"{'-'*60}")
        
        baseline_high = baseline_resource['high_load_edges']
        algorithm_high = algorithm_resource['high_load_edges']
        print(f"{'高负载边(>80%)':<15} {baseline_high:<15} {algorithm_high:<15} {algorithm_high - baseline_high:<15}")
        
        baseline_medium = baseline_resource['medium_load_edges']
        algorithm_medium = algorithm_resource['medium_load_edges']
        print(f"{'中负载边(50-80%)':<15} {baseline_medium:<15} {algorithm_medium:<15} {algorithm_medium - baseline_medium:<15}")
        
        baseline_low = baseline_resource['low_load_edges']
        algorithm_low = algorithm_resource['low_load_edges']
        print(f"{'低负载边(0-50%)':<15} {baseline_low:<15} {algorithm_low:<15} {algorithm_low - baseline_low:<15}")
        
        baseline_unused = baseline_resource['unused_edges']
        algorithm_unused = algorithm_resource['unused_edges']
        print(f"{'空闲边(0%)':<15} {baseline_unused:<15} {algorithm_unused:<15} {algorithm_unused - baseline_unused:<15}")

        # 总结
        print(f"\n--- 总结 ---")
        print(f"性能改进:")
        if path_improvement > 0:
            print(f"  ✓ 路径计算时间减少了 {path_improvement:.2f}%")
        else:
            print(f"  ✗ 路径计算时间增加了 {abs(path_improvement):.2f}%")
            
        if res_improvement > 0:
            print(f"  ✓ 资源分配时间减少了 {res_improvement:.2f}%")
        else:
            print(f"  ✗ 资源分配时间增加了 {abs(res_improvement):.2f}%")
            
        if total_improvement > 0:
            print(f"  ✓ 总处理时间减少了 {total_improvement:.2f}%")
        else:
            print(f"  ✗ 总处理时间增加了 {abs(total_improvement):.2f}%")
        
        print(f"成功率改进:")
        if rate_improvement > 0:
            print(f"  ✓ 成功率提高了 {rate_improvement:.2f}%")
        else:
            print(f"  ✗ 成功率降低了 {abs(rate_improvement):.2f}%")
        
        print(f"路径质量改进:")
        if len_improvement > 0:
            print(f"  ✓ 平均路径长度减少了 {len_improvement:.2f}%")
        else:
            print(f"  ✗ 平均路径长度增加了 {abs(len_improvement):.2f}%")
            
        if cost_improvement > 0:
            print(f"  ✓ 平均路径成本减少了 {cost_improvement:.2f}%")
        else:
            print(f"  ✗ 平均路径成本增加了 {abs(cost_improvement):.2f}%")
            
        if short_improvement > 0:
            print(f"  ✓ 短路径比例提高了 {short_improvement:.2f}%")
        else:
            print(f"  ✗ 短路径比例降低了 {abs(short_improvement):.2f}%")
            
        if overlap_improvement > 0:
            print(f"  ✓ 平均重合度减少了 {overlap_improvement:.2f}% (更好的故障隔离)")
        else:
            print(f"  ✗ 平均重合度增加了 {abs(overlap_improvement):.2f}%")
            
        if no_overlap_improvement > 0:
            print(f"  ✓ 无重合路径比例提高了 {no_overlap_improvement:.2f}%")
        else:
            print(f"  ✗ 无重合路径比例降低了 {abs(no_overlap_improvement):.2f}%")

        print(f"资源使用率改进:")
        if util_improvement < 0:
            print(f"  ✓ 资源使用率降低了 {abs(util_improvement):.2f}% (更高效)")
        else:
            print(f"  ✗ 资源使用率增加了 {util_improvement:.2f}%")
    
    def save_detailed_analysis(self, baseline_results: List[PathResult], algorithm_results: List[PathResult], 
                             dataset_name: str, output_dir: str):
        """保存详细的分析结果到单独文件，只记录有差别的SRLG"""
        print(f"\n正在生成详细分析报告...")
        
        # 分析SRLG差异
        differences = self.analyze_srlg_differences(baseline_results, algorithm_results)
        
        # 创建输出目录
        os.makedirs(output_dir, exist_ok=True)
        
        # 生成详细分析报告
        analysis_file = os.path.join(output_dir, f"detailed_analysis_{dataset_name}.txt")
        
        with open(analysis_file, 'w', encoding='utf-8') as f:
            f.write("=" * 80 + "\n")
            f.write("大网网络生存性路由算法详细分析报告\n")
            f.write("=" * 80 + "\n")
            f.write(f"分析时间: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"数据集: {dataset_name}\n\n")
            
            # 总体统计
            summary = differences['summary']
            f.write("总体统计:\n")
            f.write("-" * 40 + "\n")
            f.write(f"总SRLG数量: {summary['total_srlgs']}\n")
            f.write(f"有差异的SRLG数量: {summary['different_srlgs_count']}\n")
            f.write(f"基线算法失败业务总数: {summary['baseline_failures']}\n")
            f.write(f"新算法失败业务总数: {summary['algorithm_failures']}\n")
            f.write(f"改进的SRLG数量: {summary['improved_srlgs']}\n")
            f.write(f"退化的SRLG数量: {summary['degraded_srlgs']}\n\n")
            
            if not differences['different_srlgs']:
                f.write("没有发现SRLG级别的差异，两个算法在所有SRLG上的表现完全一致。\n")
            else:
                f.write("有差异的SRLG详细分析:\n")
                f.write("=" * 80 + "\n\n")
                
                for srlg_info in differences['different_srlgs']:
                    f.write(f"SRLG {srlg_info['srlg_id']}:\n")
                    f.write("-" * 40 + "\n")
                    f.write(f"  总业务数: {srlg_info['total_services']}\n")
                    f.write(f"  基线算法成功数: {srlg_info['baseline_success_count']}\n")
                    f.write(f"  新算法成功数: {srlg_info['algorithm_success_count']}\n")
                    
                    # 基线算法失败的业务
                    if srlg_info['baseline_failures']:
                        f.write(f"  基线算法失败的业务: {', '.join(map(str, srlg_info['baseline_failures']))}\n")
                    
                    # 新算法失败的业务
                    if srlg_info['algorithm_failures']:
                        f.write(f"  新算法失败的业务: {', '.join(map(str, srlg_info['algorithm_failures']))}\n")
                    
                    # 改进的业务
                    if srlg_info['improved_services']:
                        f.write(f"  新算法改进的业务: {', '.join(map(str, srlg_info['improved_services']))}\n")
                    
                    # 退化的业务
                    if srlg_info['degraded_services']:
                        f.write(f"  新算法退化的业务: {', '.join(map(str, srlg_info['degraded_services']))}\n")
                    
                    f.write("\n")
        
        print(f"详细分析报告已保存到: {analysis_file}")
        
        # 同时保存为CSV格式，便于进一步分析
        csv_file = os.path.join(output_dir, f"detailed_analysis_{dataset_name}.csv")
        with open(csv_file, 'w', encoding='utf-8', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['SRLG_ID', 'Total_Services', 'Baseline_Success', 'Algorithm_Success', 
                           'Baseline_Failures', 'Algorithm_Failures', 'Improved_Services', 'Degraded_Services'])
            
            for srlg_info in differences['different_srlgs']:
                writer.writerow([
                    srlg_info['srlg_id'],
                    srlg_info['total_services'],
                    srlg_info['baseline_success_count'],
                    srlg_info['algorithm_success_count'],
                    ';'.join(map(str, srlg_info['baseline_failures'])),
                    ';'.join(map(str, srlg_info['algorithm_failures'])),
                    ';'.join(map(str, srlg_info['improved_services'])),
                    ';'.join(map(str, srlg_info['degraded_services']))
                ])
        
        print(f"详细分析CSV已保存到: {csv_file}")
        
        return differences
    


def main():
    """主函数"""
    print("=== 大网网络生存性路由算法结果比较分析 ===")
    
    # 创建分析器
    analyzer = ResultAnalyzer()
    
    # 数据集配置
    data_dir = "大网生存性路由算法数据集/example6"
    dataset_name = os.path.basename(data_dir)
    
    # 基线算法结果文件
    baseline_result_file = os.path.join(data_dir, "result_1.csv")
    baseline_perf_file = os.path.join(data_dir, "perfStatis_1.csv")
    
    # 新算法结果文件
    algorithm_result_file = f"results/result/{dataset_name}/result_baseline1.csv"
    algorithm_perf_file = f"results/result/{dataset_name}/perfStatis_baseline1.csv"
    
    # 检查文件是否存在
    required_files = [
        baseline_result_file, baseline_perf_file,
        algorithm_result_file, algorithm_perf_file
    ]
    
    for file_path in required_files:
        if not os.path.exists(file_path):
            print(f"错误: 找不到文件 {file_path}")
            print("请确保已运行main.py生成新算法结果，且基线数据文件存在")
            return
    
    try:
        # 分析基线算法结果
        print("正在分析基线算法结果...")
        baseline_result = analyzer.analyze_dataset(
            "基线算法", data_dir, baseline_result_file, baseline_perf_file
        )
        
        # 分析新算法结果
        print("正在分析新算法结果...")
        algorithm_result = analyzer.analyze_dataset(
            "新算法", data_dir, algorithm_result_file, algorithm_perf_file
        )
        
        # 比较结果
        analyzer.compare_results(baseline_result, algorithm_result)
        
        # # 加载原始结果数据用于详细分析
        # baseline_results, _ = analyzer.load_results_from_files(baseline_result_file, baseline_perf_file)
        # algorithm_results, _ = analyzer.load_results_from_files(algorithm_result_file, algorithm_perf_file)
        
        # # 保存详细分析结果
        # output_dir = f"results/result/{dataset_name}"
        # analyzer.save_detailed_analysis(baseline_results, algorithm_results, dataset_name, output_dir)
        
        # 保存比较结果
        comparison_file = f"results/result/{dataset_name}/comparison_{dataset_name}.txt"
        os.makedirs(os.path.dirname(comparison_file), exist_ok=True)
        
        # 重定向输出到文件
        import io
        import contextlib
        
        output_buffer = io.StringIO()
        with contextlib.redirect_stdout(output_buffer):
            analyzer.compare_results(baseline_result, algorithm_result)
        
        with open(comparison_file, 'w', encoding='utf-8') as f:
            f.write("=== 大网网络生存性路由算法结果比较分析 ===\n")
            f.write(f"比较时间: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"基线算法文件: {baseline_result_file}\n")
            f.write(f"新算法文件: {algorithm_result_file}\n\n")
            f.write(output_buffer.getvalue())
        
        print(f"\n比较结果已保存到: {comparison_file}")
        
    except Exception as e:
        print(f"错误: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main() 