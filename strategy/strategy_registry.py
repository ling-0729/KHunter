"""
策略注册器 - 支持动态加载策略
"""
import importlib
import sys
from pathlib import Path
import yaml
from utils.feature_config_checker import FeatureConfigChecker


class StrategyRegistry:
    """策略注册器"""
    
    def __init__(self, params_file="config/strategy_params.yaml", order_file="config/strategy_order.yaml"):
        self.strategies = {}
        self.display_name_map = {}  # 从display_name到策略名称的映射
        self.params_file = Path(params_file)
        self.order_file = Path(order_file)
        self.params = self._load_params()
        self.strategy_order = self._load_strategy_order()
    
    def _load_params(self):
        """加载策略参数配置"""
        if self.params_file.exists():
            with open(self.params_file, 'r', encoding='utf-8') as f:
                return yaml.safe_load(f) or {}
        return {}
    
    def _load_strategy_order(self):
        """加载策略排序配置"""
        # 如果排序文件不存在，返回空字典
        if not self.order_file.exists():
            return {}
        
        try:
            with open(self.order_file, 'r', encoding='utf-8') as f:
                config = yaml.safe_load(f) or {}
                # 构建策略名称到排序的映射
                order_map = {}
                for item in config.get('strategy_order', []):
                    order_map[item['name']] = item['order']
                return order_map
        except Exception as e:
            print(f"[WARNING] 加载策略排序配置失败: {e}")
            return {}
    
    def register(self, strategy_class, name=None):
        """
        注册策略
        :param strategy_class: 策略类
        :param name: 策略名称（默认使用类名）
        """
        strategy_name = name or strategy_class.__name__
        
        # 获取该策略的配置 - 从 strategies 嵌套结构中获取
        strategies_config = self.params.get('strategies', {})
        strategy_config = strategies_config.get(strategy_name, {})
        
        # 分离元数据、参数定义和参数值
        # 元数据字段
        metadata_fields = {'display_name', 'description', 'icon', 'color'}
        # 参数定义字段
        definition_fields = {'param_groups', 'param_details'}
        
        # 提取参数值（排除元数据和定义字段）
        params = strategy_config.get('params', {})
        params = self._convert_param_types(params, strategy_name)
        
        # 实例化策略
        strategy = strategy_class(params=params)
        
        # 存储元数据到策略对象
        strategy.metadata = {k: strategy_config.get(k) 
                            for k in metadata_fields 
                            if k in strategy_config}
        
        # 存储参数定义到策略对象
        strategy.param_groups = strategy_config.get('param_groups', [])
        strategy.param_details = strategy_config.get('param_details', {})
        
        self.strategies[strategy_name] = strategy
        
        return strategy
    
    def _load_strategy_params(self, strategy_name):
        """
        从配置文件加载指定策略的最新参数
        :param strategy_name: 策略名称
        :return: 参数字典
        """
        params_config = self._load_params()
        strategies_config = params_config.get('strategies', {})
        strategy_config = strategies_config.get(strategy_name, {})
        params = strategy_config.get('params', {})
        return self._convert_param_types(params, strategy_name)
    
    def _convert_param_types(self, params: dict, strategy_name: str) -> dict:
        """
        转换参数类型，确保配置文件中的字符串格式正确转换为Python类型
        :param params: 原始参数字典
        :param strategy_name: 策略名称
        :return: 类型正确的参数字典
        """
        if not params:
            return {}
        
        converted = {}
        for key, value in params.items():
            if key == 'ma_periods' and value is not None:
                converted[key] = self._parse_ma_periods(value)
            elif key == 'volume_ratio_max' and value == 'null':
                converted[key] = None
            elif isinstance(value, str) and value.strip().lower() in ('true', 'false'):
                # 【2026-09-19 修复】YAML 中的 'true'/'false' 是**字符串**，被当作布尔用时
                # 非空字符串恒为真 → 配置写 'false' 实际生效 True。
                # 踩坑实例：超跌反弹策略 fractal_require_yang='false' 实际仍要求阳线，
                # 与配置意图相反（排查记录：超跌反弹选股条件梳理）。此处统一转为真 bool。
                converted[key] = value.strip().lower() == 'true'
            else:
                converted[key] = value
        return converted
    
    def _parse_ma_periods(self, value):
        """
        解析 ma_periods 参数，支持多种格式
        :param value: 原始值 (如 "5,10,20", "[5, 10, 20]", [5, 10, 20])
        :return: 整数列表
        """
        if isinstance(value, list):
            return value
        if isinstance(value, str):
            value = value.strip()
            if value.startswith('[') and value.endswith(']'):
                value = value[1:-1]
            parts = [p.strip() for p in value.split(',')]
            return [int(p) for p in parts if p]
        return value
    
    def get_strategy(self, name):
        """
        获取已注册的策略 - 每次都从配置文件重新加载参数
        :param name: 策略名称
        :return: 策略对象（参数为最新值）
        """
        if name not in self.strategies:
            return None
        
        # 从配置文件加载最新的参数
        latest_params = self._load_strategy_params(name)
        
        # 获取缓存的策略对象
        strategy = self.strategies[name]
        
        # 重新实例化策略对象，确保参数经过正确的转换逻辑
        # 这样可以确保CAP等参数的单位转换正确进行
        strategy_class = type(strategy)
        new_strategy = strategy_class(params=latest_params)
        
        # 保留元数据和参数定义
        new_strategy.metadata = getattr(strategy, 'metadata', {})
        new_strategy.param_groups = getattr(strategy, 'param_groups', [])
        new_strategy.param_details = getattr(strategy, 'param_details', {})
        
        # 更新缓存中的策略对象
        self.strategies[name] = new_strategy
        
        return new_strategy
    
    def list_strategies(self):
        """列出所有已注册的策略（按排序顺序）"""
        # 如果有排序配置，按排序顺序返回
        if self.strategy_order:
            sorted_strategies = sorted(
                self.strategies.keys(),
                key=lambda x: self.strategy_order.get(x, float('inf'))
            )
            return sorted_strategies
        # 否则返回原始顺序
        return list(self.strategies.keys())
    
    def auto_register_from_directory(self, strategy_dir="strategy"):
        """
        自动从目录加载策略
        导入所有非 _ 开头的 .py 文件
        
        注意：择时策略不在此注册，选股策略不需要配置文件检查
        """
        # 注意：移除了"如果已经有策略注册，跳过自动注册"的检查
        # 这样可以确保即使registry已经初始化过，仍然可以重新注册策略
        
        strategy_path = Path(strategy_dir)
        if not strategy_path.exists():
            strategy_path = Path(__file__).parent
        
        # 添加策略目录到路径
        if str(strategy_path) not in sys.path:
            sys.path.insert(0, str(strategy_path))
        
        # 遍历策略文件
        for py_file in strategy_path.glob("*.py"):
            if py_file.name.startswith("_"):
                continue
            
            module_name = py_file.stem
            
            try:
                # 动态导入模块
                if module_name in sys.modules:
                    module = sys.modules[module_name]
                else:
                    module = importlib.import_module(module_name)
                
                # 查找策略类（继承自 BaseStrategy 的类）
                from strategy.base_strategy import BaseStrategy
                
                # 配置检查标志（只在需要时检查一次）
                has_valid_config = None
                
                for attr_name in dir(module):
                    attr = getattr(module, attr_name)
                    if (isinstance(attr, type) and 
                        issubclass(attr, BaseStrategy) and 
                        attr is not BaseStrategy):
                        
                        # 使用类名作为策略名称，以便与配置文件中的键匹配
                        # 这样可以确保 register 方法能正确加载参数
                        strategy_class_name = attr.__name__
                        
                        # 跳过事件驱动策略（通过检查实例的name属性）
                        strategy_instance = attr()
                        if strategy_instance.name == "事件驱动策略":
                            print(f"  [SKIP] 跳过策略: {strategy_instance.name}")
                            continue
                        
                        # 仙人指路策略（ImmortalGuidanceStrategy）不需要配置文件检查
                        
                        # 注册策略（使用类名作为键，以便与配置文件匹配）
                        self.register(attr, name=strategy_class_name)
                        print(f"  [OK] 注册策略: {strategy_instance.name} (类名: {strategy_class_name})")
                        
            except Exception as e:
                print(f"  [ERROR] 加载 {module_name} 失败: {e}")
                import traceback
                traceback.print_exc()

        # ★★【2026-11-12 ✓】**清理已下线的策略** ✗→✓
        #   事故 ✓：策略文件被移入 `strategy/disabled/` 后，**单例注册表**里
        #     旧条目不会自己消失 ✗ ⇒ 前端下拉 / 回测仍可选到"已下线策略"✗✓
        #     （实测：文件已移走，接口仍返回 低波趋势策略 / 恐慌反包策略 ✗）。
        #   ⇒ 扫描完就**删掉"类所在文件已不在本目录"的条目** ✓
        #     （只看 `strategy/` 下的模块 ✓，别处注册的不动 ✗；失败则保留不动 ✓）。
        try:
            alive = set()
            for name, obj in list(self.strategies.items()):
                mod = sys.modules.get(getattr(type(obj), '__module__', '') or '')
                f = getattr(mod, '__file__', None) if mod else None
                if not f:
                    continue                            # 判不出 ⇒ 保留 ✓（保守 ✓）
                fpath = Path(f)
                try:
                    same_dir = fpath.parent.resolve() == strategy_path.resolve()
                except Exception:
                    same_dir = False
                if same_dir and not fpath.exists():
                    self.strategies.pop(name, None)
                    print(f"  [DROP] 已下线（文件不存在）: {name}")
                    continue
                alive.add(name)
        except Exception as e:                          # 纯清理 ✓ ⇒ 绝不阻断 ✗
            print(f"  [WARN] 清理已下线策略失败（忽略）: {e}")
    
    def run_strategy(self, strategy_name, stock_data_dict):
        """
        运行单个策略
        :param strategy_name: 策略名称
        :param stock_data_dict: {code: (name, df)} 格式的股票数据
        :return: {strategy_name: [signals]} 格式的结果
        """
        if strategy_name not in self.strategies:
            return {}
        
        # 从配置文件加载最新的参数并重新实例化策略
        latest_params = self._load_strategy_params(strategy_name)
        strategy_class = type(self.strategies[strategy_name])
        strategy = strategy_class(params=latest_params)
        
        # 保留元数据和参数定义
        strategy.metadata = getattr(self.strategies[strategy_name], 'metadata', {})
        strategy.param_groups = getattr(self.strategies[strategy_name], 'param_groups', [])
        strategy.param_details = getattr(self.strategies[strategy_name], 'param_details', {})
        
        # 更新缓存中的策略对象
        self.strategies[strategy_name] = strategy
        
        total_stocks = len(stock_data_dict)
        
        # 展示选股条件
        print(f"\n{'='*80}")
        print(f"执行策略: {strategy_name}")
        print(f"{'='*80}")
        
        # 获取并展示选股条件（使用最新参数）
        criteria = strategy.get_selection_criteria()
        if criteria:
            print("\n选股条件:")
            for criterion in criteria:
                print(f"  {criterion}")
        else:
            print("\n选股条件: 未定义")
        
        print(f"\n共 {total_stocks} 只股票待分析...")
        print(f"{'-'*80}")
        
        signals = []
        processed = 0
        
        for code, (name, df) in stock_data_dict.items():
            result = strategy.analyze_stock(code, name, df)
            if result:
                signals.append(result)
            
            processed += 1
            # 每100只股票显示一次进度
            if processed % 100 == 0 or processed == total_stocks:
                print(f"  进度: [{processed}/{total_stocks}] 已分析 {processed} 只，选出 {len(signals)} 只...")
        
        print(f"{'-'*80}")
        print(f"✓ 选股完成: 共 {len(signals)} 只股票符合策略")
        print(f"{'='*80}\n")
        
        return {strategy_name: signals}
    
    def run_all(self, stock_data_dict, return_indicators=False):
        """
        运行所有策略（按排序顺序）
        :param stock_data_dict: {code: (name, df)} 格式的股票数据
        :param return_indicators: 是否返回计算了指标的数据
        :return: {strategy_name: [signals]} 格式的结果，或 (results, indicators_dict)
        """
        results = {}
        indicators_dict = {}  # 存储计算了指标的数据
        total_stocks = len(stock_data_dict)
        
        # 获取排序后的策略列表
        strategy_names = self.list_strategies()
        
        for strategy_name in strategy_names:
            # 从配置文件加载最新的参数并重新实例化策略
            latest_params = self._load_strategy_params(strategy_name)
            strategy_class = type(self.strategies[strategy_name])
            strategy = strategy_class(params=latest_params)
            
            # 保留元数据和参数定义
            strategy.metadata = getattr(self.strategies[strategy_name], 'metadata', {})
            strategy.param_groups = getattr(self.strategies[strategy_name], 'param_groups', [])
            strategy.param_details = getattr(self.strategies[strategy_name], 'param_details', {})
            
            # 更新缓存中的策略对象
            self.strategies[strategy_name] = strategy
            
            # 展示选股条件
            print(f"\n{'='*80}")
            print(f"执行策略: {strategy_name}")
            print(f"{'='*80}")
            
            # 获取并展示选股条件（使用最新参数）
            criteria = strategy.get_selection_criteria()
            if criteria:
                print("\n选股条件:")
                for criterion in criteria:
                    print(f"  {criterion}")
            else:
                print("\n选股条件: 未定义")
            
            print(f"\n共 {total_stocks} 只股票待分析...")
            print(f"{'-'*80}")
            
            signals = []
            processed = 0
            
            for code, (name, df) in stock_data_dict.items():
                # 计算指标并保存
                if return_indicators:
                    df_with_indicators = strategy.calculate_indicators(df)
                    indicators_dict[code] = df_with_indicators
                    result = strategy.select_stocks(df_with_indicators, name)
                    if result:
                        signals.append({
                            'code': code,
                            'name': name,
                            'signals': result
                        })
                else:
                    result = strategy.analyze_stock(code, name, df)
                    if result:
                        signals.append(result)
                
                processed += 1
                # 每100只股票显示一次进度
                if processed % 100 == 0 or processed == total_stocks:
                    print(f"  进度: [{processed}/{total_stocks}] 已分析 {processed} 只，选出 {len(signals)} 只...")
            
            results[strategy_name] = signals
            
            print(f"{'-'*80}")
            print(f"✓ 选股完成: 共 {len(signals)} 只股票符合策略")
            print(f"{'='*80}\n")
        
        if return_indicators:
            return results, indicators_dict
        return results


# 全局注册器实例
_registry = None

def get_registry(params_file="config/strategy_params.yaml", order_file="config/strategy_order.yaml"):
    """获取全局策略注册器"""
    global _registry
    if _registry is None:
        _registry = StrategyRegistry(params_file, order_file)
    return _registry
