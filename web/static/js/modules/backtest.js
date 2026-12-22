/**
 * 回测模块相关功能
 */

// 全局变量
let backtestConfig = {
    strategy_name: '',
    start_date: '',
    end_date: '',
    initial_capital: 300000,
    score_threshold: 60,
    buy_amount: 100000,
    max_daily_buys: 8,
    support_level_method: 'ma20',
    timing_strategy: 'support',
    timing_params: {
        // 【2026-09-23】海龟类参数统一由后端读取 yaml（唯一配置源 ✓），此处不再硬编码 ✗：
        //   原 `turtle: {n_entry: 6, n_exit: 6, atr_period: 6}` ✗ 会在请求里**覆盖**后端配置 ✗，
        //   导致单次回测的海龟参数与批量回测/实盘不一致 ✗（典型的"配置漂移"来源 ✓）。
        rsi: {
            overbought: 70,
            oversold: 30,
            period: 14
        },
        bollinger: {
            period: 20,
            std_dev: 2
        }
    },
    // ★【2026-10-09 单位统一 ✓】初始值也用**百分数** ✗✓（原 `-0.05 / 0.15` 是"小数"写法 ✗
    //   ⇒ 与 yaml（`-6` / `30` ✓）相差 100 倍 ✓ —— 属"配置漂移"来源 ✓，一并修正 ✓）
    stop_loss: -6,     // 止损 6%（**负数** ✓）
    take_profit: 30,   // 止盈 30%
    max_hold_days: 10,
    enable_friday_buy_ban: true,      // 周五禁买
    enable_dynamic_stop_loss: true    // 持股3天内动态止损（2/3）
};

/**
 * 格式化日期时间
 * @param {string} dateTimeStr - 日期时间字符串
 * @returns {string} 格式化后的日期时间
 */
function formatDateTime(dateTimeStr) {
    if (!dateTimeStr) return '--';
    // 支持 YYYY-MM-DD HH:MM:SS 格式
    const match = dateTimeStr.match(/^(\d{4})-(\d{2})-(\d{2})\s+(\d{2}):(\d{2}):(\d{2})$/);
    if (match) {
        return `${match[1]}-${match[2]}-${match[3]} ${match[4]}:${match[5]}`;
    }
    // 支持 YYYY-MM-DDTHH:MM:SS 格式
    const match2 = dateTimeStr.match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})/);
    if (match2) {
        return `${match2[1]}-${match2[2]}-${match2[3]} ${match2[4]}:${match2[5]}`;
    }
    return dateTimeStr;
}

/**
 * 切换支撑位置选择框的启用/禁用状态
 */
function toggleSupportLevel() {
    const timingStrategy = document.getElementById('backtest-timing-strategy');
    const supportLevel = document.getElementById('support-level');
    
    if (timingStrategy && supportLevel) {
        if (timingStrategy.value === 'turtle') {
            supportLevel.disabled = true;
            supportLevel.style.opacity = '0.5';
        } else {
            supportLevel.disabled = false;
            supportLevel.style.opacity = '1';
        }
    }
}

/**
 * 初始化回测配置页面
 */
export async function initBacktestConfigPage() {
    console.log('初始化回测配置页面');
    
    // 加载选股策略列表
    await loadStrategies();
    
    // 加载择时策略列表
    await loadTimingStrategies();
    
    // 绑定表单事件
    bindConfigFormEvents();
    
    // 初始化日期选择器
    initDatePickers();
}

/**
 * 加载择时策略列表
 */
async function loadTimingStrategies() {
    try {
        console.log('开始加载择时策略列表');
        const response = await fetch('/api/timing-strategies');
        if (!response.ok) {
            throw new Error('加载择时策略列表失败: ' + response.status);
        }
        const data = await response.json();
        console.log('择时策略API返回:', data);
        
        if (data.success && data.strategies) {
            const timingSelect = document.getElementById('backtest-timing-strategy');
            if (timingSelect) {
                timingSelect.innerHTML = '';
                data.strategies.forEach(strategy => {
                    const option = document.createElement('option');
                    option.value = strategy.name;
                    option.textContent = strategy.display_name || strategy.name;
                    timingSelect.appendChild(option);
                });
                console.log('择时策略列表加载成功, 共', data.strategies.length, '个策略');
            }
        } else {
            console.warn('择时策略列表为空或数据格式不正确');
        }
    } catch (error) {
        console.error('加载择时策略列表失败:', error);
    }
}

/**
 * 初始化回测参数配置页面
 */
export function initBacktestParamsPage() {
    console.log('初始化回测参数配置页面');
    
    // 加载保存的配置
    loadBacktestParams();
    
    // 绑定表单事件
    bindParamsFormEvents();
}

/**
 * 初始化回测结果页面
 */
export function initBacktestResultsPage() {
    console.log('初始化回测结果页面');
    
    // 显示默认提示
    showResultsEmptyState('请先运行回测以查看结果');
}

/**
 * 初始化回测历史页面
 */
export function initBacktestHistoryPage() {
    console.log('初始化回测历史页面');
    
    // 加载策略列表
    loadHistoryStrategies();
    
    // 加载历史回测记录
    loadBacktestHistory();
}

/**
 * 加载回测历史页面的策略列表
 */
async function loadHistoryStrategies() {
    try {
        console.log('loadHistoryStrategies 开始执行');
        
        // 先清空并重新构建选项
        const strategySelect = document.getElementById('backtest-history-strategy-filter');
        if (!strategySelect) {
            console.warn('未找到 backtest-history-strategy-filter 元素');
            return;
        }
        
        // 清空所有选项
        strategySelect.innerHTML = '';
        
        // 添加默认选项
        const defaultOption = document.createElement('option');
        defaultOption.value = '';
        defaultOption.textContent = '全部策略';
        defaultOption.selected = true;
        strategySelect.appendChild(defaultOption);
        
        // 调用策略API加载策略列表
        const response = await fetch('/api/trading/backtest/strategies');
        console.log('API 响应状态:', response.status);
        
        if (!response.ok) {
            throw new Error('加载策略列表失败: ' + response.status);
        }
        
        const data = await response.json();
        console.log('API 返回数据:', data);
        
        if (data.success && data.data && data.data.strategies) {
            const strategies = data.data.strategies;
            
            strategies.forEach(strategy => {
                const strategyName = strategy.display_name || strategy.name;
                const option = document.createElement('option');
                option.value = strategyName;
                option.textContent = strategyName;
                strategySelect.appendChild(option);
            });
            
            console.log('回测历史策略列表加载成功, 共', strategies.length, '个策略');
        } else {
            console.warn('API 返回数据为空或格式不正确:', data.message);
            // 如果没有策略数据，添加提示
            const emptyOption = document.createElement('option');
            emptyOption.value = '';
            emptyOption.textContent = '暂无策略数据';
            emptyOption.disabled = true;
            strategySelect.appendChild(emptyOption);
        }
    } catch (error) {
        console.error('加载回测历史策略列表失败:', error);
        // 加载失败时显示错误提示
        const strategySelect = document.getElementById('backtest-history-strategy-filter');
        if (strategySelect) {
            strategySelect.innerHTML = '';
            const errorOption = document.createElement('option');
            errorOption.value = '';
            errorOption.textContent = '加载策略失败，请刷新页面';
            errorOption.disabled = true;
            errorOption.selected = true;
            strategySelect.appendChild(errorOption);
        }
    }
}

/**
 * 加载策略列表
 */
async function loadStrategies() {
    try {
        const response = await fetch('/api/trading/backtest/strategies');
        if (!response.ok) {
            throw new Error('加载策略列表失败');
        }
        const data = await response.json();
        if (data.success && data.data && data.data.strategies) {
            const strategies = data.data.strategies;
            const strategySelect = document.getElementById('strategy-select');
            if (strategySelect) {
                strategySelect.innerHTML = '';
                strategies.forEach(strategy => {
                    const option = document.createElement('option');
                    // 使用中文名称作为value和显示文本
                    const chineseName = strategy.display_name || strategy.name;
                    option.value = chineseName;
                    option.textContent = chineseName;
                    strategySelect.appendChild(option);
                });
            }
        } else {
            console.warn('策略列表为空或数据格式不正确');
        }
    } catch (error) {
        console.error('加载策略列表失败:', error);
        alert('加载策略列表失败，请刷新页面重试');
    }
}

/**
 * 绑定配置表单事件
 */
function bindConfigFormEvents() {
    const runBacktestBtn = document.getElementById('run-backtest-btn');
    if (runBacktestBtn) {
        runBacktestBtn.addEventListener('click', async () => {
            await runBacktest();
        });
    }
}

/**
 * 绑定参数表单事件
 */
function bindParamsFormEvents() {
    const saveBacktestParamsBtn = document.getElementById('save-backtest-params-btn');
    if (saveBacktestParamsBtn) {
        saveBacktestParamsBtn.addEventListener('click', saveBacktestParams);
    }
}

/**
 * 保存回测配置
 */
async function saveBacktestParams() {
    try {
        // 收集配置数据
        const initialCapitalInput = document.getElementById('params-initial-capital');
        const scoreThresholdInput = document.getElementById('params-score-threshold');
        // ★【2026-10-09 用户要求 ✓】`buy_amount`（「买入金额」）**已从前端移除** ✗✓
        //   （用户原话："**买入金额 这个参数是没有使用的，应该从前端去除**" ✓）；
        //   ⚠️ 白名单**保留**该键 ✗✓ ⇒ 下面"启动回测"那条链仍能读到 yaml 值 ✓（零连带影响 ✓）
        const maxDailyBuysInput = document.getElementById('params-max-daily-buys');
        const stopLossInput = document.getElementById('params-stop-loss');
        const takeProfitInput = document.getElementById('params-take-profit');
        const maxHoldDaysInput = document.getElementById('params-hold-period');
        // ★【2026-10-09 用户要求 ✓】移动止损「回撤比例」（**主区**控件 ✓ —— 不用
        //   「高级参数」里的 `_num` ✗：那个 helper 只在 `#params-advanced` 块内可见 ✓）
        const trailingDrawdownInput = document.getElementById('params-trailing-drawdown-pct');
        
        const params = {
            config_name: '默认配置',
            score_threshold: parseFloat(scoreThresholdInput?.value) || 60,
            hold_period: parseInt(maxHoldDaysInput?.value) || 10,
            // ★★【2026-10-09 用户要求 ✓】**单位统一为「%」** ✗→✓
            //   动机 ✗✓：本页原填**小数**（`0.05` ✗）⇒ yaml 存**百分数**（`-6` ✗）
            //     两侧来回换算正是**历史事故源** ✗ —— 实测：`-6` 被回填成 `-0.06` ✗
            //     与控件 `min="0.01"` ✗ **自相矛盾** ✗✓（浏览器直接标红 ✗）；
            //   ⇒ 统一为「**直接填百分数**」✓ —— 与 yaml ✓ / 数据库 ✓ / 日志 ✓ /
            //     **批量回测页**（`backtest-batch.js:1343` "数据库存的是百分比，直接使用" ✓）
            //     **四处同一口径** ✓✓。
            //   ⚠️ **止损必须取负** ✗✓：yaml 约定"负数 = 止损" ✓ ⇒ 用 `-Math.abs(...)` ✓
            //     （否则你填 `6` 会被存成 **+6** ⇒ 语义变成"止盈"✗✗ —— 灾难级 ✓）。
            stop_loss: -Math.abs(parseFloat(stopLossInput?.value)) || -6,
            take_profit: parseFloat(takeProfitInput?.value) || 30,
            initial_capital: parseFloat(initialCapitalInput?.value) || 300000,
            // ⚠️ `buy_amount` **不再提交** ✗✓（前端已移除 ✓ —— 用户要求 ✓；白名单仍保留 ✓
            //    ⇒ yaml/DB 里的旧值**逐字不动** ✓，不会有"被清成 0"的副作用 ✗）
            max_daily_buys: parseInt(maxDailyBuysInput?.value) || 5
        };

        // ★★【2026-10-09 用户要求 ✓】**移动止损「回撤比例」** ✗→✓（前端可设 ✓）
        //   · 单位 = **%** ✓（yaml 里就是 `8` ✓，**不做 ×100 / ÷100 换算** ✗✓）
        //   · 留空 ⇒ 发 **null** ⇒ 后端把该键**还原为注释** ✓ = 走代码默认（**8%** ✓）
        //     —— ⚠️ **绝不**把空值变成 **0** ✗✓（0 ⇒ 最高价原价止损 ⇒ 语义全变 ✗）
        if (trailingDrawdownInput) {
            const _tv = (trailingDrawdownInput.value === null
                || trailingDrawdownInput.value === undefined)
                ? '' : String(trailingDrawdownInput.value).trim();
            const _tn = _tv === '' ? NaN : Number(_tv);
            params.trailing_drawdown_pct = Number.isFinite(_tn) ? _tn : null;
        }

        // ★【2026-11-30 修复 ✓】**移动止损总开关**（三态下拉：`''` / `true` / `false`）
        //   ⚠️ **不用** `_bool()` —— 该 helper 在本函数**更下方**才 `const` 定义（TDZ ✗）；
        //   ⚠️ 留空 ⇒ 发 **null** ⇒ 后端**还原为注释** ✓ = 走默认（开启 ✓）。
        const enableTrailingStopSel = document.getElementById('params-enable-trailing-stop');
        if (enableTrailingStopSel) {
            const _ev = String(enableTrailingStopSel.value || '').trim();
            params.enable_trailing_stop = _ev === '' ? null : (_ev === 'true');
        }

        // ★★【2026-12-18 用户要求 ✓】七态五档分组止损止盈（非默认档 12 键）保存侧接线
        //   · 多萌芽档沿用既有 3 键（take_profit/stop_loss/trailing_drawdown_pct）；
        //   · 多加强档（regime7_stop_bull_strong_*）与多萌芽分开，独立 3 键；
        //   · 每档 3 项：止盈 / 固定止损 / 移动止损回撤（%）；留空发 null ⇒ 继承多萌芽档；
        //   · 固定止损控件填正数 ⇒ 落库取负（`-Math.abs`）；
        //   · 原宽档两键（`trailing_mode` / `trailing_adx_k_wide`）已整体删除 ✓。
        //   ⚠️ 键必须**字面量逐个写**（`params.<键> =`），供白名单/前端接线校验识别。
        const _spNum = (id) => {
            const el = document.getElementById(id);
            if (!el) return null;
            const t = (el.value === null || el.value === undefined)
                ? '' : String(el.value).trim();
            const n = t === '' ? NaN : Number(t);
            return Number.isFinite(n) ? n : null;
        };
        const _spNeg = (id) => {
            const n = _spNum(id);
            return n === null ? null : -Math.abs(n);
        };
        params.regime7_stop_bull_strong_take_profit =
            _spNum('params-regime7-stop-bull-strong-take-profit');
        params.regime7_stop_bull_strong_stop_loss =
            _spNeg('params-regime7-stop-bull-strong-stop-loss');
        params.regime7_stop_bull_strong_trailing_drawdown_pct =
            _spNum('params-regime7-stop-bull-strong-trailing-drawdown-pct');
        params.regime7_stop_range_take_profit =
            _spNum('params-regime7-stop-range-take-profit');
        params.regime7_stop_range_stop_loss =
            _spNeg('params-regime7-stop-range-stop-loss');
        params.regime7_stop_range_trailing_drawdown_pct =
            _spNum('params-regime7-stop-range-trailing-drawdown-pct');
        params.regime7_stop_bear_take_profit =
            _spNum('params-regime7-stop-bear-take-profit');
        params.regime7_stop_bear_stop_loss =
            _spNeg('params-regime7-stop-bear-stop-loss');
        params.regime7_stop_bear_trailing_drawdown_pct =
            _spNum('params-regime7-stop-bear-trailing-drawdown-pct');
        params.regime7_stop_bull_weak_take_profit =
            _spNum('params-regime7-stop-bull-weak-take-profit');
        params.regime7_stop_bull_weak_stop_loss =
            _spNeg('params-regime7-stop-bull-weak-stop-loss');
        params.regime7_stop_bull_weak_trailing_drawdown_pct =
            _spNum('params-regime7-stop-bull-weak-trailing-drawdown-pct');

        // ★★【2026-10-10 用户要求 ✓】**加仓标的止损（3 键）：保存侧接线已移除** ✗ ★★
        //   用户原话 ✓："**前端去除加仓标的止损的相关设置，默认为否，不启用**" ✓
        //   · 原先这里把 3 个控件读成 `params.enable_add_stop` /
        //     `add_stop_return_threshold` / `add_stop_drawdown_pct` ✗ ⇒ **已删** ✗；
        //   · 控件与后端白名单登记也**一并拔掉** ✓（`index.html` ✓ /
        //     `backtest_config_store.EXTRA_KEYS` ✓）⇒ 不会再"半边接线"✗；
        //   · **默认不启用** ✓（内核 `DEFAULT_ENABLE_ADD_STOP = False` ✓）；
        //     要启用 ⇒ 手改 `config/backtest_engine_config.yaml` 写 `enable_add_stop: true` ✓；
        //   · ⚠️ 千万**别**在这里补"把 `enable_add_stop` 赋成 false"这类接线 ✗ ——
        //     那会**每次保存都把它写进 yaml**✗（= 从"跟随默认"✗ 变成"显式关"✗，
        //     以后再改内核默认就不生效了 ✗✓）。
        //     （★ 此处**刻意不写出**赋值的字面串 ✗✓ —— 免得与
        //       `test_backtest_config_store.py` 的"`params.<键> =` 即算接线"✗ 判据
        //       打架 ⇒ 将来有人误以为控件只是"被隐藏"✗。此处即为最小示例 ✓。）

        // 【2026-09-27 新增】模式与开关 ✓（写入 `config/backtest_engine_config.yaml` ✓）
        //   选「跟随回测模式」（空值 ✓）⇒ 发送 **null** ✓
        //   ⇒ 后端会把这些键**还原为注释** ✓✓（不再覆盖模式预设 ✓）
        const modeEl = document.getElementById('params-backtest-mode');
        const poolModeEl = document.getElementById('params-pool-entry-mode');
        // ⚠️ 控件 id 一律 = **键名派生** ✓（`params-` + 键名 `_`→`-` ✓）⇒ 见
        //   `test_backtest_config_store.py::TestExtraKeysAllHaveFrontendControls` ✓
        //   （穷尽校验"每个白名单键都有控件"✓，防再犯"加了键没加控件"✗）。
        const addRiseEl = document.getElementById('params-enable-add-open-rise-check');
        if (modeEl) params.backtest_mode = modeEl.value || null;
        if (poolModeEl) params.pool_entry_mode = poolModeEl.value || null;
        if (addRiseEl) {
            params.enable_add_open_rise_check = (addRiseEl.value === '')
                ? null : (addRiseEl.value === 'true');
        }
        // ★【2026-09-29 用户要求 ✓】"不开新仓 ⇒ 跳过选股"开关 ✗→✓
        //   空值 ⇒ 发 **null** ⇒ 后端把该键**还原为注释** ✓ = 走代码默认（**开启** ✓）
        //   ⇒ 不显式覆盖 ✓（与其它"跟随模式预设"的键同一处理 ✓）
        const skipSelEl = document.getElementById('params-skip-selection-when-no-new-position');
        if (skipSelEl) {
            params.skip_selection_when_no_new_position = (skipSelEl.value === '')
                ? null : (skipSelEl.value === 'true');
        }
        // ★★【2026-09-29 用户要求 ✓】**高级参数（ADX 口径 / 大盘仓位上限）** ✗→✓
        //   动机 ✗✓（用户："没有看到前端设置的地方"✗）：这些键此前**只有后端白名单** ✗、
        //     前端**零控件** ✗ ⇒ 只能手改 yaml ✗。
        //   统一口径 ✓：**留空 ⇒ 发 null** ⇒ 后端把该键**还原为注释** ✓ = 走模式预设/代码默认 ✓；
        //     ⚠️ 空值**绝不能**变成 0 / [] ✗✓（那是"**显式**改掉默认行为"✗）。
        //   ⚠️ 控件缺失（旧页面缓存 ✓）⇒ **整个块跳过** ✓（不发这些键 ✗，绝不清空用户配置 ✗✓）。
        const advEl = document.getElementById('params-advanced');
        if (advEl) {
            const _blank = (id) => {
                const el = document.getElementById(id);
                if (!el) return undefined;
                const v = (el.value === null || el.value === undefined)
                    ? '' : String(el.value).trim();
                return v === '' ? null : v;
            };
            const _num = (id) => {
                const v = _blank(id);
                if (v === undefined || v === null) return v;
                const n = Number(v);
                return Number.isFinite(n) ? n : null;   // 非法输入 ⇒ 当"未填"✓（绝不写坏值 ✗）
            };
            const _bool = (id) => {
                const v = _blank(id);
                return (v === 'true') ? true : (v === 'false' ? false : v);
            };
            // ★【2026-11-12 用户要求 ✓】**复选框**（三条规则逐条启用 ✓）：
            //   ⚠️ checkbox 的 `.value` 恒为 'on' ✗ ⇒ **必须读 `.checked`** ✓；
            //   控件缺失（旧页面缓存 ✓）⇒ undefined ⇒ 不发该键 ✓（绝不清空用户配置 ✗）
            const _chk = (id) => {
                const el = document.getElementById(id);
                return el ? !!el.checked : undefined;
            };
            params.enable_stock_adx_filter = _bool('params-enable-stock-adx-filter');
            // ★ 方向口径（兼容保留；七态判定固定复用两日同向）
            params.adx_dir_mode = _blank('params-adx-dir-mode');
            // ★★【2026-12-15 七态】原个股入场区间 / 档位 / MA20 参数已废弃移除，
            //   改与大盘共用下方 regime7_* 七态参数与交易权限表（不再发送旧键）。
            params.index_adx_code = _blank('params-index-adx-code');
            params.index_adx_dir_mode = _blank('params-index-adx-dir-mode');
            params.enable_index_position_cap = _bool('params-enable-index-position-cap');
            // ★★【2026-12-15 七态】**七态判定与仓位上限参数**（替换旧 v2.2 规则1/2/3）
            //   留空 ⇒ null ⇒ 后端把该键还原为注释 ✓ = 走代码默认 ✓；
            //   ⚠️ 填 0 是有效值（= 该态上限 0% ✓）—— 不得用 `||` 兜底 ✗。
            params.regime7_adx_threshold = _num('params-regime7-adx-threshold');
            params.regime7_di_deadband = _num('params-regime7-di-deadband');
            params.regime7_di_confirm_days = _num('params-regime7-di-confirm-days');
            params.regime7_state_confirm_days = _num('params-regime7-state-confirm-days');
            params.regime7_price_lookback = _num('params-regime7-price-lookback');
            params.regime7_price_band = _num('params-regime7-price-band');
            params.regime7_ma_period = _num('params-regime7-ma-period');
            params.regime7_cap_range = _num('params-regime7-cap-range');
            params.regime7_cap_bull_sprout = _num('params-regime7-cap-bull-sprout');
            params.regime7_cap_bull_strong = _num('params-regime7-cap-bull-strong');
            params.regime7_cap_bull_weak = _num('params-regime7-cap-bull-weak');
            params.regime7_cap_bear_sprout = _num('params-regime7-cap-bear-sprout');
            params.regime7_cap_bear_strong = _num('params-regime7-cap-bear-strong');
            params.regime7_cap_bear_weak = _num('params-regime7-cap-bear-weak');
            // ★【2026-11-12 用户要求 ✓】**板块回退已整体删除** ✗✓
            //   ⇒ 这里不再发送 `index_cap_board_fallback` / `index_cap_star_code` /
            //     `index_cap_chinext_code` 三个键 ✓（后端白名单也已移除 ✓）。
            // ★★【2026-10-10 用户要求 ✓】**三条「拥挤度应用阈值」上前端** ✗→✓
            //   用户原话 ✓："**板块拥挤度的相关应用阈值作为参数在前端设置。**" ✓
            //   ★【2026-11-12 ✓】原 ① `index_cap_crowding_max_pct`（板块回退放行上限）
            //     已随板块回退**一并删除** ✗✓；现在只剩：
            //   ① `board_crowding_stop_buy_pct`（默认 96 ✓）= 停买线 ✓；
            //   ② `board_crowding_sell_pct`（默认 99 ✓）= 卖出线 ✓。
            //   ⚠️ 留空 ⇒ `_num` 返回 **null** ⇒ 后端把该键**还原为注释** ✓ = 走代码默认 ✓；
            //   ⚠️ ★ **填 `0` 是有效值** ✗✓（= **关闭该条** ✓ —— 绝不能用 `|| ` / `? :` 兜底 ✗
            //     ⇒ 否则 `0` 会被当假值吞掉 ⇒ 用户"填了 0 却没关掉"✗✓）
            params.board_crowding_stop_buy_pct =
                _num('params-board-crowding-stop-buy-pct');
            params.board_crowding_sell_pct =
                _num('params-board-crowding-sell-pct');
            // ★★【2026-10-08 用户需求 ✓ REQ-2026-008】**池排序（持仓股优先 + K2）** ✗→✓
            //   留空 ⇒ **null** ⇒ 后端把该键**还原为注释** ✓ = 回落 `reverse_pool_order`
            //     ⇒ 再回落默认 `added_asc`（= 现状 ✓）；**绝不**把空值写成 0 ✗✓
            params.pool_order = _blank('params-pool-order');
        }
        
        // 调用后端API保存配置
        const response = await fetch('/api/trading/backtest/configs', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify(params)
        });
        
        if (!response.ok) {
            throw new Error('保存回测配置失败');
        }
        
        const data = await response.json();
        if (data.success) {
            // ★【2026-09-29 用户提问 ✓】"改这些参数要不要重启服务？" ⇒ **不用** ✓
            //   `save()` 写成功后会**自动清掉进程内的 yaml 缓存** ✓
            //   （`utils/backtest_mode.clear_engine_yaml_cache()` ✓，见 `backtest_config_store.py` ✓）
            //   ⇒ 下一轮回测/实盘**立刻**按新值判定 ✓。
            //   ⚠️ 唯一例外 ✓：**正在跑**的任务在启动时已快照参数 ✓ ⇒ 它按旧值跑完 ✓（下一轮生效 ✓）。
            alert('回测配置保存成功（已即时生效，无需重启服务；正在运行的任务下一轮生效）');
        } else {
            throw new Error(data.message || '保存回测配置失败');
        }
    } catch (error) {
        console.error('保存回测配置失败:', error);
        alert('保存回测配置失败: ' + error.message);
    }
}

/**
 * ★★【2026-10-10 用户要求 ✓】**「参数总览（条目式）」渲染器与加载器：已整块删除** ✗ ★★
 *
 *   原文 ✅→❌ 沿革 ✓（别当成"从来没做过" ✗✓）：
 *     ① 用户要求 ✓："**参数保存，展示不对**" ✓ + "我希望**按条目式清楚展示各个
 *        参数的情况**。现在有点混乱" ✓ ⇒ 做了 `renderParamOverview`（`_poEsc` 转义 ✓）
 *        + 从 `/api/trading/backtest/configs` 取 `param_overview` 渲染 ✓；
 *     ② 用户要求 ✓："**不要在这里展示参数总览，在回测历史详情中展示**" ✓ ⇒ 迁到
 *        回测历史详情弹窗 ✓（`loadParamOverviewToDetail` ✓）；
 *     ③ 用户要求 ✓："**不需要重复展示，请去除**" ✓ ⇒ **本块整体删除** ✗→✓ ——
 *        因为它与上方「本次回测的参数设置」**内容重叠** ✗：那张是**该次回测的历史值**
 *        ✓（别处看不到 ✓），而本表是**当前配置** ✗（「回测参数」页随时可看 ✓）
 *        ⇒ 放在历史详情里既重复 ✗、又容易被误读成"那次回测的参数"✗✓。
 *
 *   ⚠️ **三处必须一起删净** ✗✓（只删卡片会留死代码 ✗ —— 与"加仓标的止损控件"同规矩 ✓）：
 *     ① 详情弹窗里的卡片（`bt-ov-body` / `bt-ov-summary` ✓）；
 *     ② 本渲染器 + `_poEsc` + 加载器（本块 ✓）；
 *     ③ 详情加载流程里的调用点 ✓。
 *   ⚠️ 后端 `/api/trading/backtest/configs` 的 `param_overview` **保留** ✗✓
 *     （真值仍算 ✓ ⇒ 以后想在别处展示 ⇒ 只需补前端两处 ✓）；
 *     后端守卫（`utils/backtest_param_overview.py` ✓）与用例照旧 ✓。
 *   ⚠️ 反向锁 ✓：`test_backtest_param_snapshot_saved.py::TestParamOverviewRemoved` ✓
 *     （防它哪天又"长"回来 ✗；判定前**剥注释** ✓ —— 否则本说明里点到的那些名字
 *      会把用例自己**假红** ✗✓）。
 */

/**
 * 加载回测配置
 */
async function loadBacktestParams() {
    try {
        // 从后端API加载配置
        const response = await fetch('/api/trading/backtest/configs');
        if (!response.ok) {
            throw new Error('加载回测配置失败');
        }
        
        const data = await response.json();
        // ★★【2026-10-10 用户要求 ✓】参数总览**已从本页迁走** ✗→✓ ★★
        //   用户原话 ✓："不要在这里展示参数总览，在回测历史详情中展示。" ✓
        //   ⇒ 本页只做**编辑 + 保存** ✓；总览改由 `loadParamOverviewToDetail()` ✓
        //     在**回测历史详情弹窗**里渲染 ✓（同一份数据 ✓ ⇒ 不会两处不一致 ✗✓）。
        if (data.success && data.data.configs && data.data.configs.length > 0) {
            // 使用最新的配置
            const params = data.data.configs[0];
            
            // 填充表单
            const initialCapitalInput = document.getElementById('params-initial-capital');
            const scoreThresholdInput = document.getElementById('params-score-threshold');
            // ★【2026-10-09 用户要求 ✓】`buy_amount` 回填也一并移除 ✗✓（控件已删 ✓）
            const maxDailyBuysInput = document.getElementById('params-max-daily-buys');
            const stopLossInput = document.getElementById('params-stop-loss');
            const takeProfitInput = document.getElementById('params-take-profit');
            const maxHoldDaysInput = document.getElementById('params-hold-period');
            
            if (initialCapitalInput) initialCapitalInput.value = params.initial_capital || 300000;
            if (scoreThresholdInput) scoreThresholdInput.value = params.score_threshold || 60;
            if (maxDailyBuysInput) maxDailyBuysInput.value = params.max_daily_buys || 5;
            // ★ 单位统一为 % ✓（与保存侧**对称** ✓）；止损取**绝对值** ⇒ 控件里恒为正 ✓
            //   ⚠️ 不用 `|| 默认` 兜底 ✗✓（那会把 `0` 也当空值吞掉 ✗）⇒ 显式判 number ✓
            if (stopLossInput) {
                const _sl = params.stop_loss;
                stopLossInput.value = (typeof _sl === 'number' && Number.isFinite(_sl))
                    ? Math.abs(_sl) : 6;
            }
            if (takeProfitInput) {
                const _tp = params.take_profit;
                takeProfitInput.value = (typeof _tp === 'number' && Number.isFinite(_tp))
                    ? _tp : 30;
            }
            if (maxHoldDaysInput) maxHoldDaysInput.value = params.hold_period || 10;

            // ★★【2026-10-09 用户要求 ✓】**移动止损「回撤比例」回填** ✗→✓
            //   ⚠️ 与保存侧是**同一个 id** ✓ 且**同一个单位（%）**✗✓
            //     （历史踩过"保存/回填 id 不一致 ⇒ 看着没保存"✗）；
            //   ⚠️ `0` / 缺键**不能**用 `||` 兜底 ✗（会被当成空值 ✗）⇒ 显式判 number ✓。
            const trailingDrawdownInput = document.getElementById('params-trailing-drawdown-pct');
            if (trailingDrawdownInput) {
                const _td = params.trailing_drawdown_pct;
                trailingDrawdownInput.value =
                    (typeof _td === 'number' && Number.isFinite(_td)) ? _td : '';
            }

            // ★【2026-11-30 修复 ✓】移动止损总开关**回填**（三态：`true` / `false` / `''`）
            //   ⚠️ 不用 `_setBoolSel()` —— 它在本函数**更下方**才定义（TDZ ✗）；
            //   ⚠️ 缺键 / `null` ⇒ 回填**空** ✓（= "未配置" ⇒ 不抹掉这个语义 ✗）。
            const _etsEl = document.getElementById('params-enable-trailing-stop');
            if (_etsEl) {
                const _ets = params.enable_trailing_stop;
                _etsEl.value = (_ets === true) ? 'true' : (_ets === false ? 'false' : '');
            }

            // ★★【2026-12-18 用户要求 ✓】七态五档分组止损止盈（非默认档 12 键）回填
            //   ⚠️ 与保存侧**同一批 id**；缺键 / `null` ⇒ 回填**空**（= 继承多萌芽档）；
            //   ⚠️ 固定止损落库为负 ⇒ 控件回填取绝对值（正数）。
            const _spFill = (id, raw, abs) => {
                const el = document.getElementById(id);
                if (!el) return;
                if (typeof raw === 'number' && Number.isFinite(raw)) {
                    el.value = abs ? Math.abs(raw) : raw;
                } else {
                    el.value = '';
                }
            };
            _spFill('params-regime7-stop-bull-strong-take-profit',
                params.regime7_stop_bull_strong_take_profit, false);
            _spFill('params-regime7-stop-bull-strong-stop-loss',
                params.regime7_stop_bull_strong_stop_loss, true);
            _spFill('params-regime7-stop-bull-strong-trailing-drawdown-pct',
                params.regime7_stop_bull_strong_trailing_drawdown_pct, false);
            _spFill('params-regime7-stop-range-take-profit',
                params.regime7_stop_range_take_profit, false);
            _spFill('params-regime7-stop-range-stop-loss',
                params.regime7_stop_range_stop_loss, true);
            _spFill('params-regime7-stop-range-trailing-drawdown-pct',
                params.regime7_stop_range_trailing_drawdown_pct, false);
            _spFill('params-regime7-stop-bear-take-profit',
                params.regime7_stop_bear_take_profit, false);
            _spFill('params-regime7-stop-bear-stop-loss',
                params.regime7_stop_bear_stop_loss, true);
            _spFill('params-regime7-stop-bear-trailing-drawdown-pct',
                params.regime7_stop_bear_trailing_drawdown_pct, false);
            _spFill('params-regime7-stop-bull-weak-take-profit',
                params.regime7_stop_bull_weak_take_profit, false);
            _spFill('params-regime7-stop-bull-weak-stop-loss',
                params.regime7_stop_bull_weak_stop_loss, true);
            _spFill('params-regime7-stop-bull-weak-trailing-drawdown-pct',
                params.regime7_stop_bull_weak_trailing_drawdown_pct, false);

            // ★★【2026-10-10 用户要求 ✓】**加仓标的止损（3 键）：回填侧接线已移除** ✗ ★★
            //   用户原话 ✓："**前端去除加仓标的止损的相关设置，默认为否，不启用**" ✓
            //   · 控件已删 ✓（`index.html` ✓）⇒ 若仍在此 `getElementById` ✗ ⇒ 恒为 `null` ✗
            //     ⇒ 留下**死代码** ✓ + 触发 `test_JS引用的控件id必须真实存在` ✗ ✓ ⇒ 一并删净 ✓。
            //   · 生效状态**不会看不见** ✓：本页顶部「参数总览 → 加仓 / 止损」
            //     仍会列出这 3 项（会显示"关 · 内置默认"✓）✓。

            // 【2026-09-27 新增】模式与开关回填 ✓
            //   ⚠️ `false` 不能用 `||` 兜底 ✗（会被当成空值 ✗）⇒ 用 `=== true/false` 显式判断 ✓
            const modeSel = document.getElementById('params-backtest-mode');
            const poolSel = document.getElementById('params-pool-entry-mode');
            // ★★【2026-10-05 修复 ✓】**控件 id 写错 ⇒ 该下拉永远不回填** ✗→✓ ★★
            //   事故 ✗✓（用户反馈："回测参数保存不成功"✓ 同一类症状 ✓）：
            //     这里原本写的 id 是 `params-add-open-rise` ✗，而模板里真实的 id 是
            //     `params-enable-add-open-rise-check` ✓（= `params-` + **键名** ✓）⇒
            //     `getElementById` 恒为 `null` ⇒ `if (riseSel)` 恒假 ✗
            //     ⇒ **保存后重新进页面，该下拉永远显示默认「跟随回测模式」** ✗
            //     （而保存侧用的是**正确** id ✓ ⇒ 值其实写进 yaml 了 ✓
            //       ⇒ 表现为"看着没保存"✗✓ —— 与 `backtest_mode` 那次同一坑 ✓）。
            //   ⚠️ 约定 ✓：控件 id **一律 = `params-` + 键名（`_`→`-`）** ✗✓ ——
            //     `test_backtest_config_store.py::TestExtraKeysAllHaveFrontendControls` 守着"有控件"✓，
            //     但**守不住"JS 读的 id 与控件 id 一致"** ✗ ⇒ 故这里按约定修正 ✓。
            const riseSel = document.getElementById('params-enable-add-open-rise-check');
            if (modeSel) modeSel.value = params.backtest_mode || 'legacy';
            // ★【2026-09-29】新增 `direct`（直通入池 ✓）⇒ 回填白名单**同步扩上** ✗→✓
            //   （否则选了 direct 保存后再进页面 ⇒ 下拉回落"跟随回测模式"✗，看着像没保存 ✗）
            if (poolSel) poolSel.value = ['veto_only', 'scored', 'direct']
                .includes(params.pool_entry_mode) ? params.pool_entry_mode : '';
            if (riseSel) {
                riseSel.value = (params.enable_add_open_rise_check === true) ? 'true'
                    : (params.enable_add_open_rise_check === false ? 'false' : '');
            }
            // ★【2026-09-29 用户要求 ✓】跳过选股开关回填 ✓
            //   ⚠️ `false` **不能**用 `||` 兜底 ✗（会被当成空值 ✗）⇒ 显式判 `=== true/false` ✓；
            //   yaml 里没写（= 默认 ✓）⇒ 后端**不会**返回该键 ⇒ 回落空值（未显式设置 ✓）。
            const skipSel = document.getElementById('params-skip-selection-when-no-new-position');
            if (skipSel) {
                skipSel.value = (params.skip_selection_when_no_new_position === true) ? 'true'
                    : (params.skip_selection_when_no_new_position === false ? 'false' : '');
            }
            // ★★【2026-09-29 用户要求 ✓】**高级参数回填** ✗→✓（与保存侧**逐键对应** ✓）
            //   ⚠️ `false` / `0` **不能**用 `||` 兜底 ✗（会被当成空值 ✗）⇒ 一律显式判类型 ✓；
            //   yaml 里没写（= 走默认 ✓）⇒ 后端**不会**返回该键 ⇒ 回落空值（未显式设置 ✓）。
            const advElL = document.getElementById('params-advanced');
            if (advElL) {
                const _setSel = (id, v) => {
                    const el = document.getElementById(id);
                    if (el) el.value = (v === null || v === undefined) ? '' : String(v);
                };
                const _setBoolSel = (id, v) => {
                    const el = document.getElementById(id);
                    if (el) {
                        el.value = (v === true) ? 'true' : (v === false ? 'false' : '');
                    }
                };
                const _setNum = (id, v) => {
                    const el = document.getElementById(id);
                    if (el) {
                        el.value = (typeof v === 'number' && Number.isFinite(v)) ? v : '';
                    }
                };
                // ★【2026-11-12 ✓】复选框回填：未设置（undefined）= 走默认（启用 ✓）
                const _setChk = (id, v) => {
                    const el = document.getElementById(id);
                    if (el) {
                        el.checked = !(v === false || v === 'false' || v === 0 || v === '0');
                    }
                };
                _setBoolSel('params-enable-stock-adx-filter', params.enable_stock_adx_filter);
                // ★ 方向口径（兼容保留；旧配置值原样回显）
                _setSel('params-adx-dir-mode', params.adx_dir_mode);
                // ★★【2026-12-15 七态】原个股入场区间 / MA 参数已移除，不再回填旧控件。
                _setSel('params-index-adx-code', params.index_adx_code);
                // 大盘方向判定：未存过 ? 显式回填默认 two_day（2 日同向）
                _setSel('params-index-adx-dir-mode',
                    params.index_adx_dir_mode || 'two_day');
                _setBoolSel('params-enable-index-position-cap', params.enable_index_position_cap);
                // ★★【2026-12-15 七态】七态判定与仓位上限回填 ✓（留空/未设置 ⇒ 输入框留空 = 走默认）
                _setNum('params-regime7-adx-threshold', params.regime7_adx_threshold);
                _setNum('params-regime7-di-deadband', params.regime7_di_deadband);
                _setNum('params-regime7-di-confirm-days', params.regime7_di_confirm_days);
                _setNum('params-regime7-state-confirm-days', params.regime7_state_confirm_days);
                _setNum('params-regime7-price-lookback', params.regime7_price_lookback);
                _setNum('params-regime7-price-band', params.regime7_price_band);
                _setNum('params-regime7-ma-period', params.regime7_ma_period);
                _setNum('params-regime7-cap-range', params.regime7_cap_range);
                _setNum('params-regime7-cap-bull-sprout', params.regime7_cap_bull_sprout);
                _setNum('params-regime7-cap-bull-strong', params.regime7_cap_bull_strong);
                _setNum('params-regime7-cap-bull-weak', params.regime7_cap_bull_weak);
                _setNum('params-regime7-cap-bear-sprout', params.regime7_cap_bear_sprout);
                _setNum('params-regime7-cap-bear-strong', params.regime7_cap_bear_strong);
                _setNum('params-regime7-cap-bear-weak', params.regime7_cap_bear_weak);
                // ★【2026-11-12 ✓】板块回退已删 ⇒ 三个键不再回填 ✗✓
                // ★★【2026-10-10 用户要求 ✓】三条拥挤度应用阈值回填 ✓
                //   （yaml 里没写 = 走代码默认 90/96/99 ✓ ⇒ 后端**不返回该键** ⇒ 回落空值 ✓；
                //     ⚠️ ★ `0` 必须**原样回显** ✗✓（= 关闭 ✓）—— `_setNum` 判空用 `== null` ✓
                //     ⇒ `0` 不会被吞 ✓；改完刷新若看到空 ✗ ⇒ 说明它没真正写进 yaml ✓）
                _setNum('params-board-crowding-stop-buy-pct',
                    params.board_crowding_stop_buy_pct);
                _setNum('params-board-crowding-sell-pct',
                    params.board_crowding_sell_pct);
                // ★【2026-10-08 REQ-2026-008】池排序回填 ✓（白名单判 ⇒ 认不出值就回落"未设置"✓）
                //   ⚠️ 与保存侧是**同一个 id** ✓（历史踩过"保存/回填 id 不一致 ⇒ 看着没保存"✗）
                _setSel('params-pool-order',
                    ['added_asc', 'added_desc', 'mid_score'].includes(params.pool_order)
                        ? params.pool_order : '');
            }
        }
    } catch (error) {
        console.error('加载回测配置失败:', error);
    }
}

/**
 * 初始化日期选择器
 */
function initDatePickers() {
    // 获取当前日期
    const today = new Date();
    
    // 开始日期：重置为上个月1日
    const startDate = new Date(today.getFullYear(), today.getMonth() - 1, 1);
    
    const startDateInput = document.getElementById('start-date');
    const endDateInput = document.getElementById('end-date');
    
    if (startDateInput) {
        startDateInput.value = startDate.toISOString().split('T')[0];
    }
    
    if (endDateInput) {
        endDateInput.value = today.toISOString().split('T')[0];
    }
}

/**
 * 运行回测
 */
async function runBacktest() {
    try {
        // 收集表单数据
        const strategySelect = document.getElementById('strategy-select');
        const startDateInput = document.getElementById('start-date');
        const endDateInput = document.getElementById('end-date');
        const supportLevelSelect = document.getElementById('support-level');
        const timingStrategySelect = document.getElementById('backtest-timing-strategy');
        const backtestEngineSelect = document.getElementById('backtest-engine');
        
        // 验证表单数据
        if (!strategySelect?.value || !startDateInput?.value || !endDateInput?.value) {
            alert('请填写完整的回测执行条件');
            return;
        }
        
        // 加载保存的回测配置
        let savedParams = {  
            initial_capital: 300000,
            score_threshold: 60,
            buy_amount: 100000,
            max_daily_buys: 8,
            // ★【2026-10-09 单位统一 ✓】默认值也用**百分数** ✗✓
            //   （原 `0.05 / 0.15` 是"小数"写法 ✗ ⇒ 会与 yaml 的百分数**混用** ✗）
            stop_loss: -6,
            take_profit: 30,
            max_hold_days: 10,
            enable_friday_buy_ban: 1,
            enable_dynamic_stop_loss: 1
        };
        
        // 从后端API加载配置
        try {
            const response = await fetch('/api/trading/backtest/configs');
            if (response.ok) {
                const data = await response.json();
                if (data.success && data.data.configs && data.data.configs.length > 0) {
                    const config = data.data.configs[0];
                    savedParams = {
                        initial_capital: config.initial_capital || 300000,
                        score_threshold: config.score_threshold || 60,
                        buy_amount: config.buy_amount || 100000,
                        max_daily_buys: config.max_daily_buys || 5,
                        // ★【2026-10-09 单位统一 ✓】直接沿用**百分数** ✗✓
                        //   （原为"÷100 转小数、下面再 ×100 转回"✗ ⇒ 两次换算是纯噪声 ✗，
                        //     且与批量回测页口径不一致 ✗）
                        stop_loss: config.stop_loss || -6,
                        take_profit: config.take_profit || 30,
                        max_hold_days: config.hold_period || 10,
                        enable_friday_buy_ban: config.enable_friday_buy_ban !== 0 ? 1 : 0,
                        enable_dynamic_stop_loss: config.enable_dynamic_stop_loss !== 0 ? 1 : 0
                    };
                }
            }
        } catch (error) {
            console.error('加载回测配置失败:', error);
        }
        
        // 生成配置名称
        const configName = `${strategySelect?.value || '未知策略'}_${startDateInput?.value || ''}_${endDateInput?.value || ''}`;
        
        // 直接使用中文策略名称
        const chineseStrategyName = strategySelect?.value || '';
        
        let timingStrategy = timingStrategySelect?.value || 'turtle';
        let supportLevelMethod = 'ma20';
        
        // 处理支撑位策略的情况
        if (timingStrategy.startsWith('support_')) {
            supportLevelMethod = timingStrategy.replace('support_', '');
            timingStrategy = 'support';
        }
        
        backtestConfig = {
            config_name: configName,
            strategy_name: chineseStrategyName,  // 发送中文名称给后端
            start_date: startDateInput?.value || '',
            end_date: endDateInput?.value || '',
            initial_capital: savedParams.initial_capital,
            score_threshold: savedParams.score_threshold,
            buy_amount: savedParams.buy_amount,
            max_daily_buys: savedParams.max_daily_buys,
            support_level_method: supportLevelMethod,
            timing_strategy: timingStrategy,
            timing_params: backtestConfig.timing_params,
            // ★ 与上面**对称** ✓（`savedParams` 里已是百分数 ✓ ⇒ 直接传 ✓）
            stop_loss: savedParams.stop_loss,
            take_profit: savedParams.take_profit,
            max_hold_days: savedParams.max_hold_days,
            // 新增：周五禁买和动态止损
            enable_friday_buy_ban: savedParams.enable_friday_buy_ban !== undefined ? savedParams.enable_friday_buy_ban : 1,
            enable_dynamic_stop_loss: savedParams.enable_dynamic_stop_loss !== undefined ? savedParams.enable_dynamic_stop_loss : 1
        };
        
        // 显示加载状态
        const runBacktestBtn = document.getElementById('run-backtest-btn');
        if (runBacktestBtn) {
            runBacktestBtn.disabled = true;
            runBacktestBtn.textContent = '运行中...';
        }
        
        // 运行回测
        const response = await fetch('/api/trading/backtest/run', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify(backtestConfig)
        });
        
        if (!response.ok) {
            throw new Error('运行回测失败');
        }
        
        const data = await response.json();
        if (data.success) {
            // 直接在当前页面展示回测结果
            const result = data.data;
            displayBacktestResultOnConfigPage(result);
            
            // 直接使用返回的交易记录数据，无需再次调用API
            if (result.trades && result.trades.length > 0) {
                displayBacktestTradesOnConfigPage(result.trades);
            } else {
                // 如果没有交易记录，显示空状态
                const tradesBody = document.getElementById('backtest-trades-body');
                if (tradesBody) {
                    tradesBody.innerHTML = '<tr><td colspan="9" class="text-center">暂无交易记录</td></tr>';
                }
            }
        } else {
            throw new Error(data.message || '运行回测失败');
        }
    } catch (error) {
        console.error('运行回测失败:', error);
        alert('运行回测失败: ' + error.message);
    } finally {
        // 恢复按钮状态
        const runBacktestBtn = document.getElementById('run-backtest-btn');
        if (runBacktestBtn) {
            runBacktestBtn.disabled = false;
            runBacktestBtn.textContent = '运行回测';
        }
    }
}

/**
 * 加载回测结果
 * @param {number} resultId - 回测结果ID
 */
async function loadBacktestResult(resultId) {
    try {
        const response = await fetch(`/api/trading/backtest/results/${resultId}`);
        if (!response.ok) {
            throw new Error('加载回测结果失败');
        }
        
        const data = await response.json();
        if (data.success) {
            const result = data.data;
            displayBacktestResult(result);
            
            // 绘制收益曲线
            if (result.equity_curve) {
                const capitalHistory = result.equity_curve.map(item => item.capital);
                const dates = result.equity_curve.map(item => item.date);
                drawEquityChart(capitalHistory, dates);
            }
            
            // 加载交易记录
            loadBacktestTrades(resultId);
        } else {
            throw new Error(data.message || '加载回测结果失败');
        }
    } catch (error) {
        console.error('加载回测结果失败:', error);
        showResultsEmptyState('加载回测结果失败: ' + error.message);
    }
}

/**
 * 显示回测结果
 * @param {Object} result - 回测结果数据
 */
function displayBacktestResult(result) {
    // 择时策略中文名称映射
    const timingStrategyNames = {
        'turtle': '海龟策略',
        'turtle_plus': '海龟plus',
        'rsi': 'RSI策略',
        'bollinger': '布林带策略',
        'support': '支撑位策略',
        'macd_bollinger': '顺势宝',
        'uptrend_pullback': '趋势回调缩量策略'
    };
    
    // 获取择时策略显示名称
    const timingStrategyDisplay = timingStrategyNames[result.support_level_method] || result.support_level_method || '支撑位策略';
    
    const resultsContainer = document.getElementById('backtest-results-container');
    if (resultsContainer) {
        resultsContainer.innerHTML = `
            <div class="card">
                <div class="card-header">
                    <h3>回测结果</h3>
                </div>
                <div class="card-body">
                    <div class="grid grid-cols-2 gap-4">
                        <div class="form-group">
                            <label>策略名称</label>
                            <input type="text" value="${result.strategy_name || ''}" disabled>
                        </div>
                        <div class="form-group">
                            <label>回测期间</label>
                            <input type="text" value="${result.start_date || ''} 至 ${result.end_date || ''}" disabled>
                        </div>
                        <div class="form-group">
                            <label>择时策略</label>
                            <input type="text" value="${timingStrategyDisplay}" disabled>
                        </div>
                        <div class="form-group">
                            <label>初始资金</label>
                            <input type="text" value="${result.initial_capital || 0}" disabled>
                        </div>
                        <div class="form-group">
                            <label>最终资金</label>
                            <input type="text" value="${(result.final_capital || 0).toFixed(2)}" disabled>
                        </div>
                        <div class="form-group">
                            <label>总收益率</label>
                            <input type="text" value="${(result.total_return || 0).toFixed(2)}%" disabled>
                        </div>
                        <div class="form-group">
                            <label>胜率</label>
                            <input type="text" value="${(result.win_rate || 0).toFixed(2)}%" disabled>
                        </div>
                        <div class="form-group">
                            <label>平均收益率</label>
                            <input type="text" value="${(result.avg_return || 0).toFixed(2)}%" disabled>
                        </div>
                        <div class="form-group">
                            <label>盈亏比</label>
                            <input type="text" value="${(result.profit_loss_ratio || 0).toFixed(2)}" disabled>
                        </div>
                        <div class="form-group">
                            <label>最大回撤</label>
                            <input type="text" value="${(result.max_drawdown || 0).toFixed(2)}%" disabled>
                        </div>
                        <div class="form-group">
                            <label>夏普比率</label>
                            <input type="text" value="${(result.sharpe_ratio || 0).toFixed(2)}" disabled>
                        </div>
                        <div class="form-group">
                            <label>波动率</label>
                            <input type="text" value="${(result.volatility || 0).toFixed(2)}%" disabled>
                        </div>
                        <div class="form-group">
                            <label>索提诺比率</label>
                            <input type="text" value="${(result.sortino_ratio || 0).toFixed(2)}" disabled>
                        </div>
                        <div class="form-group">
                            <label>总交易次数</label>
                            <input type="text" value="${result.total_trades || 0}" disabled>
                        </div>
                        <div class="form-group">
                            <label>盈利交易次数</label>
                            <input type="text" value="${result.winning_trades || 0}" disabled>
                        </div>
                        <div class="form-group">
                            <label>亏损交易次数</label>
                            <input type="text" value="${result.losing_trades || 0}" disabled>
                        </div>
                        <div class="form-group">
                            <label>平均持有天数</label>
                            <input type="text" value="${(result.avg_hold_days || 0).toFixed(2)}" disabled>
                        </div>
                    </div>
                </div>
            </div>
        `;
    }
}

/**
 * 加载回测交易记录
 * @param {number} resultId - 回测结果ID
 */
async function loadBacktestTrades(resultId) {
    try {
        const response = await fetch(`/api/trading/backtest/results/${resultId}/trades`);
        if (!response.ok) {
            throw new Error('加载交易记录失败');
        }
        
        const data = await response.json();
        if (data.success) {
            const trades = data.data.trades;
            displayBacktestTrades(trades);
        } else {
            throw new Error(data.message || '加载交易记录失败');
        }
    } catch (error) {
        console.error('加载交易记录失败:', error);
        alert('加载交易记录失败: ' + error.message);
    }
}

/**
 * 显示回测交易记录
 * @param {Array} trades - 交易记录数组
 */
function displayBacktestTrades(trades) {
    const tradesContainer = document.getElementById('backtest-trades-container');
    if (tradesContainer) {
        if (trades.length === 0) {
            tradesContainer.innerHTML = `
                <div class="card">
                    <div class="card-header">
                        <h3>交易记录</h3>
                    </div>
                    <div class="card-body">
                        <p class="text-center">暂无交易记录</p>
                    </div>
                </div>
            `;
        } else {
            tradesContainer.innerHTML = `
                <div class="card">
                    <div class="card-header">
                        <h3>交易记录</h3>
                    </div>
                    <div class="card-body">
                        <div class="overflow-x-auto">
                            <table class="table">
                                <thead>
                                    <tr>
                                        <th>股票代码</th>
                                        <th>股票名称</th>
                                        <th>买入日期</th>
                                        <th>买入价格</th>
                                        <th>卖出日期</th>
                                        <th>卖出价格</th>
                                        <th>收益率</th>
                                        <th>交易类型</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    ${trades.map(trade => `
                                        <tr>
                                            <td><a href="${trade.detail_url || 'javascript:void(0)'}" onclick="viewStockDetail('${trade.stock_code}'); return false;" class="stock-link" style="color: #2563eb; text-decoration: none; cursor: pointer; font-weight: 600;">${trade.stock_code}</a></td>
                                            <td>${trade.stock_name || ''}</td>
                                            <td>${trade.buy_date || ''}</td>
                                            <td>${trade.buy_price || 0}</td>
                                            <td>${trade.sell_date || ''}</td>
                                            <td>${trade.sell_price || 0}</td>
                                            <td class="${(trade.return_rate || 0) >= 0 ? 'text-green-500' : 'text-red-500'}">
                                                ${(trade.return_rate || 0).toFixed(2)}%
                                            </td>
                                            <td>${trade.sell_type || trade.trade_type || 'normal'}</td>
                                        </tr>
                                    `).join('')}
                                </tbody>
                            </table>
                        </div>
                    </div>
                </div>
            `;
        }
    }
}

/**
 * 加载回测历史记录
 */
async function loadBacktestHistory() {
    try {
        console.log('开始加载回测历史...');
        const response = await fetch('/api/trading/backtest/results');
        console.log('API 响应状态:', response.status);
        
        if (!response.ok) {
            throw new Error(`HTTP 错误! 状态: ${response.status}`);
        }
        
        const data = await response.json();
        console.log('API 返回数据:', data);
        
        if (data.success) {
            const results = data.data.results || [];
            console.log('回测结果数量:', results.length);
            displayBacktestHistory(results);
        } else {
            throw new Error(data.message || '加载回测历史失败');
        }
    } catch (error) {
        console.error('加载回测历史失败:', error);
        showHistoryEmptyState('加载回测历史失败: ' + error.message);
    }
}

/**
 * 显示回测历史记录
 * @param {Array} results - 回测结果数组
 */
function displayBacktestHistory(results) {
    // 择时策略中文名称映射
    const timingStrategyNames = {
        'turtle': '海龟策略',
        'turtle_plus': '海龟plus',
        'rsi': 'RSI策略',
        'bollinger': '布林带策略',
        'support': '支撑位策略',
        'macd_bollinger': '顺势宝',
        'uptrend_pullback': '趋势回调缩量策略'
    };
    
    const historyBody = document.getElementById('backtest-history-body');
    if (historyBody) {
        if (results.length === 0) {
            historyBody.innerHTML = '<tr><td colspan="12" class="loading">暂无回测历史记录</td></tr>';
        } else {
            historyBody.innerHTML = results.map(result => {
                // 获取择时策略显示名称
                const timingStrategyDisplay = timingStrategyNames[result.support_level_method] || result.support_level_method || '支撑位策略';
                return `
                <tr>
                    <td>${result.strategy_name || ''}</td>
                    <td>${timingStrategyDisplay}</td>
                    <td>${result.start_date || ''}</td>
                    <td>${result.end_date || ''}</td>
                    <td>${result.created_at ? formatDateTime(result.created_at) : ''}</td>
                    <td class="${result.total_return >= 0 ? 'text-green-500' : 'text-red-500'}">
                        ${(result.total_return || 0).toFixed(2)}%
                    </td>
                    <td>${(result.win_rate || 0).toFixed(2)}%</td>
                    <td>${(result.profit_loss_ratio || 0).toFixed(2)}</td>
                    <td>${(result.max_drawdown || 0).toFixed(2)}%</td>
                    <td>${(result.sharpe_ratio || 0).toFixed(2)}</td>
                    <td>
                        <button class="btn btn-primary btn-sm" onclick="viewBacktestResult(${result.id})">
                            查看
                        </button>
                    </td>
                    <td>
                        <button class="btn btn-success btn-sm" onclick="exportBacktestResult(${result.id})" title="导出Excel">
                            📥 导出
                        </button>
                    </td>
                    <td>
                        <button class="btn btn-danger btn-sm" onclick="deleteBacktestResult(${result.id})" title="删除回测结果">
                            🗑️ 删除
                        </button>
                    </td>
                </tr>
            `}).join('');
        }
    }
}

/**
 * 删除回测结果
 * @param {number} resultId - 回测结果ID
 */
export async function deleteBacktestResult(resultId) {
    try {
        // 确认删除操作
        if (!confirm('确定要删除这条回测结果吗？此操作不可撤销！')) {
            return;
        }

        const response = await fetch(`/api/trading/backtest/results/${resultId}`, {
            method: 'DELETE',
            headers: {
                'Content-Type': 'application/json'
            }
        });

        const data = await response.json();
        if (data.success) {
            showAlert('删除回测结果成功', 'success');
            // 刷新回测历史列表
            loadBacktestHistory();
        } else {
            throw new Error(data.message || '删除失败');
        }
    } catch (error) {
        console.error('删除回测结果失败:', error);
        showAlert('删除回测结果失败: ' + error.message, 'error');
    }
}

/**
 * 导出回测结果为Excel
 * @param {number} resultId - 回测结果ID
 */
export async function exportBacktestResult(resultId) {
    try {
        // 显示加载提示
        showAlert('正在导出回测报告...', 'info');
        
        const response = await fetch(`/api/trading/backtest/results/${resultId}/export`);
        
        if (response.ok) {
            // 获取文件名
            const contentDisposition = response.headers.get('Content-Disposition');
            let filename = '回测报告.xlsx';
            if (contentDisposition) {
                const match = contentDisposition.match(/filename="([^"]+)"/);
                if (match && match[1]) {
                    filename = decodeURIComponent(match[1]);
                }
            }
            
            // 下载文件
            const blob = await response.blob();
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = filename;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            window.URL.revokeObjectURL(url);
            
            showAlert('导出成功', 'success');
        } else {
            const data = await response.json().catch(() => ({}));
            throw new Error(data.message || '导出失败');
        }
    } catch (error) {
        console.error('导出回测结果失败:', error);
        showAlert('导出失败: ' + error.message, 'error');
    }
}

/**
 * 查看回测结果
 * @param {number} resultId - 回测结果ID
 */
export function viewBacktestResult(resultId) {
    // 显示模态框
    const modal = document.getElementById('backtest-result-modal');
    if (modal) {
        modal.style.display = 'block';
    }
    
    // 加载回测结果到模态框
    loadBacktestResultInModal(resultId);
}

/**
 * 关闭回测结果模态框
 */
export function closeBacktestModal() {
    const modal = document.getElementById('backtest-result-modal');
    if (modal) {
        modal.style.display = 'none';
    }
}

/**
 * 在模态框中加载回测结果
 * @param {number} resultId - 回测结果ID
 */
async function loadBacktestResultInModal(resultId) {
    try {
        const response = await fetch(`/api/trading/backtest/results/${resultId}`);
        if (!response.ok) {
            throw new Error('加载回测结果失败');
        }
        
        const data = await response.json();
        if (data.success) {
            const result = data.data;
            displayBacktestResultInModal(result);
            
            // 绘制收益曲线
            if (result.equity_curve) {
                const capitalHistory = result.equity_curve.map(item => item.capital);
                const dates = result.equity_curve.map(item => item.date);
                drawEquityChartInModal(capitalHistory, dates);
            }
            
            // 加载交易记录
            loadBacktestTradesInModal(resultId);

            // ★【2026-10-10 用户要求 ✓】**原先此处会异步加载「参数总览（当前生效值）」卡** ✗
            //   用户原话 ✓："**不需要重复展示，请去除**" ✓
            //   ⇒ 卡片 + 加载器 + 调用点**一并删净** ✗✓（只删卡会留死代码 ✗）；
            //     该次回测的参数看上方「本次回测的参数设置」✓（那是历史值 ✓，别处看不到 ✓）。
        } else {
            throw new Error(data.message || '加载回测结果失败');
        }
    } catch (error) {
        console.error('加载回测结果失败:', error);
        alert('加载回测结果失败: ' + error.message);
        closeBacktestModal();
    }
}

/**
 * 在模态框中显示回测结果
 * @param {Object} result - 回测结果数据
 */
function displayBacktestResultInModal(result) {
    const resultsContainer = document.getElementById('modal-backtest-results-container');
    if (resultsContainer) {
        resultsContainer.innerHTML = `
            <div class="card" style="margin-bottom: 20px;">
                <div class="card-header">
                    <h3>回测概览</h3>
                </div>
                <div class="card-body">
                    <!-- 第一行：基本信息 -->
                    <div style="display: flex; gap: 15px; margin-bottom: 15px; flex-wrap: wrap;">
                        <div class="form-group" style="flex: 1; min-width: 200px;">
                            <label>策略名称</label>
                            <input type="text" value="${result.strategy_name || ''}" disabled>
                        </div>
                        <div class="form-group" style="flex: 1; min-width: 200px;">
                            <label>回测期间</label>
                            <input type="text" value="${result.start_date || ''} 至 ${result.end_date || ''}" disabled>
                        </div>
                        <div class="form-group" style="flex: 1; min-width: 200px;">
                            <label>择时策略</label>
                            <input type="text" value="${result.support_level_method || ''}" disabled>
                        </div>
                    </div>
                    
                    <!-- 第二行：资金信息 -->
                    <div style="display: flex; gap: 15px; margin-bottom: 15px; flex-wrap: wrap;">
                        <div class="form-group" style="flex: 1; min-width: 150px;">
                            <label>初始资金</label>
                            <input type="text" value="${result.initial_capital || 0}" disabled>
                        </div>
                        <div class="form-group" style="flex: 1; min-width: 150px;">
                            <label>最终资金</label>
                            <input type="text" value="${(result.final_capital || 0).toFixed(2)}" disabled>
                        </div>
                        <div class="form-group" style="flex: 1; min-width: 150px;">
                            <label>总收益率</label>
                            <input type="text" value="${(result.total_return || 0).toFixed(2)}%" disabled>
                        </div>
                        <div class="form-group" style="flex: 1; min-width: 150px;">
                            <label>最大回撤</label>
                            <input type="text" value="${(result.max_drawdown || 0).toFixed(2)}%" disabled>
                        </div>
                    </div>
                    
                    <!-- 第三行：交易统计 -->
                    <div style="display: flex; gap: 15px; margin-bottom: 15px; flex-wrap: wrap;">
                        <div class="form-group" style="flex: 1; min-width: 150px;">
                            <label>胜率</label>
                            <input type="text" value="${(result.win_rate || 0).toFixed(2)}%" disabled>
                        </div>
                        <div class="form-group" style="flex: 1; min-width: 150px;">
                            <label>平均收益率</label>
                            <input type="text" value="${(result.avg_return || 0).toFixed(2)}%" disabled>
                        </div>
                        <div class="form-group" style="flex: 1; min-width: 150px;">
                            <label>盈亏比</label>
                            <input type="text" value="${(result.profit_loss_ratio || 0).toFixed(2)}" disabled>
                        </div>
                        <div class="form-group" style="flex: 1; min-width: 150px;">
                            <label>总交易次数</label>
                            <input type="text" value="${result.total_trades || 0}" disabled>
                        </div>
                    </div>
                    
                    <!-- 第四行：风险指标 -->
                    <div style="display: flex; gap: 15px; margin-bottom: 15px; flex-wrap: wrap;">
                        <div class="form-group" style="flex: 1; min-width: 150px;">
                            <label>夏普比率</label>
                            <input type="text" value="${(result.sharpe_ratio || 0).toFixed(2)}" disabled>
                        </div>
                        <div class="form-group" style="flex: 1; min-width: 150px;">
                            <label>索提诺比率</label>
                            <input type="text" value="${(result.sortino_ratio || 0).toFixed(2)}" disabled>
                        </div>
                        <div class="form-group" style="flex: 1; min-width: 150px;">
                            <label>波动率</label>
                            <input type="text" value="${(result.volatility || 0).toFixed(2)}%" disabled>
                        </div>
                        <div class="form-group" style="flex: 1; min-width: 150px;">
                            <label>盈利交易次数</label>
                            <input type="text" value="${result.winning_trades || 0}" disabled>
                        </div>
                    </div>
                    
                    <!-- 第五行：其他统计 -->
                    <div style="display: flex; gap: 15px; flex-wrap: wrap;">
                        <div class="form-group" style="flex: 1; min-width: 150px;">
                            <label>亏损交易次数</label>
                            <input type="text" value="${result.losing_trades || 0}" disabled>
                        </div>
                        <div class="form-group" style="flex: 1; min-width: 150px;">
                            <label>平均持有天数</label>
                            <input type="text" value="${(result.avg_hold_days || 0).toFixed(2)}" disabled>
                        </div>
                    </div>
                </div>
            </div>
            
            ${result.params_snapshot ? `
            <!-- ★★【2026-10-03 用户要求 ✓】本次回测的「**主要参数设置情况**」 ✗→✓
                 来源 ✓：trading/backtest_engine.py::build_param_snapshot ✓
                   ⇒ 与「回测参数」日志**同一份** ✓（日志里看到的 = 这里显示的 ✓）；
                 为什么要看它 ✗✓：两次回测收益不同时，**先看这里**就能定位
                   "是哪项参数变了" ✓（此前只能翻日志 + 手查 yaml ✗✓）。
                 ⚠️ timing_params 单独补打 ✗✓ —— 海龟参数（n_entry / n_exit / atr_period ✓）
                   不在文本快照里 ✓，但它恰恰是最常被调的一项 ✗。
                 ⚠️【2026-10-04 修复 ✓】**本注释内严禁反引号** ✗✓ —— 本块位于**模板字符串**
                   内部 ✗（外层是反引号包裹的 HTML 串 ✓），而反引号会**提前结束模板串** ✗
                   ⇒ 整个模块**语法错误** ✗ ⇒ 浏览器报「加载模块失败，请刷新页面重试」✗✓
                   （实测发生 ✓）。⇒ 以后此块注释请用普通文字 ✓
                   （旁边 router_config 那块同样没有反引号 ✓）。 -->
            <div class="card" style="margin-bottom: 20px;">
                <div class="card-header">
                    <h3>本次回测的参数设置</h3>
                </div>
                <div class="card-body">
                    <pre style="white-space: pre-wrap; margin: 0; font-size: 13px; line-height: 1.8; color: #334155; font-family: inherit;">${(() => {
                        try {
                            const s = JSON.parse(result.params_snapshot);
                            const tp = (s.timing_params && Object.keys(s.timing_params).length)
                                ? ('\n\n择时策略: ' + (s.timing_strategy || '-')
                                   + '\n择时参数: ' + JSON.stringify(s.timing_params, null, 2))
                                : '';
                            return String(s.text || result.params_snapshot) + tp;
                        } catch (e) {
                            return String(result.params_snapshot);
                        }
                    })().replace(/&/g, '&amp;').replace(/</g, '&lt;')}</pre>
                </div>
            </div>` : ''}

            <!-- ★★【2026-10-10 用户要求 ✓】「参数总览（当前生效值 · 来源）」**整块移除** ✗→✓ ★★
                 用户原话 ✓："**不需要重复展示，请去除**" ✓（截图 = 本详情里该卡 ✓）。
                 为什么是**这张**该走 ✗✓：它与上方「本次回测的参数设置」**内容重叠** ✗ ——
                   那张是**该次回测的历史值** ✓（别处看不到 ✓，是这张的唯一价值 ✓）；
                   本卡是**当前配置** ✗ ⇒ 在「回测参数」页随时能看 ✓ ⇒ 放在历史详情里
                   既是重复 ✗、又容易误读成"那次回测的参数"✗✓（本卡原文案已自认这点 ✓）。
                 ⚠️ 连带**删净** ✗✓：渲染器 renderParamOverview / _poEsc、
                   加载器 loadParamOverviewToDetail、以及本处的调用点 ✓
                   （只删卡片会留下死代码 ✗ —— 与"加仓标的止损控件"那次同规矩 ✓）。
                 ⚠️ 后端 /api/trading/backtest/configs 的 param_overview **保留** ✗✓
                   （真值仍算 ✓ ⇒ 以后想换个地方展示 ⇒ 只需补前端 ✓）；
                   ⚠️⚠️ 本注释在**模板串内** ✗✓ ⇒ **一律不得出现反引号** ✗✗
                     （会提前结束模板串 ⇒ 整模块语法错误 ⇒ 页面报「加载模块失败」✗✓；
                       2026-10-10 我刚踩过一次 ✓，当场被守卫抓住 ✓）；
                   后端守卫照旧有效 ✓（utils/backtest_param_overview.py 未动 ✓）。
                 反向锁 ✓：test_backtest_param_snapshot_saved.py
                   ::TestParamOverviewRemoved ✓（防它哪天又"长"回来 ✗）。 -->

            ${result.router_config ? `
            <!-- 选股/择时条件（各档位配置）——自适应回测保存时持久化 -->
            <div class="card" style="margin-bottom: 20px;">
                <div class="card-header">
                    <h3>选股/择时条件（各档位配置）</h3>
                </div>
                <div class="card-body">
                    <pre style="white-space: pre-wrap; margin: 0; font-size: 13px; line-height: 1.8; color: #334155; font-family: inherit;">${String(result.router_config).replace(/&/g, '&amp;').replace(/</g, '&lt;')}</pre>
                </div>
            </div>` : ''}
            
            <!-- 收益曲线图表 -->
            <div class="card" style="margin-bottom: 20px;">
                <div class="card-header">
                    <h3>收益曲线</h3>
                </div>
                <div class="card-body">
                    <!-- 【2026-09-20】Chart.js 标准写法：外层固定高度定位容器。
                         原为 canvas 内联 height（只改显示盒、不改绘制缓冲）→ 父容器高度自适应
                         时画布缓冲为 0 → 图表一片空白。 -->
                    <div style="position:relative; height:300px; width:100%;">
                        <canvas id="modal-backtest-equity-chart"></canvas>
                    </div>
                </div>
            </div>
        `;
    }
}

/**
 * 在模态框中加载回测交易记录
 * @param {number} resultId - 回测结果ID
 */
async function loadBacktestTradesInModal(resultId) {
    try {
        const response = await fetch(`/api/trading/backtest/results/${resultId}/trades`);
        if (!response.ok) {
            throw new Error('加载交易记录失败');
        }
        
        const data = await response.json();
        if (data.success) {
            const trades = data.data.trades;
            displayBacktestTradesInModal(trades);
        } else {
            throw new Error(data.message || '加载交易记录失败');
        }
    } catch (error) {
        console.error('加载交易记录失败:', error);
        alert('加载交易记录失败: ' + error.message);
    }
}

/**
 * 在模态框中显示回测交易记录
 * @param {Array} trades - 交易记录数组
 */
function displayBacktestTradesInModal(trades) {
    const tradesContainer = document.getElementById('modal-backtest-trades-container');
    if (tradesContainer) {
        if (trades.length === 0) {
            tradesContainer.innerHTML = `
                <div class="card">
                    <div class="card-header">
                        <h3>交易记录</h3>
                    </div>
                    <div class="card-body">
                        <p class="text-center">暂无交易记录</p>
                    </div>
                </div>
            `;
        } else {
            tradesContainer.innerHTML = `
                <div class="card">
                    <div class="card-header">
                        <h3>交易记录</h3>
                    </div>
                    <div class="card-body">
                        <div class="overflow-x-auto">
                            <table class="table">
                                <thead>
                                    <tr>
                                        <th>股票代码</th>
                                        <th>股票名称</th>
                                        <th>买入日期</th>
                                        <th>买入价格</th>
                                        <th>卖出日期</th>
                                        <th>卖出价格</th>
                                        <th>收益率</th>
                                        <th>交易类型</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    ${trades.map(trade => `
                                        <tr>
                                            <td><a href="${trade.detail_url || 'javascript:void(0)'}" onclick="viewStockDetail('${trade.stock_code}'); return false;" class="stock-link" style="color: #2563eb; text-decoration: none; cursor: pointer; font-weight: 600;">${trade.stock_code}</a></td>
                                            <td>${trade.stock_name}</td>
                                            <td>${trade.buy_date}</td>
                                            <td>${trade.buy_price}</td>
                                            <td>${trade.sell_date}</td>
                                            <td>${trade.sell_price}</td>
                                            <td class="${trade.return_rate >= 0 ? 'text-green-500' : 'text-red-500'}">
                                                ${trade.return_rate.toFixed(2)}%
                                            </td>
                                            <td>${trade.sell_type}</td>
                                        </tr>
                                    `).join('')}
                                </tbody>
                            </table>
                        </div>
                    </div>
                </div>
            `;
        }
    }
}

/**
 * 显示结果页面空状态
 * @param {string} message - 提示信息
 */
function showResultsEmptyState(message) {
    const resultsContainer = document.getElementById('backtest-results-container');
    const tradesContainer = document.getElementById('backtest-trades-container');
    
    if (resultsContainer) {
        resultsContainer.innerHTML = `
            <div class="card">
                <div class="card-header">
                    <h3>回测结果</h3>
                </div>
                <div class="card-body">
                    <p class="text-center">${message}</p>
                </div>
            </div>
        `;
    }
    
    if (tradesContainer) {
        tradesContainer.innerHTML = '';
    }
}

/**
 * 显示历史页面空状态
 * @param {string} message - 提示信息
 */
function showHistoryEmptyState(message) {
    const historyBody = document.getElementById('backtest-history-body');
    if (historyBody) {
        historyBody.innerHTML = `<tr><td colspan="11" class="loading">${message}</td></tr>`;
    }
}

/**
 * 搜索回测历史
 */
export async function searchBacktestHistory() {
    try {
        const strategyFilter = document.getElementById('backtest-history-strategy-filter');
        const dateInput = document.getElementById('backtest-history-date');
        
        const params = new URLSearchParams();
        if (strategyFilter?.value) params.append('strategy', strategyFilter.value);
        if (dateInput?.value) params.append('created_date', dateInput.value);
        
        const queryString = params.toString();
        const url = `/api/trading/backtest/results${queryString ? `?${queryString}` : ''}`;
        
        const response = await fetch(url);
        if (!response.ok) {
            throw new Error('搜索回测历史失败');
        }
        
        const data = await response.json();
        if (data.success) {
            const results = data.data.results;
            displayBacktestHistory(results);
        } else {
            throw new Error(data.message || '搜索回测历史失败');
        }
    } catch (error) {
        console.error('搜索回测历史失败:', error);
        showHistoryEmptyState('搜索回测历史失败: ' + error.message);
    }
}

/**
 * 在策略回测页面显示回测结果
 * @param {Object} result - 回测结果数据
 */
function displayBacktestResultOnConfigPage(result) {
    // 显示结果容器
    const resultContainer = document.getElementById('backtest-result-container');
    if (resultContainer) {
        resultContainer.style.display = 'block';
    }
    
    // 更新绩效指标卡片
    const totalReturnEl = document.getElementById('backtest-total-return');
    const winRateEl = document.getElementById('backtest-win-rate');
    const profitLossRatioEl = document.getElementById('backtest-profit-loss-ratio');
    const maxDrawdownEl = document.getElementById('backtest-max-drawdown');
    const sharpeRatioEl = document.getElementById('backtest-sharpe-ratio');
    
    if (totalReturnEl) totalReturnEl.textContent = `${(result.total_return || 0).toFixed(2)}%`;
    if (winRateEl) winRateEl.textContent = `${(result.win_rate || 0).toFixed(2)}%`;
    if (profitLossRatioEl) profitLossRatioEl.textContent = (result.profit_loss_ratio || 0).toFixed(2);
    if (maxDrawdownEl) maxDrawdownEl.textContent = `${(result.max_drawdown || 0).toFixed(2)}%`;
    if (sharpeRatioEl) sharpeRatioEl.textContent = (result.sharpe_ratio || 0).toFixed(2);
    
    // 更新温度约束统计
    const tempStatsEl = document.getElementById('temp-constraint-stats');
    if (tempStatsEl && result.temp_constraint_stats) {
        const stats = result.temp_constraint_stats;
        if (stats.enabled) {
            tempStatsEl.style.display = 'block';
            const modeNames = {'count': '数量', 'position': '仓位', 'both': '两者'};
            document.getElementById('temp-stats-mode').textContent = modeNames[stats.mode] || stats.mode || '--';
            document.getElementById('temp-stats-constrained').textContent = `${stats.days_constrained || 0}天`;
            document.getElementById('temp-stats-banned').textContent = `${stats.days_banned || 0}天`;
            document.getElementById('temp-stats-position').textContent = `${((stats.avg_position_applied || 0) * 100).toFixed(0)}%`;
            document.getElementById('temp-stats-count').textContent = `${stats.constrained_by_count || 0}天`;
            document.getElementById('temp-stats-pos').textContent = `${stats.constrained_by_position || 0}天`;
        } else {
            tempStatsEl.style.display = 'none';
        }
    } else if (tempStatsEl) {
        tempStatsEl.style.display = 'none';
    }
    
    // 绘制收益曲线
    // 注意：result 中没有 capital_history 和 dates，需要从 equity_curve 中提取
    if (result.equity_curve && result.equity_curve.length > 0) {
        const capitalHistory = result.equity_curve.map(item => item.capital);
        const dates = result.equity_curve.map(item => item.date);
        drawEquityChart(capitalHistory, dates);
    } else if (result.capital_history && result.capital_history.length > 0) {
        // 如果没有 equity_curve，尝试使用 capital_history 和 dates（备用方案）
        drawEquityChart(result.capital_history, result.dates || []);
    } else {
        // 如果没有任何收益曲线数据，显示提示信息
        console.warn('没有收益曲线数据');
        const ctx = document.getElementById('backtest-equity-chart');
        if (ctx && ctx.parentElement) {
            ctx.parentElement.innerHTML = '<div style="text-align: center; padding: 40px; color: #6b7280;">暂无收益曲线数据</div>';
        }
    }
}

/**
 * 绘制收益曲线
 * @param {Array} capitalHistory - 资金历史
 * @param {Array} dates - 日期列表
 */
function drawEquityChart(capitalHistory, dates) {
    // 检查数据有效性
    if (!capitalHistory || capitalHistory.length === 0 || !dates || dates.length === 0) {
        console.warn('收益曲线数据为空，无法绘制图表');
        const ctx = document.getElementById('backtest-equity-chart');
        if (ctx) {
            const parent = ctx.parentElement;
            if (parent) {
                parent.innerHTML = '<div style="text-align: center; padding: 40px; color: #6b7280;">暂无收益曲线数据</div>';
            }
        }
        return;
    }
    
    const ctx = document.getElementById('backtest-equity-chart');
    if (!ctx) {
        console.error('找不到图表容器元素');
        return;
    }
    
    // 销毁旧图表
    if (window.equityChart) {
        window.equityChart.destroy();
    }
    
    // 准备数据
    const labels = dates.map(date => {
        if (date instanceof Date) {
            return date.toISOString().split('T')[0];
        }
        return date;
    });
    
    // 计算收益率
    const initialCapital = capitalHistory[0] || 1000000;
    const returns = capitalHistory.map(capital => {
        return ((capital - initialCapital) / initialCapital) * 100;
    });
    
    // 创建新图表
    try {
        if (!window.Chart) { throw new Error('图表库(Chart.js)未加载'); }
        window.equityChart = new window.Chart(ctx, {
            type: 'line',
            data: {
                labels: labels,
                datasets: [{
                    label: '收益率 (%)',
                    data: returns,
                    borderColor: '#3b82f6',
                    backgroundColor: 'rgba(59, 130, 246, 0.1)',
                    borderWidth: 2,
                    fill: true,
                    tension: 0.4
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: 'top',
                    },
                    tooltip: {
                        mode: 'index',
                        intersect: false
                    }
                },
                scales: {
                    y: {
                        beginAtZero: true,
                        title: {
                            display: true,
                            text: '收益率 (%)'
                        }
                    },
                    x: {
                        title: {
                            display: true,
                            text: '日期'
                        }
                    }
                }
            }
        });
    } catch (error) {
        console.error('绘制收益曲线失败:', error);
    }
}

/**
 * 在模态框中绘制收益曲线
 * @param {Array} capitalHistory - 资金历史
 * @param {Array} dates - 日期列表
 */
function _backtestChartHint() {
    const box = document.getElementById('modal-backtest-results-container');
    if (!box || document.getElementById('backtest-chart-hint')) return;
    const div = document.createElement('div');
    div.id = 'backtest-chart-hint';
    div.className = 'card';
    div.style.marginBottom = '20px';
    div.innerHTML = '<div class="card-header"><h3>收益曲线</h3></div>'
        + '<div class="card-body" style="color:#b45309;font-size:13px;">'
        + '⚠️ 图表库（Chart.js）未加载。项目已内置本地副本（无需联网），'
        + '请按 <b>F5</b> 重新加载页面；其余回测数据不受影响。</div>';
    box.appendChild(div);
}

function drawEquityChartInModal(capitalHistory, dates) {
    // 【2026-09-20 修复】Chart.js 由 CDN 引入，若未加载/被网络阻断，
    //   原实现用裸标识符 `new Chart(...)` 会抛 "Chart is not defined" →
    //   被 loadBacktestResultInModal 的 try 兜住 → 整个详情报"加载回测结果失败"。
    //   现：改用 window.Chart（ES 模块下更稳妥）+ 缺库时只提示、不阻断详情加载。
    if (!window.Chart) {
        // 【2026-09-20】自愈：缺库时动态加载**项目内置**的本地 Chart.js，加载完成后重绘本图。
        //   注意：不依赖 dashboard_stats.js（可能未加载或未更新），此处自带加载逻辑，
        //   因此只要页面重新加载过（F5）就一定能画出来，且**无需联网**。
        if (window.ensureChartJs) {
            window.ensureChartJs(function () { drawEquityChartInModal(capitalHistory, dates); });
            return;
        }
        if (!window.__backtestChartLoading) {
            window.__backtestChartLoading = true;
            const s = document.createElement('script');
            s.src = '/static/js/lib/chart.umd.min.js';
            s.onload = function () {
                window.__backtestChartLoading = false;
                if (window.Chart) {
                    drawEquityChartInModal(capitalHistory, dates);   // 加载成功 → 重绘
                } else {
                    _backtestChartHint();
                }
            };
            s.onerror = function () { window.__backtestChartLoading = false; _backtestChartHint(); };
            document.head.appendChild(s);
            return;
        }
        _backtestChartHint();
        return;
    }
    const ctx = document.getElementById('modal-backtest-equity-chart');
    if (!ctx) {
        // 如果模态框中没有图表元素，添加一个
        const modalContent = document.getElementById('modal-backtest-results-container');
        if (modalContent) {
            modalContent.innerHTML += `
                <div class="card" style="margin-bottom: 20px;">
                    <div class="card-header">
                        <h3>收益曲线</h3>
                    </div>
                    <div class="card-body">
                        <!-- 【2026-09-20】同上：固定高度定位容器（否则画布缓冲为 0 → 图表空白） -->
                        <div style="position:relative; height:300px; width:100%;">
                            <canvas id="modal-backtest-equity-chart"></canvas>
                        </div>
                    </div>
                </div>
            `;
        }
    }
    
    const _canvasEl = document.getElementById('modal-backtest-equity-chart');
    if (!_canvasEl) {   // 【2026-09-20】兜底：画布不存在时不再抛错中断整个详情加载
        console.warn('[回测详情] 未找到收益曲线画布，跳过绘制');
        return;
    }
    const chartCtx = _canvasEl.getContext('2d');
    
    // 销毁旧图表
    if (window.modalEquityChart) {
        window.modalEquityChart.destroy();
    }
    
    // 准备数据
    const labels = dates.map(date => {
        if (date instanceof Date) {
            return date.toISOString().split('T')[0];
        }
        return date;
    });
    
    // 计算收益率
    const initialCapital = capitalHistory[0] || 1000000;
    const returns = capitalHistory.map(capital => {
        return ((capital - initialCapital) / initialCapital) * 100;
    });
    
    // 创建新图表（window.Chart：ES 模块下避免裸标识符解析问题）
    window.modalEquityChart = new window.Chart(chartCtx, {
        type: 'line',
        data: {
            labels: labels,
            datasets: [{
                label: '收益率 (%)',
                data: returns,
                borderColor: '#3b82f6',
                backgroundColor: 'rgba(59, 130, 246, 0.1)',
                borderWidth: 2,
                fill: true,
                tension: 0.4
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: {
                    position: 'top',
                },
                tooltip: {
                    mode: 'index',
                    intersect: false
                }
            },
            scales: {
                y: {
                    beginAtZero: true,
                    title: {
                        display: true,
                        text: '收益率 (%)'
                    }
                },
                x: {
                    title: {
                        display: true,
                        text: '日期'
                    }
                }
            }
        }
    });
}

/**
 * 加载回测交易记录（在策略回测页面）
 * @param {number} resultId - 回测结果ID
 */
async function loadBacktestTradesOnConfigPage(resultId) {
    try {
        const response = await fetch(`/api/trading/backtest/results/${resultId}/trades`);
        if (!response.ok) {
            throw new Error('加载交易记录失败');
        }
        
        const data = await response.json();
        if (data.success) {
            const trades = data.data.trades;
            displayBacktestTradesOnConfigPage(trades);
        } else {
            throw new Error(data.message || '加载交易记录失败');
        }
    } catch (error) {
        console.error('加载交易记录失败:', error);
        alert('加载交易记录失败: ' + error.message);
    }
}

/**
 * 在策略回测页面显示交易记录
 * @param {Array} trades - 交易记录数组
 */
function _tradeTypeLabel(tradeType, sellType) {
    // ★【2026-09-29 用户要求 ✓】交易类型**中文化** ✗→✓（自适应那份直接打英文 `normal/sell` ✗）
    //   口径 ✓：先看 `trade_type`（`new`=建仓 / `add`=加仓 / `sell`=清仓 / `reduce`=减仓 ✓），
    //   再看 `sell_type`（卖出原因 ✓，如 `stop_loss` / `take_profit` ✓）；
    //   ⚠️ **认不出就原样显示** ✓（绝不伪造语义 ✗），空值显示 `-` ✓。
    const MAP = {
        new: '建仓', add: '加仓', sell: '清仓', reduce: '减仓',
        stop_loss: '止损', take_profit: '止盈', time_exit: '到期',
        pool_remove: '池移除', normal: '普通卖出', final: '期末平仓',
    };
    const t = String(tradeType || '').trim();
    const s = String(sellType || '').trim();
    if (t && MAP[t]) return MAP[t];
    if (s && MAP[s]) return MAP[s];
    return (t || s || '-');
}

function displayBacktestTradesOnConfigPage(trades) {
    const tradesBody = document.getElementById('backtest-trades-body');
    if (!tradesBody) {
        console.error('找不到交易记录表格容器');
        return;
    }
    
    // 检查trades是否为有效的数组
    if (!Array.isArray(trades)) {
        console.warn('交易记录不是数组:', trades);
        tradesBody.innerHTML = '<tr><td colspan="9" class="text-center">交易记录格式错误</td></tr>';
        return;
    }
    
    if (trades.length === 0) {
        // ★【2026-09-29】`colspan` 必须与**表头列数**一致 ✗✓（表头 9 列 ✓ ⇒ 否则空态行错位 ✗）
        tradesBody.innerHTML = '<tr><td colspan="9" class="text-center">暂无交易记录</td></tr>';
    } else {
        try {
            tradesBody.innerHTML = trades.map(trade => {
                // 安全地获取交易数据
                const stockCode = trade.stock_code || '-';
                const stockName = trade.stock_name || '-';
                const buyDate = trade.buy_date || '-';
                const sellDate = trade.sell_date || '-';
                // ★【2026-09-29】`0` **不能**被 `||` 吞掉 ✗✓（持有 0 日 = 当日买当日卖 ✓ 是真值 ✓）
                const holdDays = (trade.hold_days === null || trade.hold_days === undefined)
                    ? '-' : trade.hold_days;
                // ★【2026-09-29 用户要求 ✓】新增三列 ✓（照自适应那份 ✓）：
                //   买入价格 / 卖出价格 / 交易类型 ✓；⚠️ 未平仓(`None`) ⇒ `-` ✓（**不写 0** ✗）
                const _num2 = (v) => (v === null || v === undefined || v === '')
                    ? '-' : Number(v).toFixed(2);
                const buyPrice = _num2(trade.buy_price);
                const sellPrice = _num2(trade.sell_price);
                const typeText = _tradeTypeLabel(trade.trade_type, trade.sell_type);
                const returnRate = trade.return_rate;
                const detailUrl = trade.detail_url || 'javascript:void(0)';
                
                // 确定收益率的颜色
                let returnRateClass = '';
                let returnRateText = '-';
                if (returnRate !== null && returnRate !== undefined) {
                    returnRateClass = returnRate >= 0 ? 'text-green-500' : 'text-red-500';
                    returnRateText = returnRate.toFixed(2) + '%';
                }
                
                // 生成股票代码链接
                const stockCodeLink = stockCode !== '-' 
                    ? `<a href="${detailUrl}" onclick="viewStockDetail('${stockCode}'); return false;" class="stock-link" style="color: #2563eb; text-decoration: none; cursor: pointer; font-weight: 600;">${stockCode}</a>`
                    : stockCode;
                
                return `
                    <tr>
                        <td>${stockCodeLink}</td>
                        <td>${stockName}</td>
                        <td>${buyDate}</td>
                        <td>${buyPrice}</td>
                        <td>${sellDate}</td>
                        <td>${sellPrice}</td>
                        <td>${holdDays}</td>
                        <td class="${returnRateClass}">${returnRateText}</td>
                        <td>${typeText}</td>
                    </tr>
                `;
            }).join('');
        } catch (error) {
            console.error('显示交易记录失败:', error);
            tradesBody.innerHTML = '<tr><td colspan="9" class="text-center">显示交易记录失败</td></tr>';
        }
    }
}

/**
 * 显示提示信息（兼容函数，确保在所有页面都能正常工作）
 * @param {string} message - 提示信息
 * @param {string} type - 提示类型：info/success/error/warning
 */
function showAlert(message, type = 'info') {
    // 如果全局已有showAlert函数，直接调用
    if (typeof window.showAlert === 'function') {
        window.showAlert(message, type);
        return;
    }
    
    // 否则使用原生alert作为后备（简化版）
    if (type === 'error') {
        alert('错误: ' + message);
    } else if (type === 'success') {
        alert('成功: ' + message);
    } else {
        console.log(message);
    }
}

// 暴露全局函数
window.viewBacktestResult = viewBacktestResult;
window.searchBacktestHistory = searchBacktestHistory;
window.closeBacktestModal = closeBacktestModal;
window.exportBacktestResult = exportBacktestResult;
