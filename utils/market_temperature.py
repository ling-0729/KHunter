# -*- coding: utf-8 -*-
"""
市场温度计算器

基于四维度指标计算市场温度：
- 涨跌家数比（权重35%）
- 跌停家数（权重35%）
- 昨日涨停表现（权重20%）
- 成交额相对位置（权重10%）

注意：本模块只使用真实数据，不使用任何模拟数据。
如果数据获取失败，会返回错误而不会使用模拟数据填充。
"""

import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
import pandas as pd

logger = logging.getLogger(__name__)

# 数据获取异常类
class MarketTemperatureError(Exception):
    """市场温度计算异常"""
    pass

class DataNotAvailableError(MarketTemperatureError):
    """数据不可用异常（非交易日或API无数据）"""
    pass


class MarketTemperature:
    """市场温度计算器"""
    
    # 权重配置
    WEIGHT_UP_DOWN_RATIO = 0.35       # 涨跌家数比权重
    WEIGHT_LIMIT_DOWN = 0.35          # 跌停家数权重
    WEIGHT_LIMIT_UP_PERFORMANCE = 0.20  # 昨日涨停表现权重
    WEIGHT_VOLUME = 0.10              # 成交额权重
    
    # 温度区间阈值
    STATUS_THRESHOLDS = [
        (80, "活跃", 1.0, "正常执行，可买入多只"),
        (65, "正常", 0.8, "正常执行，控制数量"),
        (50, "偏冷", 0.5, "只买入最高分的前3只"),
        (30, "寒冷", 0.25, "只买入最高分的1只"),
        (15, "冰封", 0.1, "极轻仓试探或暂停"),
        (0, "极端", 0.0, "禁止任何买入")
    ]
    
    def __init__(self, tushare_pro=None):
        """
        初始化市场温度计算器
        
        Args:
            tushare_pro: Tushare Pro API实例，如果为None则使用默认实例
        """
        self.tushare_pro = tushare_pro
        if tushare_pro is None:
            try:
                import tushare as ts
                self.tushare_pro = ts.pro_api()
            except Exception as e:
                logger.warning(f"初始化Tushare失败: {e}")
    
    def calculate(self, trade_date: str, use_cache: bool = True,
                  skip_risk_eval: bool = False) -> Dict:
        """
        计算指定日期的市场温度
        
        注意：只有在收盘后（15:00后）或数据已存在于数据库时才返回温度数据。
        交易期间不会自动生成昨日数据，只返回已有数据。
        
        Args:
            trade_date: 交易日期（YYYYMMDD格式）
            use_cache: 是否使用缓存，默认True
            skip_risk_eval: 是否跳过连续温度风控评估，默认False。
                设为True可避免递归级联（如自动补录缺失温度数据时），
                仅顶级调用者应触发风控评估。
        
        Returns:
            市场温度数据字典，包含：
            - trade_date: 交易日期
            - temperature: 综合温度值
            - status: 市场状态
            - position_ratio: 仓位系数
            - action: 狩猎场执行规则
            - 各维度得分和原始数据
        
        Raises:
            DataNotAvailableError: 当日期不是交易日、数据不可用时
        """
        # 检查是否为交易日
        if not self.is_trading_day(trade_date):
            raise DataNotAvailableError(f"日期 {trade_date} 不是交易日，无法计算市场温度")
        
        # 尝试从缓存加载
        if use_cache:
            from trading.market_temperature_dao import MarketTemperatureDAO
            dao = MarketTemperatureDAO()
            cached = dao.query_by_date(trade_date)
            if cached:
                logger.info(f"使用缓存的市场温度数据: {trade_date}")
                
                # 检查缓存的action是否是连续温度风控的action
                # 如果不是（不包含SCENARIO标识），需要执行连续温度风控评估
                cached_action = cached.get('action', '')
                if 'SCENARIO' not in cached_action and not skip_risk_eval:
                    logger.info(f"缓存数据的action不是连续温度风控结果，执行风控评估")
                    try:
                        from utils.continuous_temp_risk import evaluate_continuous_temp_risk
                        evaluate_continuous_temp_risk(trade_date)
                        
                        # 重新读取更新后的数据
                        updated = dao.query_by_date(trade_date)
                        if updated:
                            return updated
                    except Exception as e:
                        logger.warning(f"连续温度风控评估失败，使用缓存数据: {e}")
                
                return cached
        
        # 获取四个维度的数据（不再使用模拟数据）
        up_down_ratio_data = self.get_up_down_ratio_data(trade_date)
        limit_down_data = self.get_limit_down_data(trade_date)
        limit_up_performance_data = self.get_limit_up_performance_data(trade_date)
        volume_data = self.get_volume_data(trade_date)
        
        # 验证数据完整性
        if up_down_ratio_data.get('up_count') is None or up_down_ratio_data.get('down_count') is None:
            raise DataNotAvailableError(f"涨跌家数数据不可用，日期: {trade_date}")
        if limit_down_data.get('limit_down_count') is None:
            raise DataNotAvailableError(f"跌停家数数据不可用，日期: {trade_date}")
        if volume_data.get('total_volume') is None:
            raise DataNotAvailableError(f"成交额数据不可用，日期: {trade_date}")
        
        # 计算各维度得分
        up_down_ratio_score = self.get_up_down_ratio_score(up_down_ratio_data)
        limit_down_score = self.get_limit_down_score(limit_down_data)
        limit_up_performance_score = self.get_limit_up_performance_score(limit_up_performance_data)
        volume_score = self.get_volume_score(volume_data)
        
        # 计算综合温度
        temperature = (
            up_down_ratio_score * self.WEIGHT_UP_DOWN_RATIO +
            limit_down_score * self.WEIGHT_LIMIT_DOWN +
            limit_up_performance_score * self.WEIGHT_LIMIT_UP_PERFORMANCE +
            volume_score * self.WEIGHT_VOLUME
        )
        
        # 确定市场状态和仓位系数
        status, position_ratio, action = self.get_status_from_temperature(temperature)
        
        result = {
            'trade_date': trade_date,
            'temperature': round(temperature, 1),
            'status': status,
            'position_ratio': position_ratio,
            'action': action,
            'up_down_ratio_score': round(up_down_ratio_score, 1),
            'limit_down_score': round(limit_down_score, 1),
            'limit_up_performance_score': round(limit_up_performance_score, 1),
            'volume_score': round(volume_score, 1),
            'up_count': up_down_ratio_data.get('up_count'),
            'down_count': up_down_ratio_data.get('down_count'),
            'limit_down_count': limit_down_data.get('limit_down_count'),
            'avg_limit_up_change': limit_up_performance_data.get('avg_change'),
            'total_volume': volume_data.get('total_volume'),
            'volume_ma5_ratio': volume_data.get('volume_ma5_ratio')
        }
        
        # 保存到数据库（无论是否使用缓存，都保存数据）
        from trading.market_temperature_dao import MarketTemperatureDAO
        dao = MarketTemperatureDAO()
        dao.save(result)
        
        # 自动触发连续温度风控评估（替代原有单日温度风控）
        # 仅在顶层调用时触发，避免自动补录时的递归级联
        if not skip_risk_eval:
            try:
                from utils.continuous_temp_risk import evaluate_continuous_temp_risk
                evaluate_continuous_temp_risk(trade_date)
                logger.info(f"连续温度风控评估已自动执行，日期: {trade_date}")
                
                # 从数据库重新读取数据，获取连续温度风控更新后的action和position_ratio
                updated_result = dao.query_by_date(trade_date)
                if updated_result:
                    # 更新result中的action和position_ratio为连续温度风控的结果
                    result['action'] = updated_result.get('action', result['action'])
                    result['position_ratio'] = updated_result.get('position_ratio', result['position_ratio'])
            except Exception as e:
                logger.warning(f"连续温度风控评估执行失败: {e}")
        
        return result
    
    def is_trading_day(self, trade_date: str) -> bool:
        """
        判断指定日期是否为交易日

        数据源优先级（★ 2026-11-18 修复）：
          ① utils.trade_date_utils.is_trading_day —— 本地缓存 → 权威日历 → Tushare，
             且「接口返空」绝不会被当成“非交易日”（旧实现在 Tushare 502 时把 20261118
             误判为非交易日，导致整个市场温度环节被跳过）；
          ② 兜底：直接问 Tushare 单日接口（原逻辑）。
        """
        # ① 统一日历工具（本地缓存优先，离线可用）
        try:
            from utils.trade_date_utils import is_trading_day as _is_trading_day
            return bool(_is_trading_day(str(trade_date)))
        except Exception as e:
            logger.warning(f"统一交易日历判断失败（回退 Tushare 单日）: {e}")

        # ② 兜底：Tushare 单日
        try:
            if self.tushare_pro:
                df = self.tushare_pro.trade_cal(
                    start_date=trade_date,
                    end_date=trade_date,
                    is_open='1'
                )
                if df is not None and not df.empty:
                    return len(df) > 0
            return False
        except Exception as e:
            logger.warning(f"检查交易日失败: {e}")
            return False
    
    # ------------------------------------------------------------------
    # 降级通道：本地全市场 K 线 / 东财成交额（2026-11-18 新增）
    #   背景：四个维度原先全部走 Tushare pro.daily / index_daily，
    #         Tushare 网关故障（502）时 pro 接口返回空表 ⇒ 整个市场温度环节被跳过。
    #   口径：涨跌幅、跌停阈值、涨停阈值与 Tushare 通道**完全一致**，
    #         仅数据来源换成日更落库的 stock_kline（覆盖全市场约 5200 只）。
    # ------------------------------------------------------------------
    def _local_kline_pct(self, trade_date: str,
                         base_date: Optional[str] = None) -> Dict[str, float]:
        """用本地 stock_kline 自算全市场个股涨跌幅（%）

        口径与 Tushare daily.pct_chg 一致：当日收盘 / 前收 - 1。

        Returns:
            {code: pct_chg}；本地无数据时返回 {}
        """
        d = str(trade_date).replace('-', '')
        iso_today = f'{d[:4]}-{d[4:6]}-{d[6:]}'
        base = base_date or self._get_prev_trade_date(d)
        if not base:
            logger.warning(f'本地K线降级失败：无法确定 {d} 的前一交易日')
            return {}
        b = str(base).replace('-', '')
        iso_base = f'{b[:4]}-{b[4:6]}-{b[6:]}'
        try:
            from utils.global_db import get_global_db
            rows = get_global_db().connect().execute(
                "SELECT code, date, close FROM stock_kline WHERE date IN (?, ?)",
                (iso_base, iso_today)).fetchall()
        except Exception as e:
            logger.warning(f'本地K线读取失败: {e}')
            return {}

        today, prev = {}, {}
        for code, date, close in rows:
            if close is None:
                continue
            (today if str(date) == iso_today else prev)[str(code)] = float(close)
        return {c: (today[c] / prev[c] - 1) * 100
                for c in today if prev.get(c)}

    def _fetch_amount_em(self, trade_date: str) -> Dict[str, float]:
        """沪深两市每日成交额（亿元），东财指数日线（带重试）

        Tushare index_daily 不可用时的成交额通道；口径同为"两市成交额合计"。
        """
        import time
        import requests

        start = self._date_minus_days(trade_date, 20)
        period = f'&beg={start}&end={trade_date}'
        total = {}
        for secid in ('1.000001', '0.399001'):
            url = ('https://push2his.eastmoney.com/api/qt/stock/kline/get'
                   f'?secid={secid}&fields1=f1,f2,f3'
                   f'&fields2=f51,f52,f53,f54,f55,f56,f57&klt=101&fqt=0{period}')
            for attempt in range(3):
                try:
                    payload = requests.get(
                        url, timeout=20,
                        headers={'User-Agent': 'Mozilla/5.0'}).json()
                    for line in (payload.get('data') or {}).get('klines') or []:
                        parts = line.split(',')
                        if len(parts) < 7:
                            continue
                        day = parts[0].replace('-', '')
                        total[day] = total.get(day, 0.0) + float(parts[6]) / 1e8
                    break
                except Exception as e:
                    if attempt == 2:
                        logger.warning(f'东财指数成交额获取失败 {secid}: {e}')
                    else:
                        time.sleep(1)
        return total

    def _local_volume_ratio(self, trade_date: str) -> Dict[str, float]:
        """最后兜底：本地 K 线成交量口径的"当日 / 近5日均量"（单位：亿手）"""
        d = str(trade_date).replace('-', '')
        days = self._get_trade_dates(d, 5)
        isos = [f'{x[:4]}-{x[4:6]}-{x[6:]}' for x in days]
        iso = f'{d[:4]}-{d[4:6]}-{d[6:]}'
        if iso not in isos:
            return {}
        try:
            from utils.global_db import get_global_db
            sql = ("SELECT date, SUM(volume) FROM stock_kline WHERE date IN ("
                   + ','.join('?' * len(isos)) + ") GROUP BY date")
            rows = get_global_db().connect().execute(sql, tuple(isos)).fetchall()
        except Exception as e:
            logger.warning(f'本地成交量读取失败: {e}')
            return {}
        daily = {str(k): float(v or 0) for k, v in rows}
        today = daily.get(iso, 0)
        ma = sum(daily.values()) / len(daily) if daily else 0
        if not today or not ma:
            return {}
        return {'total': today / 1e8, 'ratio': today / ma}

    def _fetch_amount_tencent_realtime(self, trade_date: str) -> float:
        """腾讯快照：沪深两市当日成交额合计（亿元）

        ⚠️ 快照只有**当日**数据 ⇒ 补算历史日期时会核对返回日期，不符则返回 0
        （由调用方回落成交量口径，避免把今天的成交额写到历史日上）。
        """
        import requests

        try:
            resp = requests.get('https://qt.gtimg.cn/q=sh000001,sz399001', timeout=15)
            resp.encoding = 'gbk'
            total, snap_date = 0.0, ''
            for line in resp.text.strip().split(';'):
                if '=' not in line:
                    continue
                parts = line.split('=', 1)[1].strip().strip('"').split('~')
                if len(parts) > 37 and parts[37]:
                    total += float(parts[37]) / 1e4          # 万元 → 亿元
                if len(parts) > 30 and len(parts[30]) >= 8:
                    snap_date = parts[30][:8]                # 20261118161500
            if snap_date and snap_date != str(trade_date).replace('-', ''):
                logger.warning(f'腾讯快照日期 {snap_date} 与请求日 {trade_date} 不符，不采用')
                return 0.0
            return round(total, 2)
        except Exception as e:
            logger.warning(f'腾讯快照成交额获取失败: {e}')
            return 0.0

    def get_up_down_ratio_data(self, trade_date: str) -> Dict:
        """获取涨跌家数数据（Tushare 优先，失败/空 ⇒ 本地 K 线降级）

        Raises:
            DataNotAvailableError: 当两个通道都无数据时
        """
        # ① Tushare 主通道
        df = None
        if self.tushare_pro:
            try:
                df = self.tushare_pro.daily(trade_date=trade_date)
            except Exception as e:
                logger.warning(f"Tushare 获取涨跌家数失败（降级本地K线）: {e}")

        if df is not None and not df.empty:
            up_count = len(df[df['pct_chg'] > 0])
            down_count = len(df[df['pct_chg'] < 0])
            logger.info(f"涨跌家数数据: 涨={up_count}, 跌={down_count}, 日期={trade_date}")
            return {
                'up_count': up_count,
                'down_count': down_count
            }

        # ② 降级：本地全市场 K 线
        pct = self._local_kline_pct(trade_date)
        if not pct:
            raise DataNotAvailableError(f"涨跌家数数据为空，日期: {trade_date}")
        up_count = sum(1 for v in pct.values() if v > 0)
        down_count = sum(1 for v in pct.values() if v < 0)
        logger.warning(f"涨跌家数（本地K线降级，{len(pct)}只）: "
                       f"涨={up_count}, 跌={down_count}, 日期={trade_date}")
        return {
            'up_count': up_count,
            'down_count': down_count
        }

    def get_limit_down_data(self, trade_date: str) -> Dict:
        """获取跌停家数（Tushare 优先，失败/空 ⇒ 本地 K 线降级）

        口径不变：涨跌幅 <= -9.9% 视为跌停。

        Raises:
            DataNotAvailableError: 当两个通道都无数据时
        """
        # ① Tushare 主通道
        df = None
        if self.tushare_pro:
            try:
                df = self.tushare_pro.daily(trade_date=trade_date)
            except Exception as e:
                logger.warning(f"Tushare 获取跌停家数失败（降级本地K线）: {e}")

        if df is not None and not df.empty:
            limit_down_count = len(df[df['pct_chg'] <= -9.9])
            logger.info(f"跌停家数数据: {limit_down_count}, 日期={trade_date}")
            return {'limit_down_count': limit_down_count}

        # ② 降级：本地全市场 K 线
        pct = self._local_kline_pct(trade_date)
        if not pct:
            raise DataNotAvailableError(f"涨跌停数据为空，日期: {trade_date}")
        limit_down_count = sum(1 for v in pct.values() if v <= -9.9)
        logger.warning(f"跌停家数（本地K线降级，{len(pct)}只）: "
                       f"{limit_down_count}, 日期={trade_date}")
        return {'limit_down_count': limit_down_count}

    def get_limit_up_performance_data(self, trade_date: str) -> Dict:
        """获取昨日涨停股今日表现（Tushare 优先，失败/空 ⇒ 本地 K 线降级）

        口径不变：昨日涨幅 >= 9.9% 视为涨停，取前 50 只，算今日平均涨幅。

        Raises:
            DataNotAvailableError: 当两个通道都无数据时
        """
        # ① Tushare 主通道
        prev_trade_date = self._get_prev_trade_date(trade_date)
        if self.tushare_pro and prev_trade_date:
            try:
                prev_daily_df = self.tushare_pro.daily(trade_date=prev_trade_date)
                today_daily_df = self.tushare_pro.daily(trade_date=trade_date)
                if prev_daily_df is not None and not prev_daily_df.empty \
                        and today_daily_df is not None and not today_daily_df.empty:
                    limit_up_codes = prev_daily_df[
                        prev_daily_df['pct_chg'] >= 9.9]['ts_code'].tolist()[:50]
                    today_limit_up = today_daily_df[
                        today_daily_df['ts_code'].isin(limit_up_codes)]
                    avg_change = today_limit_up['pct_chg'].mean() if not today_limit_up.empty else 0
                    stock_count = len(today_limit_up)
                    logger.info(f"涨停表现数据: 昨日涨停={stock_count}只, "
                                f"今日均涨幅={avg_change:.2f}%, 日期={trade_date}")
                    return {
                        'avg_change': round(avg_change, 2),
                        'stock_count': stock_count
                    }
                logger.warning("Tushare 昨日涨停表现数据为空（降级本地K线）")
            except Exception as e:
                logger.warning(f"Tushare 获取涨停表现失败（降级本地K线）: {e}")

        # ② 降级：本地全市场 K 线
        if not prev_trade_date:
            raise DataNotAvailableError(f"无法获取前一交易日，日期: {trade_date}")
        prev_pct = self._local_kline_pct(prev_trade_date)
        today_pct = self._local_kline_pct(trade_date)
        if not prev_pct or not today_pct:
            raise DataNotAvailableError(f"今日行情数据为空，日期: {trade_date}")

        limit_up_codes = [c for c, v in prev_pct.items() if v >= 9.9][:50]
        changes = [today_pct[c] for c in limit_up_codes if c in today_pct]
        avg_change = sum(changes) / len(changes) if changes else 0
        logger.warning(f"涨停表现（本地K线降级）: 昨日涨停={len(changes)}只, "
                       f"今日均涨幅={avg_change:.2f}%, 日期={trade_date}")
        return {
            'avg_change': round(avg_change, 2),
            'stock_count': len(changes)
        }

    def get_volume_data(self, trade_date: str) -> Dict:
        """获取两市成交额与近5日量能比

        通道优先级（2026-11-18）：
          ① Tushare index_daily（原口径，千元 → 亿元）
          ② 东财指数日线 f57 成交额（同口径，带重试）
          ③ 本地 stock_kline 成交量（最后兜底，单位亿手，此时量能比为"量"口径）

        Raises:
            DataNotAvailableError: 三个通道都无数据时
        """
        # ① Tushare 主通道
        total_volume = 0
        if self.tushare_pro:
            try:
                for index_code in ['000001.SH', '399001.SZ']:
                    df = self.tushare_pro.index_daily(
                        ts_code=index_code, trade_date=trade_date)
                    if df is not None and not df.empty:
                        # 成交额单位为千元，转换为亿元
                        total_volume += df['amount'].iloc[0] / 100000
            except Exception as e:
                logger.warning(f"Tushare 获取成交额失败（降级）: {e}")

        if total_volume > 0:
            ma5_volume = self._get_ma5_volume(trade_date)
            if ma5_volume == 0:
                raise DataNotAvailableError(f"5日平均成交额计算失败，日期: {trade_date}")
            logger.info(f"成交额数据: 总成交={total_volume:.2f}亿, "
                        f"量能比={total_volume / ma5_volume:.2f}, 日期={trade_date}")
            return {
                'total_volume': round(total_volume, 2),
                'volume_ma5_ratio': round(total_volume / ma5_volume, 2)
            }

        # ② 降级：东财指数日线成交额
        d = str(trade_date).replace('-', '')
        daily = self._fetch_amount_em(d)
        if daily.get(d):
            today_amt = daily[d]
            usable = [k for k in sorted(daily) if k <= d][-5:]
            ma5 = sum(daily[k] for k in usable) / len(usable)
            if ma5 > 0:
                logger.warning(f"成交额（东财降级）: 总成交={today_amt:.2f}亿, "
                               f"量能比={today_amt / ma5:.2f}, 日期={trade_date}")
                return {
                    'total_volume': round(today_amt, 2),
                    'volume_ma5_ratio': round(today_amt / ma5, 2)
                }

        # ③ 兜底：本地 K 线成交量口径
        local = self._local_volume_ratio(d)
        if local:
            # 成交额字段尽量给真实成交额（腾讯快照，仅当日可用）；量比仍用本地成交量
            amt = self._fetch_amount_tencent_realtime(d)
            logger.warning(f"成交额（本地成交量兜底，量比口径=成交量）: "
                           f"成交额={'%.2f亿' % amt if amt else '不可用'}, "
                           f"量能比={local['ratio']:.2f}, 日期={trade_date}")
            return {
                'total_volume': amt if amt else round(local['total'], 2),
                'volume_ma5_ratio': round(local['ratio'], 2)
            }

        raise DataNotAvailableError(f"成交额数据为空，日期: {trade_date}")

    def _get_ma5_volume(self, trade_date: str) -> float:
        """
        计算5日平均成交额
        
        Args:
            trade_date: 交易日期（YYYYMMDD格式）
        
        Returns:
            5日平均成交额（亿元）
        
        Raises:
            DataNotAvailableError: 当数据不可用时
        """
        try:
            # 获取近期历史数据（需要足够计算5日均值）
            start_date = self._date_minus_days(trade_date, 15)
            
            # 逐个获取指数数据
            all_data = []
            for index_code in ['000001.SH', '399001.SZ']:
                df = self.tushare_pro.index_daily(
                    ts_code=index_code,
                    start_date=start_date,
                    end_date=trade_date
                )
                if df is not None and not df.empty:
                    all_data.append(df)
            
            if not all_data:
                raise DataNotAvailableError(f"历史成交额数据为空，日期: {trade_date}")
            
            # 合并数据
            combined_df = pd.concat(all_data, ignore_index=True)
            
            # 按日期分组计算每日总成交额（成交额单位为千元，转换为亿元）
            daily_volumes = combined_df.groupby('trade_date')['amount'].sum() / 100000
            
            # 按日期排序
            daily_volumes = daily_volumes.sort_index()
            
            if len(daily_volumes) < 5:
                raise DataNotAvailableError(f"历史成交额数据不足，日期: {trade_date}")
            
            # 计算5日平均（包含今日）
            ma5 = daily_volumes.rolling(5).mean().iloc[-1]
            
            return ma5
        except DataNotAvailableError:
            raise
        except Exception as e:
            logger.error(f"计算5日平均成交额异常: {e}")
            raise DataNotAvailableError(f"计算5日平均成交额失败: {str(e)}")
    
    def get_up_down_ratio_score(self, data: Dict) -> float:
        """
        计算涨跌家数比得分
        
        评分规则：
        - 涨跌比 >= 2.5: 100分
        - 涨跌比 1.5-2.5: 80分
        - 涨跌比 0.8-1.5: 50分
        - 涨跌比 0.3-0.8: 20分
        - 涨跌比 < 0.3: 0分
        """
        up_count = data.get('up_count') or 0
        down_count = data.get('down_count') or 0
        
        if up_count is None or down_count is None:
            return 0
        
        if down_count == 0:
            return 100 if up_count > 0 else 50
        
        ratio = up_count / down_count
        
        if ratio >= 2.5:
            return 100
        elif ratio >= 1.5:
            return 80
        elif ratio >= 0.8:
            return 50
        elif ratio >= 0.3:
            return 20
        else:
            return 0
    
    def get_limit_down_score(self, data: Dict) -> float:
        """
        计算跌停家数得分
        
        评分规则：
        - 跌停 0-2家: 100分
        - 跌停 3-10家: 70分
        - 跌停 11-20家: 40分
        - 跌停 21-50家: 10分
        - 跌停 > 50家: 0分
        """
        count = data.get('limit_down_count') or 0
        
        if count is None:
            return 0
        
        if count <= 2:
            return 100
        elif count <= 10:
            return 70
        elif count <= 20:
            return 40
        elif count <= 50:
            return 10
        else:
            return 0
    
    def get_limit_up_performance_score(self, data: Dict) -> float:
        """
        计算昨日涨停表现得分
        
        评分规则：
        - 平均涨幅 >= 5%: 100分
        - 平均涨幅 2-5%: 80分
        - 平均涨幅 0-2%: 50分
        - 平均涨幅 -3-0%: 20分
        - 平均涨幅 < -3%: 0分
        """
        avg_change = data.get('avg_change') or 0
        
        if avg_change is None:
            return 50  # 无数据时给中间值
        
        if avg_change >= 5:
            return 100
        elif avg_change >= 2:
            return 80
        elif avg_change >= 0:
            return 50
        elif avg_change >= -3:
            return 20
        else:
            return 0
    
    def get_volume_score(self, data: Dict) -> float:
        """
        计算成交额得分
        
        评分规则：
        - 成交额/5日均值 >= 1.3: 100分
        - 成交额/5日均值 1.1-1.3: 75分
        - 成交额/5日均值 0.9-1.1: 50分
        - 成交额/5日均值 0.7-0.9: 25分
        - 成交额/5日均值 < 0.7: 0分
        """
        ratio = data.get('volume_ma5_ratio') or 1.0
        
        if ratio is None:
            return 50  # 无数据时给中间值
        
        if ratio >= 1.3:
            return 100
        elif ratio >= 1.1:
            return 75
        elif ratio >= 0.9:
            return 50
        elif ratio >= 0.7:
            return 25
        else:
            return 0
    
    def get_status_from_temperature(self, temperature: float) -> Tuple[str, float, str]:
        """
        根据温度值获取市场状态和仓位系数
        
        Args:
            temperature: 温度值（0-100）
        
        Returns:
            (市场状态, 仓位系数, 狩猎场执行规则)
        """
        for threshold, status, position_ratio, action in self.STATUS_THRESHOLDS:
            if temperature >= threshold:
                return status, position_ratio, action
        
        return "极端", 0.0, "禁止任何买入"
    
    def _get_prev_trade_date(self, trade_date: str, days: int = 1) -> Optional[str]:
        """
        获取前一交易日
        
        Args:
            trade_date: 当前日期（YYYYMMDD格式）
            days: 向前多少天
        
        Returns:
            前一交易日期，如果不存在返回None
        """
        try:
            dates = self._get_trade_dates(trade_date, days + 5)
            
            # 找到当前日期在列表中的位置
            date_str = trade_date
            if date_str in dates:
                idx = dates.index(date_str)
                if idx >= days:
                    return dates[idx - days]
            
            return None
        except DataNotAvailableError:
            return None
    
    def get_prev_trade_date(self, trade_date: str) -> Optional[str]:
        """
        获取前一交易日（公开方法，供外部调用）
        
        Args:
            trade_date: 当前日期（YYYYMMDD格式）
        
        Returns:
            前一交易日期，如果不存在返回None
        """
        return self._get_prev_trade_date(trade_date)
    
    def _get_trade_dates(self, trade_date: str, count: int) -> List[str]:
        """
        获取最近的交易日列表
        
        Args:
            trade_date: 参考日期（YYYYMMDD格式）
            count: 需要的天数
        
        Returns:
            交易日列表（按日期升序排列）
        
        Raises:
            DataNotAvailableError: 当无法获取交易日历时
        """
        # ① 本地交易日历优先（★ 2026-11-18：Tushare 不可用时不能断，本地表覆盖到 2026-12-31）
        try:
            from utils.local_calendar import load_local_trade_dates
            from utils.global_db import get_global_db
            conn = get_global_db().connect()
            local_dates = [str(d).replace('-', '')
                           for d in load_local_trade_dates(conn)]
            usable = [d for d in local_dates if d <= str(trade_date).replace('-', '')]
            if len(usable) >= count:
                return usable[-count:]
            logger.warning(
                f"本地交易日历不足（请求 {count} 个，本地 {len(usable)} 个），回退 Tushare")
        except Exception as e:
            logger.warning(f"本地交易日历不可用，回退 Tushare: {e}")

        try:
            if self.tushare_pro:
                df = self.tushare_pro.trade_cal(
                    start_date=self._date_minus_days(trade_date, 30),
                    end_date=trade_date,
                    is_open='1'
                )
                if df is not None and not df.empty:
                    # 按日期升序排列并返回最近的count个
                    dates = df['cal_date'].tolist()
                    dates_sorted = sorted(dates)  # 升序排列
                    return dates_sorted[-count:] if len(dates_sorted) >= count else dates_sorted
            raise DataNotAvailableError("无法获取交易日历数据")
        except DataNotAvailableError:
            raise
        except Exception as e:
            logger.error(f"获取交易日历异常: {e}")
            raise DataNotAvailableError(f"获取交易日历失败: {str(e)}")
    
    def _date_minus_days(self, date_str: str, days: int) -> str:
        """日期减天数"""
        date = datetime.strptime(date_str, '%Y%m%d')
        prev_date = date - timedelta(days=days)
        return prev_date.strftime('%Y%m%d')
