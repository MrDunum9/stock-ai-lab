"""Local dashboard for Stock AI Lab."""

from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

from stocklab import __version__, charts
from stocklab.data import DataError, example, last_complete_date, online, read_file, symbols
from stocklab.engine import CASH, COSTS, HOLD, PERIODS, experiment
from stocklab.export import package
from stocklab.models import DEFAULT_MODELS, available, features
from stocklab.portfolio import combine

st.set_page_config(page_title="Stock AI Lab", layout="wide", initial_sidebar_state="expanded")
st.html("""
<style>
[data-testid="stMainBlockContainer"] {max-width: 1500px; padding: 3rem 3.1rem 4rem;}
[data-testid="stSidebarContent"] {background:#f2f6f6;}
[data-testid="stSidebarUserContent"] {padding:0 .55rem;}
[data-testid="stForm"] {padding:0; border:0;}
[data-testid="stMetric"] {padding:.9rem 1.1rem; border:1px solid #e1e9ea; border-radius:12px;}
[data-testid="stMetricValue"] {font-weight:600; font-size:1.65rem; letter-spacing:-.03em;}
[data-testid="stMetricLabel"] {color:#59707c;}
.lab-name {display:flex; gap:11px; align-items:center; font-size:1.38rem;
font-weight:700; letter-spacing:-.65px; margin-bottom:1.35rem;}
.lab-name::before {content:""; width:32px; height:32px; border-radius:9px; background:
linear-gradient(white,white) 7px 16px/3px 8px no-repeat,
linear-gradient(white,white) 12px 10px/3px 14px no-repeat,
linear-gradient(white,white) 17px 13px/3px 11px no-repeat,
linear-gradient(white,white) 22px 7px/3px 17px no-repeat,#087967;}
.lab-overline {color:#087967; font-size:11px; font-weight:700; letter-spacing:2px;}
.lab-head {font-size:1.8rem; margin:4px 0; font-weight:700; line-height:1.45;}
.lab-note {color:#536b76; font-size:14px; margin-bottom:.5rem;}
@media (max-width:840px) {
[data-testid="stMainBlockContainer"] {padding:3.5rem 1.1rem 3rem;}
}
</style>
""")
SOURCE_OPTIONS = ["合成示例", "本地文件", "沪深日线"]


def get_universe(mode, files, codes, start, end):
    if mode == SOURCE_OPTIONS[0]:
        bars = example()
        return bars, dict.fromkeys(bars, "synthetic")
    data, sources = {}, {}
    if mode == SOURCE_OPTIONS[1]:
        if not files:
            raise DataError("请选择至少一个文件。")
        for number, file in enumerate(files, start=1):
            key = f"Asset-{number:02}"
            data[key] = read_file(file.getvalue(), Path(file.name).suffix)
            sources[key] = "local"
    else:
        for code in symbols(codes):
            try:
                data[code], sources[code] = online(code, start, end)
            except DataError as exc:
                raise DataError(f"{code} · {exc}") from exc
    return data, sources


with st.sidebar:
    st.html("""<div class="lab-name">
Stock AI Lab</div>""")
    mode = st.radio("数据来源", SOURCE_OPTIONS, horizontal=False)
    files, codes, start, end = [], "", None, None
    with st.form("settings", border=False):
        if mode == SOURCE_OPTIONS[1]:
            files = st.file_uploader(
                "每个标的一个文件", ["csv", "xlsx"], accept_multiple_files=True
            )
            st.caption("按上传顺序编号。必填列为 date、open、high、low、close、volume。")
        elif mode == SOURCE_OPTIONS[2]:
            codes = st.text_area("股票代码", "000001, 600036, 000333", height=88)
            start = st.date_input("起始日期", date(2016, 1, 1))
            end = st.date_input("截止日期", last_complete_date(), max_value=last_complete_date())
            st.caption("使用 AKShare 获取后复权日线，代码与日期将发送到行情源。")
        else:
            st.caption("固定随机种子生成三组虚构日线，离线即可复现。")
        names = tuple(
            st.multiselect(
                "参与对比的模型",
                available(),
                default=DEFAULT_MODELS,
                format_func=lambda name: {"Logistic": "逻辑回归", "Random Forest": "随机森林"}.get(
                    name, name
                ),
            )
        )
        submitted = st.form_submit_button("运行实验", type="primary", width="stretch")
    st.divider()
    st.caption("实验设置")
    st.markdown("**5** 个交易日持有期　\n\n**10 / 20 bp** 单边成本　\n\n**3** 段扩展窗口")
    with st.expander("如何读结果"):
        st.write("前两段选规则，最后一段只评估。若没有候选规则得分为正，保留现金。")
        st.write("平均收益是逐标的收益的算术平均。回撤取单个标的的最差值。")
        st.write("Brier 分数越低越好。基准概率为训练期内正收益样本的占比。")
    st.caption(f"v{__version__}　·　仅供研究")

if mode != st.session_state.get("mode"):
    st.session_state.pop("study", None)
    st.session_state["mode"] = mode

if submitted or ("study" not in st.session_state and mode == SOURCE_OPTIONS[0]):
    st.session_state.pop("study", None)
    try:
        with st.spinner("正在按时间分段训练并评估交易成本…"):
            inputs, sources = get_universe(mode, files, codes, start, end)
            report = experiment(inputs, names)
            st.session_state["study"] = inputs, report, sources, names
    except DataError as exc:
        st.error(str(exc))
        st.stop()
    except Exception:
        st.error("无法完成本次运行。请检查数据格式与可选依赖，或先使用合成示例验证环境。")
        st.stop()

if "study" not in st.session_state:
    st.title("新建实验")
    st.info("请在侧栏设置数据和模型，然后点击「运行实验」。")
    st.stop()

bars, result, providers, trained = st.session_state["study"]
last = result.detail[result.detail.period == PERIODS[-1]]
coverage = result.coverage.set_index("symbol")
low, high = coverage["first"].min(), coverage["last"].max()
st.html(f"""<div class="lab-overline">STOCK AI LAB　 /　 WALK-FORWARD</div>
<div class="lab-head">跨标的策略评估</div>
<div class="lab-note">{mode}　 ·　 评估期 {low:%Y-%m-%d} — {high:%Y-%m-%d}　 ·　 {len(trained)} 个模型</div>""")
if names != trained:
    st.info("下方显示上次运行的模型结果。请重新运行以应用更改。")
if mode == SOURCE_OPTIONS[2]:
    st.caption(
        "实际数据源及末日　"
        + "　 /　 ".join(f"{s} {v} {bars[s].index[-1]:%Y-%m-%d}" for s, v in providers.items())
    )
elif mode == SOURCE_OPTIONS[1]:
    st.caption("结果按上次提交的文件顺序编号，更改文件后请重新运行。")

if (
    coverage["first"].nunique() > 1
    or coverage["last"].nunique() > 1
    or any(frame.index[-1] != coverage.loc[key, "last"] for key, frame in bars.items())
):
    with st.expander("各标的实际评估日期 · 部分数据未对齐", expanded=True):
        st.caption("按每只股票的完整五日交易窗口计算。请核对末日，避免将较早的结果当作最新行情。")
        st.dataframe(
            coverage.rename(columns={"first": "首个信号", "last": "最后退出"})
            .rename_axis("标的")
            .astype(str)
        )

if not result.gaps.empty:
    with st.expander(f"数据检查 · {len(result.gaps)} 条相对其他标的缺少的日线", expanded=True):
        st.caption(
            "仅比较共同区间内其他标的出现过的日期。可能是停牌、交易日历差异或漏数，未自动填补。"
        )
        st.dataframe(
            result.gaps.rename(columns={"symbol": "标的", "date": "待核对日期"}), hide_index=True
        )

view, basket, asset, quality, export = st.tabs(
    ["实验概览", "组合分析", "单标的回测", "概率评估", "导出报告"]
)
with basket:
    st.markdown("**起始资金分配**")
    st.caption(
        "默认等权。自定义时按下方顺序输入相对份额，系统自动归一化。各标的独立滚动，不做每日再平衡。"
    )
    st.caption("标的顺序　" + " / ".join(bars))
    raw_weights = st.text_input(
        "相对份额（空格或逗号分隔）", placeholder="留空使用等权", key="weights_" + str(tuple(bars))
    )
    try:
        amounts = (
            [float(v) for v in raw_weights.replace("，", " ").replace(",", " ").split()]
            if raw_weights.strip()
            else None
        )
        portfolio = combine(result.curves, amounts)
    except ValueError as exc:
        st.error(str(exc) if isinstance(exc, DataError) else "请输入数值权重。")
        portfolio = None
    if portfolio is not None:
        col1, col2 = st.columns(2)
        rule = col1.selectbox(
            "组合规则",
            [name for name in last.rule.unique() if name != HOLD],
            index=list(last.rule.unique()).index(result.selected),
        )
        charge = col2.selectbox("组合单边成本（bp）", COSTS)
        risk = portfolio.risk[portfolio.risk.bps == charge].set_index("rule")
        picked = risk.loc[rule]
        for col, title, key in zip(
            st.columns(4),
            ["组合收益", "相对持有", "最大回撤", "最差单日"],
            ["total_return", "excess", "max_drawdown", "worst_day"],
            strict=True,
        ):
            col.metric(title, f"{picked[key]:.2%}")
        h = portfolio.history
        h = h[(h.bps == charge) & h.rule.isin([rule, HOLD])]
        for field, label in [("equity", "组合净值"), ("drawdown", "组合回撤（小数）")]:
            st.markdown(f"**{label}**")
            st.altair_chart(
                charts.lines(
                    h.pivot(index="date", columns="rule", values=field)[[rule, HOLD]], label
                ),
                theme=None,
                width="stretch",
            )
        st.markdown("**各标的收益贡献**")
        a = portfolio.attribution
        table = a[(a.bps == charge) & (a.rule == rule)].drop(columns=["rule", "bps"])
        table.columns = ["标的", "初始权重", "标的收益", "收益贡献", "期末权重"]
        st.dataframe(table.style.format({k: "{:.2%}" for k in table.columns[1:]}), hide_index=True)
        st.caption(
            "尚未开始的份额按现金计算，缺少交易日时沿用上次净值。权重只用于评估，不改变规则筛选。"
        )
        st.download_button(
            "下载全部组合风险指标",
            portfolio.risk.to_csv(index=False).encode("utf-8-sig"),
            "risk.csv",
        )
with view:
    a, b, c, d = st.columns(4)
    a.metric("标的数量", len(bars))
    b.metric("规则与基准", result.summary.rule.nunique())
    c.metric("验证期选择", "现金" if result.selected == CASH else result.selected)
    bench = result.summary[(result.summary.rule == HOLD) & (result.summary.bps == COSTS[0])]
    d.metric("持有基准 · 10 bp", f"{bench.mean_return.iloc[0]:+.2%}")
    one, two = st.columns(2, gap="medium")
    with one:
        with st.container(border=True):
            st.markdown("**标的走势**")
            st.caption("评估期内首个收盘价归一为 1")
            prices = pd.concat(
                {
                    k: v.loc[coverage.loc[k, "first"] : coverage.loc[k, "last"], "close"]
                    for k, v in bars.items()
                },
                axis=1,
            )
            normalized = prices.apply(lambda x: x / x.dropna().iloc[0])
            st.altair_chart(
                charts.lines(normalized.iloc[:, :6], "相对价格"), theme=None, width="stretch"
            )
            if len(prices.columns) > 6:
                st.caption("走势图仅展示前六个标的，统计包含全部标的。")
    with two:
        with st.container(border=True):
            st.markdown("**成本敏感度**")
            st.caption("两档单边成本下的逐标的平均累计收益")
            st.altair_chart(charts.costs(result.summary), theme=None, width="stretch")
    left, right = st.columns([3, 2], vertical_alignment="center")
    left.markdown("**规则明细**")
    cost = (
        right.segmented_control(
            "单边成本",
            COSTS,
            default=10,
            format_func=lambda v: f"{v} bp",
            label_visibility="collapsed",
        )
        or 10
    )
    rows = result.summary[result.summary.bps == cost].drop(columns=["bps", "assets"])
    rows.columns = ["规则", "平均收益", "中位超额", "最差回撤", "跑赢占比", "选择分"]
    st.dataframe(
        rows.assign(
            **{
                k: rows[k].map(lambda value: "—" if pd.isna(value) else f"{value:.2%}")
                for k in rows.columns[1:]
            }
        ),
        hide_index=True,
        width="stretch",
    )
    st.caption(
        "跑赢占比按标的数计算。选择分取两档成本中较低的一项。基准与缺少足够交易的规则不评分。"
    )
with asset:
    left, mid, right = st.columns(3)
    ticker = left.selectbox("标的", list(bars))
    chosen = mid.selectbox("对比规则", [r for r in last.rule.unique() if r != HOLD])
    bps = right.selectbox("单边成本（bp）", COSTS)
    curve = result.curves[(result.curves.symbol == ticker) & (result.curves.bps == bps)]
    stat = last[(last.symbol == ticker) & (last.bps == bps) & (last.rule == chosen)].iloc[0]
    a, b, c, d = st.columns(4)
    a.metric("累计收益", f"{stat['return']:+.2%}")
    b.metric("相对持有", f"{stat.excess:+.2%}")
    c.metric("最大回撤", f"{stat.drawdown:.2%}")
    d.metric("完整交易", int(stat.trades))
    st.markdown("**评估期净值**")
    st.altair_chart(
        charts.lines(curve.set_index("date")[[chosen, HOLD]], "净值"), theme=None, width="stretch"
    )
    st.caption(
        f"净值区间 {stat['first']:%Y-%m-%d} 至 {stat['last']:%Y-%m-%d}，原始行情截至 {bars[ticker].index[-1]:%Y-%m-%d}。"
    )
    records = result.trades
    fills = records[
        (records.symbol == ticker)
        & (records.period == PERIODS[-1])
        & (records.rule == chosen)
        & (records.bps == bps)
    ]
    st.markdown("**逐笔模拟交易**")
    if fills.empty:
        st.caption("所选规则在评估期没有交易。")
    else:
        st.caption(
            f"盈利交易占比 {(fills.net_return > 0).mean():.1%}　·　每笔平均净收益 {fills.net_return.mean():+.2%}　·　最差单笔 {fills.net_return.min():+.2%}"
        )
        table = fills[
            [
                "signal_date",
                "entry_date",
                "exit_date",
                "bars",
                "gross_return",
                "cost_drag",
                "net_return",
            ]
        ].copy()
        table.columns = ["信号日", "买入日", "卖出日", "持有日数", "毛收益", "成本影响", "净收益"]
        for col in table.columns[:3]:
            table[col] = table[col].dt.date
        st.dataframe(table.style.format({c: "{:.3%}" for c in table.columns[-3:]}), hide_index=True)
        st.download_button(
            "下载当前交易明细",
            fills.to_csv(index=False).encode("utf-8-sig"),
            f"{ticker}-trades.csv",
        )
    st.markdown("**最近 90 条日线**")
    st.altair_chart(charts.candles(bars[ticker]), theme=None, width="stretch")
    market = bars[ticker].join(features(bars[ticker]))
    st.download_button("下载该标的日线与特征", market.to_csv().encode("utf-8-sig"), f"{ticker}.csv")
with quality:
    st.markdown("**各阶段预测表现**")
    stage = st.radio("窗口", PERIODS, index=2, horizontal=True)
    part = result.scores[result.scores.period == stage].drop(columns="period")
    st.dataframe(part.style.format({"accuracy": "{:.2%}", "brier": "{:.4f}"}), hide_index=True)
    st.caption("每日计算未来五日的正收益概率，相邻标签存在重叠。Base rate 为训练样本基线。")
    st.markdown("**共同区间末日估计**")
    st.dataframe(
        result.latest.style.format({k: "{:.2%}" for k in ["Base rate", *trained]}), hide_index=True
    )
    st.caption("仅使用末日前已结算的样本重新训练，估计未扣费的正收益概率。此表不参与评分。")
with export:
    if portfolio is None:
        st.warning("请先在组合分析中更正权重，再导出报告。")
        st.stop()
    st.markdown("**本次实验报告**")
    st.write(
        "ZIP 内含组合净值、风险、收益贡献、模拟交易明细、日期缺口、逐标的结果、概率评分、样本外预测、净值、末日估计、汇总及运行参数。"
    )
    st.caption("报告包含日期、标的代号和衍生指标。请根据数据来源的授权范围使用。")
    st.download_button(
        "下载 ZIP",
        package(result, providers, trained, portfolio),
        "stock-ai-lab.zip",
        mime="application/zip",
    )
st.caption("仅供研究。结果未模拟停牌、涨跌停、流动性及额外滑点，历史表现不能保证未来收益。")
