#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
增量恢复功能使用示例
基于实际测试结果进行增量恢复测试
"""

import sys
import os
import time
import csv
import pickle
import json
import random
import copy
from datetime import datetime
from typing import Dict, List, Set, Tuple, Optional

# 添加src目录到Python路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from src.core.survivability import SurvivabilityRouter
from src.core.incremental_recovery import IncrementalRecoveryManager, ResourceChangeEvent


def load_test_results(result_dir: str) -> Dict:
    """
    加载测试结果数据
    
    Args:
        result_dir: 结果目录路径
        
    Returns:
        Dict: 包含测试结果的字典
    """
    results = {
        'path_results': {},  # {srlg_id: [PathResult]}
        'performance_stats': {},  # {srlg_id: PerformanceStats}
        'affected_services': {}  # {srlg_id: [Service]}
    }
    
    # 加载路径结果
    result_file = os.path.join(result_dir, "result_cross_srlg_reuse.csv")
    if os.path.exists(result_file):
        with open(result_file, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                srlg_id = int(row['srlg_id'])
                if srlg_id not in results['path_results']:
                    results['path_results'][srlg_id] = []
                
                # 创建PathResult对象
                from src.core.path import PathResult
                path_result = PathResult(
                    service_id=int(row['service_id']),
                    srlg_id=srlg_id,
                    original_hops=row.get('original_hops', ''),  # 原始路径可能为空
                    recovery_hops=row.get('hops', ''),  # 恢复路径
                    original_cost=float(row.get('original_cost', 0.0)),  # 原始成本
                    recovery_cost=float(row.get('cost', 0.0)),  # 恢复成本
                    success=row.get('success', 'true').lower() == 'true',
                    failure_reason=row.get('failure_reason', '')
                )
                results['path_results'][srlg_id].append(path_result)
    
    # 加载性能统计
    perf_file = os.path.join(result_dir, "perfStatis_cross_srlg_reuse.csv")
    if os.path.exists(perf_file):
        with open(perf_file, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                srlg_id = int(row['srlg_id'])
                from src.core.survivability import PerformanceStats
                perf_stats = PerformanceStats(
                    srlg_id=srlg_id,
                    path_calc_time=int(row['path_calc_time']),
                    res_assign_time=int(row['res_assign_time']),
                    total_consume=float(row['total_consume']),
                    path_calc_time_cost=float(row['path_calc_time_cost']),
                    res_assign_time_cost=float(row['res_assign_time_cost']),
                    time_cost=float(row['time_cost']),
                    total_num=int(row['total_num']),
                    failed_num=int(row['failed_num'])
                )
                results['performance_stats'][srlg_id] = perf_stats
    
    # 加载受影响的业务
    # 动态生成文件名，从result_dir路径中提取网络名称
    network_name_from_path = os.path.basename(result_dir)
    affected_services_file = os.path.join(result_dir, f"srlg_affected_services_{network_name_from_path}.pkl")
    if os.path.exists(affected_services_file):
        with open(affected_services_file, 'rb') as f:
            results['affected_services'] = pickle.load(f)
    
    return results


def get_available_networks() -> List[str]:
    """
    获取可用的测试网络列表
    
    Returns:
        List[str]: 网络名称列表
    """
    

    result_base_dir = "results/Result"
    if not os.path.exists(result_base_dir):
        return []
    
    networks = []
    for item in os.listdir(result_base_dir):
        item_path = os.path.join(result_base_dir, item)
        if os.path.isdir(item_path):
            # 检查是否包含必要的结果文件
            required_files = ["result_cross_srlg_reuse.csv", "perfStatis_cross_srlg_reuse.csv"]
            if all(os.path.exists(os.path.join(item_path, f)) for f in required_files):
                networks.append(item)
    
    return sorted(networks)


def save_results_to_csv(network_name: str, scenario: Dict, test_srlg_groups: List[List[int]], all_stats: List[Dict]):
    """
    保存测试结果到CSV文件
    
    Args:
        network_name: 网络名称
        scenario: 测试场景信息
        test_srlg_groups: SRLG组列表
        all_stats: 统计信息列表
    """
    import datetime
    
    # 创建结果目录
    result_dir = "results/incremental_recovery"
    os.makedirs(result_dir, exist_ok=True)
    
    # 计算测试基本信息
    total_groups = len(test_srlg_groups)
    if test_srlg_groups:
        srlg_counts = [len(group) for group in test_srlg_groups]
        srlg_per_group_min = min(srlg_counts)
        srlg_per_group_max = max(srlg_counts)
        srlg_per_group_avg = sum(srlg_counts) / len(srlg_counts)
        if srlg_per_group_min == srlg_per_group_max:
            srlg_per_group_str = str(srlg_per_group_min)
            srlg_per_group_filename = str(srlg_per_group_min)
        else:
            srlg_per_group_str = f"{srlg_per_group_min}-{srlg_per_group_max} (平均: {srlg_per_group_avg:.1f})"
            srlg_per_group_filename = f"{srlg_per_group_min}-{srlg_per_group_max}"
    else:
        srlg_per_group_str = "0"
        srlg_per_group_filename = "0"
    total_srlgs = sum(len(group) for group in test_srlg_groups)
    
    # 生成文件名（包含故障类型、组数、每组SRLG数量和网络名称）
    sanitized_change_type = scenario['change_type'].replace(' ', '_')
    filename = (
        f"{sanitized_change_type}_groups{total_groups}_per{srlg_per_group_filename}_"
        f"{network_name}.csv"
    )
    filepath = os.path.join(result_dir, filename)
    
    # 准备CSV数据
    csv_rows = []
    
    # 添加测试基本信息
    csv_rows.append({
        '字段': '测试基本信息',
        '值': ''
    })
    csv_rows.append({
        '字段': '网络名称',
        '值': network_name
    })
    csv_rows.append({
        '字段': '测试类型',
        '值': scenario['name']
    })
    csv_rows.append({
        '字段': '测试描述',
        '值': scenario['description']
    })
    csv_rows.append({
        '字段': 'SRLG组数',
        '值': total_groups
    })
    csv_rows.append({
        '字段': '每组SRLG数量',
        '值': srlg_per_group_str
    })
    csv_rows.append({
        '字段': '总SRLG数',
        '值': total_srlgs
    })
    csv_rows.append({
        '字段': '测试时间',
        '值': datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    })
    csv_rows.append({
        '字段': '',
        '值': ''
    })
    
    # 添加统计信息
    csv_rows.append({
        '字段': '统计信息',
        '值': ''
    })
    
    for stats in all_stats:
        mode = stats['mode']
        csv_rows.append({
            '字段': f'[{mode}] 总事件数',
            '值': stats['total_events']
        })
        csv_rows.append({
            '字段': f'[{mode}] 总业务数',
            '值': stats['total_services']
        })
        csv_rows.append({
            '字段': f'[{mode}] 路径搜索次数',
            '值': stats['path_search_count']
        })
        csv_rows.append({
            '字段': f'[{mode}] 成功率',
            '值': f"{stats['success_rate']:.2%}"
        })
        csv_rows.append({
            '字段': f'[{mode}] 总路径成本',
            '值': f"{stats['total_path_cost']:.2f}"
        })
        csv_rows.append({
            '字段': f'[{mode}] 平均路径成本',
            '值': f"{stats['average_path_cost']:.2f}"
        })
        csv_rows.append({
            '字段': f'[{mode}] 缓存命中次数',
            '值': stats['total_cache_hits']
        })
        csv_rows.append({
            '字段': f'[{mode}] 增量重算次数',
            '值': stats['total_recalculations']
        })
        csv_rows.append({
            '字段': f'[{mode}] 缓存命中率',
            '值': f"{stats['cache_hit_rate']:.2%}"
        })
        if 'optimized_services' in stats:
            csv_rows.append({
                '字段': f'[{mode}] 优化迁移业务数',
                '值': stats['optimized_services']
            })
            csv_rows.append({
                '字段': f'[{mode}] 累计成本降低',
                '值': f"{stats['total_cost_reduction']:.2f}"
            })
        # 对于带宽增加场景，添加基准线对比信息
        if 'baseline_total_cost' in stats:
            csv_rows.append({
                '字段': f'[{mode}] 基准线总成本',
                '值': f"{stats['baseline_total_cost']:.2f}"
            })
            csv_rows.append({
                '字段': f'[{mode}] 优化后总成本',
                '值': f"{stats['total_path_cost']:.2f}"
            })
            csv_rows.append({
                '字段': f'[{mode}] 相对基准线成本降低',
                '值': f"{stats['cost_reduction_from_baseline']:.2f}"
            })
            csv_rows.append({
                '字段': f'[{mode}] 成本降低率',
                '值': f"{stats['cost_reduction_rate']:.2f}%"
            })
        csv_rows.append({
            '字段': '',
            '值': ''
        })
    
    # 写入CSV文件
    with open(filepath, 'w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=['字段', '值'])
        writer.writeheader()
        writer.writerows(csv_rows)
    
    print(f"\n测试结果已保存到: {filepath}")


def simulate_incremental_recovery_for_network(
    network_name: str, 
    selected_recovery_indices: Optional[List[int]] = None,
    scenario: Optional[Dict] = None,
    srlg_selection_config: Optional[Dict] = None
):
    """
    为指定网络模拟增量恢复
    
    Args:
        network_name: 网络名称
        selected_recovery_indices: 选择的恢复策略索引列表（从1开始），如果为None则让用户选择
        scenario: 故障类型配置，如果为None则让用户选择
        srlg_selection_config: SRLG选择配置，如果为None则让用户选择
    """
    print(f"\n=== 网络 {network_name} 增量恢复测试 ===")
    
    # 1. 初始化路由器
    router = SurvivabilityRouter()
    
    # 2. 加载网络数据
    print(f"加载网络数据: {network_name}")
    edges_file = f"大网生存性路由算法数据集/{network_name}/edges.csv"
    services_file = f"大网生存性路由算法数据集/{network_name}/services.csv"
    
    if not os.path.exists(edges_file) or not os.path.exists(services_file):
        print(f"  错误: 找不到数据文件 {network_name}")
        return
    
    router.load_data(edges_file, services_file)
    router.initialize_network()
    
    # 3. 加载测试结果
    result_dir = f"results/Result/{network_name}"
    print(f"加载测试结果: {result_dir}")
    test_results = load_test_results(result_dir)
    
    if not test_results['path_results']:
        print(f"  错误: 找不到测试结果 {network_name}")
        return
    
    # 4. 创建增量恢复管理器（包含使用缓存与不使用缓存两种模式）
    all_recovery_managers = [
        {
            "label": "路径迁移-使用缓存（加载历史缓存）",
            "manager": IncrementalRecoveryManager(
                router.topology,
                router.path_calculator,
                router.bandwidth_manager,
                enable_path_cache=True,
                bandwidth_increase_strategy="path_migration"
            ),
            "load_precomputed_cache": True
        },
        {
            "label": "路径迁移-实时缓存（不加载历史缓存）",
            "manager": IncrementalRecoveryManager(
                router.topology,
                router.path_calculator,
                router.bandwidth_manager,
                enable_path_cache=True,
                bandwidth_increase_strategy="path_migration"  # 允许运行过程中动态维护缓存池
            ),
            "load_precomputed_cache": False
        },
        {
            "label": "路径搜索-全量重算",
            "manager": IncrementalRecoveryManager(
                router.topology,
                router.path_calculator,
                router.bandwidth_manager,
                enable_path_cache=False,
                bandwidth_increase_strategy="path_search"
            ),
            "load_precomputed_cache": False
        }
    ]

    # 根据传入的索引选择恢复策略，如果没有传入则让用户选择
    if selected_recovery_indices is not None:
        # 使用传入的索引选择恢复策略
        recovery_managers = [
            all_recovery_managers[idx - 1] for idx in selected_recovery_indices
            if 1 <= idx <= len(all_recovery_managers)
        ]
        if not recovery_managers:
            print(f"  警告: 传入的恢复策略索引无效，将使用所有策略")
            recovery_managers = all_recovery_managers
        else:
            print(f"  使用选择的恢复策略:")
            for config in recovery_managers:
                print(f"    - {config['label']}")
    else:
        # 允许用户选择要运行的恢复策略
        recovery_managers = select_recovery_modes(all_recovery_managers)
    
    # 5. 尝试从基线算法保存的缓存路径文件中加载
    print(f"  尝试加载基线算法的缓存路径池...")
    cached_paths = router._load_cached_paths(result_dir, network_name)
    
    if cached_paths:
        total_paths = sum(len(paths) for paths in cached_paths.values())
        print(f"  成功加载基线算法缓存路径池 (共 {len(cached_paths)} 个键, {total_paths} 条路径)")
        for config in recovery_managers:
            if config["load_precomputed_cache"]:
                config["manager"].path_cache = copy.deepcopy(cached_paths)

    # 6. 为所有业务分配初始带宽，以便计算正确的带宽占用比例
    print(f"  为所有业务分配初始带宽...")
    router.allocate_initial_bandwidth()
    
    # 7. 基于实际SRLG结果进行增量恢复测试
    print(f"  发现 {len(test_results['path_results'])} 个SRLG的恢复结果")
    
    # 选择故障类型
    if scenario is None:
        # 让用户选择要测试的故障类型（统一应用到所有SRLG）
        print(f"\n请选择要测试的故障类型（将应用到所有SRLG）:")
        print(f"1. 链路故障模拟 (模拟SRLG中部分链路故障)")
        print(f"2. 带宽减少模拟 (模拟SRLG中链路带宽减少)")
        print(f"3. 带宽增加模拟 (模拟SRLG中链路带宽增加)")
        
        try:
            scenario_choice = input(f"\n请输入选择 (1-3): ").strip()
            
            if scenario_choice == '1':
                scenario = {
                    'name': '链路故障模拟',
                    'change_type': 'link_failure',
                    'description': '模拟SRLG中部分链路故障'
                }
            elif scenario_choice == '2':
                scenario = {
                    'name': '带宽减少模拟',
                    'change_type': 'bandwidth_decrease', 
                    'description': '模拟SRLG中链路带宽减少'
                }
            elif scenario_choice == '3':
                scenario = {
                    'name': '带宽增加模拟',
                    'change_type': 'bandwidth_increase',
                    'description': '模拟SRLG中链路带宽增加'
                }
            else:
                print(f"无效选择，退出测试")
                return
                
        except KeyboardInterrupt:
            print(f"\n用户中断，退出测试")
            return
        except Exception as e:
            print(f"输入错误: {e}，退出测试")
            return
    
    print(f"\n选择的故障类型: {scenario['name']}")
    print(f"描述: {scenario['description']}")
    
    # 选择要测试的SRLG
    available_srlgs = sorted(list(test_results['path_results'].keys()))
    print(f"\n可用SRLG列表: {available_srlgs[:10]}..." if len(available_srlgs) > 10 else f"\n可用SRLG列表: {available_srlgs}")
    print(f"总共有 {len(available_srlgs)} 个SRLG")
    
    multi_group_mode = False
    if srlg_selection_config is None:
        print(f"\n请选择要测试的SRLG:")
        print(f"1. 指定SRLG编号（多个用逗号分隔，如：99,100,101）")
        print(f"2. 随机选择SRLG（输入要测试的数量）")
        print(f"3. 测试所有SRLG")
        print(f"4. 测试多组同时发生多个SRLG故障（如：100组，每组2个SRLG）")
        
        try:
            choice = input(f"\n请输入选择 (1-4): ").strip()
            
            if choice == '1':
                # 指定SRLG编号
                srlg_input = input(f"请输入SRLG编号（用逗号分隔）: ").strip()
                test_srlgs = [int(s.strip()) for s in srlg_input.split(',') if s.strip()]
                # 过滤出实际存在的SRLG
                test_srlgs = [s for s in test_srlgs if s in available_srlgs]
                if not test_srlgs:
                    print(f"错误: 没有找到有效的SRLG编号")
                    return
                print(f"将测试指定的 {len(test_srlgs)} 个SRLG: {test_srlgs}")
                # 转换为单SRLG测试格式：每个SRLG单独一组
                test_srlg_groups = [[srlg] for srlg in test_srlgs]
            elif choice == '2':
                # 随机选择SRLG
                count_input = input(f"请输入要随机选择的SRLG数量: ").strip()
                count = int(count_input)
                if count <= 0 or count > len(available_srlgs):
                    print(f"错误: 数量应该在 1 到 {len(available_srlgs)} 之间")
                    return
                test_srlgs = random.sample(available_srlgs, count)
                print(f"将随机测试 {len(test_srlgs)} 个SRLG: {test_srlgs}")
                # 转换为单SRLG测试格式：每个SRLG单独一组
                test_srlg_groups = [[srlg] for srlg in test_srlgs]
            elif choice == '3':
                # 测试所有SRLG
                test_srlgs = available_srlgs
                print(f"将测试所有 {len(test_srlgs)} 个SRLG")
                # 转换为单SRLG测试格式：每个SRLG单独一组
                test_srlg_groups = [[srlg] for srlg in test_srlgs]
            elif choice == '4':
                # 测试多组同时发生多个SRLG故障
                group_count_input = input(f"请输入要测试的组数（如：100）: ").strip()
                group_count = int(group_count_input)
                if group_count <= 0:
                    print(f"错误: 组数应该大于0")
                    return
                
                srlg_per_group_input = input(f"请输入每组同时发生的SRLG数量（如：2）: ").strip()
                srlg_per_group = int(srlg_per_group_input)
                if srlg_per_group <= 0 or srlg_per_group > len(available_srlgs):
                    print(f"错误: 每组SRLG数量应该在 1 到 {len(available_srlgs)} 之间")
                    return
                
                # 生成多组SRLG组合
                test_srlg_groups = []
                for _ in range(group_count):
                    # 随机选择不重复的SRLG组合
                    group = random.sample(available_srlgs, min(srlg_per_group, len(available_srlgs)))
                    test_srlg_groups.append(sorted(group))
                
                print(f"将测试 {group_count} 组，每组同时发生 {srlg_per_group} 个SRLG故障")
                print(f"前5组示例: {test_srlg_groups[:5]}")
                multi_group_mode = True
            else:
                print(f"无效选择，退出测试")
                return
                
        except ValueError:
            print("请输入有效的数字")
            return
        except KeyboardInterrupt:
            print(f"\n用户中断，退出测试")
            return
        except Exception as e:
            print(f"输入错误: {e}，退出测试")
            return
    else:
        # 使用传入的SRLG选择配置
        choice = srlg_selection_config.get('choice')
        if choice == '1':
            # 指定SRLG编号
            specified_srlgs = srlg_selection_config.get('specified_srlgs', [])
            # 过滤出实际存在的SRLG
            test_srlgs = [s for s in specified_srlgs if s in available_srlgs]
            if not test_srlgs:
                print(f"  警告: 没有找到有效的SRLG编号，跳过该网络")
                return
            print(f"  将测试指定的 {len(test_srlgs)} 个SRLG: {test_srlgs}")
            test_srlg_groups = [[srlg] for srlg in test_srlgs]
        elif choice == '2':
            # 随机选择SRLG
            count = srlg_selection_config.get('random_count')
            if count <= 0 or count > len(available_srlgs):
                print(f"  警告: 随机数量 {count} 超出范围 (1-{len(available_srlgs)})，跳过该网络")
                return
            test_srlgs = random.sample(available_srlgs, count)
            print(f"  将随机测试 {len(test_srlgs)} 个SRLG: {test_srlgs}")
            test_srlg_groups = [[srlg] for srlg in test_srlgs]
        elif choice == '3':
            # 测试所有SRLG
            test_srlgs = available_srlgs
            print(f"  将测试所有 {len(test_srlgs)} 个SRLG")
            test_srlg_groups = [[srlg] for srlg in test_srlgs]
        elif choice == '4':
            # 测试多组同时发生多个SRLG故障
            group_count = srlg_selection_config.get('group_count')
            srlg_per_group = srlg_selection_config.get('srlg_per_group')
            if group_count <= 0:
                print(f"  警告: 组数应该大于0，跳过该网络")
                return
            if srlg_per_group <= 0 or srlg_per_group > len(available_srlgs):
                print(f"  警告: 每组SRLG数量 {srlg_per_group} 超出范围 (1-{len(available_srlgs)})，跳过该网络")
                return
            
            # 生成多组SRLG组合
            test_srlg_groups = []
            for _ in range(group_count):
                # 随机选择不重复的SRLG组合
                group = random.sample(available_srlgs, min(srlg_per_group, len(available_srlgs)))
                test_srlg_groups.append(sorted(group))
            
            print(f"  将测试 {group_count} 组，每组同时发生 {srlg_per_group} 个SRLG故障")
            print(f"  前5组示例: {test_srlg_groups[:5]}")
            multi_group_mode = True
        else:
            print(f"  警告: 无效的SRLG选择配置，跳过该网络")
            return
    
    print(f"\n将对 {len(test_srlg_groups)} 组SRLG进行 {scenario['name']} 测试")
    
    # 对于带宽增加场景，计算基准线（不优化时的总成本）
    baseline_total_cost = 0.0
    if scenario['change_type'] == 'bandwidth_increase':
        print(f"\n计算基准线（不优化时的总成本）...")
        for srlg_group in test_srlg_groups:
            # 收集所有受影响业务
            all_affected_services_baseline = {}
            for srlg_id in srlg_group:
                affected_services = test_results['affected_services'].get(srlg_id, [])
                if not affected_services:
                    srlg_results = test_results['path_results'].get(srlg_id, [])
                    service_ids = {result.service_id for result in srlg_results}
                    affected_services = [service for service in router.service_manager.services 
                                       if service.id in service_ids]
                all_affected_services_baseline[srlg_id] = affected_services
            
            # 计算所有业务保持原路径的总成本
            for srlg_id, services in all_affected_services_baseline.items():
                for service in services:
                    original_path = []
                    if service.hops:
                        original_path = [int(edge_id) for edge_id in service.hops.split('|')]
                    current_path = service.edge_ids if service.edge_ids else original_path
                    if current_path:
                        cost = router.path_calculator.calculate_path_cost(
                            current_path, service, original_path, congestion_cost=False
                        )
                        baseline_total_cost += cost
        print(f"基准线总成本: {baseline_total_cost:.2f}")
    
    group_metrics_rows: List[Dict] = []

    for i, srlg_group in enumerate(test_srlg_groups, 1):
        
        print(f"\n--- [{i}/{len(test_srlg_groups)}] 测试SRLG组 {srlg_group} ---")
        
        # 保存测试前的网络状态
        srlg_test_state = router.topology.save_network_state()
        
        try:
            retrieve_start = time.time()
            # 收集该组所有SRLG的恢复结果和受影响业务
            all_srlg_results = {}
            all_affected_services = {}  # {srlg_id: [Service]}
            all_path_edges = set()
            
            for srlg_id in srlg_group:
                # 获取该SRLG的恢复结果
                srlg_results = test_results['path_results'].get(srlg_id, [])
                affected_services = test_results['affected_services'].get(srlg_id, [])
                
                # 如果没有受影响的业务，从路径结果中构建业务列表
                if not affected_services:
                    # 从路径结果中提取业务ID，然后从router中获取对应的业务对象
                    service_ids = {result.service_id for result in srlg_results}
                    affected_services = [service for service in router.service_manager.services 
                                       if service.id in service_ids]
                
                all_srlg_results[srlg_id] = srlg_results
                all_affected_services[srlg_id] = affected_services
                
                # 从受影响的业务中获取实际使用的路径边
                for service in affected_services:
                    if service.edge_ids:
                        all_path_edges.update(service.edge_ids)
                
                print(f"  SRLG {srlg_id}: {len(srlg_results)} 个业务结果, {len(affected_services)} 个受影响业务")
            
            gather_time = time.time() - retrieve_start
            print(f"    获取受影响业务耗时: {gather_time:.4f} 秒")

            if not all_path_edges:
                print(f"    警告: SRLG组 {srlg_group} 没有有效的路径边，跳过")
                continue
            
            print(f"    从受影响业务中提取的路径边: {sorted(all_path_edges)}")
            
            # 根据场景类型选择受影响的边
            path_edges_list = list(all_path_edges)
            
            # 对于多SRLG场景，需要为每个SRLG选择受影响的边
            # 这里简化处理：为整个组选择一个共同的故障边集合
            if scenario['change_type'] == 'link_failure':
                # 随机选择一个边作为故障边
                if path_edges_list:
                    failed_edge = random.choice(path_edges_list)
                    failed_edges = {failed_edge}
                    print(f"    随机选择的故障边: {failed_edges}")
                else:
                    failed_edges = set()
                bandwidth_delta = {}
            elif scenario['change_type'] == 'bandwidth_decrease':
                # 选择带宽占用比例最大的边进行带宽减少（减少一半）
                if path_edges_list:
                    # 计算每条边的带宽占用比例
                    edge_utilization = []
                    for edge_id in path_edges_list:
                        edge = router.topology.get_edge(edge_id)
                        if edge and edge.bw > 0:
                            utilization = edge.used_bw / edge.bw  # 带宽占用比例
                            edge_utilization.append((edge_id, utilization, edge))
                    
                    if edge_utilization:
                        # 选择占用比例最大的边
                        affected_edge, max_utilization, edge = max(edge_utilization, key=lambda x: x[1])
                        # 计算减少后的目标带宽（减少一半）
                        target_bw = edge.bw // 2
                        bandwidth_delta = {affected_edge: target_bw - edge.bw}
                        # 对于带宽减少，不将边加入 failed_edges
                        # 因为 find_shortest_path 会通过检查 edge.bw 来决定是否使用该边
                        failed_edges = set()
                        print(f"    选择的带宽减少边: {affected_edge}, 占用比例: {max_utilization:.2%}, 原带宽: {edge.bw}, 目标带宽: {target_bw}")
                    else:
                        bandwidth_delta = {}
                        failed_edges = set()
                else:
                    bandwidth_delta = {}
                    failed_edges = set()
            else:  # bandwidth_increase
                # 选择带宽占用比例最大的边进行带宽增加（翻倍）
                if path_edges_list:
                    # 计算每条边的带宽占用比例
                    edge_utilization = []
                    for edge_id in path_edges_list:
                        edge = router.topology.get_edge(edge_id)
                        if edge and edge.bw > 0:
                            utilization = edge.used_bw / edge.bw  # 带宽占用比例
                            edge_utilization.append((edge_id, utilization, edge))
                    
                    if edge_utilization:
                        # 选择占用比例最大的边
                        affected_edge, max_utilization, edge = max(edge_utilization, key=lambda x: x[1])
                        # 计算增加后的目标带宽（翻倍）
                        target_bw = edge.bw * 2
                        bandwidth_delta = {affected_edge: target_bw - edge.bw}
                        # 对于带宽增加，不将边加入 failed_edges
                        # 带宽增加意味着该边有更多可用带宽，不应该被排除
                        failed_edges = set()
                        print(f"    选择的带宽增加边: {affected_edge}, 占用比例: {max_utilization:.2%}, 原带宽: {edge.bw}, 目标带宽: {target_bw}")
                    else:
                        bandwidth_delta = {}
                        failed_edges = set()
                else:
                    bandwidth_delta = {}
                    failed_edges = set()
            
            event_priority = 1 if scenario['change_type'] == 'link_failure' else 2
            
            # 为多SRLG场景创建事件，包含所有SRLG
            event_base_data = {
                'change_type': scenario['change_type'],
                'affected_edges': failed_edges,
                'affected_srlgs': set(srlg_group),  # 包含组内所有SRLG
                'bandwidth_delta': bandwidth_delta,
                'priority': event_priority
            }
            
            per_mode_path_search = {}

            for config in recovery_managers:
                mode_label = config["label"]
                manager = config["manager"]
                mode_path_search_before = manager.path_search_count
                # 为每个模式准备独立的业务副本，避免相互影响
                # 合并所有SRLG的受影响业务
                affected_services_dict = {}
                for srlg_id in srlg_group:
                    affected_services_copy = [copy.deepcopy(service) for service in all_affected_services[srlg_id]]
                    affected_services_dict[srlg_id] = affected_services_copy
                
                print(f"    [{mode_label}] 开始执行增量恢复（{len(srlg_group)} 个SRLG同时故障）...")
                
                # 每次模式执行前恢复网络状态
                router.topology.restore_network_state(srlg_test_state)
                
                # 应用带宽变化（针对带宽增减场景）
                if scenario['change_type'] in ['bandwidth_decrease', 'bandwidth_increase']:
                    for edge_id, delta in bandwidth_delta.items():
                        edge = router.topology.get_edge(edge_id)
                        if edge:
                            edge.bw += delta
                            print(f"    [{mode_label}] 边 {edge_id} 带宽调整为: {edge.bw}")
                
                # 创建事件副本
                event = ResourceChangeEvent(
                    change_type=event_base_data['change_type'],
                    affected_edges=set(event_base_data['affected_edges']),
                    affected_srlgs=set(event_base_data['affected_srlgs']),
                    bandwidth_delta=dict(event_base_data['bandwidth_delta']),
                    timestamp=time.time(),
                    priority=event_base_data['priority']
                )
                
                start_time = time.time()
                recovery_results = manager.process_recovery_events([event], affected_services_dict)
                execution_time = time.time() - start_time
                
                for result in recovery_results:
                    print(f"      [{mode_label}] 恢复结果: 成功 {result.success_count} 个，失败 {result.failure_count} 个")
                    print(f"      [{mode_label}] 缓存命中: {result.path_cache_hits} 次，增量重算: {result.incremental_recalculations} 次")
                    print(f"      [{mode_label}] 执行时间: {execution_time:.2f} 秒")
                per_mode_path_search[mode_label] = manager.path_search_count - mode_path_search_before
                
                # 每种模式结束后回滚网络
                router.topology.restore_network_state(srlg_test_state)
                print(f"    [{mode_label}] 网络状态已恢复")
        
        finally:
            # 确保为下一次测试恢复网络状态
            router.topology.restore_network_state(srlg_test_state)

        # 记录该组的度量数据（仅在多组测试模式下）
        if multi_group_mode:
            metric_group_label = "|".join(map(str, srlg_group))
            for mode_label in per_mode_path_search or [cfg["label"] for cfg in recovery_managers]:
                search_count = per_mode_path_search.get(mode_label, 0)
                group_metrics_rows.append({
                    'group_index': i,
                    'srlg_group': metric_group_label,
                    'scenario': scenario['change_type'],
                    'mode': mode_label,
                    'retrieval_time_sec': gather_time,
                    'path_search_count': search_count
                })
    
    # 8. 显示统计信息（区分缓存模式）
    print(f"\n--- 网络 {network_name} 恢复统计 ---")
    
    # 收集统计信息用于CSV保存
    all_stats = []
    for config in recovery_managers:
        mode_label = config["label"]
        manager = config["manager"]
        stats = manager.get_recovery_statistics()
        print(f"\n[{mode_label}]")
        print(f"总事件数: {stats['total_events']}")
        print(f"总业务数: {stats['total_services']}")
        print(f"路径搜索次数: {stats['path_search_count']}")
        print(f"成功率: {stats['success_rate']:.2%}")
        print(f"总路径成本: {stats['total_path_cost']:.2f}")
        print(f"平均路径成本: {stats['average_path_cost']:.2f}")
        print(f"缓存命中: {stats['total_cache_hits']} 次")
        print(f"增量重算: {stats['total_recalculations']} 次")
        print(f"缓存命中率: {stats['cache_hit_rate']:.2%}")
        if stats.get('optimized_services', 0) > 0 or stats.get('total_cost_reduction', 0) > 0:
            print(f"优化迁移业务数: {stats['optimized_services']}")
            print(f"累计成本降低: {stats['total_cost_reduction']:.2f}")
        
        # 对于带宽增加场景，显示基准线对比
        if scenario['change_type'] == 'bandwidth_increase' and baseline_total_cost > 0:
            optimized_cost = stats['total_path_cost']
            cost_reduction = baseline_total_cost - optimized_cost
            cost_reduction_rate = (cost_reduction / baseline_total_cost * 100) if baseline_total_cost > 0 else 0
            print(f"基准线总成本: {baseline_total_cost:.2f}")
            print(f"优化后总成本: {optimized_cost:.2f}")
            print(f"成本降低: {cost_reduction:.2f} ({cost_reduction_rate:.2f}%)")
            stats['baseline_total_cost'] = baseline_total_cost
            stats['cost_reduction_from_baseline'] = cost_reduction
            stats['cost_reduction_rate'] = cost_reduction_rate
        
        # 保存统计信息
        all_stats.append({
            'mode': mode_label,
            **stats
        })
    
    # 9. 保存测试结果到CSV文件
    save_results_to_csv(network_name, scenario, test_srlg_groups, all_stats)

    # 10. 保存每组实验的耗时与搜索次数，并绘制分布图
    if multi_group_mode and group_metrics_rows:
        save_group_metrics(group_metrics_rows, network_name, scenario)



def main():
    """
    主函数 - 多网络增量恢复测试
    """
    # 设置固定随机种子以确保结果可重复
    random.seed(22)
    
    print("=== 多网络增量恢复测试 ===")
    
    # 获取可用的测试网络
    available_networks = get_available_networks()
    
    if not available_networks:
        print("错误: 找不到可用的测试网络")
        print("请确保 results/Result/ 目录下有完整的测试结果")
        return
    
    print(f"发现 {len(available_networks)} 个可用网络: {', '.join(available_networks)}")
    
    # 选择要测试的网络
    print("\n请选择要测试的网络:")
    for i, network in enumerate(available_networks, 1):
        print(f"{i}. {network}")
    print(f"{len(available_networks) + 1}. 所有网络")
    print(f"{len(available_networks) + 2}. 自定义选择（多个用逗号分隔，如：1,3,5）")
    
    try:
        choice = input(f"\n请输入选择 (1-{len(available_networks) + 2}): ").strip()
        choice_num = int(choice)
        
        if choice_num == len(available_networks) + 1:
            # 测试所有网络
            selected_networks = available_networks
        elif choice_num == len(available_networks) + 2:
            # 自定义选择多个网络
            network_input = input(f"请输入网络编号（用逗号分隔，如：1,3,5）: ").strip()
            network_indices = [int(s.strip()) for s in network_input.split(',') if s.strip()]
            # 过滤出有效的网络编号
            selected_networks = [available_networks[i - 1] for i in network_indices 
                               if 1 <= i <= len(available_networks)]
            if not selected_networks:
                print(f"错误: 没有找到有效的网络编号")
                return
                
            print(f"将测试指定的 {len(selected_networks)} 个网络: {selected_networks}")
        elif 1 <= choice_num <= len(available_networks):
            # 测试单个网络
            selected_networks = [available_networks[choice_num - 1]]
        else:
            print("无效选择")
            return
        
        print(f"\n开始测试网络: {', '.join(selected_networks)}")
        
        # 为所有网络统一选择恢复策略
        print(f"\n请为所有网络选择恢复策略（将应用到所有 {len(selected_networks)} 个网络）:")
        print("1. 路径迁移-使用缓存（加载历史缓存）")
        print("2. 路径迁移-实时缓存（不加载历史缓存）")
        print("3. 路径搜索-全量重算")
        print("0 或回车. 全部策略")
        print("（可多选，用逗号分隔，如：1,2 或 1,2,3）")
        
        try:
            recovery_choice = input(f"\n请输入选择: ").strip()
            selected_recovery_indices = None
            
            if not recovery_choice or recovery_choice == '0':
                print("  将为所有网络运行所有恢复策略")
                selected_recovery_indices = [1, 2, 3]
            else:
                try:
                    indices = [int(item.strip()) for item in recovery_choice.split(',') if item.strip()]
                    valid_indices = [idx for idx in indices if 1 <= idx <= 3]
                    if valid_indices:
                        selected_recovery_indices = valid_indices
                        print(f"  将为所有网络运行以下恢复策略:")
                        strategy_names = {
                            1: "路径迁移-使用缓存（加载历史缓存）",
                            2: "路径迁移-实时缓存（不加载历史缓存）",
                            3: "路径搜索-全量重算"
                        }
                        for idx in valid_indices:
                            print(f"    - {strategy_names[idx]}")
                    else:
                        print("  输入无效，将为所有网络运行所有恢复策略")
                        selected_recovery_indices = [1, 2, 3]
                except ValueError:
                    print("  输入无效，将为所有网络运行所有恢复策略")
                    selected_recovery_indices = [1, 2, 3]
        except KeyboardInterrupt:
            print(f"\n用户中断，退出测试")
            return
        except Exception as e:
            print(f"输入错误: {e}，将为所有网络运行所有恢复策略")
            selected_recovery_indices = [1, 2, 3]
        
        # 为所有网络统一选择故障类型
        print(f"\n请为所有网络选择故障类型（将应用到所有 {len(selected_networks)} 个网络）:")
        print("1. 链路故障模拟 (模拟SRLG中部分链路故障)")
        print("2. 带宽减少模拟 (模拟SRLG中链路带宽减少)")
        print("3. 带宽增加模拟 (模拟SRLG中链路带宽增加)")
        
        try:
            scenario_choice = input(f"\n请输入选择 (1-3): ").strip()
            scenario = None
            
            if scenario_choice == '1':
                scenario = {
                    'name': '链路故障模拟',
                    'change_type': 'link_failure',
                    'description': '模拟SRLG中部分链路故障'
                }
            elif scenario_choice == '2':
                scenario = {
                    'name': '带宽减少模拟',
                    'change_type': 'bandwidth_decrease', 
                    'description': '模拟SRLG中链路带宽减少'
                }
            elif scenario_choice == '3':
                scenario = {
                    'name': '带宽增加模拟',
                    'change_type': 'bandwidth_increase',
                    'description': '模拟SRLG中链路带宽增加'
                }
            else:
                print(f"无效选择，退出测试")
                return
                
            print(f"  将为所有网络使用故障类型: {scenario['name']}")
        except KeyboardInterrupt:
            print(f"\n用户中断，退出测试")
            return
        except Exception as e:
            print(f"输入错误: {e}，退出测试")
            return
        
        # 为所有网络统一选择SRLG配置
        print(f"\n请为所有网络选择SRLG测试配置（将应用到所有 {len(selected_networks)} 个网络）:")
        print("1. 指定SRLG编号（多个用逗号分隔，如：99,100,101）")
        print("2. 随机选择SRLG（输入要测试的数量）")
        print("3. 测试所有SRLG")
        print("4. 测试多组同时发生多个SRLG故障（如：100组，每组2个SRLG）")
        
        try:
            srlg_choice = input(f"\n请输入选择 (1-4): ").strip()
            srlg_selection_config = None
            
            if srlg_choice == '1':
                # 指定SRLG编号
                srlg_input = input(f"请输入SRLG编号（用逗号分隔）: ").strip()
                specified_srlgs = [int(s.strip()) for s in srlg_input.split(',') if s.strip()]
                srlg_selection_config = {
                    'choice': '1',
                    'specified_srlgs': specified_srlgs
                }
                print(f"  将为所有网络测试指定的SRLG: {specified_srlgs}")
            elif srlg_choice == '2':
                # 随机选择SRLG
                count_input = input(f"请输入要随机选择的SRLG数量: ").strip()
                count = int(count_input)
                if count <= 0:
                    print(f"错误: 数量应该大于0")
                    return
                srlg_selection_config = {
                    'choice': '2',
                    'random_count': count
                }
                print(f"  将为所有网络随机选择 {count} 个SRLG")
            elif srlg_choice == '3':
                # 测试所有SRLG
                srlg_selection_config = {
                    'choice': '3'
                }
                print(f"  将为所有网络测试所有SRLG")
            elif srlg_choice == '4':
                # 测试多组同时发生多个SRLG故障
                group_count_input = input(f"请输入要测试的组数（如：100）: ").strip()
                group_count = int(group_count_input)
                if group_count <= 0:
                    print(f"错误: 组数应该大于0")
                    return
                
                srlg_per_group_input = input(f"请输入每组同时发生的SRLG数量（如：2）: ").strip()
                srlg_per_group = int(srlg_per_group_input)
                if srlg_per_group <= 0:
                    print(f"错误: 每组SRLG数量应该大于0")
                    return
                
                srlg_selection_config = {
                    'choice': '4',
                    'group_count': group_count,
                    'srlg_per_group': srlg_per_group
                }
                print(f"  将为所有网络测试 {group_count} 组，每组同时发生 {srlg_per_group} 个SRLG故障")
            else:
                print(f"无效选择，退出测试")
                return
                
        except ValueError:
            print("请输入有效的数字")
            return
        except KeyboardInterrupt:
            print(f"\n用户中断，退出测试")
            return
        except Exception as e:
            print(f"输入错误: {e}，退出测试")
            return
        
        # 对每个选中的网络进行增量恢复测试
        for network in selected_networks:
            simulate_incremental_recovery_for_network(
                network, 
                selected_recovery_indices,
                scenario,
                srlg_selection_config
            )
        
        print("\n=== 所有网络增量恢复测试完成 ===")
        
    except ValueError:
        print("请输入有效的数字")
    except KeyboardInterrupt:
        print("\n测试被用户中断")
    except Exception as e:
        print(f"测试过程中发生错误: {e}")
        import traceback
        traceback.print_exc()


def select_recovery_modes(recovery_configs: List[Dict]) -> List[Dict]:
    """
    允许用户选择要运行的恢复策略
    """
    if not recovery_configs:
        return recovery_configs

    print("\n请选择要运行的恢复策略（可多选，逗号分隔，按回车默认全部）:")
    for idx, config in enumerate(recovery_configs, 1):
        print(f"{idx}. {config['label']}")
    print("0. 全部策略\n")

    choice = input("请输入选择: ").strip()
    if not choice or choice == '0':
        print("  将运行所有恢复策略")
        return recovery_configs

    try:
        indices = [int(item.strip()) for item in choice.split(',') if item.strip()]
        selected = [
            recovery_configs[idx - 1] for idx in indices
            if 1 <= idx <= len(recovery_configs)
        ]
        if selected:
            print("  将运行以下恢复策略:")
            for config in selected:
                print(f"    - {config['label']}")
            return selected
    except ValueError:
        pass

    print("  输入无效，默认运行所有恢复策略")
    return recovery_configs


def save_group_metrics(group_metrics_rows: List[Dict], network_name: str, scenario: Dict):
    """
    保存每组实验的耗时与路径搜索次数，并绘制分布图
    """
    if not group_metrics_rows:
        return

    result_dir = "results/incremental_recovery"
    os.makedirs(result_dir, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    scenario_name = scenario.get('change_type', 'unknown')
    base_name = f"group_metrics_{scenario_name}_{network_name}_{timestamp}"
    csv_path = os.path.join(result_dir, f"{base_name}.csv")

    fieldnames = ['group_index', 'srlg_group', 'scenario', 'mode', 'retrieval_time_sec', 'path_search_count']
    with open(csv_path, 'w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(group_metrics_rows)

    print(f"\n分组耗时与路径搜索次数已保存到: {csv_path}")

    # 聚合每组的耗时和路径搜索次数（按组求和）
    group_retrieval_times = {}
    group_path_search_totals = {}
    for row in group_metrics_rows:
        key = (row['group_index'], row['srlg_group'])
        group_retrieval_times.setdefault(key, row['retrieval_time_sec'])
        group_path_search_totals[key] = group_path_search_totals.get(key, 0) + row['path_search_count']

    try:
        import matplotlib.pyplot as plt
    except ImportError:
        print("  ⚠️ 未安装 matplotlib，跳过分布图绘制")
        return

    sorted_keys = sorted(group_retrieval_times.keys(), key=lambda x: x[0])
    group_indices = [key[0] for key in sorted_keys]
    retrieval_values = [group_retrieval_times[key] for key in sorted_keys]
    path_search_values = [group_path_search_totals[key] for key in sorted_keys]

    # 绘制获取受影响业务耗时分布图
    plt.figure(figsize=(10, 4))
    plt.plot(group_indices, retrieval_values, marker='o', linestyle='-', color='#1f77b4')
    plt.title(f"获取受影响业务耗时分布 - {network_name} ({scenario_name})")
    plt.xlabel("组序号")
    plt.ylabel("耗时（秒）")
    plt.grid(True, linestyle='--', alpha=0.3)
    plt.tight_layout()
    retrieval_plot_path = os.path.join(result_dir, f"{base_name}_retrieval_time.png")
    plt.savefig(retrieval_plot_path, dpi=200)
    plt.close()

    # 绘制路径搜索次数分布图
    plt.figure(figsize=(10, 4))
    plt.plot(group_indices, path_search_values, marker='o', linestyle='-', color='#ff7f0e')
    plt.title(f"路径搜索次数分布 - {network_name} ({scenario_name})")
    plt.xlabel("组序号")
    plt.ylabel("路径搜索次数")
    plt.grid(True, linestyle='--', alpha=0.3)
    plt.tight_layout()
    path_search_plot_path = os.path.join(result_dir, f"{base_name}_path_search.png")
    plt.savefig(path_search_plot_path, dpi=200)
    plt.close()

    print(f"  获取受影响业务耗时分布图: {retrieval_plot_path}")
    print(f"  路径搜索次数分布图: {path_search_plot_path}")


if __name__ == "__main__":
    main()
