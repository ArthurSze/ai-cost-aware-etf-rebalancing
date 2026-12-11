/* Page: Dashboard — overview of portfolio value, metrics, allocation,
   performance, drift and activity. All numbers come from the labelled
   synthetic sample data; the warning banner is always visible. */
window.registerPage("dashboard", {
  data() {
    return {
      loading: true,
      error: null,
      sample: null,
      charts: null,
    };
  },
  mounted() {
    this.load();
  },
  beforeUnmount() {
    if (this.charts) Object.values(this.charts).forEach((c) => Charts.dispose(c));
  },
  methods: {
    async load() {
      this.loading = true;
      this.error = null;
      try {
        const res = await API.get("/api/data/sample");
        if (res.status === "ok") {
          this.sample = res.data;
          this.$nextTick(() => this.renderCharts());
        } else {
          this.error = res.message || "Could not load sample data.";
        }
      } catch (err) {
        this.error = err.message;
      } finally {
        this.loading = false;
      }
    },
    renderCharts() {
      if (!this.sample) return;
      const s = this.sample;
      const tickers = s.tickers;

      // Allocation donut (current weights)
      const donutEl = this.$refs.chartAllocation;
      if (donutEl) {
        this.charts = this.charts || {};
        this.charts.allocation = Charts.baseChart(donutEl);
        this.charts.allocation.setOption(
          Charts.donutOption(tickers, tickers.map((t) => s.allocations.current[t]))
        );
      }

      // Cumulative performance (equal-weight on sample data)
      const perfEl = this.$refs.chartPerformance;
      if (perfEl) {
        this.charts = this.charts || {};
        this.charts.performance = Charts.baseChart(perfEl);
        this.charts.performance.setOption(
          Charts.lineOption(s.chart.dates, [
            { name: "Equal-weight portfolio (sample)", data: s.chart.equal_weight_cumulative, color: Charts.COLORS.teal, area: true },
          ], { yFmt: "index" })
        );
      }

      // Drift: current vs target weights
      const driftEl = this.$refs.chartDrift;
      if (driftEl) {
        this.charts = this.charts || {};
        this.charts.drift = Charts.baseChart(driftEl);
        this.charts.drift.setOption(
          Charts.barOption(tickers, [
            { name: "Current", data: tickers.map((t) => s.allocations.current[t]), color: Charts.COLORS.teal },
            { name: "Target (equal)", data: tickers.map((t) => s.allocations.target[t]), color: Charts.COLORS.grey },
          ])
        );
      }
    },
  },
  template: `
    <div>
      <div v-if="sample" class="banner-demo">{{ sample.label }}</div>
      <div v-if="error" class="banner-info">⚠ {{ error }}</div>

      <div v-if="loading" class="card"><span class="spin"></span> Loading sample data…</div>

      <template v-if="sample">
        <div class="kpi-grid mb-16">
          <div class="kpi">
            <div class="kpi-label">Total Portfolio Value</div>
            <div class="kpi-value">{{ Fmt.money(sample.total_value) }}</div>
            <div class="kpi-sub">Initial {{ Fmt.money(sample.initial_capital) }} · sample</div>
          </div>
          <div class="kpi">
            <div class="kpi-label">Annualized Return</div>
            <div class="kpi-value pos">{{ Fmt.pct(sample.metrics.annualized_return, 2) }}</div>
            <div class="kpi-sub">equal-weight, synthetic sample</div>
          </div>
          <div class="kpi">
            <div class="kpi-label">Annualized Volatility</div>
            <div class="kpi-value">{{ Fmt.pct(sample.metrics.annualized_volatility, 2) }}</div>
            <div class="kpi-sub">daily σ × √252</div>
          </div>
          <div class="kpi">
            <div class="kpi-label">Sharpe Ratio</div>
            <div class="kpi-value">{{ Fmt.num(sample.metrics.sharpe_ratio, 2) }}</div>
            <div class="kpi-sub">rf = 0%</div>
          </div>
          <div class="kpi">
            <div class="kpi-label">Max Drawdown</div>
            <div class="kpi-value neg">{{ Fmt.pct(sample.metrics.max_drawdown, 2) }}</div>
            <div class="kpi-sub">from peak</div>
          </div>
          <div class="kpi">
            <div class="kpi-label">Indicative Cost (illustrative)</div>
            <div class="kpi-value">{{ Fmt.money(sample.allocations.indicative_cost) }}</div>
            <div class="kpi-sub">at {{ sample.allocations.indicative_cost_rate_bps }} bps · to rebalance to target</div>
          </div>
          <div class="kpi">
            <div class="kpi-label">Drift / Turnover</div>
            <div class="kpi-value">{{ Fmt.pct(sample.allocations.turnover_to_target, 2) }}</div>
            <div class="kpi-sub">½·Σ|Δw| vs target</div>
          </div>
          <div class="kpi">
            <div class="kpi-label">Last Optimization</div>
            <div class="kpi-value" style="font-size:14px;">Engine wired (C3)</div>
            <div class="kpi-sub">run on Optimize page</div>
          </div>
        </div>

        <div class="grid-2">
          <div class="card">
            <div class="card-title">Current Portfolio Allocation — sample</div>
            <div ref="chartAllocation" class="chart-box"></div>
          </div>
          <div class="card">
            <div class="card-title">Cumulative Performance — equal-weight on sample</div>
            <div ref="chartPerformance" class="chart-box"></div>
          </div>
        </div>

        <div class="card mt-16">
          <div class="card-title">Current vs Target Weights (drift) — sample</div>
          <div ref="chartDrift" class="chart-box" style="height:260px;"></div>
        </div>

        <div class="card mt-16">
          <div class="card-title">Recent Activity</div>
          <div class="row-line"><span class="k">Evaluation period</span><span class="v">{{ sample.start_date }} → {{ sample.end_date }} ({{ sample.rows }} rows)</span></div>
          <div class="row-line"><span class="k">Data source</span><span class="v">Synthetic sample (UI testing only) — not real market data</span></div>
          <div class="row-line"><span class="k">Tickers</span><span class="v">{{ sample.tickers.join(", ") }}</span></div>
          <div class="row-line"><span class="k">Optimization engine</span><span class="v">Wired (Stage C3) — real C1 engine on Optimize page</span></div>
          <div class="row-line"><span class="k">Backtesting engine</span><span class="v">Wired (Stage C3) — real C2 engine on Backtest/Compare pages</span></div>
        </div>
      </template>
    </div>
  `,
});
