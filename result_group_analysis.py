#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SRLG故障性能统计分析
根据影响的业务数分组统计平均每个业务花费的时间
支持批量分析多个网络
"""

import csv
import os
from collections import defaultdict
from typing import Dict, List, Tuple, Optional

def analyze_srlg_performance(csv_file_path: str, network_name: str = None):
    """
    分析SRLG故障性能数据
    
    Args:
        csv_file_path: CSV文件路径
        network_name: 网络名称（用于显示）
    
    Returns:
        Dict: 分析结果
    """
    if not os.path.exists(csv_file_path):
        print(f"错误: 文件不存在: {csv_file_path}")
        return None
    
    # 定义分组：业务数范围 -> 组名
    groups = {
        (0, 10): "0-10业务",
        (10, 100): "10-100业务",
        (100, 1000): "100-1000业务",
        (1000, float('inf')): "1000以上业务"
    }
    
    # 存储每组的数据: {组名: [(total_consume, total_num), ...]}
    group_data = defaultdict(list)
    
    # 读取CSV文件
    with open(csv_file_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                total_num = int(row['total_num'])
                total_consume = float(row['total_consume'])
                srlg_id = row.get('srlg_id', 'N/A')
                
                # 跳过total_num为0的行（没有业务受影响）
                if total_num == 0:
                    continue
                
                # 确定该记录属于哪个组
                for (min_num, max_num), group_name in groups.items():
                    if min_num <= total_num < max_num:
                        group_data[group_name].append({
                            'srlg_id': srlg_id,
                            'total_num': total_num,
                            'total_consume': total_consume,
                            'avg_time_per_service': total_consume / total_num
                        })
                        break
            except (ValueError, KeyError) as e:
                print(f"警告: 跳过无效行: {row}, 错误: {e}")
                continue
    
    # 统计和输出结果
    if network_name:
        print("\n" + "=" * 80)
        print(f"SRLG故障性能统计分析 - {network_name}")
        print("=" * 80)
        print(f"数据文件: {csv_file_path}\n")
    
    results = []
    
    for group_name in ["0-10业务", "10-100业务", "100-1000业务", "1000以上业务"]:
        if group_name not in group_data:
            if network_name:
                print(f"{group_name}: 无数据")
            continue
        
        data = group_data[group_name]
        total_records = len(data)
        total_services = sum(d['total_num'] for d in data)
        total_consume_sum = sum(d['total_consume'] for d in data)
        
        # 计算平均每个业务花费的时间
        if total_services > 0:
            avg_time_per_service = total_consume_sum / total_services
        else:
            avg_time_per_service = 0
        
        # 计算每个SRLG的平均时间，然后求整体平均
        avg_per_srlg = sum(d['avg_time_per_service'] for d in data) / total_records if total_records > 0 else 0
        
        # 计算中位数
        sorted_avg_times = sorted([d['avg_time_per_service'] for d in data])
        median_time = sorted_avg_times[len(sorted_avg_times) // 2] if sorted_avg_times else 0
        
        # 计算最大值和最小值
        max_time = max(d['avg_time_per_service'] for d in data) if data else 0
        min_time = min(d['avg_time_per_service'] for d in data) if data else 0
        
        if network_name:
            print(f"\n【{group_name}】")
            print(f"  故障SRLG数量: {total_records}")
            print(f"  总业务数: {total_services}")
            print(f"  总耗时: {total_consume_sum:.4f} 秒")
            print(f"  平均每个业务耗时: {avg_time_per_service:.6f} 秒")
            print(f"  每个SRLG的平均业务耗时: {avg_per_srlg:.6f} 秒")
            print(f"  中位数业务耗时: {median_time:.6f} 秒")
            print(f"  最大业务耗时: {max_time:.6f} 秒")
            print(f"  最小业务耗时: {min_time:.6f} 秒")
        
        results.append({
            'group': group_name,
            'srlg_count': total_records,
            'total_services': total_services,
            'total_consume': total_consume_sum,
            'avg_time_per_service': avg_time_per_service,
            'avg_per_srlg': avg_per_srlg,
            'median_time': median_time,
            'max_time': max_time,
            'min_time': min_time
        })
    
    # 输出汇总表格
    if network_name:
        print("\n" + "=" * 80)
        print("汇总表格")
        print("=" * 80)
        print(f"{'组别':<15} {'SRLG数':<10} {'总业务数':<12} {'平均业务耗时(秒)':<20} {'中位数(秒)':<15}")
        print("-" * 80)
        for r in results:
            print(f"{r['group']:<15} {r['srlg_count']:<10} {r['total_services']:<12} {r['avg_time_per_service']:<20.6f} {r['median_time']:<15.6f}")
    
    return {
        'network_name': network_name or os.path.basename(os.path.dirname(csv_file_path)),
        'results': results
    }


def analyze_all_networks(result_dir: str = "results/Result"):
    """
    分析所有网络的数据
    
    Args:
        result_dir: 结果目录路径
    """
    if not os.path.exists(result_dir):
        print(f"错误: 目录不存在: {result_dir}")
        return
    
    # 查找所有包含 perfStatis_cross_srlg_reuse.csv 的子目录
    networks = []
    for item in os.listdir(result_dir):
        item_path = os.path.join(result_dir, item)
        if os.path.isdir(item_path):
            csv_file = os.path.join(item_path, "perfStatis_cross_srlg_reuse.csv")
            if os.path.exists(csv_file):
                networks.append((item, csv_file))
    
    if not networks:
        print(f"错误: 在 {result_dir} 中未找到任何 perfStatis_cross_srlg_reuse.csv 文件")
        return
    
    print("=" * 80)
    print("批量分析所有网络")
    print("=" * 80)
    print(f"找到 {len(networks)} 个网络:\n")
    for name, _ in networks:
        print(f"  - {name}")
    
    # 分析每个网络
    all_network_results = []
    for network_name, csv_file in sorted(networks):
        result = analyze_srlg_performance(csv_file, network_name)
        if result:
            all_network_results.append(result)
    
    # 汇总所有网络的结果
    print("\n" + "=" * 80)
    print("所有网络汇总统计")
    print("=" * 80)
    
    # 按组别汇总
    group_names = ["0-10业务", "10-100业务", "100-1000业务", "1000以上业务"]
    summary_by_group = {group: {
        'total_srlg_count': 0,
        'total_services': 0,
        'total_consume': 0,
        'network_count': 0,
        'avg_times': []
    } for group in group_names}
    
    for network_result in all_network_results:
        for group_result in network_result['results']:
            group_name = group_result['group']
            if group_name in summary_by_group:
                summary_by_group[group_name]['total_srlg_count'] += group_result['srlg_count']
                summary_by_group[group_name]['total_services'] += group_result['total_services']
                summary_by_group[group_name]['total_consume'] += group_result['total_consume']
                summary_by_group[group_name]['network_count'] += 1
                summary_by_group[group_name]['avg_times'].append(group_result['avg_time_per_service'])
    
    # 输出汇总表格
    print(f"\n{'组别':<15} {'网络数':<10} {'总SRLG数':<12} {'总业务数':<15} {'总耗时(秒)':<15} {'平均业务耗时(秒)':<20} {'网络平均耗时(秒)':<20}")
    print("-" * 110)
    
    for group_name in group_names:
        summary = summary_by_group[group_name]
        if summary['total_services'] > 0:
            overall_avg = summary['total_consume'] / summary['total_services']
        else:
            overall_avg = 0
        
        if summary['avg_times']:
            network_avg = sum(summary['avg_times']) / len(summary['avg_times'])
        else:
            network_avg = 0
        
        print(f"{group_name:<15} {summary['network_count']:<10} {summary['total_srlg_count']:<12} "
              f"{summary['total_services']:<15} {summary['total_consume']:<15.4f} "
              f"{overall_avg:<20.6f} {network_avg:<20.6f}")
    
    # 输出每个网络的详细对比表格
    print("\n" + "=" * 80)
    print("各网络详细对比（平均每个业务耗时，单位：秒）")
    print("=" * 80)
    
    # 表头
    header = f"{'网络名称':<20}"
    for group_name in group_names:
        header += f" {group_name:<15}"
    print(header)
    print("-" * 95)
    
    # 每个网络的数据
    for network_result in sorted(all_network_results, key=lambda x: x['network_name']):
        row = f"{network_result['network_name']:<20}"
        group_dict = {r['group']: r['avg_time_per_service'] for r in network_result['results']}
        for group_name in group_names:
            if group_name in group_dict:
                row += f" {group_dict[group_name]:<15.6f}"
            else:
                row += f" {'N/A':<15}"
        print(row)
    
    # 保存结果到CSV文件
    output_file = os.path.join(result_dir, "group_analysis_summary.csv")
    save_results_to_csv(all_network_results, summary_by_group, group_names, output_file)
    print(f"\n结果已保存到: {output_file}")
    
    return all_network_results


def save_results_to_csv(all_network_results, summary_by_group, group_names, output_file):
    """
    将分析结果保存到CSV文件
    
    Args:
        all_network_results: 所有网络的分析结果
        summary_by_group: 按组别汇总的数据
        group_names: 组别名称列表
        output_file: 输出文件路径
    """
    import csv
    from datetime import datetime
    
    # 创建输出目录（如果不存在）
    os.makedirs(os.path.dirname(output_file), exist_ok=True)
    
    with open(output_file, 'w', newline='', encoding='utf-8-sig') as f:
        writer = csv.writer(f)
        
        # 写入汇总统计
        writer.writerow(["所有网络汇总统计"])
        writer.writerow(["生成时间", datetime.now().strftime("%Y-%m-%d %H:%M:%S")])
        writer.writerow([])
        writer.writerow(["组别", "网络数", "总SRLG数", "总业务数", "总耗时(秒)", "平均业务耗时(秒)", "网络平均耗时(秒)"])
        
        for group_name in group_names:
            summary = summary_by_group[group_name]
            if summary['total_services'] > 0:
                overall_avg = summary['total_consume'] / summary['total_services']
            else:
                overall_avg = 0
            
            if summary['avg_times']:
                network_avg = sum(summary['avg_times']) / len(summary['avg_times'])
            else:
                network_avg = 0
            
            writer.writerow([
                group_name,
                summary['network_count'],
                summary['total_srlg_count'],
                summary['total_services'],
                f"{summary['total_consume']:.4f}",
                f"{overall_avg:.6f}",
                f"{network_avg:.6f}"
            ])
        
        writer.writerow([])
        writer.writerow([])
        
        # 写入各网络详细对比
        writer.writerow(["各网络详细对比（平均每个业务耗时，单位：秒）"])
        writer.writerow([])
        
        # 表头
        header = ["网络名称"] + group_names
        writer.writerow(header)
        
        # 每个网络的数据
        for network_result in sorted(all_network_results, key=lambda x: x['network_name']):
            group_dict = {r['group']: r['avg_time_per_service'] for r in network_result['results']}
            row = [network_result['network_name']]
            for group_name in group_names:
                if group_name in group_dict:
                    row.append(f"{group_dict[group_name]:.6f}")
                else:
                    row.append("N/A")
            writer.writerow(row)
        
        writer.writerow([])
        writer.writerow([])
        
        # 写入每个网络的详细统计
        writer.writerow(["各网络详细统计"])
        writer.writerow([])
        
        for network_result in sorted(all_network_results, key=lambda x: x['network_name']):
            writer.writerow([f"网络: {network_result['network_name']}"])
            writer.writerow(["组别", "SRLG数", "总业务数", "总耗时(秒)", "平均业务耗时(秒)", "中位数(秒)", "最大(秒)", "最小(秒)"])
            
            for group_result in network_result['results']:
                writer.writerow([
                    group_result['group'],
                    group_result['srlg_count'],
                    group_result['total_services'],
                    f"{group_result['total_consume']:.4f}",
                    f"{group_result['avg_time_per_service']:.6f}",
                    f"{group_result['median_time']:.6f}",
                    f"{group_result['max_time']:.6f}",
                    f"{group_result['min_time']:.6f}"
                ])
            
            writer.writerow([])


if __name__ == "__main__":
    # 分析所有网络
    results = analyze_all_networks("results/Result")
    
    # 如果只想分析单个网络，可以取消下面的注释
    # single_file = "results/Result/example1/perfStatis_cross_srlg_reuse.csv"
    # if os.path.exists(single_file):
    #     analyze_srlg_performance(single_file, "example1")
