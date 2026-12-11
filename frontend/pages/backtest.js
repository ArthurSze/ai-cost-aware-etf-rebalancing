/* Page: Multi-Period Backtesting — real C2 walk-forward engine via
   POST /api/backtest. Signal on quarter-end, execution on the next trading
   day at its closing price, costs deducted at execution, net/gross separate. */
window.registerPage("backtest", {
  data() {
    return {
      strategy: "cost_aware",
      config: {
        capital: 1000000,
        costBps: 10,
        gamma: 2,
        tau: 1,
        designWindow: 756,
        startDate: "",
        endDate: "",
      },
      running: false,
      result: null,
      error: null,
      charts: null,
    };
  },
  beforeUnmount() {
    if (this.charts) Object.values(this.charts).forEach((c) => Charts.dispose(c));
  },
  methods: {
    async run() {
      this.running = true;
      this.result = null;
      this.error = null;
      try {
        const res = await API.post("/api/backtest", {
          tickers: ["SPY", "QQQ", "IWM", "EFA", "GLD", "AGG"],
          strategy: this.strategy,
          start_date: this.config.startDate || null,
          end_date: this.config.endDate || null,
          initial_capital: this.config.capital,
          cost_bps: this.config.costBps,
          gamma: this.config.gamma,
          tau: this.config.tau,
          design_window_days: this.config.designWindow,
          risk_free_rate: 0.0,
          shrink: true,
        });
        if (res.status === "ok") {
          this.result = res.data;
          this.$nextTick(() => this.renderCharts());
        } else {
          this.error = res.message || "Backtest failed.";
        }
      } catch (err) {
        this.error = err.message;
      } finally {
        this.running = false;
      }
    },
    renderCharts() {
      const el = this.$refs.chartNav;
      if (el) {
        this.charts = this.charts || {};
        this.charts.nav = Charts.baseChart(el);
        this.charts.nav.setOption(
          Charts.lineOption(this.result.daily.dates, [
            { name: "Net (after costs)", data: this.result.daily.net, color: Charts.COLORS.teal, area: true },
            { name: "Gross (before costs)", data: this.result.daily.gross, color: Charts.COLORS.grey },
          ])
        );
      }
    },
  },
  template: `
    <div>
      <div class="banner-info">Walk-forward: signal on the last trading day of each calendar quarter (target chosen after that close using data through the signal — no look-ahead) → execution on the next trading day at its closing price → costs deducted at execution → actual post-cost holdings rolled forward. Gross runs the identical trades without cost deduction.</div>

      <div class="grid-2">
        <div class="card">
          <div class="card-title">Evaluation Setup</div>
          <div class="field">
            <label>Strategy</label>
            <select class="select" v-model="strategy">
              <option value="cost_aware">Cost-aware optimizer (τ in objective)</option>
              <option value="cost_free">Cost-free optimizer (τ=0 in decisions; costs still deducted)</option>
              <option value="equal_weight">Equal-weight quarterly rebalancing</option>
              <option value="buy_hold">Buy-and-hold (initial 1/n, no trading)</option>
            </select>
          </div>
          <div class="grid-2">
            <div class="field"><label>Initial capital (USD)</label><input type="number" class="input" v-model.number="config.capital" min="1"></div>
            <div class="field"><label>Cost rate cᵢ (bps)</label><input type="number" class="input" v-model.number="config.costBps" min="0" step="1"></div>
          </div>
          <div class="grid-2">
            <div class="field"><label>Risk-aversion γ</label><input type="number" class="input" v-model.number="config.gamma" min="0.1" step="0.5"></div>
            <div class="field"><label>Cost penalty τ</label><input type="number" class="input" v-model.number="config.tau" min="0" step="0.5"></div>
          </div>
          <div class="grid-2">
            <div class="field"><label>Design window, days</label><input type="number" class="input" v-model.number="config.designWindow" min="60" step="21"></div>
            <div class="field"><label>Rebalancing</label><div class="small muted" style="padding-top:24px;">Quarterly (confirmed research configuration)</div></div>
          </div>
          <div class="grid-2">
            <div class="field"><label>Start date (empty = full history)</label><input type="date" class="input" v-model="config.startDate"></div>
            <div class="field"><label>End date (empty = last price date)</label><input type="date" class="input" v-model="config.endDate"></div>
          </div>
          <button class="btn btn-primary" :disabled="running" @click="run">
            <span v-if="running" class="spin"></span> {{ running ? "Running backtest…" : "Run Backtest" }}
          </button>
          <div v-if="error" class="banner-demo mt-8">⚠ {{ error }}</div>
          <div v-if="result" class="mt-8">
            <div class="badge teal mb-8">● {{ result.n_periods }} periods · signals {{ result.signals[0] }} → {{ result.signals[result.signals.length - 1] }} · executions {{ result.executions[0] }} → {{ result.executions[result.executions.length - 1] }}</div>
          </div>
        </div>

        <div class="card">
          <div class="card-title">Portfolio NAV — {{ result ? result.strategy.replace(/_/g, " ") : "strategy" }} (net vs gross)</div>
          <div v-if="result" ref="chartNav" class="chart-box" style="height:300px;"></div>
          <div v-else class="empty-state" style="min-height:220px;display:flex;flex-direction:column;justify-content:center;">
            <div class="big">Run a backtest</div>
            The net and gross NAV curves appear here.
          </div>
        </div>
      </div>

      <template v-if="result">
        <div class="kpi-grid mt-16">
          <div class="kpi">
            <div class="kpi-label">Net CAGR</div>
            <div class="kpi-value pos">{{ Fmt.pct(result.metrics_net.annualized_return, 2) }}</div>
            <div class="kpi-sub">gross {{ Fmt.pct(result.metrics_gross.annualized_return, 2) }}</div>
          </div>
          <div class="kpi">
            <div class="kpi-label">Net Volatility</div>
            <div class="kpi-value">{{ Fmt.pct(result.metrics_net.annualized_volatility, 2) }}</div>
            <div class="kpi-sub">gross {{ Fmt.pct(result.metrics_gross.annualized_volatility, 2) }}</div>
          </div>
          <div class="kpi">
            <div class="kpi-label">Net Sharpe (historical)</div>
            <div class="kpi-value">{{ Fmt.num(result.metrics_net.sharpe, 3) }}</div>
            <div class="kpi-sub">gross {{ Fmt.num(result.metrics_gross.sharpe, 3) }} · rf = 0</div>
          </div>
          <div class="kpi">
            <div class="kpi-label">Net Max Drawdown</div>
            <div class="kpi-value neg">{{ Fmt.pct(result.metrics_net.max_drawdown, 2) }}</div>
            <div class="kpi-sub">V0 baseline included</div>
          </div>
          <div class="kpi">
            <div class="kpi-label">Cumulative Return (net)</div>
            <div class="kpi-value pos">{{ Fmt.pct(result.metrics_net.cumulative_return, 2) }}</div>
            <div class="kpi-sub">final {{ Fmt.money(result.metrics_net.final_value) }}</div>
          </div>
          <div class="kpi">
            <div class="kpi-label">Cumulative Costs</div>
            <div class="kpi-value">{{ Fmt.money(result.cumulative_costs, 2) }}</div>
            <div class="kpi-sub">{{ Fmt.pct(result.cumulative_costs_pct, 3) }} of V0 · turnover {{ Fmt.num(result.total_turnover, 3) }}</div>
          </div>
        </div>

        <div class="card mt-16">
          <div class="card-title">Period-by-Period Results</div>
          <div style="max-height:420px;overflow:auto;">
            <table class="table">
              <thead><tr><th>#</th><th>Signal</th><th>Execution</th><th class="num">Value pre</th><th class="num">Value post</th><th class="num">Cost</th><th class="num">Turnover</th><th class="num">Net return</th><th class="num">Gross return</th><th>Solver</th></tr></thead>
              <tbody>
                <tr v-for="p in result.periods" :key="p.period_index">
                  <td>{{ p.period_index }}</td>
                  <td>{{ p.signal_date }}</td>
                  <td>{{ p.execution_date }}</td>
                  <td class="num">{{ Fmt.money(p.value_pre) }}</td>
                  <td class="num">{{ Fmt.money(p.value_post) }}</td>
                  <td class="num">{{ Fmt.money(p.cost, 2) }}</td>
                  <td class="num">{{ Fmt.num(p.turnover, 4) }}</td>
                  <td class="num">{{ Fmt.signedPct(p.period_net_return, 2) }}</td>
                  <td class="num">{{ Fmt.signedPct(p.period_gross_return, 2) }}</td>
                  <td>{{ p.solver || "—" }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <div class="row-line mt-8"><span class="k">Establishment cost (first execution, part of net performance)</span><span class="v">{{ Fmt.money(result.establishment_cost, 2) }}</span></div>
        </div>

        <div class="card mt-16">
          <div class="card-title">Disclosures</div>
          <div v-for="d in result.disclosures" :key="d.key" class="row-line">
            <span class="k">{{ d.title }}</span>
            <span class="v small">{{ d.text }}</span>
          </div>
        </div>
      </template>
    </div>
  `,
});
