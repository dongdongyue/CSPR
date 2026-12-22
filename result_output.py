#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
大网网络生存性路由算法主程序
"""

import sys
import os
import time
from pathlib import Path

# 添加src目录到Python路径
sys.path.append(os.path.join(os.path.dirname(__file__), 'src'))

from core.survivability import SurvivabilityRouter  # type: ignore


def main():
    """主函数"""
    print("=== 大网网络生存性路由算法 ===")
    
    # 创建路由器实例
    router = SurvivabilityRouter()
    
    # 数据文件路径
    data_dir = "大网生存性路由算法数据集/example6"
    edges_file = os.path.join(data_dir, "edges.csv")
    services_file = os.path.join(data_dir, "services.csv")
    
    # 提取数据集名称作为文件后缀
    dataset_name = os.path.basename(data_dir)  # 获取 "example6"
    
    # 结果文件路径
    results_dir = f"results/result/{dataset_name}"
    result_file = os.path.join(results_dir, f"result_baseline1.csv")
    perf_file = os.path.join(results_dir, f"perfStatis_baseline1.csv")
    
    print(f"数据目录: {data_dir}")
    print(f"边数据文件: {edges_file}")
    print(f"业务数据文件: {services_file}")
    
    # 检查数据文件是否存在
    if not os.path.exists(edges_file):
        print(f"错误: 找不到边数据文件 {edges_file}")
        return
    
    if not os.path.exists(services_file):
        print(f"错误: 找不到业务数据文件 {services_file}")
        return
    
    # 确保结果目录存在
    os.makedirs(results_dir, exist_ok=True)
    print(f"结果目录: {results_dir}")
    
    try:
        print("\n--- 阶段1: 数据加载 ---")
        print("正在加载网络数据...")
        
        # 加载数据
        router.load_data(edges_file, services_file)

        print("\n--- 阶段2: 网络初始化 ---")
        print("正在初始化网络...")

        # 初始化网络
        router.initialize_network() 
        
        print("\n--- 阶段3: 初始带宽分配 ---")
        print("正在分配初始带宽...")
        # 分配初始带宽
        router.allocate_initial_bandwidth()
        
        print("\n--- 阶段4: 基线算法执行 ---")
        print("正在运行基线算法...")
        # 运行基线算法
        start_time = time.time()
        print(router.service_manager.services[107])
        results = router.run_baseline_algorithm()
        end_time = time.time()
        
        print("\n--- 阶段5: 结果保存 ---")
        # 保存结果文件
        router.save_results(results, result_file)
        
        # 保存性能统计文件
        router.save_performance_stats(perf_file)
        
        # 保存成功率统计
        success_rate_file = os.path.join(results_dir, f"success_rate_stats_baseline1.txt")
        router.save_success_rate_stats(results, success_rate_file)
        
        # 保存资源使用率统计
        resource_util_file = os.path.join(results_dir, f"resource_utilization_stats_baseline1.txt")
        router.save_resource_utilization_stats(results, resource_util_file)

        print(f"\n=== 算法执行完成 ===")
        print(f"运行时间: {end_time - start_time:.2f} 秒")
        print(f"结果文件: {result_file}")
        print(f"性能统计文件: {perf_file}")
        print(f"成功率统计文件: {success_rate_file}")
        print(f"资源使用率统计文件: {resource_util_file}")
        
    except Exception as e:
        print(f"错误: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main() 