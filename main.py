#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
大网网络生存性路由算法主程序
支持批量测试多个网络
"""

import sys
import os
import time


# 添加src目录到Python路径
sys.path.append(os.path.join(os.path.dirname(__file__), 'src'))

from core.survivability import SurvivabilityRouter # type: ignore

# 算法配置常量
ALGORITHM_CONFIG = {
    "single_path": {"name": "跨SRLG复用算法", "suffix": "cross_srlg_reuse"},
}

# 可用的网络列表
AVAILABLE_NETWORKS = [
    "example1", "example2", "example3", "example4", "example5", "example6", 
    "bn_format_1", "bn_format_2", 
    "bn_gen_1", "bn_gen_2", "bn_gen_3",
]


def get_algorithm_info(algorithm_type: str) -> tuple:
    """获取算法信息"""
    config = ALGORITHM_CONFIG.get(algorithm_type, ALGORITHM_CONFIG["single_path"])
    return config["name"], config["suffix"]


def check_files_exist(*file_paths: str) -> bool:
    """检查文件是否存在"""
    for file_path in file_paths:
        if not os.path.exists(file_path):
            print(f"错误: 找不到文件 {file_path}")
            return False
    return True


def run_algorithm_test(example_name: str, algorithm_type: str = "cross-srlg reuse", visualize_network: bool = False) -> bool:
    """运行指定网络的算法测试"""
    algorithm_name, algorithm_suffix = get_algorithm_info(algorithm_type)
    
    print(f"\n{'='*60}")
    print(f"开始测试网络: {example_name} - {algorithm_name}")
    print(f"{'='*60}")
    
    # 创建路由器实例
    router = SurvivabilityRouter()
    
    # 数据文件路径
    data_dir = f"大网生存性路由算法数据集/{example_name}"
    edges_file = os.path.join(data_dir, "edges.csv")
    services_file = os.path.join(data_dir, "services.csv")
    
    print(f"数据目录: {data_dir}")
    print(f"边数据文件: {edges_file}")
    print(f"业务数据文件: {services_file}")
    
    # 检查数据文件是否存在
    if not check_files_exist(edges_file, services_file):
        return False
    
    # 结果文件路径
    results_dir = f"results/result/{example_name}"
    result_file = os.path.join(results_dir, f"result_{algorithm_suffix}.csv")
    perf_file = os.path.join(results_dir, f"perfStatis_{algorithm_suffix}.csv")
    time_file = os.path.join(results_dir, f"timeStatis_{algorithm_suffix}.txt")
    failure_analysis_file = os.path.join(results_dir, f"failureAnalysis_{algorithm_suffix}.txt")
    
    # 确保结果目录存在
    os.makedirs(results_dir, exist_ok=True)
    print(f"结果目录: {results_dir}")
    
    try:
        print("\n--- 阶段1: 数据加载 ---")
        print("正在加载网络数据...")
        router.load_data(edges_file, services_file)

        print("\n--- 阶段2: 网络初始化 ---")
        print("正在初始化网络...")
        router.initialize_network(visualize=visualize_network, network_name=example_name) 
        
        print("\n--- 阶段3: 初始带宽分配 ---")
        print("正在分配初始带宽...")
        router.allocate_initial_bandwidth()
        
        print(f"\n--- 阶段4: {algorithm_name}执行 ---")
        print(f"正在运行{algorithm_name}...")

        # 运行算法
        start_time = time.time()
        results,time_cost = router.run_baseline_algorithm(algorithm_type, result_dir=results_dir, example_name=example_name)
        end_time = time.time()
        
        print("\n--- 阶段5: 结果保存 ---")
        # 保存结果文件
        router.save_results(results, result_file)
        router.save_performance_stats(perf_file)
        router.save_time_stats(time_file, end_time - start_time, time_cost)
        router.save_failure_analysis_report(results, failure_analysis_file)
        print(f"\n=== {algorithm_name}执行完成 ===")
        print(f"运行总时间: {end_time - start_time:.2f} 秒")
        print(f"SRLG算法执行时间: {time_cost:.2f} 秒")
        print(f"结果文件: {result_file}")
        print(f"性能统计文件: {perf_file}")
        
        return True
        
    except Exception as e:
        print(f"错误: {e}")
        import traceback
        traceback.print_exc()
        return False


def run_result_analysis(example_name: str, algorithm_type: str = "single_path") -> bool:
    """运行指定网络的结果分析"""
    algorithm_name, algorithm_suffix = get_algorithm_info(algorithm_type)
    
    print(f"\n{'='*60}")
    print(f"开始分析网络结果: {example_name} - {algorithm_name}")
    print(f"{'='*60}")
    
    try:
        from result_analysis import ResultAnalyzer
        
        analyzer = ResultAnalyzer()
        
        # 文件路径
        data_dir = f"大网生存性路由算法数据集/{example_name}"
        baseline_result_file = os.path.join(data_dir, "result_1.csv")
        baseline_perf_file = os.path.join(data_dir, "perfStatis_1.csv")
        algorithm_result_file = f"results/result/{example_name}/result_{algorithm_suffix}.csv"
        algorithm_perf_file = f"results/result/{example_name}/perfStatis_{algorithm_suffix}.csv"
        
        # 检查文件是否存在
        required_files = [baseline_result_file, baseline_perf_file, algorithm_result_file, algorithm_perf_file]
        if not check_files_exist(*required_files):
            return False
        
        # 加载原始结果数据（用于比较分析和详细分析）
        print("正在加载结果数据...")
        baseline_results, baseline_perf_stats = analyzer.load_results_from_files(baseline_result_file, baseline_perf_file)
        algorithm_results, algorithm_perf_stats = analyzer.load_results_from_files(algorithm_result_file, algorithm_perf_file)
        
        # 分析基线算法结果（使用已加载的数据，避免重复加载）
        print("正在分析基线算法结果...")
        baseline_result = analyzer.analyze_dataset_with_data(
            "基线算法", data_dir, baseline_results, baseline_perf_stats, load_network=True
        )
        
        # 分析新算法结果（使用已加载的数据，避免重复加载）
        print(f"正在分析{algorithm_name}结果...")
        algorithm_result = analyzer.analyze_dataset_with_data(
            algorithm_name, data_dir, algorithm_results, algorithm_perf_stats, load_network=False
        )
        
        # 比较结果并保存
        comparison_file = f"results/result/{example_name}/comparison_{example_name}_{algorithm_suffix}.txt"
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
            f.write(f"网络: {example_name}\n")
            f.write(f"算法: {algorithm_name}\n")
            f.write(f"基线算法文件: {baseline_result_file}\n")
            f.write(f"新算法文件: {algorithm_result_file}\n\n")
            f.write(output_buffer.getvalue())
        
        print(f"\n比较结果已保存到: {comparison_file}")     
        return True
        
    except Exception as e:
        print(f"结果分析错误: {e}")
        import traceback
        traceback.print_exc()
        return False


def get_user_algorithm_choice() -> list:
    """获取用户算法选择"""
    print("\n请选择要使用的算法:")
    print("1. 跨SRLG复用算法 (Cross-SRLG Reuse Algorithm)")
    
    choice_map = {
        '1': ["cross-srlg reuse"],
    }
    
    while True:
        choice = input("\n请输入选择 (1): ").strip()
        if choice in choice_map:
            selected_algorithms = choice_map[choice]
            print(f"\n已选择: {', '.join([get_algorithm_info(alg)[0] for alg in selected_algorithms])}")
            
            # 确认选择
            confirm = input("确认选择? (y/n): ").strip().lower()
            if confirm in ['y', 'yes', '是']:
                return selected_algorithms
            else:
                print("请重新选择算法...")
                continue
        print("无效选择，请输入 1")


def get_network_choice() -> list:
    """获取用户网络选择"""
    print("\n可用的测试网络:")
    for i, network in enumerate(AVAILABLE_NETWORKS, 1):
        print(f"{i}. {network}")
    print(f"{len(AVAILABLE_NETWORKS) + 1}. 所有网络")
    print(f"{len(AVAILABLE_NETWORKS) + 2}. 自定义选择")
    
    while True:
        try:
            choice = input(f"\n请输入选择 (1-{len(AVAILABLE_NETWORKS) + 2}): ").strip()
            choice_num = int(choice)
            
            if choice_num == len(AVAILABLE_NETWORKS) + 1:
                # 选择所有网络
                selected_networks = AVAILABLE_NETWORKS.copy()
                print(f"\n已选择所有网络: {', '.join(selected_networks)}")
                return selected_networks
                
            elif choice_num == len(AVAILABLE_NETWORKS) + 2:
                # 自定义选择
                print("\n请输入要测试的网络编号（用逗号分隔，如: 1,3,5）:")
                custom_input = input().strip()
                try:
                    # 解析输入的编号
                    input_parts = [x.strip() for x in custom_input.split(',') if x.strip()]
                    if not input_parts:
                        print("输入不能为空，请重新选择")
                        continue

                    network_indices = []
                    invalid_indices = []

                    for part in input_parts:
                        try:
                            idx = int(part) - 1  # 转换为0-based索引
                            if 0 <= idx < len(AVAILABLE_NETWORKS):
                                network_indices.append(idx)
                            else:
                                invalid_indices.append(part)
                        except ValueError:
                            invalid_indices.append(part)

                    # 检查是否有无效输入
                    if invalid_indices:
                        print(f"无效的网络编号: {', '.join(invalid_indices)}")
                        print(f"有效范围: 1-{len(AVAILABLE_NETWORKS)}")
                        continue

                    # 去重并保持顺序
                    unique_indices = []
                    seen = set()
                    for idx in network_indices:
                        if idx not in seen:
                            unique_indices.append(idx)
                            seen.add(idx)

                    selected_networks = [AVAILABLE_NETWORKS[i] for i in unique_indices]
                    print(f"\n已选择网络: {', '.join(selected_networks)}")
                    return selected_networks

                except Exception as e:
                    print(f"输入格式错误: {e}")
                    print("请使用逗号分隔的数字编号，如: 1,3,5")
                    continue
                    
            elif 1 <= choice_num <= len(AVAILABLE_NETWORKS):
                # 选择单个网络
                selected_networks = [AVAILABLE_NETWORKS[choice_num - 1]]
                print(f"\n已选择网络: {', '.join(selected_networks)}")
                return selected_networks
            else:
                print(f"无效选择，请输入 1-{len(AVAILABLE_NETWORKS) + 2}")
                
        except ValueError:
            print("请输入有效的数字")


def main():
    """主函数"""
    print("=== 大网网络生存性路由算法批量测试 ===")
    
    # 获取网络选择
    networks_to_test = get_network_choice()
    
    # 获取算法选择
    algorithms_to_test = get_user_algorithm_choice()

    # 获取可视化选择
    visualize_choice = input("\n是否在网络初始化时生成网络拓扑可视化图片? (y/n): ").strip().lower()
    visualize_network = visualize_choice in ['y', 'yes', '是']
    if visualize_network:
        print("✅ 已启用网络可视化功能")
        print("   可视化图片将保存到 results/result/{网络名称}/network_topology_{网络名称}.png")
        print("   注意: 需要安装可选依赖 networkx 和 matplotlib")
        print("   安装命令: pip install networkx matplotlib")
    else:
        print("❌ 已禁用网络可视化功能")
    
    # 显示测试配置
    print(f"\n{'='*60}")
    print("测试配置确认:")
    print(f"{'='*60}")
    print(f"测试网络: {', '.join(networks_to_test)}")
    algorithm_names = [get_algorithm_info(alg)[0] for alg in algorithms_to_test]
    print(f"测试算法: {', '.join(algorithm_names)}")
    total_tests = len(networks_to_test) * len(algorithms_to_test)
    print(f"总测试数: {total_tests}")
    print(f"{'='*60}")
    
    # 确认是否继续
    confirm = input("\n是否开始测试? (y/n): ").strip().lower()
    if confirm not in ['y', 'yes', '是']:
        print("测试已取消")
        return
    
    # 执行测试
    total_start_time = time.time()
    success_count = 0
    current_test = 0
    total_tests = len(networks_to_test) * len(algorithms_to_test)
    
    for network in networks_to_test:
        for algorithm_type in algorithms_to_test:
            current_test += 1
            algorithm_name = get_algorithm_info(algorithm_type)[0]
            
            print(f"\n{'='*80}")
            print(f"测试进度: {current_test}/{total_tests} - {network} - {algorithm_name}")
            print(f"{'='*80}")
            
            network_success = True
            
            # 运行算法测试
            if not run_algorithm_test(network, algorithm_type, visualize_network):
                network_success = False
                print(f"网络 {network} 的{algorithm_name}测试失败")
                continue
            
            # 运行结果分析
            if not run_result_analysis(network, algorithm_type):
                network_success = False
                print(f"网络 {network} 的{algorithm_name}结果分析失败")
                continue
            
            if network_success:
                success_count += 1
                print(f"网络 {network} 的{algorithm_name}测试完成!")
            else:
                print(f"网络 {network} 的{algorithm_name}测试失败!")
    
    total_end_time = time.time()
    
    # 总结
    print(f"\n{'='*80}")
    print(f"测试总结")
    print(f"{'='*80}")
    print(f"总测试数: {total_tests}")
    print(f"成功测试数: {success_count}")
    print(f"失败测试数: {total_tests - success_count}")
    print(f"总耗时: {total_end_time - total_start_time:.2f} 秒")
    
    if success_count == total_tests:
        print("🎉 所有测试成功!")
    elif success_count > 0:
        print(f"⚠️  部分测试成功 ({success_count}/{total_tests})")
    else:
        print("❌ 所有测试失败")
    
    # 等待用户按键
    input("\n按回车键退出...")


if __name__ == "__main__":
    main() 