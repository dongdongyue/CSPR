# -*- coding: utf-8 -*-
"""
大网网络生存性路由算法核心模块

本模块包含网络生存性路由算法的主要实现，提供以下核心功能：
- 网络拓扑管理 (NetworkTopology, Edge)
- 业务管理 (ServiceManager, Service)  
- 带宽管理 (BandwidthManager)
- 路径计算 (PathCalculator, PathResult)
- 生存性路由算法 (SurvivabilityRouter, PerformanceStats)

主要类说明：
- SurvivabilityRouter: 生存性路由算法主控制器
- NetworkTopology: 网络拓扑结构管理
- ServiceManager: 业务请求管理
- BandwidthManager: 网络带宽资源管理
- PathCalculator: 路径计算引擎
"""

from .survivability import (
    SurvivabilityRouter,
    PerformanceStats
)
from .network import (
    NetworkTopology,
    Edge
)
from .service import (
    ServiceManager,
    Service,
)
from .bandwidth import (
    BandwidthManager
)
from .path import (
    PathCalculator,
    PathResult
)
from .incremental_recovery import (
    IncrementalRecoveryManager,
    ResourceChangeEvent,
    RecoveryResult
)


__all__ = [
    'SurvivabilityRouter',
    'PerformanceStats',
    'NetworkTopology', 
    'BandwidthManager',
    'ServiceManager',
    'PathCalculator',
    'Edge',
    'Service',
    'PathResult',
    'IncrementalRecoveryManager',
    'ResourceChangeEvent',
    'RecoveryResult'
] 