"""
Web 服务器 - A股量化选股系统前端
"""
from trading.strategy_runner import StrategyRunner
from flask import Flask, render_template, jsonify, request, send_from_directory
from flask_socketio import SocketIO, emit
import json
import sys
import math
from pathlib import Path
from datetime import datetime
from utils.trade_date_utils import is_trading_day, get_previous_trading_day
from datetime import datetime as dt, timedelta
import pandas as pd
import numpy as np
import logging
import os
import traceback
import sqlite3
from json import JSONEncoder

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# 自定义JSON编码器，处理numpy类型和NaN值
class NumpyEncoder(JSONEncoder):
    """自定义JSON编码器，处理numpy类型和NaN值"""
    def default(self, obj):
        if isinstance(obj, np.integer):
            return int(obj)
        elif isinstance(obj, np.floating):
            # 处理NaN和Inf值，转换为null或0
            if np.isnan(obj):
                return None  # NaN转换为null
            elif np.isinf(obj):
                return None  # Inf转换为null
            else:
                return float(obj)
        elif isinstance(obj, np.ndarray):
            return obj.tolist()
        elif isinstance(obj, pd.Timestamp):
            return obj.strftime('%Y-%m-%d %H:%M:%S')
        return super().default(obj)
    
    def encode(self, o):
        """重写encode方法，处理Python原生的float NaN和Inf"""
        result = super().encode(o)
        # 替换JSON中的NaN、Infinity和-Infinity为null
        result = result.replace('NaN', 'null')
        result = result.replace('Infinity', 'null')
        result = result.replace('-Infinity', 'null')
        return result


def clean_data_for_json(obj):
    """
    递归清理数据中的NaN和Inf值，确保可以序列化为JSON
    
    参数:
        obj: 任意Python对象（dict, list, float等）
    
    返回:
        清理后的对象，所有NaN/Inf值转换为None
    """
    if isinstance(obj, dict):
        # 递归处理字典
        return {k: clean_data_for_json(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        # 递归处理列表
        return [clean_data_for_json(item) for item in obj]
    elif isinstance(obj, float):
        # 处理Python原生float
        if math.isnan(obj) or math.isinf(obj):
            return None
        return obj
    elif isinstance(obj, np.floating):
        # 处理numpy float
        if np.isnan(obj) or np.isinf(obj):
            return None
        return float(obj)
    elif isinstance(obj, np.integer):
        # 处理numpy int
        return int(obj)
    elif isinstance(obj, np.bool_):
        # 处理numpy bool
        return bool(obj)
    elif isinstance(obj, np.ndarray):
        # 处理numpy数组
        return clean_data_for_json(obj.tolist())
    elif isinstance(obj, pd.Timestamp):
        # 处理pandas时间戳
        return obj.strftime('%Y-%m-%d %H:%M:%S')
    else:
        return obj

# 添加项目根目录到路径
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from utils.db_manager import DBManager
from strategy.strategy_registry import get_registry
from main import QuantSystem
import threading
from utils.selection_record_manager import SelectionRecordManager
from utils.ranking_manager import RankingManager
from scheduler.feishu_commander import get_commander
from utils.db_initializer import init_databases_if_needed
from utils.stock_filter import StockFilter
from utils.data_collection_service import get_data_collection_service
from utils.kline_initializer import KlineInitializer
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from stock_analyzer import StockAnalyzer
from utils.strategy_name_mapper import STRATEGY_NAME_MAP, get_chinese_name

app = Flask(__name__, 
            template_folder='web/templates',
            static_folder='web/static')

# 配置JSON编码器
app.json_encoder = NumpyEncoder

# ★★★★【2026-10-05 用户要求 ✓】**模板自动重载** ✗→✓ ★★★★
#   事故 ✗✓（用户排查"回测参数保存不成功"✓ 时实测发现 ✓）：
#     · 本进程**没设** `TEMPLATES_AUTO_RELOAD` ✗，而 `run_web_server(debug=False)` ✓
#       ⇒ Flask 的该项回落到 `app.debug` ✓ = **False** ✗
#       ⇒ **Jinja 把模板编译结果缓存住** ✗ ⇒ 改了 `web/templates/*.html` 后
#         **必须重启服务**才生效 ✗（**只刷新浏览器不够** ✗✓）；
#     · 铁证 ✓：直连运行中的服务 ✓，它吐出的 HTML 里前端版本是 `app.js?v=33` ✗，
#       而磁盘上早已是 `v=34/35` ✓ ⇒ 模板读的确实是**缓存**✗✓；
#     · 后果 ✗：用户反复以为"保存不成功 / 改动没生效"✗ —— 其实是**页面根本没更新** ✓，
#       排查时会一路去怀疑后端/接口/缓存版本号 ✗（本次就绕了很久 ✓）。
#   ⇒ 现显式打开 ✓（`debug` **仍保持 False** ✗✓ —— 绝不为热重载去开调试器 ✗：
#     那会启用 Werkzeug 调试器 = **任意代码执行**风险 ✗，且会带动 Python 模块重载 ✗）。
#   ⚠️ 代价 ✓：每次渲染多一次 `stat` 模板文件（微秒级 ✓，可忽略 ✓）。
#   ⚠️ 覆盖范围 ✓：**只**管模板（`.html` ✓）；`.py` 改动**仍需手动重启** ✗（这是刻意的 ✓）；
#     静态资源（`.js/.css`）本就按磁盘提供 ✓，其缓存由模板里的 `?v=NN` **统一版本号**控制 ✓
#     （见 `web/templates/index.html` 顶部规则 ✓）。
#   ⚠️ 回归锁 ✓：`test_template_autoreload.py` ✓（含"`debug` 必须仍为 False"✗✓）。
app.config['TEMPLATES_AUTO_RELOAD'] = True
# ⚠️ 双保险 ✗✓：`config` 是 Flask 读取项 ✓，而**真正生效**的是 Jinja 环境上的
#   `auto_reload` ✓ ⇒ 两处都显式置位 ✓（历史上有人只设 config 却被别处覆盖过 ✓）。
app.jinja_env.auto_reload = True

# 初始化SocketIO（配置长连接参数以支持长时间的回测任务）
socketio = SocketIO(
    app, 
    cors_allowed_origins="*", 
    async_mode='threading',
    ping_timeout=3600,  # 1小时 ping 超时
    ping_interval=60,   # 60秒 ping 间隔
    max_http_buffer_size=int(1e8)  # 100MB 缓冲区
)

# ==================== 日志配置 ====================
# 使用新的日志配置模块
from utils.log_config import LogConfig, get_logger

# 初始化日志系统
LogConfig.setup_logging(log_dir="logs", log_file="app.log")

# 获取应用日志记录器
logger = get_logger(__name__)
logger.info("=" * 60)
logger.info("Web服务器启动")
logger.info("=" * 60)


# 初始化数据库（确保所有表都已创建）
logger.info("初始化数据库...")
init_databases_if_needed()
logger.info("数据库初始化完成")

# 检查并添加缺失的数据库列
logger.info("检查数据库模式...")
from utils.db_migration_helper import ensure_database_schema
ensure_database_schema()
logger.info("数据库模式检查完成")

# 导入全局数据库管理器
from utils.global_db import get_global_db

# 全局实例
db_manager = get_global_db()
registry = get_registry("config/strategy_params.yaml")
# 注释掉QuantSystem初始化，避免数据库初始化错误
# quant_system = QuantSystem("config/config.yaml")
selection_record_manager = SelectionRecordManager()
ranking_manager = RankingManager()
stock_analyzer = StockAnalyzer()
data_collection_service = get_data_collection_service("data")

# 初始化K线初始化器
from utils.akshare_fetcher import AKShareFetcher
akshare_fetcher = AKShareFetcher("data")
kline_initializer = KlineInitializer(db_manager, akshare_fetcher)

# 初始化参数锁定机制
from strategy.param_lock import get_param_lock
param_lock = get_param_lock("config/strategy_params.yaml")

# 初始化参数追踪机制
from strategy.param_tracker import get_param_tracker
param_tracker = get_param_tracker("config/strategy_params.yaml")

# 加载策略
logger.info("正在加载策略...")
try:
    registry.auto_register_from_directory("strategy")
    logger.info(f"已加载 {len(registry.strategies)} 个策略")
except Exception as e:
    logger.error(f"加载策略失败: {str(e)}")
    import traceback
    logger.error(traceback.format_exc())

# 注册trading蓝图
from trading.routes import trading_bp
app.register_blueprint(trading_bp, url_prefix='/api/trading')
logger.info("已注册trading蓝图")

# 注册个股评分API蓝图
from trading.stock_score_api import stock_score_bp
app.register_blueprint(stock_score_bp)
logger.info("已注册个股评分API蓝图")

# 注册KHunter蓝图
from trading.routes import khunter_bp
from utils.strategy_config_manager import StrategyConfigManager
app.register_blueprint(khunter_bp)
logger.info("已注册KHunter蓝图")

# 全局更新状态
update_status = {
    'running': False,
    'progress': 0,
    'total': 0,
    'success': 0,
    'failed': 0,
    'message': '',
    'start_time': None,
    'end_time': None
}


@app.route('/')
def index():
    """主页"""
    return render_template('index.html')


@app.route('/api/stocks')
def get_stocks():
    """获取股票列表 - 从 stock_basic 表获取基础数据"""
    try:
        # 获取分页参数
        page = int(request.args.get('page', 1))
        per_page = int(request.args.get('per_page', 500))  # 默认每页500只
        
        # 计算分页偏移
        offset = (page - 1) * per_page
        
        # 从 stock_basic 表获取总数
        total_result = db_manager.query('SELECT COUNT(*) as count FROM stock_basic')
        total = total_result[0]['count'] if total_result else 0
        
        # 从 stock_basic 表获取分页数据
        query = '''
            SELECT code, name, industry, area, market, list_date, market_cap
            FROM stock_basic
            ORDER BY code
            LIMIT ? OFFSET ?
        '''
        basic_stocks = db_manager.query(query, (per_page, offset))
        
        stock_list = []
        for stock in basic_stocks:
            # 处理 market_cap 为 None 或 NaN 的情况
            market_cap = stock.get('market_cap', 0)
            if market_cap is None or (isinstance(market_cap, float) and market_cap != market_cap):
                market_cap = 0
            
            # 单位转换：如果市值 > 10000，说明是万元单位，需要转换为亿元
            # 否则已经是亿元单位
            if market_cap > 10000:
                # 万元转亿元：除以 10000
                market_cap = market_cap / 10000
            
            # 从 stock_kline 表获取最新价格和日期
            kline_query = '''
                SELECT close, date FROM stock_kline
                WHERE code = ?
                ORDER BY date DESC
                LIMIT 1
            '''
            kline_result = db_manager.query(kline_query, (stock['code'],))
            
            latest_price = 0
            latest_date = ''
            data_count = 0
            
            if kline_result:
                latest_price = round(kline_result[0]['close'], 2)
                latest_date = kline_result[0]['date']
                
                # 获取该股票的数据条数
                count_query = 'SELECT COUNT(*) as count FROM stock_kline WHERE code = ?'
                count_result = db_manager.query(count_query, (stock['code'],))
                data_count = count_result[0]['count'] if count_result else 0
            
            stock_list.append({
                'code': stock['code'],
                'name': stock['name'],
                'latest_price': latest_price,
                'latest_date': latest_date,
                'market_cap': round(market_cap, 2),  # 总市值，单位：亿
                'data_count': data_count
            })
        
        return jsonify({
            'success': True, 
            'data': stock_list, 
            'total': total,
            'page': page,
            'per_page': per_page,
            'total_pages': (total + per_page - 1) // per_page
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})


def get_latest_trading_date() -> str:
    """获取最近交易日（纯时间判断，与 strategy_runner.get_working_date 逻辑一致）
    
    1. 今日是交易日且已收盘(≥15:00) → 今日
    2. 今日是交易日但未收盘 → 前一交易日
    3. 今日非交易日 → 前一交易日
    """
    today = datetime.now()
    today_str = today.strftime('%Y-%m-%d')

    # 判断是否已收盘（15:00之后）
    if today.hour >= 15 and is_trading_day(today_str):
        return today_str

    # 未收盘或非交易日，返回前一交易日
    return get_previous_trading_day(today_str)


@app.route('/api/dashboard/my-golden-stocks')
def get_my_golden_stocks():
    """获取我的金股 - 最近交易日的top5股票（考虑收盘时间）"""
    try:
        # 获取最近交易日
        target_date = get_latest_trading_date()
        
        # 查询该交易日的选股记录
        rows = db_manager.query("""
            SELECT stock_code, stock_name, industry, sector, score, rank_position
            FROM stock_selection_record
            WHERE selection_date = ?
            ORDER BY rank_position ASC
            LIMIT 5
        """, (target_date,))
        
        # 如果没有数据，直接返回空列表
        if not rows:
            return jsonify({
                'success': True,
                'date': target_date,
                'stocks': []
            })
        
        # 转换为字典列表
        items = []
        for row in rows:
            items.append({
                'stock_code': row['stock_code'],
                'stock_name': row['stock_name'],
                'industry': row['industry'] or '-',
                'area': row['sector'] or '-',  # 这里sector对应前端的area
                'total_score': row['score'] or 0
            })
        
        return jsonify({
            'success': True,
            'date': target_date,
            'stocks': items
        })
    except Exception as e:
        logger.error(f"获取我的金股失败: {str(e)}")
        return jsonify({'success': False, 'error': str(e)})


@app.route('/api/dashboard/hot-industries')
def get_hot_industries():
    """获取最热行业 - top50股票的行业分布（考虑收盘时间）"""
    try:
        # 获取最近交易日
        score_date = get_latest_trading_date()
        
        # 获取top50股票
        rows = db_manager.query("""
            SELECT industry
            FROM stock_selection_record
            WHERE selection_date = ?
            ORDER BY rank_position ASC
            LIMIT 50
        """, (score_date,))
        
        # 如果没有数据，直接返回空列表
        if not rows:
            return jsonify({
                'success': True,
                'date': score_date,
                'industries': []
            })
        
        # 统计行业分布
        industry_count = {}
        for row in rows:
            industry = row['industry'] or '未知'
            if industry in industry_count:
                industry_count[industry] += 1
            else:
                industry_count[industry] = 1
        
        # 转换为列表并排序
        industries = []
        total = len(rows)
        for industry, count in industry_count.items():
            industries.append({
                'industry': industry,
                'count': count,
                'percentage': round(count / total * 100, 2)
            })
        
        # 按股票数量排序
        industries.sort(key=lambda x: x['count'], reverse=True)
        
        return jsonify({
            'success': True,
            'date': score_date,
            'industries': industries
        })
    except Exception as e:
        logger.error(f"获取最热行业失败: {str(e)}")
        return jsonify({'success': False, 'error': str(e)})


@app.route('/api/dashboard/hot-areas')
def get_hot_areas():
    """获取最热板块 - top50股票的板块分布（考虑收盘时间）"""
    try:
        # 获取最近交易日
        score_date = get_latest_trading_date()
        
        # 获取top50股票
        rows = db_manager.query("""
            SELECT sector
            FROM stock_selection_record
            WHERE selection_date = ?
            ORDER BY rank_position ASC
            LIMIT 50
        """, (score_date,))
        
        # 如果没有数据，直接返回空列表
        if not rows:
            return jsonify({
                'success': True,
                'date': score_date,
                'areas': []
            })
        
        # 统计板块分布
        area_count = {}
        for row in rows:
            area = row['sector'] or '未知'
            if area in area_count:
                area_count[area] += 1
            else:
                area_count[area] = 1
        
        # 转换为列表并排序
        areas = []
        total = len(rows)
        for area, count in area_count.items():
            areas.append({
                'area': area,
                'count': count,
                'percentage': round(count / total * 100, 2)
            })
        
        # 按股票数量排序
        areas.sort(key=lambda x: x['count'], reverse=True)
        
        return jsonify({
            'success': True,
            'date': score_date,
            'areas': areas
        })
    except Exception as e:
        logger.error(f"获取最热板块失败: {str(e)}")
        return jsonify({'success': False, 'error': str(e)})


@app.route('/api/dashboard/industry-stocks')
def get_industry_stocks():
    """获取指定行业的股票列表 - top50"""
    try:
        # 获取参数
        industry = request.args.get('industry', '')
        limit = int(request.args.get('limit', 50))
        
        if not industry:
            return jsonify({'success': False, 'error': '行业参数不能为空'})
        
        # 获取最近交易日（遵循收盘规则 + DB校验）
        score_date = get_latest_trading_date()
        
        # 获取指定行业的股票，按评分排序
        rows = db_manager.query("""
            SELECT stock_code, stock_name, industry, sector, score, rank_position, selection_price
            FROM stock_selection_record
            WHERE selection_date = ? AND industry = ?
            ORDER BY score DESC
            LIMIT ?
        """, (score_date, industry, limit))
        
        # 初始化AKShareFetcher获取实时价格
        from utils.akshare_fetcher import AKShareFetcher
        akshare_fetcher = AKShareFetcher()
        
        # 转换为字典列表并计算实时数据
        stocks = []
        for row in rows:
            stock_code = row['stock_code']
            stock_name = row['stock_name']
            industry = row['industry'] or '-'
            sector = row['sector'] or '-'
            score = row['score'] or 0
            rank_position = row['rank_position'] or 0
            selection_price = row['selection_price'] or 0
            
            # 获取实时价格
            current_price = akshare_fetcher.get_stock_price(stock_code)
            
            # 计算当前收益率
            current_yield = 0.0
            if current_price and selection_price:
                current_yield = (current_price - selection_price) / selection_price * 100
            
            # 获取选入后最高价格
            highest_price = ranking_manager._get_highest_price(stock_code, score_date)
            
            # 计算最高收益率
            highest_yield = 0.0
            if highest_price and selection_price:
                highest_yield = (highest_price - selection_price) / selection_price * 100
            
            stocks.append({
                'stock_code': stock_code,
                'stock_name': stock_name,
                'industry': industry,
                'sector': sector,
                'score': score,
                'rank_position': rank_position,
                'selection_price': selection_price,
                'current_price': current_price or 0,
                'current_yield': round(current_yield, 2) or 0,
                'highest_price': highest_price or 0,
                'highest_yield': round(highest_yield, 2) or 0
            })
        
        return jsonify({
            'success': True,
            'date': score_date,
            'stocks': stocks
        })
    except Exception as e:
        logger.error(f"获取行业股票失败: {str(e)}")
        return jsonify({'success': False, 'error': str(e)})


@app.route('/api/dashboard/area-stocks')
def get_area_stocks():
    """获取指定板块的股票列表 - top50"""
    try:
        # 获取参数
        area = request.args.get('area', '')
        limit = int(request.args.get('limit', 50))
        
        if not area:
            return jsonify({'success': False, 'error': '板块参数不能为空'})
        
        # 获取最近交易日（遵循收盘规则 + DB校验）
        score_date = get_latest_trading_date()
        
        # 获取指定板块的股票，按评分排序
        rows = db_manager.query("""
            SELECT stock_code, stock_name, industry, sector, score, rank_position, selection_price
            FROM stock_selection_record
            WHERE selection_date = ? AND sector = ?
            ORDER BY score DESC
            LIMIT ?
        """, (score_date, area, limit))
        
        # 初始化AKShareFetcher获取实时价格
        from utils.akshare_fetcher import AKShareFetcher
        akshare_fetcher = AKShareFetcher()
        
        # 转换为字典列表并计算实时数据
        stocks = []
        for row in rows:
            stock_code = row['stock_code']
            stock_name = row['stock_name']
            industry = row['industry'] or '-'
            sector = row['sector'] or '-'
            score = row['score'] or 0
            rank_position = row['rank_position'] or 0
            selection_price = row['selection_price'] or 0
            
            # 获取实时价格
            current_price = akshare_fetcher.get_stock_price(stock_code)
            
            # 计算当前收益率
            current_yield = 0.0
            if current_price and selection_price:
                current_yield = (current_price - selection_price) / selection_price * 100
            
            # 获取选入后最高价格
            highest_price = ranking_manager._get_highest_price(stock_code, score_date)
            
            # 计算最高收益率
            highest_yield = 0.0
            if highest_price and selection_price:
                highest_yield = (highest_price - selection_price) / selection_price * 100
            
            stocks.append({
                'stock_code': stock_code,
                'stock_name': stock_name,
                'industry': industry,
                'sector': sector,
                'score': score,
                'rank_position': rank_position,
                'selection_price': selection_price,
                'current_price': current_price or 0,
                'current_yield': round(current_yield, 2) or 0,
                'highest_price': highest_price or 0,
                'highest_yield': round(highest_yield, 2) or 0
            })
        
        return jsonify({
            'success': True,
            'date': score_date,
            'stocks': stocks
        })
    except Exception as e:
        logger.error(f"获取板块股票失败: {str(e)}")
        return jsonify({'success': False, 'error': str(e)})


# ==================== 股票收藏夹相关接口 ====================
# 注意：收藏相关路由必须放在 /api/stock/<code> 之前，避免被 <code> 通配拦截

@app.route('/api/stock/favorites', methods=['GET'])
def get_stock_favorites():
    """获取收藏股票列表接口"""
    try:
        favorites = db_manager.get_favorites()
        return jsonify({'success': True, 'data': favorites})
    except Exception as e:
        logger.error(f"获取收藏列表失败: {e}")
        return jsonify({'success': False, 'error': str(e)})


@app.route('/api/stock/favorite', methods=['POST'])
def add_stock_favorite():
    """收藏股票接口
    接收 stock_code，自动从选股历史获取最近一次选股策略和选入日期
    """
    try:
        data = request.get_json(force=True) or request.form
        stock_code = data.get('stock_code', '').strip()
        if not stock_code:
            return jsonify({'success': False, 'error': '股票代码不能为空'})

        # 从 stock_basic 获取股票名称
        stock_name = ''
        name_rows = db_manager.query(
            "SELECT name FROM stock_basic WHERE code = ? LIMIT 1", (stock_code,)
        )
        if name_rows:
            stock_name = name_rows[0].get('name', '')

        # 从选股历史获取最近一次选股策略和选入日期
        sel_record = db_manager.get_latest_selection_record(stock_code)
        strategy_name = sel_record.get('strategy_name', '')
        selection_date = sel_record.get('selection_date', '')

        # 保存收藏
        ok = db_manager.add_favorite(
            stock_code=stock_code,
            stock_name=stock_name,
            strategy_name=strategy_name,
            selection_date=selection_date,
        )
        if ok:
            return jsonify({
                'success': True,
                'data': {
                    'stock_code': stock_code,
                    'stock_name': stock_name,
                    'strategy_name': strategy_name,
                    'selection_date': selection_date,
                },
            })
        return jsonify({'success': False, 'error': '收藏失败'})
    except Exception as e:
        logger.error(f"收藏股票失败: {e}")
        return jsonify({'success': False, 'error': str(e)})


@app.route('/api/stock/favorite/<code>', methods=['GET'])
def check_stock_favorite(code):
    """检查股票是否已收藏接口"""
    try:
        favorited = db_manager.is_favorited(code)
        return jsonify({'success': True, 'favorited': favorited})
    except Exception as e:
        logger.error(f"检查收藏状态失败: {e}")
        return jsonify({'success': False, 'error': str(e)})


@app.route('/api/stock/favorite/<code>', methods=['DELETE'])
def remove_stock_favorite(code):
    """取消收藏股票接口"""
    try:
        ok = db_manager.remove_favorite(code)
        if ok:
            return jsonify({'success': True})
        return jsonify({'success': False, 'error': '取消收藏失败'})
    except Exception as e:
        logger.error(f"取消收藏股票失败: {e}")
        return jsonify({'success': False, 'error': str(e)})


@app.route('/api/stock/<code>')
def get_stock_detail(code):
    """获取单只股票详情"""
    try:
        # 从数据库读取股票数据
        df = db_manager.read_stock(code)
        
        # 如果数据库没有数据，尝试从Tushare实时获取
        if df.empty:
            logger.info(f"数据库中无 {code} 数据，尝试从Tushare获取")
            try:
                import tushare as ts
                pro = ts.pro_api()
                # 转换代码格式：000001 -> 000001.SZ, 600000 -> 600000.SH
                if not code.endswith(('.SH', '.SZ')):
                    if code.startswith('6'):
                        code_fmt = f"{code}.SH"
                    else:
                        code_fmt = f"{code}.SZ"
                else:
                    code_fmt = code
                
                # 获取最近400个交易日的数据
                end_date = dt.now().strftime('%Y%m%d')
                start_date = (dt.now() - timedelta(days=400)).strftime('%Y%m%d')
                
                df = pro.daily(ts_code=code_fmt, start_date=start_date, end_date=end_date)
                
                if df is not None and not df.empty:
                    # 转换列名以匹配数据库格式
                    df = df.rename(columns={
                        'trade_date': 'date', 'vol': 'volume', 'pct_chg': 'pct_change'
                    })
                    # 将日期字符串转换为datetime
                    df['date'] = pd.to_datetime(df['date'], format='%Y%m%d')
                    df = df.sort_values('date')
                    df = df.reset_index(drop=True)
                    logger.info(f"从Tushare获取 {code} 数据成功，共 {len(df)} 条")
                else:
                    return jsonify({'success': False, 'error': '股票不存在或数据获取失败'})
            except Exception as e:
                logger.error(f"从Tushare获取 {code} 数据失败: {e}")
                return jsonify({'success': False, 'error': '股票不存在'})
        
        # 确保数据按日期升序排列（从早到晚）
        df = df.sort_values('date', ascending=True).reset_index(drop=True)
        
        # 计算KDJ指标
        from utils.technical import KDJ
        kdj_df = KDJ(df, n=9, m1=3, m2=3)
        
        # 【2026-09-20】九转(TD)标注：在**完整历史**上算序列（避免 Setup 前置被截断），
        #   再把结果按日期挂到每根 K 线行上（前端零签名改动即可绘制 1..9）。
        td9_map = {}
        try:
            from utils.td_sequential import compute_td_marks
            # 【2026-09-20】only_complete=False：同时输出"**进行中**"的序列（未走到 9），
            #   供前端展示"末端在最后一根 K 线且计数 >= 7"的**即将完成九转** ✓
            #   （策略侧仍用默认 only_complete=True ✓ 行为零变化 ✓）
            _res = compute_td_marks(df.iloc[::-1].reset_index(drop=True),
                                    only_complete=False)                    # 倒序喂入
            for _m in _res.get('marks', []):
                _slot = td9_map.setdefault(_m['date'], {})
                _slot[_m['type']] = _m['seq']
                if _m.get('cancelled'):
                    _slot[_m['type'] + '_cancelled'] = True
            td9_meta = {'bars_used': _res.get('bars', 0),
                        'buy_countdown_complete_on': _res.get('buy_countdown_complete_on'),
                        'sell_countdown_complete_on': _res.get('sell_countdown_complete_on')}
        except Exception as e:
            logger.warning(f"九转标注计算失败（忽略，不影响K线）: {e}")
            td9_meta = {}

        # 转换为列表格式，返回最近 120 条数据（2026-09-20 由 100 扩到 120）
        data = []
        start_idx = max(0, len(df) - 120)
        for i in range(start_idx, len(df)):
            row = df.iloc[i]
            kdj_row = kdj_df.iloc[i]
            _d = row['date'].strftime('%Y-%m-%d')
            data.append({
                'td9': td9_map.get(_d),
                'date': row['date'].strftime('%Y-%m-%d'),
                'open': round(row['open'], 2) if pd.notna(row['open']) else None,
                'high': round(row['high'], 2) if pd.notna(row['high']) else None,
                'low': round(row['low'], 2) if pd.notna(row['low']) else None,
                'close': round(row['close'], 2) if pd.notna(row['close']) else None,
                'volume': int(row['volume']) if pd.notna(row['volume']) else 0,
                'turnover': round(row.get('turnover', 0), 2) if 'turnover' in row and pd.notna(row.get('turnover')) else 0,
                'market_cap': round(row.get('market_cap', 0) / 1e8, 2) if 'market_cap' in row and pd.notna(row.get('market_cap')) else 0,  # 总市值，单位：亿
                'K': round(kdj_row['K'], 2) if pd.notna(kdj_row['K']) else None,
                'D': round(kdj_row['D'], 2) if pd.notna(kdj_row['D']) else None,
                'J': round(kdj_row['J'], 2) if pd.notna(kdj_row['J']) else None
            })
        
        stock_name = db_manager.get_stock_name(code)

        return jsonify({'success': True, 'code': code, 'stock_name': stock_name, 
                        'data': data, 'td9_meta': td9_meta})
    
    except Exception as e:
        logger.error(f"获取股票详情失败: {e}")
        return jsonify({'success': False, 'error': str(e)})


def analyze_intersection(results):
    """
    分析多策略选股结果的交集。构建股票->策略映射，按交集数量分组
    :param results: 策略选股结果字典 {策略名: [信号列表]}
    :return: 交集分析结果
    """
    try:
        # 获取策略的中文名称映射
        import yaml
        config_file = Path("config/strategy_params.yaml")
        with open(config_file, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f) or {}
        
        strategies_config = config.get('strategies', {})
        strategy_display_names = {}
        for strategy_name, strategy_config in strategies_config.items():
            strategy_display_names[strategy_name] = strategy_config.get('display_name', strategy_name)
        
        # 构建股票->策略映射
        stock_strategies = {}
        for strategy_name, signals in results.items():
            # 确保 signals 是列表
            if not isinstance(signals, list):
                logger.warning(f"策略 {strategy_name} 的信号不是列表，跳过")
                continue
            
            for signal in signals:
                # 验证信号结构
                if not isinstance(signal, dict) or 'code' not in signal:
                    logger.warning(f"无效的信号结构: {signal}")
                    continue
                
                code = signal['code']
                if code not in stock_strategies:
                    stock_strategies[code] = {
                        'code': code,
                        'name': signal.get('name', '未知'),
                        'strategies': [],
                        'strategy_display_names': [],  # 存储中文名称
                        'count': 0,
                        'signals': signal.get('signals', [])  # 保存信号信息
                    }
                
                stock_strategies[code]['strategies'].append(strategy_name)
                stock_strategies[code]['strategy_display_names'].append(strategy_display_names.get(strategy_name, strategy_name))
                stock_strategies[code]['count'] += 1
        
        # 按交集数量分组
        by_count = {}
        for code, data in stock_strategies.items():
            count = data['count']
            if count not in by_count:
                by_count[count] = []
            by_count[count].append(data)
        
        # 计算统计信息
        total_strategies = len(results)
        stocks_by_strategy = {name: len(signals) if isinstance(signals, list) else 0 for name, signals in results.items()}
        multi_strategy_count = sum(len(stocks) for count, stocks in by_count.items() if count > 1)
        intersection_rate = (multi_strategy_count / len(stock_strategies)) if stock_strategies else 0
        
        return {
            'total': len(stock_strategies),
            'by_count': by_count,
            'intersection_stats': {
                'total_strategies': total_strategies,
                'stocks_by_strategy': stocks_by_strategy,
                'intersection_rate': round(intersection_rate, 2)
            }
        }
    except Exception as e:
        logger.error(f"交集分析失败: {str(e)}")
        logger.error(f"错误堆栈: {traceback.format_exc()}")
        # 返回空的分析结果而不是抛出异常
        return {
            'total': 0,
            'by_count': {},
            'intersection_stats': {
                'total_strategies': 0,
                'stocks_by_strategy': {},
                'intersection_rate': 0
            }
        }


@app.route('/api/select', methods=['GET', 'POST'])
def run_selection():
    """执行选股 - 支持GET（执行所有策略）和POST（执行指定策略）。POST请求支持OR/AND逻辑：OR（并集）任意策略选中即可；AND（交集）所有策略都选中"""
    import traceback
    
    # 获取日志记录器
    func_logger = logging.getLogger(__name__)
    
    try:
        # 记录请求开始和时间
        request_start_time = dt.now()
        func_logger.info("=" * 60)
        func_logger.info("选股请求开始")
        
        # 检查参数是否被修改，如果被修改则恢复
        is_modified, restored_params = param_lock.check_and_restore()
        if is_modified:
            func_logger.warning("⚠️  检测到参数被修改，已自动恢复")
            func_logger.warning(f"   恢复的参数: {restored_params}")
        
        # 检查参数是否有变化（用于追踪）
        is_changed, changes = param_tracker.check_changes()
        if is_changed:
            func_logger.warning("⚠️  检测到参数变化")
            for strategy_name, param_changes in changes.items():
                for param_name, change in param_changes.items():
                    func_logger.warning(f"   {strategy_name}.{param_name}: {change['old']} -> {change['new']}")
        
        strategies_to_run = None
        logic = 'or'
        end_date = None
        board_filters = []

        # 解析请求参数
        if request.method == 'POST':
            try:
                data = request.json or {}
                strategies_to_run = data.get('strategies')
                logic = data.get('logic', 'or')
                end_date = data.get('end_date')
                board_filters = data.get('board_filters') or []
                if not isinstance(board_filters, list):
                    board_filters = []
                allowed_boards = {'sh_main', 'sh_kcb', 'sz_main', 'sz_cyb', 'bj'}
                board_filters = [board for board in board_filters if board in allowed_boards]
                b1_match = data.get('b1_match', False)  # 是否启用B1完美图形匹配
                min_similarity = data.get('min_similarity', 60.0)  # 最小相似度阈值
                lookback_days = data.get('lookback_days', 25)  # 回看天数

                # 如果end_date为空，使用当前工作日期
                if not end_date:
                    today = dt.now().strftime('%Y-%m-%d')
                    end_date = today
                    func_logger.warning(f"⚠️ end_date为空，使用当前日期: {end_date}")

                func_logger.warning(
                    f"⚠️ 请求参数 - 策略: {strategies_to_run}, 逻辑: {logic}, "
                    f"结束日期: {end_date}, 板块过滤: {board_filters or '全部'}, B1匹配: {b1_match}")
            except Exception as e:
                func_logger.error(f"解析请求参数失败: {str(e)}")
                return jsonify({'success': False, 'error': f'请求参数解析失败: {str(e)}'})
            
            # 检查策略列表是否为空
            if strategies_to_run is not None and len(strategies_to_run) == 0:
                func_logger.info("策略列表为空，返回空结果")
                return jsonify({'success': True, 'data': {}, 'time': dt.now().strftime('%Y-%m-%d %H:%M:%S')})
        
        # 加载股票数据
        try:
            func_logger.info("开始加载股票数据...")
            # 从数据库获取所有股票代码
            stock_codes = db_manager.list_all_stocks()

            # 从数据库获取所有股票名称（不再使用 stock_names.json）
            stock_names = db_manager.get_all_stock_names()
            func_logger.info(f"加载了 {len(stock_codes)} 只股票数据")
        except Exception as e:
            func_logger.error(f"加载股票数据失败: {str(e)}")
            return jsonify({'success': False, 'error': f'加载股票数据失败: {str(e)}'})
        
        # 选股日归一化规则：
        #   1. 交易日收盘后(>15:00) → 当日（K线已生成）
        #   2. 交易日交易时段(9:30-15:00) → 前一个交易日（K线未生成）
        #   3. 非交易日(周末/节假日) → 前一个交易日
        #   4. 历史交易日 → 保持当日（数据库中已有K线）
        from utils.trade_date_utils import is_trading_day, get_previous_trading_day
        if end_date:
            now = dt.now()
            today_str = now.strftime('%Y-%m-%d')
            # 仅当 end_date 为今天且在交易时段内(9:30-15:00)，才回退
            # 15:00 收盘时刻 K 线未生成也需回退，15:01 起视为收盘后
            in_trading_session = (
                end_date == today_str
                and (now.hour < 15 or (now.hour == 15 and now.minute == 0))
            )
            need_rollback = False
            rollback_reason = ""
            if in_trading_session:
                need_rollback = True
                rollback_reason = "交易时段"
            elif not is_trading_day(end_date):
                need_rollback = True
                rollback_reason = "非交易日"

            if need_rollback:
                original = end_date
                end_date = get_previous_trading_day(end_date)
                func_logger.info(f"选股日 {original}({rollback_reason}) → 回退至 {end_date}")

        # 构建股票数据字典（批量加载优化：2次SQL替代N次逐只查询）
        try:
            import pandas as pd
            load_start_time = dt.now()
            func_logger.warning(f"⚠️ 开始批量加载股票数据, end_date={end_date}")

            # 第1步：一次SQL查出end_date当天有K线的股票（退市/停牌自动排除）
            step1_start = dt.now()
            active_codes = db_manager.get_active_stock_codes(end_date)
            unfiltered_active_count = len(active_codes)
            if board_filters:
                def classify_stock_board(stock_code):
                    code = str(stock_code).split('.')[0].strip()
                    if code.startswith('688') or code.startswith('689'):
                        return 'sh_kcb'
                    if code.startswith(('600', '601', '603', '605')):
                        return 'sh_main'
                    if code.startswith(('300', '301')):
                        return 'sz_cyb'
                    if code.startswith(('000', '001', '002', '003', '005', '006', '008')):
                        return 'sz_main'
                    if code.startswith(('4', '83', '87', '88', '920')):
                        return 'bj'
                    return None

                before_board_filter = len(active_codes)
                active_codes = {
                    code for code in active_codes
                    if classify_stock_board(code) in board_filters
                }
                func_logger.info(
                    f"[板块过滤] 已选择板块 {board_filters}: "
                    f"{before_board_filter} -> {len(active_codes)} 只")
            step1_time = (dt.now() - step1_start).total_seconds()
            no_kline_count = len(stock_codes) - unfiltered_active_count
            func_logger.info(
                f"[第1步] 选股日{end_date}有效股票: {len(active_codes)} 只, "
                f"无K线(退市/停牌): {no_kline_count} 只, 耗时 {step1_time:.1f}秒")

            if not active_codes:
                func_logger.warning("没有可用的股票数据")
                return jsonify({'success': True, 'data': {}, 'time': dt.now().strftime('%Y-%m-%d %H:%M:%S')})

            # 第2步：SQL只加载活跃股票（选股日有K线的5172只）近 320 个自然日数据
            # ★ 320 天 ≈ 210 个交易日；必须 ≥ 策略的 min_data_len（恐慌反包=140）。
            #   原 200 天只有 ~132 根：长回看策略会在 select_stocks 第一行被静默过滤，
            #   表现为“Web 执行选股 0 只、回测却能选出”。
            step2_start = dt.now()
            from datetime import timedelta
            start_date = (dt.strptime(end_date, '%Y-%m-%d') - timedelta(days=320)).strftime('%Y-%m-%d')
            all_kline_df = db_manager.read_all_stocks_kline(start_date, end_date, codes=active_codes)
            step2_time = (dt.now() - step2_start).total_seconds()

            # 第3步：按code分组构建stock_data字典
            step3_start = dt.now()
            stock_data = {}
            discarded_by_rows = 0  # 数据不足30行被丢弃的股票数
            if not all_kline_df.empty:
                # 按code分组（SQL已限定active_codes，无需再过滤）
                grouped = all_kline_df.groupby('code')
                for code, group_df in grouped:
                    if len(group_df) < 30:
                        discarded_by_rows += 1
                        continue
                    # 保持与read_stock相同的格式：date为列，按日期降序排列
                    group_df = group_df.copy()
                    group_df['date'] = pd.to_datetime(group_df['date'])
                    group_df = group_df.sort_values('date', ascending=False)
                    stock_name = stock_names.get(code, '未知')
                    stock_data[code] = (stock_name, group_df)
            step3_time = (dt.now() - step3_start).total_seconds()

            load_time = (dt.now() - load_start_time).total_seconds()
            func_logger.info(
                f"[结果] 最终加载 {len(stock_data)} 只股票 (全市场{len(stock_codes)}只 "
                f"→ 选股日有效{len(active_codes)}只 → 数据充足{len(stock_data)}只, "
                f"丢弃{discarded_by_rows}只(<30行)), "
                f"步骤耗时：SQL-1={step1_time:.1f}s SQL-2={step2_time:.1f}s 分组={step3_time:.1f}s, "
                f"总耗时 {load_time:.1f}秒")
        except Exception as e:
            func_logger.error(f"构建股票数据字典失败: {str(e)}")
            return jsonify({'success': False, 'error': f'构建股票数据字典失败: {str(e)}'})
        
        # 检查是否有可用的股票数据
        if not stock_data:
            func_logger.warning("没有可用的股票数据")
            return jsonify({'success': True, 'data': {}, 'time': dt.now().strftime('%Y-%m-%d %H:%M:%S')})
        
        results = {}
        
        # AND逻辑：找出被所有选中策略都选中的股票
        if logic == 'and' and strategies_to_run and len(strategies_to_run) > 1:
            try:
                func_logger.info(f"执行AND逻辑，策略数: {len(strategies_to_run)}")
                func_logger.info(f"选中策略列表: {strategies_to_run}")
                all_signals = {}
                
                strategy_idx = 0
                for strategy_name in strategies_to_run:
                    if strategy_name not in registry.strategies:
                        continue
                    
                    # 使用 get_strategy 获取最新参数的策略对象
                    strategy = registry.get_strategy(strategy_name)
                    if not strategy:
                        continue
                    
                    strategy_idx += 1
                    func_logger.info(f"[{strategy_idx}/{len(strategies_to_run)}] 开始执行策略: {strategy_name}")
                    signals = []
                    error_count = 0
                    success_count = 0
                    strategy_start_time = dt.now()
                    last_progress_time = dt.now()
                    
                    total_stocks = len(stock_data)
                    for idx, (code, (name, df)) in enumerate(stock_data.items()):
                        try:
                            result = strategy.analyze_stock(code, name, df, selection_date=end_date)
                            if result:
                                success_count += 1
                                # 从 stock_names 字典中获取股票名称
                                fallback_name = stock_names.get(code, '未知')
                                signals.append({
                                    'code': result['code'],
                                    'name': result.get('name', fallback_name),
                                    'signals': result['signals']
                                })
                        except Exception as e:
                            # 跳过分析失败的股票
                            error_count += 1
                            if error_count <= 5:  # 只记录前5个错误
                                func_logger.warning(f"策略 {strategy_name} 分析股票 {code} 失败: {str(e)}")
                        
                        # 每500只股票输出一次进度
                        if (idx + 1) % 500 == 0:
                            elapsed = (dt.now() - last_progress_time).total_seconds()
                            progress = (idx + 1) / total_stocks * 100
                            func_logger.info(f"  策略 {strategy_name} 进度: [{idx + 1}/{total_stocks}] {progress:.1f}% - 选中 {len(signals)} 只，耗时 {elapsed:.1f}秒")
                            last_progress_time = dt.now()
                    
                    strategy_time = (dt.now() - strategy_start_time).total_seconds()
                    func_logger.info(f"策略 {strategy_name} 执行完成: 选中 {len(signals)} 只股票，分析成功 {success_count} 只，失败 {error_count} 只，耗时 {strategy_time:.1f}秒")
                    
                    results[strategy_name] = signals
                    
                    # 计算交集
                    if not all_signals:
                        all_signals = {s['code']: s for s in signals}
                        func_logger.info(f"第一个策略完成，当前交集数量: {len(all_signals)}")
                    else:
                        prev_count = len(all_signals)
                        all_signals = {code: s for code, s in all_signals.items() if any(sig['code'] == code for sig in signals)}
                        func_logger.info(f"交集计算完成: {prev_count} -> {len(all_signals)}")
                
                # 返回交集结果
                intersection_result = list(all_signals.values())
                results = {'_intersection': intersection_result}
                func_logger.info(f"AND逻辑执行完成，最终交集结果: {len(intersection_result)} 只股票")
            except Exception as e:
                func_logger.error(f"AND逻辑执行失败: {str(e)}")
                func_logger.error(f"错误堆栈: {traceback.format_exc()}")
                return jsonify({'success': False, 'error': f'AND逻辑执行失败: {str(e)}'})
        else:
            # OR逻辑（默认）：分别执行每个策略
            try:
                # 加载策略的中文名称映射
                import yaml
                config_file = Path("config/strategy_params.yaml")
                strategy_display_names = {}
                if config_file.exists():
                    with open(config_file, 'r', encoding='utf-8') as f:
                        config = yaml.safe_load(f) or {}
                    strategies_config = config.get('strategies', {})
                    for strategy_name, strategy_config in strategies_config.items():
                        strategy_display_names[strategy_name] = strategy_config.get('display_name', strategy_name)
                
                func_logger.info(f"执行OR逻辑，策略数: {len(registry.strategies)}")
                func_logger.info(f"指定执行的策略: {strategies_to_run}")
                
                # 优化：直接从strategies_to_run中获取策略，避免逐个跳过
                strategies_to_execute = []
                if strategies_to_run:
                    # 去重处理：保持顺序的同时去除重复策略
                    unique_strategies = list(dict.fromkeys(strategies_to_run))
                    if len(unique_strategies) < len(strategies_to_run):
                        func_logger.warning(f"检测到重复策略，已去重: {strategies_to_run} -> {unique_strategies}")
                    
                    # 只获取指定的策略
                    for strategy_name in unique_strategies:
                        if strategy_name in registry.strategies:
                            # 使用 get_strategy 获取最新参数的策略对象
                            strategy = registry.get_strategy(strategy_name)
                            if strategy:
                                strategies_to_execute.append((strategy_name, strategy))
                        else:
                            func_logger.warning(f"指定的策略不存在: {strategy_name}")
                else:
                    # 如果没有指定策略，执行所有策略
                    # 获取所有策略名称
                    all_strategy_names = list(registry.strategies.keys())
                    strategies_to_execute = [(name, registry.get_strategy(name)) for name in all_strategy_names if registry.get_strategy(name)]
                
                for strategy_name, strategy in strategies_to_execute:
                    func_logger.info(f"执行策略: {strategy_name}")
                    signals = []
                    error_count = 0
                    strategy_start_time = dt.now()
                    
                    # 获取该策略的中文名称
                    strategy_display_name = strategy_display_names.get(strategy_name, strategy_name)
                    
                    for idx, (code, (name, df)) in enumerate(stock_data.items()):
                        try:
                            result = strategy.analyze_stock(code, name, df, selection_date=end_date)
                            if result:
                                # 从 stock_names 字典中获取股票名称
                                fallback_name = stock_names.get(code, '未知')
                                signals.append({
                                    'code': result['code'],
                                    'name': result.get('name', fallback_name),
                                    'signals': result['signals'],
                                    'strategy_display_name': strategy_display_name  # 添加中文名称
                                })
                        except Exception as e:
                            # 跳过分析失败的股票
                            error_count += 1
                            if error_count <= 3:  # 只记录前3个错误
                                func_logger.debug(f"策略 {strategy_name} 分析股票 {code} 失败: {str(e)}")
                        
                        # 每处理100只股票输出一次进度
                        if (idx + 1) % 100 == 0:
                            elapsed = (dt.now() - strategy_start_time).total_seconds()
                            func_logger.info(f"    {strategy_display_name} 进度: [{idx + 1}/{len(stock_data)}] 已选中 {len(signals)} 只，耗时 {elapsed:.1f}秒")
                    
                    strategy_time = (dt.now() - strategy_start_time).total_seconds()
                    results[strategy_name] = signals
                    func_logger.info(f"策略 {strategy_name} 完成 - 选中 {len(signals)} 只股票，分析失败 {error_count} 只，总耗时 {strategy_time:.1f}秒")
                
                # 计算交集分析（仅当有多个策略且都有结果时）
                if len(results) > 1:
                    # 检查是否有任何策略有结果
                    has_results = any(len(signals) > 0 for signals in results.values())
                    func_logger.info(f"多策略结果 - 总策略数: {len(results)}, 有结果: {has_results}")
                    
                    if has_results:
                        try:
                            func_logger.info("计算交集分析...")
                            intersection_analysis = analyze_intersection(results)
                            results['_intersection_analysis'] = intersection_analysis
                            func_logger.info(f"交集分析完成 - 总股票数: {intersection_analysis.get('total', 0)}")
                        except Exception as e:
                            func_logger.error(f"交集分析计算失败: {str(e)}")
                            func_logger.error(f"错误堆栈: {traceback.format_exc()}")
                            # 不返回错误，继续返回结果
            except Exception as e:
                func_logger.error(f"OR逻辑执行失败: {str(e)}")
                func_logger.error(f"错误堆栈: {traceback.format_exc()}")
                return jsonify({'success': False, 'error': f'OR逻辑执行失败: {str(e)}'})
        
        # 返回结果
        total_time = (dt.now() - request_start_time).total_seconds()
        func_logger.info(f"选股完成 - 返回结果数: {len(results)}，总耗时 {total_time:.1f}秒")
        func_logger.info("=" * 60)
        
        # 应用过滤条件
        filter_stats = {}
        try:
            func_logger.info("应用过滤条件...")
            # 直接从配置文件读取过滤配置
            import yaml
            with open('config/config.yaml', 'r', encoding='utf-8') as f:
                config = yaml.safe_load(f)
            filter_config = config.get('filters', {})
            stock_filter = StockFilter(filter_config)
            
            # 应用过滤 - 使用与策略分析相同的stock_data
            # 这样可以确保过滤逻辑使用与策略分析相同的数据，避免数据不一致
            filtered_results, filter_stats = stock_filter.apply_filters(results, stock_data)
            
            # 显示过滤统计
            if filter_stats.get('enabled', False):
                func_logger.info(f"过滤统计: 过滤前{filter_stats['total_before']}只 -> 过滤后{filter_stats['total_after']}只 (被过滤{filter_stats['filtered_out']}只)")
                for filter_name, count in filter_stats.get('filters_applied', {}).items():
                    if count > 0:
                        func_logger.info(f"  - {filter_name}: {count}只")
            
            # 使用过滤后的结果
            results = filtered_results
            
            # 重新计算交集分析（基于过滤后的结果）
            if len(results) > 1:
                # 检查是否有任何策略有结果
                has_results = any(len(signals) > 0 for signals in results.values() if isinstance(signals, list))
                func_logger.info(f"多策略结果（过滤后）- 总策略数: {len(results)}, 有结果: {has_results}")
                
                if has_results:
                    try:
                        func_logger.info("重新计算交集分析...")
                        intersection_analysis = analyze_intersection(results)
                        results['_intersection_analysis'] = intersection_analysis
                        func_logger.info(f"交集分析完成（过滤后）- 总股票数: {intersection_analysis.get('total', 0)}")
                    except Exception as e:
                        func_logger.error(f"交集分析计算失败: {str(e)}")
                        func_logger.error(f"错误堆栈: {traceback.format_exc()}")
                        # 不返回错误，继续返回结果
            
        except Exception as e:
            func_logger.warning(f"应用过滤条件失败: {str(e)}")
            func_logger.warning(f"错误堆栈: {traceback.format_exc()}")
        
        # 用腾讯财经实时价格替换选股结果中的close字段
        try:
            from utils.akshare_fetcher import AKShareFetcher
            fetcher = AKShareFetcher()
            # 收集所有选中股票的代码
            all_codes = set()
            for key, signals in results.items():
                if isinstance(signals, list):
                    for s in signals:
                        if isinstance(s, dict) and 'code' in s:
                            all_codes.add(s['code'])
            
            if all_codes:
                # 批量获取实时价格
                realtime_prices = fetcher.get_stock_prices_batch(list(all_codes))
                func_logger.info(f"获取实时价格: 请求{len(all_codes)}只, 成功{len(realtime_prices)}只")
                
                # 替换signals中的close字段为实时价格
                for key, signals in results.items():
                    if isinstance(signals, list):
                        for item in signals:
                            if not isinstance(item, dict):
                                continue
                            code = item.get('code', '')
                            price = realtime_prices.get(code)
                            if price is None:
                                continue
                            # 替换嵌套signals列表中的close
                            if 'signals' in item and isinstance(item['signals'], list):
                                for sig in item['signals']:
                                    if isinstance(sig, dict) and 'close' in sig:
                                        sig['close'] = round(price, 2)
        except Exception as e:
            func_logger.warning(f"获取实时价格失败，使用CSV收盘价: {str(e)}")
        
        # 不再自动保存选股结果，由前端手动触发保存
        # 清理数据中的NaN和Inf值
        cleaned_results = clean_data_for_json(results)
        cleaned_filter_stats = clean_data_for_json(filter_stats)
        
        # 将结果中的键从类名转换为中文名称
        if strategy_display_names:
            converted_results = {}
            for strategy_name, signals in cleaned_results.items():
                # 获取中文名称，如果没有则使用原名称
                display_name = strategy_display_names.get(strategy_name, strategy_name)
                converted_results[display_name] = signals
            cleaned_results = converted_results
        
        # 如果启用了B1完美图形匹配
        if b1_match:
            func_logger.info(f"启用B1完美图形匹配，最小相似度: {min_similarity}，回看天数: {lookback_days}")
            try:
                # 初始化CSV管理器
                from utils.csv_manager import CSVManager
                csv_manager = CSVManager('data')
                
                # 初始化B1完美图形库
                from strategy.pattern_library import B1PatternLibrary
                library = B1PatternLibrary(csv_manager)
                
                # 执行B1完美图形匹配
                matched_results = []
                # 收集所有选中的股票
                all_stocks = []
                for strategy_name, signals in results.items():
                    if isinstance(signals, list):
                        all_stocks.extend(signals)
                
                # 去重
                seen_codes = set()
                unique_stocks = []
                for stock in all_stocks:
                    if stock['code'] not in seen_codes:
                        seen_codes.add(stock['code'])
                        unique_stocks.append(stock)
                
                func_logger.info(f"B1匹配 - 处理 {len(unique_stocks)} 只股票")
                
                for stock in unique_stocks:
                    code = stock['code']
                    name = stock['name']
                    
                    # 读取股票数据
                    df = csv_manager.read_stock(code)
                    if df.empty:
                        continue
                    
                    # 执行匹配
                    match_result = library.find_best_match(code, df, lookback_days=lookback_days)
                    if match_result.get('best_match'):
                        best = match_result['best_match']
                        similarity_score = best.get('similarity_score', 0)
                        
                        if similarity_score >= min_similarity:
                            # 计算基础数据
                            latest_data = df.iloc[0]
                            base_data = {
                                'price': float(latest_data['close']),
                                'change': float(latest_data.get('change', 0)),
                                'volume': float(latest_data['volume'])
                            }
                            
                            matched_results.append({
                                'code': code,
                                'name': name,
                                'similarity_score': similarity_score,
                                'matched_case': best.get('case_name', ''),
                                'matched_date': best.get('case_date', ''),
                                'matched_code': best.get('case_code', ''),
                                'base_data': base_data,
                                'signals': stock.get('signals', {}),
                                'all_matches': best.get('all_matches', [])
                            })
                
                # 按相似度排序
                matched_results.sort(key=lambda x: x['similarity_score'], reverse=True)
                func_logger.info(f"B1完美图形匹配完成 - 匹配结果数: {len(matched_results)}")
                
                # 返回匹配结果
                return jsonify({
                    'success': True,
                    'data': {
                        'matched': matched_results,
                        'count': len(matched_results)
                    },
                    'filter_stats': cleaned_filter_stats,
                    'b1_match': True,
                    'time': dt.now().strftime('%Y-%m-%d %H:%M:%S')
                })
            except Exception as e:
                func_logger.error(f"执行B1完美图形匹配失败: {str(e)}")
                func_logger.error(f"错误堆栈: {traceback.format_exc()}")
                # 匹配失败时返回原始结果
                pass
        
        return jsonify({
            'success': True,
            'data': cleaned_results,
            'filter_stats': cleaned_filter_stats,
            'b1_match': False,
            'time': dt.now().strftime('%Y-%m-%d %H:%M:%S'),
            'selection_date': end_date if end_date else dt.now().strftime('%Y-%m-%d'),  # 添加选股日期
            'strategy_display_names': strategy_display_names  # 添加策略名称映射
        })
    
    except Exception as e:
        # 捕获所有未预期的异常
        func_logger = logging.getLogger(__name__)
        error_msg = str(e)
        func_logger.error("=" * 60)
        func_logger.error(f"选股执行失败（未预期的异常）: {error_msg}")
        func_logger.error(f"错误堆栈: {traceback.format_exc()}")
        func_logger.error("=" * 60)
        
        return jsonify({
            'success': False,
            'error': f'选股执行失败: {error_msg}'
        })


@app.route('/api/save_selection', methods=['POST'])
def save_selection():
    """手动保存选股结果到数据库"""
    func_logger = logging.getLogger(__name__)
    try:
        data = request.json or {}
        # 从前端接收选股结果数据
        results = data.get('results', {})
        selection_time_str = data.get('time', '')
        end_date = data.get('end_date')

        # 解析选股时间
        try:
            selection_time = dt.strptime(selection_time_str, '%Y-%m-%d %H:%M:%S')
        except (ValueError, TypeError):
            selection_time = dt.now()

        # 收集所有选股信号和策略名称
        all_signals = []
        strategy_names = []
        
        # 构建股票代码到策略名称的映射
        stock_strategy_map = {}
        
        for strategy_name, signals in results.items():
            # 跳过特殊字段（如_intersection_analysis）
            if strategy_name.startswith('_'):
                continue
            strategy_names.append(strategy_name)
            
            # 为每只股票添加策略信息
            for signal in signals:
                code = signal.get('code')
                if code:
                    if code not in stock_strategy_map:
                        stock_strategy_map[code] = []
                    stock_strategy_map[code].append(strategy_name)
            
            all_signals.extend(signals)

        # 处理交集中的股票（被多个策略同时选中的股票）
        intersection_analysis = results.get('_intersection_analysis', {})
        if intersection_analysis:
            by_count = intersection_analysis.get('by_count', {})
            
            # 清空all_signals，重新构建
            all_signals = []
            
            # 处理所有股票（包括被1个策略选中的股票）
            for count, stocks in by_count.items():
                for stock in stocks:
                    code = stock.get('code')
                    if code:
                        # 获取该股票命中的策略列表
                        strategies = stock.get('strategies', [])
                        if not strategies:
                            # 如果没有strategies字段，从stock_strategy_map中获取
                            strategies = stock_strategy_map.get(code, [])
                        
                        # 构建信号对象
                        signal = {
                            'code': code,
                            'name': stock.get('name', '未知'),
                            'strategies': strategies,
                            'signals': stock.get('signals', [])
                        }
                        all_signals.append(signal)
                        func_logger.info(f"添加股票: {code} {stock.get('name')} - 策略: {strategies} (被{count}个策略选中)")

        # 为每只股票添加命中的策略列表
        for signal in all_signals:
            code = signal.get('code')
            if code and code in stock_strategy_map:
                signal['strategies'] = stock_strategy_map[code]

        # 检查是否有数据可保存
        if not all_signals or not strategy_names:
            return jsonify({'success': False, 'error': '没有可保存的选股结果'})

        # 调用保存方法
        save_result = selection_record_manager.save_selection_result(
            strategy_names=strategy_names,
            signals=all_signals,
            selection_time=selection_time,
            end_date=end_date
        )
        func_logger.info(f"手动保存选股结果 - {save_result}")
        return jsonify(save_result)

    except Exception as e:
        func_logger.error(f"手动保存选股结果失败: {str(e)}")
        return jsonify({'success': False, 'error': str(e)})


@app.route('/api/strategies/<name>')
def get_strategy_detail(name):
    """获取策略详情 - 包含参数详细信息"""
    try:
        # 从YAML文件直接读取原始参数，而不是转换后的参数
        import yaml
        config_file = Path("config/strategy_params.yaml")
        with open(config_file, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f) or {}
        
        # 获取策略对象
        strategy = registry.get_strategy(name)
        if not strategy:
            return jsonify({'success': False, 'error': '策略不存在'})
        
        # 从strategies键下获取策略配置
        strategies_config = config.get('strategies', {})
        
        # 尝试从YAML中获取策略配置
        # 首先使用类名作为键查找
        strategy_class_name = type(strategy).__name__
        strategy_config = strategies_config.get(strategy_class_name, {})
        
        # 如果找不到，再使用中文名称作为键查找
        if not strategy_config:
            strategy_config = strategies_config.get(name, {})
        
        if not strategy_config:
            return jsonify({'success': False, 'error': '策略不存在'})
        
        # 从YAML中获取原始参数值（不经过转换）
        original_params = strategy_config.get('params', {})
        
        # 构建详情数据
        detail = {
            'name': name,
            'display_name': strategy_config.get('display_name', name),
            'description': strategy_config.get('description', ''),
            'icon': strategy_config.get('icon', '📊'),
            'color': strategy_config.get('color', '#2563eb'),
            'param_groups': strategy_config.get('param_groups', []),
            'param_details': strategy_config.get('param_details', {}),
            'current_params': original_params  # 使用原始参数，不是转换后的
        }
        
        return jsonify({'success': True, 'data': detail})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})


@app.route('/api/strategies/names', methods=['GET'])
def get_strategy_names():
    """
    获取策略名称映射（英文类名 -> 中文名称）
    复用 utils.strategy_name_mapper 模块
    
    :return: 策略名称映射字典
    """
    try:
        return jsonify({
            "success": True,
            "data": STRATEGY_NAME_MAP
        })
    except Exception as e:
        logger.error(f"获取策略名称映射失败: {str(e)}")
        return jsonify({
            "success": False,
            "error": str(e)
        })


@app.route('/api/strategies')
def get_strategies():
    """获取策略列表 - 包含中文名称和元数据，按照strategy_order.yaml中定义的顺序排列"""
    try:
        # 从YAML文件直接读取原始参数，而不是转换后的参数
        import yaml
        config_file = Path("config/strategy_params.yaml")
        with open(config_file, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f) or {}
        
        # 从strategies键下获取策略配置
        strategies_config = config.get('strategies', {})
        
        # 构建策略列表
        strategies = []
        
        # 使用registry中的排序信息（从strategy_order.yaml加载）
        # 按照排序顺序获取策略名称
        sorted_strategy_names = registry.list_strategies()
        
        # 按照排序顺序遍历策略
        for name in sorted_strategy_names:
            if name not in registry.strategies:
                continue
            
            # 获取策略对象用于获取元数据
            strategy = registry.strategies.get(name)
            metadata = getattr(strategy, 'metadata', {}) if strategy else {}
            
            # 尝试从YAML中获取策略配置
            # 首先使用类名作为键查找
            strategy_class_name = type(strategy).__name__
            strategy_config = strategies_config.get(strategy_class_name, {})
            
            # 如果找不到，再使用中文名称作为键查找
            if not strategy_config:
                strategy_config = strategies_config.get(name, {})
            
            # 从YAML中获取原始参数值（不经过转换）
            original_params = strategy_config.get('params', {})
            
            strategies.append({
                'name': name,
                'display_name': strategy_config.get('display_name', name),
                'description': strategy_config.get('description', ''),
                'icon': strategy_config.get('icon', '📊'),
                'color': strategy_config.get('color', '#2563eb'),
                'params': original_params  # 使用原始参数，不是转换后的
            })
        
        return jsonify({'success': True, 'strategies': strategies, 'data': strategies})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})


@ app.route('/api/timing-strategies')
def get_timing_strategies():
    """获取择时策略列表 - 根据配置文件存在与否决定是否包含顺势宝策略"""
    logger.info("开始获取择时策略列表")
    try:
        from utils.feature_config_checker import FeatureConfigChecker
        
        # 检查功能配置
        checker = FeatureConfigChecker()
        has_valid_config = False
        try:
            valid_files, expire_date = checker.check_config()
            has_valid_config = bool(valid_files)
            logger.info(f"功能配置检查结果: 有效文件={valid_files}, 过期日期={expire_date}, has_valid_config={has_valid_config}")
        except Exception as e:
            logger.warning(f"检查功能配置时发生异常: {e}")
        
        # 基础择时策略列表
        timing_strategies = [
            {'name': 'turtle', 'display_name': '海龟策略'},
            {'name': 'low_turtle', 'display_name': '低位海龟策略'},
            {'name': 'turtle_plus', 'display_name': '海龟plus'},
            {'name': 'support', 'display_name': '支撑位策略'},
            {'name': 'rsi', 'display_name': 'RSI策略'},
            {'name': 'bollinger', 'display_name': '布林带策略'},
            {'name': 'uptrend_pullback', 'display_name': '趋势回调缩量策略'}
        ]
        logger.info(f"基础择时策略列表: {[s['display_name'] for s in timing_strategies]}")
        
        # 只有配置文件存在时才添加顺势宝策略
        if has_valid_config:
            timing_strategies.append({'name': 'macd_bollinger', 'display_name': '顺势宝'})
            logger.info("检测到有效配置文件，添加顺势宝策略")
        else:
            logger.info("未检测到有效配置文件，不添加顺势宝策略")
        
        return jsonify({'success': True, 'strategies': timing_strategies})
    except Exception as e:
        logger.error(f"获取择时策略列表失败: {str(e)}")
        return jsonify({'success': False, 'error': str(e)})


@app.route('/api/strategy/has-config')
def check_strategy_config():
    """检查策略配置文件是否存在"""
    logger.info("检查策略配置文件是否存在")
    try:
        from utils.feature_config_checker import FeatureConfigChecker
        
        checker = FeatureConfigChecker()
        valid_files, expire_date = checker.check_config()
        has_valid_config = bool(valid_files)
        
        logger.info(f"配置文件检查结果: has_valid_config={has_valid_config}, expire_date={expire_date}")
        
        return jsonify({
            'success': True,
            'has_config': has_valid_config,
            'expire_date': expire_date
        })
    except Exception as e:
        logger.error(f"检查配置文件失败: {str(e)}")
        return jsonify({
            'success': True,
            'has_config': False,
            'expire_date': None
        })


@app.route('/api/strategies/<name>/validate', methods=['POST'])
def validate_strategy_params(name):
    """验证策略参数 - 检查策略是否存在"""
    try:
        # 检查策略是否存在
        strategy = registry.strategies.get(name)
        
        if not strategy:
            return jsonify({'success': False, 'error': '策略不存在'})
        
        # 获取待验证的参数
        params = request.get_json() or {}
        
        # 在新架构中，只需检查策略存在即可
        # 参数验证由前端或策略类自身处理
        return jsonify({'success': True, 'message': '参数验证通过'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})


@app.route('/api/strategies/<name>/params', methods=['POST'])
def save_strategy_params(name):
    """
    保存策略参数 - 更新策略的参数配置并持久化到文件
    只更新前端发送的参数，保留其他参数不变
    :param name: 策略名称
    :return: JSON响应
    """
    global registry
    
    try:
        # 检查策略是否存在
        if name not in registry.strategies:
            return jsonify({'success': False, 'error': '策略不存在'})
        
        # 获取待保存的参数
        params = request.get_json() or {}
        strategy = registry.strategies[name]
        
        # 将参数保存到配置文件
        import yaml
        config_path = Path("config/strategy_params.yaml")
        
        # 读取现有配置
        with open(config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f) or {}
        
        # 确保 strategies 字段存在
        if 'strategies' not in config:
            config['strategies'] = {}
        
        # 确保该策略的配置存在
        if name not in config['strategies']:
            config['strategies'][name] = {}
        
        # 确保 params 字段存在
        if 'params' not in config['strategies'][name]:
            config['strategies'][name]['params'] = {}
        
        # 获取该策略的现有参数
        existing_params = config['strategies'][name]['params']
        
        # 只更新前端发送的参数，保留其他参数
        for param_name, param_value in params.items():
            # 获取原参数的类型进行转换
            if param_name in existing_params:
                param_type = type(existing_params[param_name])
            else:
                # 如果参数不存在，尝试从策略对象获取类型
                if param_name in strategy.params:
                    param_type = type(strategy.params[param_name])
                else:
                    param_type = type(param_value)
            
            try:
                if param_type == int:
                    existing_params[param_name] = int(param_value)
                elif param_type == float:
                    existing_params[param_name] = float(param_value)
                else:
                    existing_params[param_name] = param_value
            except (ValueError, TypeError):
                return jsonify({'success': False, 'error': f'参数{param_name}类型转换失败'})
        
        # 写回配置文件
        with open(config_path, 'w', encoding='utf-8') as f:
            yaml.dump(config, f, allow_unicode=True, default_flow_style=False)
        
        # 记录参数保存
        func_logger = logging.getLogger(__name__)
        func_logger.info(f"参数已保存: {name}")
        func_logger.info(f"保存的参数: {params}")
        
        # 重新加载策略参数 - 使用global声明确保更新全局registry
        registry = get_registry("config/strategy_params.yaml")
        registry.auto_register_from_directory("strategy")
        
        return jsonify({'success': True, 'message': '参数保存成功'})
    except Exception as e:
        import traceback
        func_logger = logging.getLogger(__name__)
        func_logger.error(f"保存策略参数失败: {str(e)}")
        func_logger.error(f"错误堆栈: {traceback.format_exc()}")
        return jsonify({'success': False, 'error': str(e)})


@app.route('/api/stats')
def get_stats():
    """获取系统统计信息"""
    try:
        # 从数据库获取所有股票代码
        stocks = db_manager.list_all_stocks()
        
        # 获取K线数据的最新日期（表示数据更新到了哪一天）
        # 使用SQL直接查询所有股票的最新日期
        sql = "SELECT MAX(date) as latest_date FROM stock_kline"
        result = db_manager.query_one(sql)
        latest_date = result['latest_date'] if result and result['latest_date'] else '-'
        
        return jsonify({
            'success': True,
            'data': {
                'total_stocks': len(stocks),
                'latest_date': latest_date,
                'strategies': len(registry.strategies)
            }
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})


@app.route('/api/config', methods=['GET'])
def get_config():
    """获取配置"""
    try:
        config_file = Path("config/strategy_params.yaml")
        if config_file.exists():
            import yaml
            with open(config_file, 'r', encoding='utf-8') as f:
                config = yaml.safe_load(f)
            return jsonify({'success': True, 'data': config})
        return jsonify({'success': False, 'error': '配置文件不存在'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})


@app.route('/api/config', methods=['POST'])
def update_config():
    """
    更新配置 - 只更新指定的参数，保留其他参数
    """
    try:
        import yaml
        from pathlib import Path
        
        # 获取前端发送的配置更新
        update_data = request.json or {}
        
        # 读取现有配置
        config_file = Path("config/strategy_params.yaml")
        with open(config_file, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f) or {}
        
        # 确保 strategies 字段存在
        if 'strategies' not in config:
            config['strategies'] = {}
        
        # 更新指定策略的参数
        # update_data 格式: {strategy_name: {param_name: value, ...}, ...}
        for strategy_name, params_update in update_data.items():
            if strategy_name not in config['strategies']:
                config['strategies'][strategy_name] = {}
            
            # 获取该策略的现有配置
            strategy_config = config['strategies'][strategy_name]
            
            # 确保 params 字段存在
            if 'params' not in strategy_config:
                strategy_config['params'] = {}
            
            # 只更新指定的参数，保留其他参数
            for param_name, param_value in params_update.items():
                strategy_config['params'][param_name] = param_value
        
        # 写回配置文件
        with open(config_file, 'w', encoding='utf-8') as f:
            yaml.dump(config, f, allow_unicode=True, default_flow_style=False)
        
        # 记录配置更新
        func_logger = logging.getLogger(__name__)
        func_logger.info(f"配置已更新")
        func_logger.info(f"更新的数据: {update_data}")
        
        # 重新加载策略
        global registry
        registry = get_registry("config/strategy_params.yaml")
        registry.auto_register_from_directory("strategy")
        
        return jsonify({'success': True, 'message': '配置更新成功'})
    except Exception as e:
        import traceback
        func_logger = logging.getLogger(__name__)
        func_logger.error(f"更新配置失败: {str(e)}")
        func_logger.error(f"错误堆栈: {traceback.format_exc()}")
        return jsonify({'success': False, 'error': str(e)})


def emit_update_progress():
    """通过WebSocket发送更新进度"""
    socketio.emit('update_progress', {
        'running': update_status['running'],
        'progress': update_status['progress'],
        'total': update_status['total'],
        'success': update_status['success'],
        'failed': update_status['failed'],
        'message': update_status['message'],
        'start_time': update_status['start_time'],
        'end_time': update_status['end_time']
    }, namespace='/')


def emit_init_progress():
    """通过WebSocket发送初始化进度
    
    改进点：
    - 添加连接状态检查
    - 添加详细的日志记录
    - 添加异常处理
    """
    try:
        # 检查 socketio 是否可用
        if not socketio:
            logger.warning("socketio 不可用，无法发送初始化进度")
            return
        
        # 获取初始化进度
        progress = data_collection_service.get_init_progress()
        
        # 发送进度到所有连接的客户端
        socketio.emit('init_progress', progress, namespace='/')
        
        # 记录发送成功的日志（仅在进度变化时记录，避免日志过多）
        if progress.get('progress', 0) % 10 == 0 or progress.get('status') in ['completed', 'failed']:
            logger.debug(f"已发送初始化进度: {progress.get('progress', 0)}% - {progress.get('status', 'unknown')}")
    
    except Exception as e:
        logger.error(f"发送初始化进度失败: {str(e)}", exc_info=True)


@app.route('/api/update', methods=['POST'])
def trigger_update():
    """触发数据更新"""
    global update_status
    
    # 检查是否已有更新在运行
    if update_status['running']:
        return jsonify({'success': False, 'error': '已有更新任务在运行中'})
    
    # 获取参数
    max_stocks = request.json.get('max_stocks') if request.json else None
    
    # 在后台线程中执行更新
    def update_thread():
        global update_status
        try:
            update_status['running'] = True
            update_status['start_time'] = dt.now().strftime('%Y-%m-%d %H:%M:%S')
            update_status['message'] = '正在更新数据...'
            emit_update_progress()
            
            # ★★【2026-10-08 修复 ✓】**原先调用 `quant_system.update_data(...)`** ✗ ——
            #   `quant_system` 在**本文件里从未定义** ✗（那是 `main.py` 的 CLI 对象 ✓，
            #   而 `main.py` 只在 `if __name__ == '__main__'` 下才建实例 ✗）
            #   ⇒ 该路由**一点就 `NameError`** ✗（前端 `web/static/js/app.js` **确实**
            #   在打 `/api/update` ✓ ⇒ 用户可见的失败 ✗✓）。
            # ⇒ 改为**唯一实现** ✓：走 `data_collection_service`（与
            #   `/api/data/update/start` **同一个入口** ✓ ⇒ 不再有两套数据更新口径 ✗）。
            #   ⚠️ 本路由**不支持** `max_stocks` ✗（现代入口没有这个概念 ✓）——
            #     传了就**明确告警** ✓，不静默吞 ✗。
            if max_stocks:
                logger.warning('【数据更新】旧路由 /api/update 不支持 max_stocks ✗'
                               '（已忽略 ✓；如需限流请用 /api/data/update/start ✓）')
            _r = data_collection_service.start_update(None, force=True)

            if not (_r or {}).get('success'):
                raise RuntimeError((_r or {}).get('message') or '启动数据更新失败 ✗')

            update_status['success'] += 1
            # ⚠️ **不写"已完成"** ✗✓：`start_update` 是**异步启动** ✓
            #   ⇒ 写"完成"是**假报** ✗（进度由数据更新页 / `/api/data/update/progress` 给出 ✓）。
            update_status['message'] = ('已启动数据更新 ✓（进度见"数据更新"页 ✓；'
                                        '旧路由 /api/update ✓）')
            update_status['end_time'] = dt.now().strftime('%Y-%m-%d %H:%M:%S')
            emit_update_progress()
        except Exception as e:
            update_status['failed'] += 1
            update_status['message'] = f'更新失败: {str(e)}'
            update_status['end_time'] = dt.now().strftime('%Y-%m-%d %H:%M:%S')
            emit_update_progress()
        finally:
            update_status['running'] = False
            emit_update_progress()
    
    # 启动后台线程
    thread = threading.Thread(target=update_thread, daemon=True)
    thread.start()
    
    return jsonify({
        'success': True,
        'message': '数据更新已启动',
        'status': update_status
    })


@app.route('/api/update/status', methods=['GET'])
def get_update_status():
    """获取更新状态"""
    return jsonify({
        'success': True,
        'status': update_status
    })




@app.route('/api/selection-history', methods=['GET'])
def get_selection_history():
    """
    查询选股历史
    
    参数：
        strategy_name: 策略名称（可选）
        start_date: 开始日期 YYYY-MM-DD（可选）
        end_date: 结束日期 YYYY-MM-DD（可选）
        stock_code: 股票代码（可选）
        page: 分页页码，默认1
        limit: 每页数量，默认20
    
    返回：
        {
            'success': True,
            'total': 100,
            'page': 1,
            'limit': 20,
            'data': [...]
        }
    """
    try:
        # 获取查询参数
        strategy_name = request.args.get('strategy_name', '')
        start_date = request.args.get('start_date', '')
        end_date = request.args.get('end_date', '')
        stock_code = request.args.get('stock_code', '')
        page = int(request.args.get('page', 1))
        limit = int(request.args.get('limit', 20))
        
        # 构建筛选条件
        filters = {}
        if strategy_name:
            filters['strategy_name'] = strategy_name
        if start_date:
            filters['start_date'] = start_date
        if end_date:
            filters['end_date'] = end_date
        if stock_code:
            filters['stock_code'] = stock_code
        
        # 查询选股历史
        result = selection_record_manager.get_selection_history(
            filters=filters,
            page=page,
            limit=limit
        )
        
        # 转换 numpy 类型为 Python 原生类型
        if result.get('success') and result.get('data'):
            for record in result['data']:
                for key, value in record.items():
                    # 将 numpy 类型转换为 Python 原生类型
                    if hasattr(value, 'item'):
                        record[key] = value.item()
        
        return jsonify(result)
    
    except Exception as e:
        logger.error(f"查询选股历史失败: {str(e)}")
        return jsonify({
            'success': False,
            'error': str(e)
        })


# ==================== 股票分析相关路由 ====================



@app.route('/api/analyze-stock', methods=['POST'])
def analyze_stock():
    """
    分析股票
    
    参数：
        stock_code: 股票代码
        period: 分析周期
    
    返回：
        {
            'success': True,
            'data': 分析结果
        }
    """
    try:
        # 获取请求参数
        data = request.json or {}
        stock_code = data.get('stock_code', '')
        period = data.get('period', '30d')
        
        if not stock_code:
            return jsonify({'success': False, 'message': '股票代码不能为空'})
        
        # 分析股票
        analysis_result = stock_analyzer.analyze(stock_code, period=period)
        
        if not analysis_result:
            return jsonify({'success': False, 'message': '分析失败'})
        
        # 转换numpy类型为Python原生类型，同时清理NaN/Infinity
        def convert_numpy_types(obj):
            """递归转换numpy类型，将NaN/Infinity替换为None"""
            if isinstance(obj, dict):
                return {k: convert_numpy_types(v) for k, v in obj.items()}
            elif isinstance(obj, list):
                return [convert_numpy_types(item) for item in obj]
            # 先检查float类型的NaN/Infinity（含numpy.floating）
            elif isinstance(obj, float):
                if math.isnan(obj) or math.isinf(obj):
                    return None
                return obj
            elif hasattr(obj, 'item'):
                # numpy标量类型，先转为Python原生类型再检查NaN
                val = obj.item()
                if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
                    return None
                return val
            elif isinstance(obj, np.ndarray):
                return convert_numpy_types(obj.tolist())
            elif isinstance(obj, pd.Timestamp):
                return obj.strftime('%Y-%m-%d %H:%M:%S')
            # 使用hasattr检查其他numpy类型
            elif hasattr(obj, 'dtype'):
                val = obj.item()
                if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
                    return None
                return val
            else:
                return obj
        
        # 转换分析结果
        analysis_result = convert_numpy_types(analysis_result)
        
        # 使用json.dumps并指定default参数来处理所有numpy类型
        import json
        def default_handler(obj):
            """处理json.dumps无法序列化的类型"""
            if isinstance(obj, np.integer):
                return int(obj)
            elif isinstance(obj, np.floating):
                # 检查NaN/Infinity
                val = float(obj)
                if math.isnan(val) or math.isinf(val):
                    return None
                return val
            elif isinstance(obj, np.ndarray):
                return convert_numpy_types(obj.tolist())
            elif isinstance(obj, pd.Timestamp):
                return obj.strftime('%Y-%m-%d %H:%M:%S')
            else:
                return obj
        
        response_data = {
            'success': True,
            'data': analysis_result
        }
        json_str = json.dumps(response_data, default=default_handler)
        return app.response_class(
            response=json_str,
            mimetype='application/json'
        )
        
    except Exception as e:
        logger.error(f"分析股票失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


@app.route('/api/analysis-history')
def get_analysis_history():
    """
    获取分析历史
    
    返回：
        {
            'success': True,
            'data': 分析历史列表
        }
    """
    try:
        # 这里简化处理，实际应该从数据库获取
        # 暂时返回模拟数据
        history = [
            {
                'id': 1,
                'stock_code': '600519',
                'stock_name': '贵州茅台',
                'analysis_time': '2026-03-23 10:00:00',
                'rating': '买入'
            },
            {
                'id': 2,
                'stock_code': '000858',
                'stock_name': '五粮液',
                'analysis_time': '2026-03-22 15:30:00',
                'rating': '中性'
            }
        ]
        
        return jsonify({
            'success': True,
            'data': history
        })
        
    except Exception as e:
        logger.error(f"获取分析历史失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


@app.route('/api/export-report')
def export_report():
    """
    导出分析报告
    
    参数：
        stock_code: 股票代码
    
    返回：
        报告文件
    """
    try:
        stock_code = request.args.get('stock_code', '')
        
        if not stock_code:
            return jsonify({'success': False, 'message': '股票代码不能为空'})
        
        # 生成报告
        report_content, report_path = stock_analyzer.generate_report(stock_code)
        
        # 返回报告文件
        return send_from_directory(
            directory=str(Path(report_path).parent),
            path=Path(report_path).name,
            as_attachment=True
        )
        
    except Exception as e:
        logger.error(f"导出报告失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


@app.route('/api/report/<int:report_id>')
def get_report(report_id):
    """
    获取分析报告
    
    参数：
        report_id: 报告ID
    
    返回：
        报告内容
    """
    try:
        # 这里简化处理，实际应该根据ID获取报告
        # 暂时返回模拟数据
        return jsonify({
            'success': True,
            'message': '报告获取功能暂未实现'
        })
        
    except Exception as e:
        logger.error(f"获取报告失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


# ==================== K线初始化 API ====================

@app.route('/api/data/kline/init', methods=['POST'])
def init_kline_data():
    """
    手动触发K线数据初始化
    
    请求参数：
        stock_codes: 股票代码列表（可选，不提供则使用全部）
        years: 历史年份数（可选，默认3年）
        batch_size: 每批处理的股票数（可选，默认100）
    
    返回：
        初始化任务信息
    """
    # 获取请求参数
    try:
        data = request.json or {}
        stock_codes = data.get('stock_codes')
        years = data.get('years', 3)
        batch_size = data.get('batch_size', 100)
        
        logger.info(f"开始K线初始化: 股票数={len(stock_codes) if stock_codes else '全部'}, 年份={years}")
        
        # 先检查是否可以初始化（不启动线程）
        result = kline_initializer._check_kline_initialized()
        if result:
            return jsonify({
                'success': False,
                'message': 'K线数据初始化已经完成，无需再次初始化'
            })
        
        # 在后台线程中执行初始化
        def run_init():
            kline_initializer.initialize_kline_data(stock_codes, years, batch_size)
        
        # 启动后台线程
        init_thread = threading.Thread(target=run_init, daemon=True)
        init_thread.start()
        
        # 返回任务信息
        return jsonify({
            'success': True,
            'task_id': kline_initializer.progress['task_id'],
            'message': 'K线初始化已启动',
            'total_stocks': len(stock_codes) if stock_codes else '全部',
            'estimated_time': '30-60分钟'
        })
    
    except Exception as e:
        logger.error(f"启动K线初始化失败: {str(e)}")
        return jsonify({
            'success': False,
            'error': str(e)
        })


@app.route('/api/data/kline/init/progress')
def get_kline_init_progress():
    """
    获取K线初始化进度
    
    查询参数：
        task_id: 任务ID（可选）
    
    返回：
        初始化进度信息
    """
    # 获取进度信息
    progress = kline_initializer.get_progress()
    
    return jsonify({
        'success': True,
        'data': progress
    })


# ==================== 数据采集 API ====================

@app.route('/api/data/init/config')
def get_init_config():
    """
    获取数据初始化配置
    
    返回：
        初始化配置信息
    """
    try:
        config = data_collection_service.get_init_config()
        return jsonify({
            'success': True,
            'data': config
        })
    except Exception as e:
        logger.error(f"获取初始化配置失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


@app.route('/api/data/init/start', methods=['POST'])
def start_initialization():
    """
    开始数据初始化
    
    请求体：
        {
            'type': 'full|structure_only|custom',
            'options': {...}
        }
    
    返回：
        初始化任务信息
    """
    try:
        data = request.get_json()
        init_type = data.get('type', 'full')
        options = data.get('options', {})
        
        # 启动初始化任务
        result = data_collection_service.start_initialization(init_type, options)
        
        return jsonify({
            'success': result['success'],
            'message': result['message'],
            'taskId': result.get('taskId')
        })
    except Exception as e:
        logger.error(f"启动初始化失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


@app.route('/api/data/init/progress')
def get_init_progress():
    """
    获取数据初始化进度
    
    返回：
        初始化进度信息
    """
    try:
        progress = data_collection_service.get_init_progress()
        # 返回测试期望的格式
        return jsonify({
            'success': True,
            'data': progress
        })
    except Exception as e:
        logger.error(f"获取初始化进度失败: {str(e)}")
        return jsonify({
            'success': False,
            'data': {
                'status': 'failed',
                'message': str(e),
                'logs': []
            }
        })


@app.route('/api/data/init/cancel', methods=['POST'])
def cancel_initialization():
    """
    取消数据初始化
    
    返回：
        取消结果
    """
    try:
        result = data_collection_service.cancel_initialization()
        return jsonify({
            'success': result['success'],
            'message': result['message']
        })
    except Exception as e:
        logger.error(f"取消初始化失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


@app.route('/api/data/init/pause', methods=['POST'])
def pause_initialization():
    """
    暂停数据初始化
    
    返回：
        暂停结果
    """
    try:
        result = data_collection_service.pause_initialization()
        return jsonify({
            'success': result['success'],
            'message': result['message']
        })
    except Exception as e:
        logger.error(f"暂停初始化失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


@app.route('/api/data/init/resume', methods=['POST'])
def resume_initialization():
    """
    恢复数据初始化
    
    返回：
        恢复结果
    """
    try:
        result = data_collection_service.resume_initialization()
        return jsonify({
            'success': result['success'],
            'message': result['message']
        })
    except Exception as e:
        logger.error(f"恢复初始化失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


@app.route('/api/data/check')
def check_data_completeness():
    """
    检查数据完整性
    
    返回：
        各数据表的完整性信息
    """
    try:
        result = data_collection_service.check_data_completeness()
        return jsonify(result)
    except Exception as e:
        logger.error(f"检查数据完整性失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


@app.route('/api/data/status')
def get_data_status():
    """
    获取数据状态摘要
    
    返回：
        数据状态信息
    """
    try:
        status = data_collection_service.get_data_status()
        return jsonify({
            'success': True,
            'data': status
        })
    except Exception as e:
        logger.error(f"获取数据状态失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


@app.route('/api/data/reinit', methods=['POST'])
def start_reinit():
    """
    强制重新初始化数据
    
    请求体（可选）：
        {
            'stockCount': 2000,
            'klineDays': 250
        }
    
    返回：
        任务信息
    """
    try:
        data = request.get_json() or {}
        stock_count = data.get('stockCount')
        kline_days = data.get('klineDays')
        
        result = data_collection_service.start_reinit(stock_count, kline_days)
        return jsonify(result)
    except Exception as e:
        logger.error(f"启动重新初始化失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


@app.route('/api/data/update/config')
def get_update_config():
    """
    获取数据更新配置
    
    返回：
        更新配置信息
    """
    try:
        config = data_collection_service.get_update_config()
        return jsonify({
            'success': True,
            'data': config
        })
    except Exception as e:
        logger.error(f"获取更新配置失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


@app.route('/api/data/update/start', methods=['POST'])
def start_update():
    """
    开始数据更新
    
    请求体：
        {
            'updateTypes': ['basic_data', 'history_data', ...],
            'force': true      # 可选：手动重新更新（不考虑当天是否已更新过）
        }
    
    返回：
        更新任务信息
    """
    try:
        data = request.get_json() or {}
        update_types = data.get('updateTypes', None)
        # 前端"更新数据"按钮传 force=True：忽略"数据已是最新"的幂等跳过，重新开始更新
        force = bool(data.get('force', False))
        
        # 启动更新任务
        result = data_collection_service.start_update(update_types, force=force)
        
        return jsonify({
            'success': result['success'],
            'message': result['message'],
            'taskId': result.get('taskId')
        })
    except Exception as e:
        logger.error(f"启动更新失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


@app.route('/api/data/update/progress')
def get_update_progress():
    """
    获取数据更新进度
    
    返回：
        更新进度信息
    """
    try:
        progress = data_collection_service.get_update_progress()
        return jsonify({
            'success': True,
            'data': progress
        })
    except Exception as e:
        logger.error(f"获取更新进度失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


@app.route('/api/data/update/cancel', methods=['POST'])
def cancel_update():
    """
    取消数据更新
    
    返回：
        取消结果
    """
    try:
        result = data_collection_service.cancel_update()
        return jsonify({
            'success': result['success'],
            'message': result['message']
        })
    except Exception as e:
        logger.error(f"取消更新失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


@app.route('/api/data/update/pause', methods=['POST'])
def pause_update():
    """
    暂停数据更新
    
    返回：
        暂停结果
    """
    try:
        result = data_collection_service.pause_update()
        return jsonify({
            'success': result['success'],
            'message': result['message']
        })
    except Exception as e:
        logger.error(f"暂停更新失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


@app.route('/api/data/update/resume', methods=['POST'])
def resume_update():
    """
    恢复数据更新
    
    返回：
        恢复结果
    """
    try:
        result = data_collection_service.resume_update()
        return jsonify({
            'success': result['success'],
            'message': result['message']
        })
    except Exception as e:
        logger.error(f"恢复更新失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


@app.route('/api/data/update/last-update-time')
def get_last_update_time():
    """
    获取上次更新时间（从本地文件读取）
    
    返回：
        {
            'success': bool,
            'data': {
                'lastUpdateTime': '2026-04-02 15:30:00',
                'lastUpdateDate': '2026-04-02'
            }
        }
    """
    try:
        # 获取交易时间验证器
        from utils.trading_time_validator import TradingTimeValidator, UPDATE_LOG_DIR
        
        validator = TradingTimeValidator()
        
        # 获取上次更新日期
        last_update_date = validator.get_last_update_date()
        
        if not last_update_date:
            return jsonify({
                'success': True,
                'data': {
                    'lastUpdateTime': '未更新',
                    'lastUpdateDate': ''
                }
            })
        
        # 从本地文件读取更新时间
        import json, os
        log_file = os.path.join(UPDATE_LOG_DIR, f'update_log_{last_update_date}.json')
        last_update_time = f"{last_update_date} 00:00:00"
        if os.path.exists(log_file):
            try:
                with open(log_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                last_update_time = data.get('update_time', last_update_time)
            except Exception:
                pass
        
        return jsonify({
            'success': True,
            'data': {
                'lastUpdateTime': last_update_time,
                'lastUpdateDate': last_update_date
            }
        })
    
    except Exception as e:
        logger.error(f"获取上次更新时间失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


@app.route('/api/data/update/rebuild-recent-exdividend', methods=['POST'])
def rebuild_recent_exdividend():
    """
    重建近期（默认2个月内）发生除权的股票历史数据
    
    请求体：
        {
            'months': 2  # 可选，默认2个月
        }
    
    返回：
        {
            'success': bool,
            'message': str,
            'data': {
                'detectedCount': 检测到的除权股票数量,
                'rebuiltCount': 成功重建的股票数量,
                'stocks': ['股票代码列表']
            }
        }
    """
    try:
        data = request.get_json()
        months = data.get('months', 2)
        
        # 获取KlineUpdater实例
        from utils.kline_updater import KlineUpdater
        from utils.global_db import get_global_db
        from utils.stock_data_fetcher import StockDataFetcher
        
        # 检查 Tushare 配置是否存在，没有则跳过除权重建
        tushare_config_path = Path('config/tushare_config.json')
        if not tushare_config_path.exists():
            logger.info("未找到 Tushare 配置文件，跳过除权重建")
            return jsonify({
                'success': True,
                'message': '未配置 Tushare，跳过除权重建',
                'data': {'detectedCount': 0, 'rebuiltCount': 0, 'stocks': []}
            })

        fetcher = StockDataFetcher()
        kline_updater = KlineUpdater(get_global_db(), fetcher)
        
        # 获取当前日期
        from datetime import datetime, timedelta
        end_date = datetime.now().strftime('%Y%m%d')
        
        # 计算开始日期（2个月前）
        start_date = (datetime.now() - timedelta(days=months * 30)).strftime('%Y%m%d')
        
        # 获取所有股票代码
        stock_codes = fetcher.get_all_stock_codes()
        
        # 调用现有的除权检测和重建方法
        result = kline_updater.check_exdividend_and_rebuild(stock_codes, end_date, start_date)
        
        return jsonify({
            'success': True,
            'message': f"成功检测到 {len(result.get('exdividend_stocks', []))} 只除权股票，已重建 {len(result.get('rebuilt_stocks', []))} 只",
            'data': {
                'detectedCount': len(result.get('exdividend_stocks', [])),
                'rebuiltCount': len(result.get('rebuilt_stocks', [])),
                'stocks': result.get('rebuilt_stocks', []),
                'startDate': start_date,
                'endDate': end_date
            }
        })
    
    except Exception as e:
        logger.error(f"重建近期除权股票失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


@app.route('/api/data/tables/info')
def get_tables_info():
    """
    获取新增表的信息
    
    返回：
        新增表的信息
    """
    try:
        info = data_collection_service.get_tables_info()
        return jsonify({
            'success': True,
            'data': info
        })
    except Exception as e:
        logger.error(f"获取表信息失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


@app.route('/api/data/tables/stats')
def get_tables_stats():
    """
    获取表数据统计
    
    返回：
        表数据统计信息
    """
    try:
        stats = data_collection_service.get_tables_stats()
        return jsonify({
            'success': True,
            'data': stats
        })
    except Exception as e:
        logger.error(f"获取表统计失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


# ==================== 排名相关API ====================

@app.route('/api/ranking/dates')
def get_ranking_dates():
    """
    获取可用的选股日期
    
    返回：
        可用选股日期列表
    """
    try:
        dates = ranking_manager.get_available_dates()
        return jsonify({
            'success': True,
            'data': dates
        })
    except Exception as e:
        logger.error(f"获取可用日期失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


@app.route('/api/ranking/generate', methods=['POST'])
def generate_ranking():
    """
    生成排名
    
    参数：
        selection_date: 选股日期，格式为YYYY-MM-DD
    
    返回：
        排名结果
    """
    try:
        data = request.get_json()
        selection_date = data.get('selection_date')
        
        if not selection_date:
            return jsonify({
                'success': False,
                'message': '缺少选股日期参数'
            })
        
        results = ranking_manager.generate_ranking(selection_date)
        # 清理数据，确保可以正确序列化为JSON
        cleaned_results = clean_data_for_json(results)
        
        return jsonify({
            'success': True,
            'data': cleaned_results
        })
    except Exception as e:
        logger.error(f"生成排名失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


@app.route('/api/ranking/track', methods=['GET'])
def track_ranking():
    """
    跟踪排名
    
    参数：
        selection_date: 选股日期，格式为YYYY-MM-DD
        top_n: 返回前N条记录，默认5
    
    返回：
        排名跟踪结果
    """
    try:
        selection_date = request.args.get('selection_date')
        top_n = int(request.args.get('top_n', 5))
        
        if not selection_date:
            return jsonify({
                'success': False,
                'message': '缺少选股日期参数'
            })
        
        results = ranking_manager.track_ranking(selection_date, top_n)
        # 清理数据，确保可以正确序列化为JSON
        cleaned_results = clean_data_for_json(results)
        
        return jsonify({
            'success': True,
            'data': cleaned_results
        })
    except Exception as e:
        logger.error(f"跟踪排名失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


@app.route('/api/ranking/regenerate', methods=['POST'])
def regenerate_ranking():
    """
    重新生成排名 - 用于修复评分不完整或为0的情况
    
    参数：
        selection_date: 选股日期，格式为YYYY-MM-DD
        force_recalculate: 是否强制重新计算所有评分（可选，默认false）
    
    返回：
        重新生成结果，包含成功/失败、重新计算数量、失败数量等
    """
    try:
        data = request.get_json()
        selection_date = data.get('selection_date')
        force_recalculate = data.get('force_recalculate', False)
        
        if not selection_date:
            return jsonify({
                'success': False,
                'message': '缺少选股日期参数'
            })
        
        # 调用排名管理器的重新生成方法
        result = ranking_manager.regenerate_ranking(selection_date, force_recalculate)
        
        return jsonify({
            'success': result.get('success', False),
            'message': result.get('message', ''),
            'data': {
                'total': result.get('total', 0),
                'recalculated': result.get('recalculated', 0),
                'failed': result.get('failed', 0)
            }
        })
    except Exception as e:
        logger.error(f"重新生成排名失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


# ==================== 市场温度计 API ====================

@app.route('/api/market-temperature/calculate', methods=['POST'])
def calculate_market_temperature():
    """
    计算市场温度
    
    请求参数：
        trade_date: 交易日期（YYYYMMDD格式），可选，默认为今日
        use_cache: 是否使用缓存，默认True
    
    返回：
        市场温度数据，包含：
        - trade_date: 交易日期
        - temperature: 综合温度值（0-100）
        - status: 市场状态
        - position_ratio: 仓位系数
        - action: 狩猎场执行规则
        - 各维度得分和原始数据
    """
    try:
        data = request.get_json() or {}
        trade_date = data.get('trade_date')
        use_cache = data.get('use_cache', True)
        
        # 如果未指定日期，使用今日
        if not trade_date:
            from datetime import date
            trade_date = date.today().strftime('%Y%m%d')
        
        # 调用温度计算器
        from utils.market_temperature import MarketTemperature, DataNotAvailableError
        mt = MarketTemperature()
        result = mt.calculate(trade_date, use_cache=use_cache)
        
        return jsonify({
            'success': True,
            'data': clean_data_for_json(result)
        })
    except DataNotAvailableError as e:
        # 数据不可用（非交易日或API无数据）
        logger.info(f"市场温度数据不可用: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e),
            'error_type': 'data_not_available'
        })
    except Exception as e:
        logger.error(f"计算市场温度失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e),
            'error_type': 'unknown_error'
        })


@app.route('/api/market-temperature/query', methods=['GET'])
def query_market_temperature():
    """
    查询市场温度数据
    
    请求参数：
        trade_date: 交易日期（YYYYMMDD格式）
    
    返回：
        市场温度数据
    """
    try:
        trade_date = request.args.get('trade_date')
        
        if not trade_date:
            return jsonify({
                'success': False,
                'message': '缺少trade_date参数'
            })
        
        from trading.market_temperature_dao import MarketTemperatureDAO
        dao = MarketTemperatureDAO()
        result = dao.query_by_date(trade_date)
        
        if result:
            return jsonify({
                'success': True,
                'data': clean_data_for_json(result)
            })
        else:
            return jsonify({
                'success': False,
                'message': f'未找到日期{trade_date}的温度数据'
            })
    except Exception as e:
        logger.error(f"查询市场温度失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


@app.route('/api/market-temperature/latest', methods=['GET'])
def get_latest_market_temperature():
    """
    获取最新的市场温度数据
    
    返回：
        最新市场温度数据
    """
    try:
        from trading.market_temperature_dao import MarketTemperatureDAO
        dao = MarketTemperatureDAO()
        result = dao.get_latest()
        
        if result:
            return jsonify({
                'success': True,
                'data': clean_data_for_json(result)
            })
        else:
            return jsonify({
                'success': False,
                'message': '暂无温度数据'
            })
    except Exception as e:
        logger.error(f"获取最新市场温度失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


@app.route('/api/sector-crowding/latest', methods=['GET'])
def get_sector_crowding_latest():
    """板块「拥挤度」最新值（**首页卡片用** · 2026-10-10 用户要求）

    用户原话 ✓："请帮我每天计算**科创板和创业板**相对**全a**指数的拥挤度，
      在数据库持久化，并在首页展示" ✓
      ＋ 二次口径 ✓（架构 ✓）："**不应该新建表，应该在 market_index_adx 上增加字段即可**" ✓

    数据来源：`market_index_adx` 表**就地新增的 4 列**（`ret20` / `crowding` /
      `crowding_pct` / `crowding_pct_n` ✓；每日数据更新【第13步】写入 ✓）
      → **无需实时计算** ✓（与「市场 ADX」卡同一张表、同一份数据 ✓ ⇒ 永不漂移 ✗✓）。

    口径 ✓：拥挤度 = 板块指数20日涨幅 − 全A（`000985.CSI`）20日涨幅，单位**百分点 pp** ✓；
      分位 = 该值在【**T 之前** 500 个交易日】里的**平均秩**分位（0~100 ✓，**无前视** ✓）。

    返回：
        data.items = [{sector_code, sector_name, trade_date, crowding, crowding_pct,
                       crowding_pct_n, level, ret20, index_code}, …]
        data.base_index_code / data.trade_date（取 items 里最新那天 ✓）
        ⚠️ 某项缺失（未回填/非交易日 ✓）⇒ 该项**不出现** ✗✓（前端显示"—"✓，不编数 ✓）。
    """
    try:
        from utils.sector_crowding import base_index_code, get_latest
        items = get_latest() or []
        return jsonify({
            'success': True,
            'data': {
                'items': clean_data_for_json(items),
                'base_index_code': base_index_code(),
                'trade_date': (items[0].get('trade_date') if items else None),
            }
        })
    except Exception as e:
        logger.error(f"获取板块拥挤度失败: {str(e)}")
        return jsonify({'success': False, 'message': str(e),
                        'data': {'items': []}})


@app.route('/api/market-index-adx/trend', methods=['GET'])
def get_market_index_adx_trend():
    """市场指数 ADX 趋势（市场速览"温度"旁展示 + 下钻详情用 · 2026-09-20）

    数据来源：`market_index_adx` 表（每日数据更新时由 `MarketIndexADX().calculate()`
    落库；标的为全A口径指数 000985.CSI，period=14）→ **无需实时计算**。

    请求参数：
        days: 天数，默认 30（约近一个月交易日）

    返回：
        data.trend: [{trade_date, adx, plus_di, minus_di, trend_strength, ...}]（升序）
        data.latest_adx / latest_strength / latest_trade_date / avg_adx / max_adx / min_adx
    """
    try:
        from trading.market_index_adx_dao import MarketIndexADXDAO
        days = int(request.args.get('days', 30))
        days = max(1, min(days, 250))
        # ★★【2026-10-05 修复 ✓】**必须显式指定指数** ✗→✓ ★★
        #   事故 ✗✓：本处原先调 `get_trend(days)` **不传 `index_code`** ✗ ⇒ DAO 走
        #     "跨**全部**指数、按日期倒序 LIMIT N" ✗ —— 2026-10-05 库里**新增**创业板指与
        #     科创50 后 ✗ ⇒ **同一天有 3 行** ✗ ⇒ SQLite 返回**任意一行** ✗✓
        #     （实测：首页卡片显示 **17.3** ✗ = **科创50** 2026-09-30 的值 ✗，
        #      而卡片文案写的是"全A指数 000985.CSI"✗ ⇒ **数字与标签不符** ✗✓）。
        #   ⚠️ 更隐蔽的危害 ✗：`days=30` 的"近 1 月"里**每天混着 3 个指数** ✗
        #     ⇒ 曲线 / 均值 / 最高 / 最低**全部不可信** ✗（而界面上毫无异常提示 ✗）。
        #   ⇒ 修法 ✓：**显式指定指数** ✓，且默认与大盘闸门/仓位上限**同一指数** ✗✓
        #     （`resolve_index_adx_code()` ✓ = `index_adx_code` 配置 > `regime_router.yaml` ✓）
        #     ⇒ "卡片看到的" 与 "回测按它判档的" **必然是同一个指数** ✓✓。
        #   ⚠️ 允许 `?code=` 显式覆盖 ✓（供页面/排查看别的指数 ✓）。
        from trading.index_adx_filter import resolve_index_adx_code
        code = (request.args.get('code') or '').strip() or resolve_index_adx_code()
        result = MarketIndexADXDAO().get_trend(days, code)
        result['index_code'] = code                    # ★ 回传实际指数 ✓ 供前端标注 ✓
        return jsonify({'success': True, 'data': clean_data_for_json(result)})
    except Exception as e:
        logger.error(f"获取市场指数ADX趋势失败: {e}")
        return jsonify({'success': False, 'error': str(e)})


@app.route('/api/market-temperature/trend', methods=['GET'])
def get_market_temperature_trend():
    """
    获取市场温度趋势
    
    请求参数：
        days: 天数，默认5天
    
    返回：
        趋势数据，包含：
        - trend: 温度趋势列表
        - avg_temperature: 平均温度
        - max_temperature: 最高温度
        - min_temperature: 最低温度
        - latest_status: 最新状态
        - latest_temperature: 最新温度
        - latest_trade_date: 最新交易日
    """
    try:
        days = int(request.args.get('days', 5))
        
        from trading.market_temperature_dao import MarketTemperatureDAO
        dao = MarketTemperatureDAO()
        result = dao.get_trend(days)
        
        return jsonify({
            'success': True,
            'data': clean_data_for_json(result)
        })
    except Exception as e:
        logger.error(f"获取温度趋势失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


@app.route('/api/market-temperature/position-ratio', methods=['GET'])
def get_market_temperature_position_ratio():
    """
    获取指定日期的仓位系数
    
    请求参数：
        trade_date: 交易日期（YYYYMMDD格式），可选，默认为今日
    
    返回：
        仓位系数数据
    """
    try:
        trade_date = request.args.get('trade_date')
        
        # 如果未指定日期，使用今日
        if not trade_date:
            from datetime import date
            trade_date = date.today().strftime('%Y%m%d')
        
        # 获取温度数据（只返回已有数据，不会自动生成）
        from utils.market_temperature import MarketTemperature, DataNotAvailableError
        mt = MarketTemperature()
        result = mt.calculate(trade_date, use_cache=True)
        
        return jsonify({
            'success': True,
            'data': clean_data_for_json({
                'trade_date': result.get('trade_date'),
                'position_ratio': result.get('position_ratio'),
                'temperature': result.get('temperature'),
                'status': result.get('status'),
                'action': result.get('action')
            })
        })
    except DataNotAvailableError as e:
        logger.info(f"仓位系数数据不可用: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e),
            'error_type': 'data_not_available'
        })
    except Exception as e:
        logger.error(f"获取仓位系数失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


@app.route('/api/money-flow/select', methods=['POST'])
def money_flow_select():
    """
    持续资金流入选股
    
    请求参数（JSON）：
        days: 连续天数，默认10
        min_net_amount: 最小日均净流入(万元)，默认0
        end_date: 结束日期（YYYYMMDD），默认今日
    
    返回：
        选股结果列表
    """
    try:
        data = request.json or {}
        days = data.get('days', 10)
        min_net_amount = data.get('min_net_amount', 0)
        end_date = data.get('end_date')
        
        logger.info(f"执行资金流向选股: days={days}, min_net_amount={min_net_amount}, end_date={end_date}")
        
        from trading.money_flow_dao import MoneyFlowDAO
        dao = MoneyFlowDAO()
        results = dao.select_continuous_inflow_stocks(
            end_date=end_date,
            days=days,
            min_net_amount=min_net_amount
        )
        
        return jsonify({
            'success': True,
            'data': results,
            'total': len(results),
            'params': {
                'days': days,
                'min_net_amount': min_net_amount
            }
        })
        
    except Exception as e:
        logger.error(f"资金流向选股失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


@app.route('/api/backtest/constraints', methods=['GET'])
def get_backtest_constraints():
    """
    获取回测期间的温度约束预览
    
    请求参数：
        start_date: 回测开始日期（YYYYMMDD格式）
        end_date: 回测结束日期（YYYYMMDD格式）
        mode: 约束模式，count/position/both，默认both
    
    返回：
        批量约束结果，包含每日约束详情和汇总统计
    """
    try:
        start_date = request.args.get('start_date')
        end_date = request.args.get('end_date')
        mode = request.args.get('mode', 'both')
        
        if not start_date or not end_date:
            return jsonify({
                'success': False,
                'message': '缺少start_date或end_date参数'
            })
        
        from trading.backtest_temp_constraint import BacktestTempConstraint
        constraint = BacktestTempConstraint()
        
        # 生成日期范围内的交易日列表
        trade_dates = _generate_trade_dates(start_date, end_date)
        
        result = constraint.get_batch_constraints(trade_dates, mode)
        
        return jsonify({
            'success': True,
            'data': clean_data_for_json(result)
        })
    except Exception as e:
        logger.error(f"获取回测约束失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


@app.route('/api/backtest/constraint', methods=['GET'])
def get_backtest_constraint():
    """
    获取单日回测温度约束
    
    请求参数：
        trade_date: 交易日期（YYYYMMDD格式）
        mode: 约束模式，count/position/both，默认both
    
    返回：
        单日约束详情
    """
    try:
        trade_date = request.args.get('trade_date')
        mode = request.args.get('mode', 'both')
        
        if not trade_date:
            return jsonify({
                'success': False,
                'message': '缺少trade_date参数'
            })
        
        from trading.market_temperature_dao import MarketTemperatureDAO
        from trading.backtest_temp_constraint import BacktestTempConstraint
        
        dao = MarketTemperatureDAO()
        temp_data = dao.query_by_date(trade_date)
        
        if not temp_data:
            return jsonify({
                'success': False,
                'message': f'未找到日期{trade_date}的温度数据'
            })
        
        constraint = BacktestTempConstraint(dao)
        result = constraint.get_constraint(temp_data['temperature'], mode)
        result['trade_date'] = trade_date
        result['temperature'] = temp_data['temperature']
        result['status'] = temp_data['status']
        
        return jsonify({
            'success': True,
            'data': clean_data_for_json(result)
        })
    except Exception as e:
        logger.error(f"获取单日约束失败: {str(e)}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


def _generate_trade_dates(start_date: str, end_date: str) -> list:
    """
    生成日期范围内的交易日列表（工作日）
    
    Args:
        start_date: 开始日期（YYYYMMDD）
        end_date: 结束日期（YYYYMMDD）
    
    Returns:
        交易日列表
    """
    from datetime import datetime, timedelta, timedelta
    
    start = dt.strptime(start_date, '%Y%m%d')
    end = dt.strptime(end_date, '%Y%m%d')
    
    dates = []
    current = start
    
    while current <= end:
        # 只包含周一到周五
        if current.weekday() < 5:
            dates.append(current.strftime('%Y%m%d'))
        current += timedelta(days=1)
    
    return dates


# ==================== 策略运行相关路由 ====================

# 策略运行器延迟初始化（按需加载）
strategy_runner = None

# 策略运行锁（防止并发执行）
import threading
_strategy_run_lock = threading.Lock()

def get_strategy_runner(auto_init=False):
    """获取策略运行器实例（延迟初始化）
    
    Args:
        auto_init: 是否自动初始化，默认False（禁止自动初始化）
    
    Returns:
        策略运行器实例，如果未初始化且auto_init=False则返回None
    """
    global strategy_runner
    if strategy_runner is None and auto_init:
        try:
            from trading.strategy_runner import StrategyRunner
            logger.info("开始初始化策略运行器...")
            strategy_runner = StrategyRunner()
            # 初始化当日数据（只在此处执行一次，后续 API 不再重复调用）
            strategy_runner.initialize_daily_data()
            logger.info("策略运行器初始化成功")
        except Exception as e:
            logger.error(f"策略运行器初始化失败: {str(e)}")
            import traceback
            logger.error(f"初始化错误堆栈: {traceback.format_exc()}")
            strategy_runner = None
    return strategy_runner




@app.route('/api/strategy/run-batch', methods=['POST'])
def run_strategy_batch():
    """
    批量运行策略（所有策略执行完成后统一保存文件）
    
    参数：
        tasks: 任务列表，每个任务包含：
            - selection_strategy: 选股策略名称
            - timing_strategy: 择时策略名称
    
    返回：
        {"status": "success", "message": "批量策略运行完成", "results": [...]}
    """
    try:
        # 不自动初始化策略运行器，需要手动调用初始化接口
        runner = get_strategy_runner(auto_init=False)
        if not runner:
            return jsonify({"status": "failed", "message": "策略运行器未初始化，请先调用初始化接口"})
        
        data = request.json or {}
        tasks = data.get('tasks', [])
        
        if not tasks:
            return jsonify({"status": "failed", "message": "没有任务需要执行"})
        
        logger.info(f"批量执行 {len(tasks)} 个策略任务")
        
        # 获取配置参数
        config = data.get('config', {})
        if not config:
            backtest_config = runner._get_backtest_config()
            if backtest_config:
                config = backtest_config
        
        # 海龟类策略（海龟/低位海龟/海龟plus）参数注入：按策略名写入 config['timing_params']，
        #   与 /backtest/run、自适应回测、实盘运行器同一口径（统一由
        #   trading.timing_strategies.build_turtle_family_params 合并）。
        #   2026-09-16 修复：原实现只认 'turtle' 且写顶层键 → 海龟plus 回退默认预设(10/5/10)，
        #   与 config/strategy_params.yaml（12/6/12）不一致，回测结果无法代表配置口径。
        # 【2026-09-23 合并】海龟类参数统一走**唯一读取入口** ✓（yaml 只保留一个配置块）
        from trading.timing_strategies import (
            TURTLE_FAMILY_STRATEGIES, load_turtle_family_params)
        _timing_names = {str(t.get('timing_strategy') or '') for t in tasks}
        _turtle_tasks = [n for n in TURTLE_FAMILY_STRATEGIES if n in _timing_names]
        if _turtle_tasks:
            try:
                from utils.strategy_config_manager import StrategyConfigManager
                config_manager = StrategyConfigManager()
                _timing_params = dict(config.get('timing_params') or {})
                for _name in _turtle_tasks:
                    _params = load_turtle_family_params(_name, config_manager)
                    # 调用方显式传入的同名键优先（不覆盖）
                    _timing_params[_name] = {**_params, **(_timing_params.get(_name) or {})}
                config['timing_params'] = _timing_params
                # 单一海龟类策略时同时写顶层键（运行器/引擎优先读顶层配置）
                if len(_turtle_tasks) == 1:
                    config.update({k: v for k, v in
                                   _timing_params[_turtle_tasks[0]].items() if v is not None})
            except Exception as e:
                logger.warning(f"读取海龟类策略配置失败，忽略注入（沿用调用方参数）: {str(e)}")
        
        # 执行批量任务（内部已通过 _save_batch_task_config 保存 task_history）
        results = runner.run_strategies_batch(tasks, config)
        
        return jsonify(results)
    except Exception as e:
        logger.error(f"批量运行策略失败: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        return jsonify({"status": "failed", "message": str(e)})


@app.route('/api/strategy/initialize', methods=['POST'])
def initialize_strategy_runner():
    """
    手动初始化策略运行器
    
    返回：
        {"success": true, "message": "策略运行器初始化成功"}
    """
    try:
        global strategy_runner
        if strategy_runner is not None:
            return jsonify({"success": True, "message": "策略运行器已经初始化"})
        
        from trading.strategy_runner import StrategyRunner
        logger.info("手动初始化策略运行器...")
        strategy_runner = StrategyRunner()
        # 初始化当日数据
        strategy_runner.initialize_daily_data()
        logger.info("策略运行器初始化成功")
        
        return jsonify({"success": True, "message": "策略运行器初始化成功"})
    except Exception as e:
        logger.error(f"策略运行器初始化失败: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        return jsonify({"success": False, "message": f"策略运行器初始化失败: {str(e)}"})


@app.route('/api/strategy/status')
def get_strategy_status():
    """
    获取策略运行状态
    
    返回：
        {"success": true, "data": {"date": "2026-04-24", "status": "completed", "strategy": "海龟策略"}}
    """
    try:
        # 不自动初始化策略运行器，只在有需要时才初始化
        runner = get_strategy_runner(auto_init=False)
        if not runner:
            return jsonify({"success": True, "data": {"date": "", "status": "not_initialized", "strategy": "",
                                                     "running": False, "selected_stocks": 0, "today_trades": 0, "last_run": "从未"}})
        
        # 获取当前工作日期
        working_date = runner.get_working_date()
        
        # 检查是否已处理
        processed = runner.check_if_processed(working_date)
        
        # 检查是否正在运行（通过检查锁状态）
        running = False
        if _strategy_run_lock.locked():
            running = True
        
        # 获取今日选股数量（从股票池文件获取）
        selected_stocks = 0
        pool_file = runner.running_dir / "buy_candidate_pool.json"
        if pool_file.exists():
            try:
                with open(pool_file, 'r', encoding='utf-8') as f:
                    pool_data = json.load(f)
                    # 【2026-09-18】统计口径同样剔除非股票品种（标准券/质押券）
                    from trading.strategy_runner import filter_non_stock_pool
                    selected_stocks = len(filter_non_stock_pool(
                        pool_data.get('pool', []), where='选股数量统计'))
            except Exception as e:
                logger.warning(f"读取股票池文件失败: {str(e)}")
        
        # 获取今日交易笔数（从交易记录文件获取）
        today_trades = 0
        trades_file = runner.running_dir / f"trades_{working_date}.json"
        if trades_file.exists():
            try:
                with open(trades_file, 'r', encoding='utf-8') as f:
                    trades_data = json.load(f)
                    today_trades = len(trades_data)
            except Exception as e:
                logger.warning(f"读取交易记录文件失败: {str(e)}")
        
        # 获取最后运行时间（从任务历史获取）
        last_run = "从未"
        task_history = runner.get_task_history(limit=1)
        if task_history:
            last_run = task_history[0].get('timestamp', '从未')
        
        # 构建状态数据
        status_data = {
            "date": working_date,
            "status": "completed" if processed else "pending",
            "strategy": "",
            "running": running,
            "selected_stocks": selected_stocks,
            "today_trades": today_trades,
            "last_run": last_run
        }
        
        return jsonify({"success": True, "data": status_data})
    except Exception as e:
        logger.error(f"获取策略运行状态失败: {str(e)}")
        return jsonify({"success": False, "error": str(e)})


def _derive_available_cash(total_asset, market_value, fund_available_cash=0.0):
    """按统一口径计算可用资金：总资产 − 证券市值（含 ETF）

    与策略口径统一（portfolio['cash']，见 ptrade_feedback.build_portfolio）：
    可用资金 = 总资产 − 股票市值 − ETF市值。

    为什么不用 Fund 文件的「可用资金」列：该列在清算前会扣除未成交委托冻结资金，
    低于真实可用余额 —— 2026-09-15 实盘例：Fund 列=27,425.82，真实可用=141,472.44
    （= 总资产 338,087.44 − 证券市值 196,615）；若用于展示，会与策略/日志口径不一致。
    数据异常（总资产 < 证券市值 → 反算为负）时回退 Fund 列并告警。

    Args:
        total_asset: PTrade Fund「总资产」
        market_value: PTrade Fund「证券市值」（含 ETF）
        fund_available_cash: Fund「可用资金」列（仅异常回退时使用）

    Returns:
        float：可用资金（2 位小数）
    """
    try:
        cash = round(float(total_asset or 0) - float(market_value or 0), 2)
    except (TypeError, ValueError):
        return 0.0
    if cash < 0:
        logger.warning(
            f"【资金口径】反算可用资金为负({cash})，总资产={total_asset}，"
            f"证券市值={market_value}，回退 Fund 可用资金列")
        return round(float(fund_available_cash or 0), 2)
    return cash


def _get_ptrade_fund_data(runner, working_date: str):
    """从 PTrade 反馈（Fund 文件）读取总资产，并按统一口径反算可用资金

    总资产取 Fund「总资产」列（权威值，含 ETF 市值）；
    可用资金 = 总资产 − 证券市值（与策略口径 portfolio['cash'] 统一，
    见 _derive_available_cash 的说明：Fund「可用资金」列清算前会扣除冻结资金、偏低）。
    读取失败（如反馈文件缺失或解析异常）时返回 None，由调用方回退自算。

    Args:
        runner: 策略运行器（提供 main_config 以定位 feedback_dir）
        working_date: 工作日期 YYYY-MM-DD

    Returns:
        dict {'available_cash': float, 'total_asset': float} 或 None
    """
    try:
        # 延迟导入避免模块加载时的循环依赖
        from trading.ptrade.ptrade_feedback import PTradeFeedbackHandler
        # feedback_dir 由 main_config.ptrade.feedback_dir 指定（如 D:/ptrade/input，绝对路径直接使用）
        main_config = getattr(runner, 'main_config', None)
        handler = PTradeFeedbackHandler(
            project_root=str(project_root), config=main_config)
        # 工作日期 YYYY-MM-DD → 反馈日期 YYYYMMDD
        feedback_date = working_date.replace('-', '')
        # ★★【2026-12-10 用户口径 ✓】兼容 PTrade **盘后命名** ✗→✓（当日 ⇒ 下一交易日 ✓）
        #   用户原话：“ptrade 在某个时间之前导出文件命名是当日，但过了某个时间是下一个交易日。”
        #   ⇒ 实盘症状（2026-12-10）：17:15 导出的是 `Fund_20261211.csv` ✗，
        #     而本处按 `working_date=20261210` 精确拼名 ⇒ “Fund 文件不存在”✗ ⇒
        #     面板资金/持仓全 0、资金日期 N/A ✗。
        actual_date = handler.resolve_feedback_date(feedback_date)
        if not actual_date:
            logger.error(
                f'读取 PTrade 资金数据失败：目录中无归属 {feedback_date} 的完整 Fund+Hold 文件 '
                f'（已按文件名 + mtime 归属日期查找 ✓）⇒ 回退自算 ✓')
            return None
        if actual_date != feedback_date:
            logger.info(f'资金采用 PTrade 反馈值：当日 {feedback_date} 缺失 ⇒ '
                        f'改用下一交易日文件 {actual_date} ✓')
        fund = handler.read_fund(actual_date)
        total_asset = fund.get('total_asset')
        if total_asset:
            available_cash = _derive_available_cash(
                total_asset, fund.get('market_value'), fund.get('available_cash'))
            logger.info(
                f"资金采用 PTrade 反馈值: 可用资金={available_cash}"
                f"(=总资产{total_asset}-证券市值{fund.get('market_value')}), "
                f"总资产={total_asset}, Fund列可用资金={fund.get('available_cash')} "
                f"(日期 {actual_date})")
            return {
                'available_cash': float(available_cash),
                'total_asset': float(total_asset),
                'feedback_date': actual_date,
            }
    except Exception as e:
        # 反馈文件缺失或解析失败时回退自算，不影响接口可用性
        logger.warning(f"读取 PTrade 资金数据失败，将回退自算: {e}")
    return None


def _get_ptrade_total_asset(runner, working_date: str):
    """兼容旧接口：从 PTrade 反馈读取总资产（内部调用 _get_ptrade_fund_data）"""
    fund_data = _get_ptrade_fund_data(runner, working_date)
    return fund_data.get('total_asset') if fund_data else None


def _get_ptrade_snapshot_from_runner(runner, feedback_date: str):
    """方案B：复用初始化同步（sync_portfolio_from_ptrade）落在 runner 内存的权威结果

    页面加载 `GET /api/portfolio` 时在同一请求内会经历两步：
      ① get_strategy_runner(auto_init=True) 触发初始化同步：解析 Fund+Hold 并写盘；
      ② 展示分支 _get_portfolio_auto 又新建 handler 直读 Fund+Hold。
    于是出现「进页面就解析两次」；策略跑完后前端刷新持仓还会再解析一次。

    复用条件（任一不满足即返回 None，由调用方回退直读文件）：
      - runner 已同步的 feedback_date 与本次一致（同一天）
      - runner.portfolio 非空、内存总资产有效
      - 反馈文件 mtime 与同步时一致（未被 PTrade 重新导出 → 快照仍新鲜）

    Args:
        runner: 策略运行器
        feedback_date: 反馈日期 YYYYMMDD

    Returns:
        (holdings, available_cash, total_assets) 或 None（表示应直读文件）；
        其中 available_cash 与策略口径一致（总资产 − 股票市值 − ETF市值），
        不使用 Fund「可用资金」列（该列清算前会扣除未成交委托冻结资金、偏低）
    """
    if (getattr(runner, '_ptrade_synced_feedback_date', '') or '') != feedback_date:
        return None
    positions = getattr(runner, 'portfolio', None) or {}
    if not positions:
        return None
    total_assets = getattr(runner, 'current_total_asset', None)
    if not total_assets:
        return None

    # 反馈文件被重新导出（mtime 变化）→ 内存快照已过期，回退直读文件
    from trading.ptrade.ptrade_feedback import feedback_files_stamp
    recorded_stamp = getattr(runner, '_ptrade_feedback_stamp', None)
    # ★【2026-12-10 ✓】指纹要用**实际文件名日期**：盘后提前导出时文件名是次日（如 20261211），
    #   若用工作日的 20261210 算指纹 ⇒ 文件不存在 ⇒ 指纹为 None ⇒ **新鲜度检测失效** ✗
    actual_date = (getattr(runner, '_ptrade_actual_feedback_date', '') or feedback_date)
    current_stamp = feedback_files_stamp(
        getattr(runner, '_ptrade_feedback_dir', None), actual_date)
    if recorded_stamp and current_stamp and recorded_stamp != current_stamp:
        logger.info("【前端-持仓】PTrade 反馈文件已更新，改直读文件（不复用内存快照）")
        return None

    holdings = []
    for code, pos in positions.items():
        if not isinstance(pos, dict):
            continue
        quantity = pos.get('quantity', 0) or 0
        if quantity <= 0:
            continue
        holdings.append({
            'stock_code': pos.get('stock_code') or code,
            'stock_name': pos.get('stock_name', ''),
            'quantity': quantity,
            'buy_price': pos.get('buy_price', 0) or 0,
            'current_price': pos.get('current_price', 0) or 0,
            'profit_loss': pos.get('profit_loss', 0) or 0,
        })

    # 可用资金口径与策略统一（= 总资产 − 股票市值 − ETF市值，即同步时刻的 portfolio['cash']）：
    # 取同步时冻结的快照值，缺失时退化为 runner 当前资金
    available_cash = getattr(runner, 'current_ptrade_available_cash', None)
    if available_cash is None:
        available_cash = getattr(runner, 'current_total_capital', 0) or 0
    try:
        available_cash = round(float(available_cash), 2)
        total_assets = round(float(total_assets), 2)
    except (TypeError, ValueError):
        return None
    logger.info(
        f"【前端-持仓】复用 PTrade 同步结果（跳过反馈文件重复解析）: "
        f"持仓={len(holdings)} 条, 可用资金={available_cash}, "
        f"总资产={total_assets} (日期 {feedback_date})")
    return holdings, available_cash, total_assets


def _get_portfolio_auto(runner, working_date: str):
    """自动模式下读取 PTrade 资金和持仓（展示以 PTrade 为准）

    按需求处理流程：
    1. 工作日由 get_working_date 确定（收盘后为当日，否则前一交易日）
    2. 资金/持仓来源：优先复用初始化同步的内存快照（方案B，避免同一请求内重复解析
       Fund/Hold）；未同步或反馈文件已更新时，回退直读 PTrade 反馈文件
    3. 展示信息以 PTrade 为准，不依赖 portfolio_*.json 缓存文件

    Args:
        runner: 策略运行器（提供 main_config 与 db_manager）
        working_date: 工作日期 YYYY-MM-DD

    Returns:
        Flask jsonify 响应
    """
    from trading.ptrade.ptrade_feedback import PTradeFeedbackHandler
    main_config = getattr(runner, 'main_config', None)
    feedback_date = working_date.replace('-', '')
    initial_capital = getattr(runner, 'initial_capital', 300000)

    # 1. 资金与持仓：优先复用初始化同步的内存权威结果（方案B，避免重复解析）
    snapshot = _get_ptrade_snapshot_from_runner(runner, feedback_date)
    # 实际读取的反馈文件日期 ✓（盘后导出时 = 下一交易日 ✓；优先复用快照时 = 当日键 ✓）
    actual_feedback_date = feedback_date
    if snapshot:
        holdings, available_cash, total_assets = snapshot
    else:
        handler = PTradeFeedbackHandler(project_root=str(project_root), config=main_config)
        # ★【2026-12-10 用户口径 ✓】当日缺失 ⇒ 回退到下一交易日（窗口 7 天 ✓，见
        #   `PTradeFeedbackHandler.resolve_feedback_date` ✓）；仍找不到 ⇒ 按当日读 ⇒ 抛错回退自算 ✗
        actual_feedback_date = handler.resolve_feedback_date(feedback_date) or feedback_date
        if actual_feedback_date != feedback_date:
            logger.info(f'【前端-持仓】当日 {feedback_date} 无同名文件 ⇒ 命中盘后提前导出的 '
                        f'{actual_feedback_date}（mtime 落在当日 ⇒ 归属当日 ✓）')
        # 1.1 资金（Fund 文件）：总资产取 PTrade 权威值；可用资金按统一口径反算
        #     （= 总资产 − 证券市值(含 ETF)，与策略口径 portfolio['cash'] 一致；
        #      不使用 Fund「可用资金」列：该列清算前会扣除未成交委托冻结资金、偏低）
        fund = handler.read_fund(actual_feedback_date)
        total_assets = round(fund.get('total_asset', 0.0), 2)
        available_cash = _derive_available_cash(
            total_assets, fund.get('market_value'), fund.get('available_cash'))
        # 1.2 持仓（Hold 文件，已过滤 ETF）：数量/成本/市值/盈亏均取 PTrade 值
        holdings = handler.read_holdings(actual_feedback_date)

    if not total_assets:
        logger.error(
            f"【前端-持仓】自动模式下 PTrade 总资产为 0，反馈文件可能异常 "
            f"(日期 {actual_feedback_date})")
        return jsonify({
            "success": False,
            "error": "PTrade反馈数据未就绪，无法计算总资产",
            "data": {
                "positions": [],
                "available_cash": 0,
                "total_assets": 0,
                "total_profit_percent": 0,
                "initial_capital": initial_capital,
                "run_mode": "auto",
                "ptrade_enabled": True,
                "message": "请等待PTrade反馈文件生成后刷新页面"
            }
        })

    # 3. 构建持仓展示列表
    positions_list = []
    total_value = 0  # 用最新价计算的持仓总市值
    for h in holdings:
        stock_code = h['stock_code']
        stock_name = h.get('stock_name', '')
        quantity = h.get('quantity', 0)
        cost_price = round(h.get('buy_price', 0), 2)
        # 最新价：优先数据库 working_date 收盘价，缺失时保留 PTrade 反算价
        current_price = h.get('current_price', 0)
        ptrade_profit_loss = h.get('profit_loss', 0)
        try:
            df_price = runner.db_manager.read_stock(stock_code)
            if df_price is not None and not df_price.empty:
                price_row = df_price[df_price['date'] == working_date]
                if not price_row.empty:
                    current_price = float(price_row['close'].values[0])
                else:
                    current_price = float(df_price['close'].values[-1])
        except Exception as e:
            logger.debug(f"获取股票 {stock_code} 价格失败: {e}")
        # 盈亏：优先 PTrade 盈亏金额，缺失时用最新价重算
        profit_loss = round(ptrade_profit_loss if ptrade_profit_loss else (current_price - cost_price) * quantity, 2)
        profit_loss_percent = round(((current_price - cost_price) / cost_price * 100 if cost_price > 0 else 0), 2)
        total_value += quantity * current_price
        positions_list.append({
            'id': stock_code,
            'stock_code': stock_code,
            'stock_name': stock_name,
            'quantity': quantity,
            'cost_price': cost_price,
            'current_price': current_price,
            'stop_loss_price': round(cost_price * 0.95, 2),
            'take_profit_price': round(cost_price * 1.15, 2),
            'profit_loss': profit_loss,
            'profit_loss_percent': profit_loss_percent,
            'hold_days': 0,
        })

    positions_count = len(positions_list)
    total_profit_percent = round(((total_assets - initial_capital) / initial_capital) * 100, 2)

    logger.info(
        f"【前端-持仓】自动模式以 PTrade 为准: 可用资金={available_cash}, "
        f"总资产={total_assets}, 持仓数={positions_count} (日期 {working_date})")
    return jsonify({
        "success": True,
        "data": {
            "positions": positions_list,
            "positions_count": positions_count,
            "available_cash": available_cash,
            "total_assets": total_assets,
            "total_profit_percent": total_profit_percent,
            "initial_cash": initial_capital,
            "date": working_date,
            "run_mode": "auto",
            "ptrade_enabled": True,
            "data_source": "ptrade",
            "portfolio_date": f"{actual_feedback_date[:4]}-{actual_feedback_date[4:6]}-{actual_feedback_date[6:8]}"
            if len(str(actual_feedback_date)) == 8 else actual_feedback_date,
        }
    })


_TRADING_DAYS_CACHE = {'dates': None, 'fetched_at': 0.0}


def _get_trading_days_cached():
    """近 400 天的**真实交易日**列表（`stock_kline` 去重日期 ✓）· 进程内缓存 10 分钟 ✓

    用途：`/api/portfolio` 的"持有天"需**精确到交易日** ✗
    （按工作日近似会把法定节假日算进去 ✗）
    """
    import time as _time
    from datetime import date as _date, timedelta as _tdelta

    now_ts = _time.time()
    if (_TRADING_DAYS_CACHE['dates'] is not None
            and (now_ts - _TRADING_DAYS_CACHE['fetched_at']) < 600):
        return _TRADING_DAYS_CACHE['dates']
    dates = []
    try:
        from utils.global_db import get_global_db
        _start = (_date.today() - _tdelta(days=400)).strftime('%Y-%m-%d')
        rows = get_global_db().query(
            'SELECT DISTINCT date FROM stock_kline WHERE date >= ? ORDER BY date', (_start,))
        dates = sorted({str(r['date'])[:10] for r in rows if r and r.get('date')})
    except Exception as _e:
        logger.warning(f"读取交易日历失败（持有天将回退为工作日口径）: {_e}")
    _TRADING_DAYS_CACHE['dates'] = dates
    _TRADING_DAYS_CACHE['fetched_at'] = now_ts
    return dates


@app.route('/api/portfolio')
def get_portfolio():
    """
    获取持仓信息
    
    返回：
        {"success": true, "data": {"positions": {...}, "initial_cash": 300000}}
    """
    try:
        # 使用单例模式获取策略运行器（首次调用自动初始化所有数据）
        runner = get_strategy_runner(auto_init=True)
        if not runner:
            return jsonify({"success": True, "data": {"positions": {}, "cash": 300000, "total_asset": 300000, "initial_capital": 300000, "run_mode": "manual", "ptrade_enabled": False}})
        
        # 获取当前工作日期和运行模式
        working_date = runner.get_working_date()
        run_mode = getattr(runner, 'run_mode', 'manual')
        
        # 自动模式：展示信息以 PTrade 反馈为准，直接读取 Fund/Hold 文件
        if run_mode == 'auto':
            return _get_portfolio_auto(runner, working_date)
        
        # ===== 以下为手动模式原有逻辑（读本地 portfolio 文件） =====
        # 查找工作日的 portfolio 文件
        portfolio_path, found_date, _ = runner.find_latest_portfolio_file(working_date)

        # 自动模式数据来源判定：
        # - found_date == working_date：当日 portfolio，data_source="current"
        # - found_date != working_date：回退到最近交易日的有效 portfolio（如周末/节假日后
        #   访问，working_date 取前一交易日但该日文件未生成），data_source="history"
        # - portfolio_path is None：30 天内无任何 portfolio，确属 PTrade 同步失败，提示未就绪
        data_source = "current" if found_date == working_date else "history"
        if data_source == "history":
            logger.warning(
                f"【前端-持仓】未找到 {working_date} 的 portfolio 文件，回退到最近交易日 {found_date} 的历史数据"
                f"（盘前/盘中/非交易日按前一交易日处理，盘后按当日处理）")

        if portfolio_path is None:
            portfolio_path = str(runner.running_dir / f"portfolio_{working_date}.json")
        
        # 自动模式下，portfolio 文件通常由 initialize_daily_data 的 PTrade 同步写入当日文件；
        # 但若当前为周末/节假日（working_date 为前一交易日）而该日文件缺失，find_latest_portfolio_file
        # 已回退到更早的有效文件（portfolio_path 非空），应正常加载并标注 history。
        # 仅当 30 天内完全无任何 portfolio（portfolio_path 仍为 None）时，才视为 PTrade 同步失败。
        if portfolio_path is None or not os.path.exists(portfolio_path):
            logger.error(
                f"【前端-持仓】自动模式下 {working_date} 的 portfolio 文件不存在，PTrade 同步可能失败")
            return jsonify({
                "success": False,
                "error": "PTrade反馈数据未就绪，无法获取持仓信息",
                "data": {
                    "positions": {},
                    "cash": 0,
                    "total_asset": 0,
                    "initial_capital": getattr(runner, 'initial_capital', 300000),
                    "run_mode": "auto",
                    "ptrade_enabled": True,
                    "data_source": "unavailable",
                    "message": "请等待PTrade反馈文件生成后刷新页面"
                }
            })
        
        # 先读取文件数据，获取资金和持仓
        file_data = {}
        if portfolio_path and os.path.exists(portfolio_path):
            try:
                with open(portfolio_path, 'r', encoding='utf-8') as f:
                    file_data = json.load(f)
            except Exception as e:
                logger.warning(f"读取持仓文件失败: {str(e)}")
        
        logger.debug(f"【前端-持仓】使用 portfolio 文件: {portfolio_path} (工作日期: {working_date})")
        # 再调用 _load_portfolio 恢复策略运行器中的资金和持仓
        portfolio_result = runner._load_portfolio(portfolio_path)
        positions = portfolio_result.get('positions', {})
        
        # 更新内存中的持仓，确保执行信号时可以找到
        runner.portfolio = positions
        
        # 计算统计信息
        positions_count = len(positions) if positions else 0
        
        # 先从文件中获取资金，如果没有就用默认
        available_cash = file_data.get('cash', 300000)
        initial_capital = file_data.get('initial_capital', 300000)
        
        # 转换为列表格式（同时更新价格和计算总资产）
        positions_list = []
        total_value = 0  # 用新价格计算的持仓总市值

        # ETF代码前缀过滤规则（与 ptrade_feedback.ETF_CODE_PREFIXES 保持一致）
        # 沪市ETF: 51xxxx, 50xxxx, 52xxxx, 56xxxx, 588xxx / 深市ETF: 15xxxx, 16xxxx
        _ETF_PREFIXES = ('51', '50', '52', '56', '588', '15', '16')

        if positions and isinstance(positions, dict):
            for stock_code, pos in positions.items():
                if isinstance(pos, dict):
                    # 过滤ETF：只取纯数字部分判断前缀
                    code_numeric = stock_code.rstrip('.SH').rstrip('.SZ')
                    if code_numeric.startswith(_ETF_PREFIXES):
                        logger.debug(f"【前端-持仓】过滤ETF: {stock_code}")
                        continue
                    # 获取成本价（优先buy_price，兼容cost_price）
                    cost_price = round(pos.get('buy_price', pos.get('cost_price', 0)), 2)
                    
                    # 获取最新价格（从数据库获取working_date的收盘价）
                    current_price = pos.get('current_price', 0)
                    try:
                        df_price = runner.db_manager.read_stock(stock_code)
                        if df_price is not None and not df_price.empty:
                            # 查找working_date对应的行
                            price_row = df_price[df_price['date'] == working_date]
                            if not price_row.empty:
                                current_price = float(price_row['close'].values[0])
                            else:
                                # 如果没有working_date的数据，取最后一行
                                current_price = float(df_price['close'].values[-1])
                    except Exception as e:
                        logger.debug(f"获取股票 {stock_code} 价格失败: {e}")
                    
                    quantity = pos.get('quantity', 0)
                    
                    # 计算盈亏
                    profit_loss = (current_price - cost_price) * quantity
                    profit_loss_percent = ((current_price - cost_price) / cost_price * 100 if cost_price > 0 else 0)
                    
                    # 计算止损止盈价格（止损5%，止盈15%）
                    stop_loss_price = cost_price * 0.95
                    take_profit_price = cost_price * 1.15
                    
                    # 累加持仓市值（用新价格）
                    total_value += quantity * current_price
                    
                    # 【2026-09-21】持有天数修复 ✓
                    #   原实现：'hold_days': pos.get('hold_days', …0) ✗ —— 但持仓字典里
                    #   **根本没有 hold_days 字段** ✗ → 接口恒返回 0 ✗ → 前端"持有天"全 0 ✗
                    #   现：从建仓日算到当前日，统计**工作日**（周一~周五 ✓）近似交易日口径 ✓
                    #   （不引入新依赖 ✓；与"买入当日=0 天"的习惯一致 ✓）
                    _hold_days_out = 0
                    _buy_date_str = ''
                    try:
                        _hv = pos.get('hold_days') or pos.get('holding_days')
                        if _hv not in (None, ''):
                            _hold_days_out = max(0, int(float(_hv)))
                        if _hold_days_out <= 0:
                            _raw_buy = (pos.get('first_buy_date') or pos.get('buy_date')
                                        or pos.get('added_date') or pos.get('key_date') or '')
                            _d1 = ''.join(ch for ch in str(_raw_buy) if ch.isdigit())[:8]
                            _d2 = ''.join(ch for ch in str(working_date) if ch.isdigit())[:8]
                            if len(_d1) == 8 and len(_d2) == 8 and _d1 <= _d2:
                                _iso1 = '%s-%s-%s' % (_d1[:4], _d1[4:6], _d1[6:8])
                                _iso2 = '%s-%s-%s' % (_d2[:4], _d2[4:6], _d2[6:8])
                                _buy_date_str = _iso1
                                _tds = _get_trading_days_cached()
                                if _tds:
                                    # 【2026-09-21】**精确到交易日** ✓
                                    #   统计 (建仓日, 当前日] 内的交易日数量 ✓
                                    #   例：09-17 建仓 → 09-21（含 09-18）为 2 个交易日 ✓
                                    _hold_days_out = max(
                                        0, sum(1 for _td_date in _tds if _iso1 < _td_date <= _iso2))
                                else:
                                    # 兜底：交易日历取不到时，退回"工作日"近似 ✓
                                    from datetime import date as _date, timedelta as _td
                                    _cur = _date(int(_d1[:4]), int(_d1[4:6]), int(_d1[6:8]))
                                    _end = _date(int(_d2[:4]), int(_d2[4:6]), int(_d2[6:8]))
                                    _cnt = 0
                                    while _cur <= _end:
                                        if _cur.weekday() < 5:
                                            _cnt += 1
                                        _cur += _td(days=1)
                                    _hold_days_out = max(0, _cnt - 1)
                    except Exception as _he:
                        logger.debug(f"计算持有天数失败（忽略，返回0）{stock_code}: {_he}")

                    positions_list.append({
                        'id': pos.get('id', stock_code),
                        'stock_code': stock_code,
                        'stock_name': pos.get('stock_name', ''),
                        'quantity': quantity,
                        'cost_price': cost_price,
                        'current_price': current_price,
                        'stop_loss_price': stop_loss_price,
                        'take_profit_price': take_profit_price,
                        'profit_loss': pos.get('profit_loss', profit_loss),
                        'profit_loss_percent': pos.get('profit_loss_percent', profit_loss_percent),
                        'hold_days': _hold_days_out,
                        'buy_date': _buy_date_str          # 顺带回传建仓日 ✓（前端可自行核对 ✓）
                    })
        
        # 计算总资产和盈亏率
        # 运行模式决定总资产来源：自动模式才读 PTrade 反馈；手动模式维持原有自算逻辑
        run_mode = getattr(runner, 'run_mode', 'manual')
        if run_mode == 'auto':
            # 自动模式从 PTrade Fund 文件读取总资产，并按统一口径反算可用资金
            # （总资产 − 证券市值(含 ETF)），避免 portfolio 文件不是最新时两者不一致
            ptrade_fund = _get_ptrade_fund_data(runner, working_date)
            if ptrade_fund is not None:
                available_cash = ptrade_fund['available_cash']
                total_assets = ptrade_fund['total_asset']
            else:
                logger.error(
                    f"【前端-持仓】自动模式下未获取到 PTrade 资金数据，PTrade 同步可能失败，终止返回")
                return jsonify({
                    "success": False,
                    "error": "PTrade反馈数据未就绪，无法计算总资产",
                    "data": {
                        "positions": positions_list,
                        "available_cash": available_cash,
                        "total_assets": 0,
                        "total_profit_percent": 0,
                        "initial_capital": initial_capital,
                        "run_mode": "auto",
                        "ptrade_enabled": True,
                        "message": "请等待PTrade反馈文件生成后刷新页面"
                    }
                })
        else:
            # 手动模式维持原有逻辑：不读 PTrade 反馈，总资产用「可用资金 + 持仓市值」自算
            total_assets = available_cash + total_value
        total_profit_percent = ((total_assets - initial_capital) / initial_capital) * 100
        
        # 返回持仓信息和统计数据
        return jsonify({
            "success": True, 
            "data": {
                "positions": positions_list,
                "positions_count": positions_count,
                "available_cash": available_cash,
                "total_assets": total_assets,
                "total_profit_percent": total_profit_percent,
                "initial_cash": 300000,
                "date": working_date,
                "run_mode": run_mode,
                "data_source": data_source,
                "portfolio_date": found_date
            }
        })
    except Exception as e:
        logger.error(f"获取持仓信息失败: {str(e)}")
        return jsonify({"success": False, "error": str(e)})


@app.route('/api/portfolio/sell', methods=['POST'])
def sell_position():
    """
    卖出持仓中的股票（按现价执行）
    
    参数：
        stock_code: 股票代码
        
    返回：
        {"success": true, "data": {...}} 或 {"success": false, "error": "..."}
    """
    try:
        data = request.get_json()
        stock_code = data.get('stock_code')
        
        if not stock_code:
            return jsonify({"success": False, "error": "股票代码不能为空"})
        
        # 获取策略运行器
        runner = get_strategy_runner(auto_init=True)
        if not runner:
            return jsonify({"success": False, "error": "策略运行器未初始化"})
        
        # 自动模式下禁止手动卖出，以 PTrade 实际持仓为准
        run_mode = getattr(runner, 'run_mode', 'manual')
        if run_mode == 'auto':
            return jsonify({"success": False, "error": "自动模式下请通过 PTrade 操作，不可手动卖出"})
        
        # 获取当前工作日期
        working_date = runner.get_working_date()
        
        # 加载持仓
        portfolio_file = runner.running_dir / f"portfolio_{working_date}.json"
        if portfolio_file.exists():
            portfolio_result = runner._load_portfolio(str(portfolio_file))
            runner.portfolio = portfolio_result.get('positions', {})
        else:
            return jsonify({"success": False, "error": "持仓文件不存在"})
        
        # 检查是否持有该股票
        if stock_code not in runner.portfolio:
            return jsonify({"success": False, "error": f"未持有股票: {stock_code}"})
        
        position = runner.portfolio[stock_code]
        quantity = position.get('quantity', 0)
        
        if quantity <= 0:
            return jsonify({"success": False, "error": "持仓数量为0"})
        
        # 获取当前价格
        current_price = position.get('current_price', 0)
        try:
            df_price = runner.db_manager.read_stock(stock_code)
            if df_price is not None and not df_price.empty:
                price_row = df_price[df_price['date'] == working_date]
                if not price_row.empty:
                    current_price = float(price_row['close'].values[0])
                else:
                    current_price = float(df_price['close'].values[-1])
        except Exception as e:
            logger.debug(f"获取股票 {stock_code} 价格失败: {e}")
        
        if current_price <= 0:
            return jsonify({"success": False, "error": "无法获取当前价格"})
        
        # 创建卖出信号
        signal_id = f"manual_sell_{stock_code}_{working_date}"
        signal = {
            'id': signal_id,
            'date': working_date,
            'stock_code': stock_code,
            'stock_name': position.get('stock_name', ''),
            'signal_type': 'sell',
            'sell_type': 'manual',
            'quantity': quantity,
            'price': current_price,
            'amount': quantity * current_price,
            'profit_rate': position.get('profit_rate', 0),
            'reason': '手动卖出',
            'strategy_name': position.get('strategy_name', 'N/A'),
            'timing_strategy': 'manual',
            'executed': False,
            'executed_date': None
        }
        
        # 添加到信号列表
        runner.signals.append(signal)
        
        # 执行卖出
        result = runner.execute_signal(signal_id)
        
        if result.get('success'):
            # 保存持仓（_save_portfolio只需要传入持仓字典）
            runner._save_portfolio(runner.portfolio, str(portfolio_file))
            logger.info(f"手动卖出成功: {stock_code} x {quantity} @ ¥{current_price:.2f}")
        
        return jsonify(result)
        
    except Exception as e:
        logger.error(f"卖出持仓失败: {str(e)}")
        return jsonify({"success": False, "error": str(e)})


@app.route('/api/task/history')
def get_task_history():
    """
    获取任务历史记录
    
    参数：
        limit: 返回记录数量（默认10条）
    
    返回：
        {"success": true, "data": {"history": [...]}}
    """
    try:
        # 延迟初始化策略运行器
        runner = get_strategy_runner()
        if not runner:
            return jsonify({"success": True, "data": {"history": []}})
        
        limit = request.args.get('limit', 10, type=int)
        history = runner.get_task_history(limit)
        
        return jsonify({"success": True, "data": {"history": history}})
    except Exception as e:
        logger.error(f"获取任务历史失败: {str(e)}")
        return jsonify({"success": False, "error": str(e)})


@app.route('/api/task/last')
def get_last_task():
    """
    获取上次运行的任务配置
    
    返回：
        {"success": true, "data": {"strategies": [...], "initial_capital": 300000}}
    """
    try:
        # 延迟初始化策略运行器
        runner: StrategyRunner | None = get_strategy_runner()
        if not runner:
            # 没有策略运行器，返回空任务列表
            return jsonify({
                "success": True, 
                "data": {
                    "strategies": [],
                    "initial_capital": 300000,
                    "mode": 'realtime'
                }
            })
        
        last_task = runner.get_last_task()
        
        # 如果没有上次任务，返回空列表
        if not last_task:
            return jsonify({
                "success": True, 
                "data": {
                    "strategies": [],
                    "initial_capital": 300000,
                    "mode": 'realtime'
                }
            })
        
        return jsonify({"success": True, "data": last_task})
    except Exception as e:
        logger.error(f"获取上次任务失败: {str(e)}")
        return jsonify({"success": False, "error": str(e)})


@app.route('/api/task/save', methods=['POST'])
def save_task():
    """
    保存任务运行记录
    
    参数：
        strategies: 策略列表
        initial_capital: 初始资金
        mode: 运行模式
    
    返回：
        {"success": true, "message": "任务记录已保存"}
    """
    try:
        # 延迟初始化策略运行器
        runner = get_strategy_runner()
        if not runner:
            return jsonify({"success": False, "message": "策略运行器未初始化"})
        
        data = request.json or {}
        
        result = runner.save_task_record(data)
        
        if result.get('success'):
            return jsonify({"success": True, "message": "任务记录已保存"})
        else:
            return jsonify({"success": False, "error": result.get('error', '保存失败')})
    except Exception as e:
        logger.error(f"保存任务记录失败: {str(e)}")
        return jsonify({"success": False, "error": str(e)})


@app.route('/api/signals')
def get_signals():
    """
    获取信号列表
    
    返回：
        {"success": true, "data": {"signals": [...]}}
    """
    try:
        # 初始化策略运行器
        runner = get_strategy_runner(auto_init=True)
        if not runner:
            return jsonify({"success": True, "data": {"signals": []}})
        
        # 获取当前工作日期
        working_date = runner.get_working_date()
        
        # 加载信号历史
        signals_file = runner.running_dir / f"signals_{working_date}.json"
        signals = runner._load_signals(str(signals_file))
        
        # 更新内存中的信号，确保执行时可以找到
        runner.signals = signals
        
        # 转换策略名称为中文
        for signal in signals:
            if 'strategy_name' in signal:
                signal['strategy_name'] = get_chinese_name(signal['strategy_name'])
        
        # 获取当前运行模式，前端据此控制操作按钮显隐
        run_mode = getattr(runner, 'run_mode', 'manual')
        
        return jsonify({"success": True, "data": {"signals": signals, "date": working_date, "run_mode": run_mode}})
    except Exception as e:
        logger.error(f"获取信号列表失败: {str(e)}")
        return jsonify({"success": False, "error": str(e)})


@app.route('/api/stock-pool')
def get_stock_pool():
    """
    获取股票池数据
    
    返回：
        {"success": true, "data": {"pool": [...]}}
    """
    try:
        # 初始化策略运行器
        runner = get_strategy_runner(auto_init=True)
        if not runner:
            return jsonify({"success": True, "data": {"pool": []}})
        
        from utils.trade_date_utils import get_trading_days
        
        # 获取当前工作日期
        working_date = runner.get_working_date()
        
        # 加载股票池数据
        pool_file = runner.running_dir / f"buy_candidate_pool.json"
        if pool_file.exists():
            with open(pool_file, 'r', encoding='utf-8') as f:
                pool_data = json.load(f)
                pool = pool_data.get('pool', [])
        else:
            pool = []
        # 【2026-09-18】展示层同样剔除非股票品种（标准券/质押券）：历史文件可能残留，
        #   避免前端股票池继续显示（与运行器 / 持仓回池 同一判定口径）
        from trading.strategy_runner import filter_non_stock_pool
        pool = filter_non_stock_pool(pool, where='股票池展示')
        
        # 【优化】只调用一次获取交易日列表，避免对每只股票重复查询
        # 获取历史交易日（过去60天足够了）
        from datetime import datetime, timedelta, timedelta
        hist_start = (dt.strptime(working_date, '%Y-%m-%d') - timedelta(days=60)).strftime('%Y-%m-%d')
        all_trading_days = get_trading_days(hist_start, working_date)
        trading_days_set = set(all_trading_days)  # 用集合加速查找
        
        # 转换格式
        pool_list = []
        for item in pool:
            stock = item.get('stock', {})
            added_date = item.get('added_date', working_date)
            stock_code = stock.get('stock_code', '')
            # 【优化】用集合快速计算入池天数（交易日数量）
            if added_date in trading_days_set:
                days_in_pool = len([d for d in all_trading_days if d >= added_date])
            else:
                days_in_pool = 0
            
            # 获取最新价格（从数据库获取working_date的收盘价）
            current_price = stock.get('signal', {}).get('close', 0)
            try:
                df_price = runner.db_manager.read_stock(stock_code)
                if df_price is not None and not df_price.empty:
                    # 查找working_date对应的行
                    price_row = df_price[df_price['date'] == working_date]
                    if not price_row.empty:
                        current_price = float(price_row['close'].values[0])
                    else:
                        # 如果没有working_date的数据，取最后一行
                        current_price = float(df_price['close'].values[-1])
            except Exception as e:
                logger.debug(f"获取股票 {stock_code} 价格失败: {e}")
            
            # 检查冷却状态
            is_cooling = item.get('is_cooling', False)
            cool_down_end = item.get('cool_down_end', None)
            
            # 确定状态显示
            status = 'candidate'
            status_text = '候选'
            if is_cooling and cool_down_end:
                status = 'cooling'
                status_text = f'冷却中(至{cool_down_end})'
            
            pool_list.append({
                'stock_code': stock_code,
                'stock_name': stock.get('stock_name', ''),
                'score': stock.get('score', 0),
                'status': status,
                'status_text': status_text,
                'is_cooling': is_cooling,
                'cool_down_end': cool_down_end,
                'days_in_pool': days_in_pool,
                'current_price': current_price,
                'support_level': item.get('support_level', 0),
                'strategy_name': get_chinese_name(item.get('strategy_name', ''))
            })
        
        return jsonify({"success": True, "data": {"pool": pool_list, "date": working_date}})
    except Exception as e:
        logger.error(f"获取股票池失败: {str(e)}")
        return jsonify({"success": False, "error": str(e)})


@app.route('/api/signals/<signal_id>/execute', methods=['POST'])
def execute_signal(signal_id):
    """
    执行指定的信号
    
    参数：
        signal_id: 信号ID
    
    返回：
        {"success": true, "message": "信号执行成功"}
    """
    import traceback
    try:
        # 添加详细日志追踪请求
        logger.info(f"【路由层】接收到执行信号请求: {signal_id}")
        
        # 手动触发时才初始化策略运行器
        runner = get_strategy_runner(auto_init=True)
        if not runner:
            logger.error(f"【路由层】策略运行器未初始化")
            return jsonify({"success": False, "message": "策略运行器未初始化"})
        
        # 自动模式下禁止手动执行信号，信号由 PTrade 自动读取
        run_mode = getattr(runner, 'run_mode', 'manual')
        if run_mode == 'auto':
            return jsonify({"success": False, "message": "自动模式下由 PTrade 自动执行，不可手动操作"})

        logger.info(f"【路由层】开始执行信号: {signal_id}")

        # 调用策略运行器执行信号
        result = runner.execute_signal(signal_id)
        
        if result.get('success'):
            logger.info(f"【路由层】信号执行成功: {signal_id}")
            return jsonify({"success": True, "message": "信号执行成功"})
        else:
            logger.warning(f"【路由层】信号执行失败: {signal_id}, 错误: {result.get('error')}")
            return jsonify({"success": False, "message": result.get('error', '执行失败')})
    except Exception as e:
        logger.error(f"【路由层】执行信号异常: {signal_id}, 错误: {str(e)}")
        logger.error(f"【路由层】异常堆栈: {traceback.format_exc()}")
        return jsonify({"success": False, "message": str(e)})


@app.route('/api/signals/<signal_id>/ignore', methods=['POST'])
def ignore_signal(signal_id):
    """
    忽略指定的信号
    
    参数：
        signal_id: 信号ID
    
    返回：
        {"success": true, "message": "信号已忽略"}
    """
    try:
        # 手动触发时才初始化策略运行器
        runner = get_strategy_runner(auto_init=True)
        if not runner:
            return jsonify({"success": False, "message": "策略运行器未初始化"})
        
        # 自动模式下禁止手动忽略信号
        run_mode = getattr(runner, 'run_mode', 'manual')
        if run_mode == 'auto':
            return jsonify({"success": False, "message": "自动模式下由 PTrade 自动处理，不可手动操作"})

        logger.info(f"忽略信号: {signal_id}")

        # 调用策略运行器忽略信号
        result = runner.ignore_signal(signal_id)
        
        if result.get('success'):
            return jsonify({"success": True, "message": "信号已忽略"})
        else:
            return jsonify({"success": False, "message": result.get('error', '忽略失败')})
    except Exception as e:
        logger.error(f"忽略信号失败: {str(e)}")
        return jsonify({"success": False, "message": str(e)})


@app.route('/api/signals/execute_pending', methods=['POST'])
def execute_pending_signals():
    """
    执行所有待处理的信号（T+1日盘中调用）
    
    参数：
        trade_date: 交易日期（可选，默认使用当前工作日期）
    
    返回：
        {"success": true, "message": "信号执行完成", "data": {...}}
    """
    try:
        runner = get_strategy_runner(auto_init=True)
        if not runner:
            return jsonify({"success": False, "message": "策略运行器未初始化"})
        
        data = request.json or {}
        trade_date = data.get('trade_date')
        
        logger.info(f"执行所有待处理信号: {trade_date or '当前工作日期'}")
        
        result = runner.execute_pending_signals(trade_date)
        
        if result.get('success'):
            return jsonify({
                "success": True,
                "message": result.get('message', '信号执行完成'),
                "data": result.get('data', {})
            })
        else:
            return jsonify({"success": False, "message": result.get('error', '执行失败')})
    except Exception as e:
        logger.error(f"执行待处理信号失败: {str(e)}")
        return jsonify({"success": False, "message": str(e)})


@app.route('/api/trades/execute', methods=['POST'])
def execute_trade():
    """
    执行信号
    
    参数：
        signal_id: 信号ID
    
    返回：
        {"success": true, "message": "信号执行成功"}
    """
    try:
        if not strategy_runner:
            return jsonify({"success": False, "message": "策略运行器未初始化"})
        
        # 获取请求参数
        data = request.json or {}
        signal_id = data.get('signal_id')
        
        if not signal_id:
            return jsonify({"success": False, "error": "信号ID不能为空"})
        
        # 这里简化处理，实际应该根据信号ID找到对应的信号并执行
        # 暂时返回成功
        logger.info(f"执行信号: {signal_id}")
        
        return jsonify({"success": True, "message": "信号执行成功"})
    except Exception as e:
        logger.error(f"执行信号失败: {str(e)}")
        return jsonify({"success": False, "error": str(e)})


@app.route('/api/trades/ignore', methods=['POST'])
def ignore_trade():
    """
    忽略信号
    
    参数：
        signal_id: 信号ID
    
    返回：
        {"success": true, "message": "信号已忽略"}
    """
    try:
        if not strategy_runner:
            return jsonify({"success": False, "message": "策略运行器未初始化"})
        
        # 获取请求参数
        data = request.json or {}
        signal_id = data.get('signal_id')
        
        if not signal_id:
            return jsonify({"success": False, "error": "信号ID不能为空"})
        
        # 这里简化处理，实际应该根据信号ID找到对应的信号并标记为忽略
        # 暂时返回成功
        logger.info(f"忽略信号: {signal_id}")
        
        return jsonify({"success": True, "message": "信号已忽略"})
    except Exception as e:
        logger.error(f"忽略信号失败: {str(e)}")
        return jsonify({"success": False, "error": str(e)})


#: ★【2026-11-29 用户要求 ✓】**发布端口统一为 5001** ✗→✓
#:   缘由 ✓：`wsgi.py`（`PORT=5001` ✓）与 `start_prod.bat`（`set PORT=5001` ✓）
#:     早已是 5001 ✗，而代码默认值仍是 5000 ✗ ⇒ "生产 5001 / 开发 5000" 两套口径 ✗✓
#:   ⇒ 统一到本常量 ✓，`main.py --port` 的默认值也指向它 ✓（`start.bat` 走这里 ✓）。
DEFAULT_PORT = 5001


def run_web_server(host='0.0.0.0', port=DEFAULT_PORT, debug=False):
    """启动Web服务器（默认端口见 `DEFAULT_PORT` = 5001 ✓）"""
    # 初始化日志系统
    from utils.log_config import LogConfig
    LogConfig.setup_logging()

    get_commander().start_polling()

    
    # 打印所有注册的路由
    print("\n注册的路由:")
    for rule in app.url_map.iter_rules():
        print(f"  {rule}")
    
    print(f"\n启动Web服务器: http://{host}:{port}")
    # 启动 socketio 服务器
    socketio.run(
        app, 
        host=host, 
        port=port, 
        debug=debug,
        allow_unsafe_werkzeug=True
    )


# ==================== 风控模块API ====================

@app.route('/api/risk/status')
def get_risk_status():
    """
    获取当日风控状态
    
    查询参数：
        date: 日期（可选），格式YYYY-MM-DD，默认为当日
        force_refresh: 是否强制刷新（可选），true/false
    
    返回：
        {
            "success": true,
            "data": {
                "date": "2026-05-14",
                "var_1d": -0.04,
                "var_5d": -0.09,
                "es_1d": -0.05,
                "risk_level": "注意",
                "position_limit": 0.7,
                "stop_loss_multiplier": 1.5,
                "score_extra": 5,
                "strategy_enabled": true,
                "liquidate": false
            }
        }
    """
    try:
        from utils.risk_controller import get_risk_controller
        
        # 获取查询参数
        date = request.args.get('date')
        force_refresh = request.args.get('force_refresh', 'false').lower() == 'true'
        
        # 获取风控控制器
        controller = get_risk_controller()
        
        # 获取风控状态
        risk_status = controller.get_risk_status(date, force_refresh)
        
        if risk_status is None:
            return jsonify({
                'success': False,
                'message': '获取风控状态失败'
            }), 500
        
        return jsonify({
            'success': True,
            'data': clean_data_for_json(risk_status.to_dict())
        })
        
    except Exception as e:
        logger.error(f"获取风控状态失败: {str(e)}")
        logger.error(traceback.format_exc())
        return jsonify({
            'success': False,
            'message': f'获取风控状态失败: {str(e)}'
        }), 500


@app.route('/api/risk/history')
def get_risk_history():
    """
    获取历史风控状态
    
    查询参数：
        days: 天数（可选），默认30天
    
    返回：
        {
            "success": true,
            "data": [
                {
                    "date": "2026-05-14",
                    "var_1d": -0.04,
                    "risk_level": "注意",
                    ...
                },
                ...
            ]
        }
    """
    try:
        from utils.risk_controller import get_risk_controller
        
        # 获取查询参数
        days = request.args.get('days', 30, type=int)
        
        # 获取风控控制器
        controller = get_risk_controller()
        
        # 获取历史风控状态
        history = controller.get_risk_history(days)
        
        # 转换为字典列表（2026-09-20：get_risk_history 现优先返回 DB 行 dict，
        #   内存兜底时才是 RiskStatus 对象 → 两种都兼容）
        history_data = [s if isinstance(s, dict) else s.to_dict() for s in history]
        
        return jsonify({
            'success': True,
            'data': clean_data_for_json(history_data)
        })
        
    except Exception as e:
        logger.error(f"获取风控历史失败: {str(e)}")
        logger.error(traceback.format_exc())
        return jsonify({
            'success': False,
            'message': f'获取风控历史失败: {str(e)}'
        }), 500


@app.route('/api/risk/config', methods=['GET'])
def get_risk_config():
    """
    获取风控配置
    
    返回：
        {
            "success": true,
            "data": {
                "risk": {...},
                "evt": {...},
                "cache": {...}
            }
        }
    """
    try:
        from utils.risk_controller import get_risk_controller
        
        # 获取风控控制器
        controller = get_risk_controller()
        
        # 获取配置
        config = controller.get_risk_config()
        
        return jsonify({
            'success': True,
            'data': clean_data_for_json(config)
        })
        
    except Exception as e:
        logger.error(f"获取风控配置失败: {str(e)}")
        logger.error(traceback.format_exc())
        return jsonify({
            'success': False,
            'message': f'获取风控配置失败: {str(e)}'
        }), 500


@app.route('/api/risk/config', methods=['POST'])
def update_risk_config():
    """
    更新风控配置
    
    请求体：
        {
            "risk": {...},
            "evt": {...},
            "cache": {...}
        }
    
    返回：
        {
            "success": true,
            "message": "配置更新成功"
        }
    """
    try:
        from utils.risk_controller import get_risk_controller
        
        # 获取请求体
        new_config = request.get_json()
        
        if not new_config:
            return jsonify({
                'success': False,
                'message': '请求体为空'
            }), 400
        
        # 获取风控控制器
        controller = get_risk_controller()
        
        # 更新配置
        success = controller.update_risk_config(new_config)
        
        if success:
            return jsonify({
                'success': True,
                'message': '配置更新成功'
            })
        else:
            return jsonify({
                'success': False,
                'message': '配置更新失败'
            }), 400
        
    except Exception as e:
        logger.error(f"更新风控配置失败: {str(e)}")
        logger.error(traceback.format_exc())
        return jsonify({
            'success': False,
            'message': f'更新风控配置失败: {str(e)}'
        }), 500

@app.route('/api/feishu/callback', methods=['POST'])
def feishu_callback():
    """
    飞书 Event Subscription 回调端点（仅用于 URL 验证，不处理指令）

    KHunter 飞书指令采用"仅轮询"模式：指令由后台轮询线程从群聊拉取并执行，
    本端点仅保留飞书开放平台要求的 URL 验证响应（url_verification），
    收到消息事件（event_callback）时由 handle_callback 直接忽略，不执行任何指令，
    以避免与轮询通道重复执行同一指令。

    飞书开放平台配置（如需保留事件订阅可达性）:
      - 事件回调 URL: http://<host>:<port>/api/feishu/callback
      - 订阅 im.message.receive_v1 事件（推送将被忽略）
      - 添加 im:message 权限

    返回:
        验证请求返回 challenge，其他事件返回空确认（不触发指令）
    """
    try:
        body = request.get_json(force=True)
        if not body:
            return jsonify({"error": "empty body"}), 400

        logger.debug("收到飞书回调: %s", json.dumps(body, ensure_ascii=False)[:500])



        commander = get_commander()
        result = commander.handle_callback(body)

        return jsonify(result)

    except Exception as e:
        logger.error("飞书回调处理异常: %s", e)
        return jsonify({}), 200


if __name__ == '__main__':
    run_web_server(debug=False, port=DEFAULT_PORT)
