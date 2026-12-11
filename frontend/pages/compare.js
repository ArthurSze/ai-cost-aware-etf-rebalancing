/* Page: Strategy Comparison — real C2 engine via POST /api/compare.
   Four strategies on identical dates/universe/capital/price basis; net and
   gross reported separately; optional cost and risk-aversion sensitivity. */
window.registerPage("compare", {
  data() {
    return {
      config: {
        capital: 1000000,
        costBps: 10,
        gamma: 2,
        tau: 1,
        endDate: "",
        includeSensitivity: true,
      },
      tabs: [
        { id: 1, label: "Comparison" },
        { id: 2, label: "Cost Sensitivity" },
        { id: 3, label: "Risk Aversion (γ)" },
      ],
      activeTab: 1,
      seriesMode: "net",   // "net" | "gross"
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
    switchTab(t) {
      this.activeTab = t.id;
      this.$nextTick(() => {
        if (t.id === 2 && this.charts && this.charts.cost) this.charts.cost.resize();
        if (t.id === 3 && this.charts && this.charts.gamma) this.charts.gamma.resize();
      });
    },
    async run() {
      this.running = true;
      this.result = null;
      this.error = null;
      try {
        const res = await API.post("/api/compare", {
          tickers: ["SPY", "QQQ", "IWM", "EFA", "GLD", "AGG"],
          start_date: null,
          end_date: this.config.endDate || null,
          initial_capital: this.config.capital,
          cost_bps: this.config.costBps,
          gamma: this.config.gamma,
          tau: this.config.tau,
          design_window_days: 756,
          risk_free_rate: 0.0,
          shrink: true,
          include_sensitivity: this.config.includeSensitivity,
        });
        if (res.status === "ok") {
          this.result = res.data;
          this.$nextTick(() => this.renderCharts());
        } else {
          this.error = res.message || "Comparison failed.";
        }
      } catch (err) {
        this.error = err.message;
      } finally {
        this.running = false;
      }
    },
    renderCharts() {
      const d = this.result;
      const capital = this.config.capital;
      if (!this.charts) this.charts = {};

      const dailyEl = this.$refs.chartDaily;
      if (dailyEl) {
        const first = d.strategies[this.dailyKeys()[0]].daily;
        const series = this.dailyKeys().map((k, i) => ({
          name: this.strategyName(k),
          data: d.strategies[k].daily[this.seriesMode].map((v) => v / capital),
          color: this.strategyColors()[i],
        }));
        if (!this.charts.daily) this.charts.daily = Charts.baseChart(dailyEl);
        this.charts.daily.setOption(Charts.lineOption(first.dates, series));
      }
      const costEl = this.$refs.chartCost;
      if (costEl && d.sensitivity) {
        const rows = d.sensitivity.cost_sweep;
        if (!this.charts.cost) this.charts.cost = Charts.baseChart(costEl);
        this.charts.cost.setOption(
          Charts.lineOption(rows.map((r) => r.cost_bps + " bps"), [
            { name: "Cost-aware CAGR", data: rows.map((r) => r.cost_aware_net_cagr), color: Charts.COLORS.teal },
            { name: "Cost-free CAGR", data: rows.map((r) => r.cost_free_net_cagr), color: Charts.COLORS.orange },
          ])
        );
      }
      const gammaEl = this.$refs.chartGamma;
      if (gammaEl && d.sensitivity) {
        const rows = d.sensitivity.gamma_sweep;
        if (!this.charts.gamma) this.charts.gamma = Charts.baseChart(gammaEl);
        this.charts.gamma.setOption(
          Charts.lineOption(rows.map((r) => "γ=" + r.gamma), [
            { name: "Cost-aware CAGR", data: rows.map((r) => r.cost_aware_net_cagr), color: Charts.COLORS.teal },
            { name: "Cost-free CAGR", data: rows.map((r) => r.cost_free_net_cagr), color: Charts.COLORS.orange },
          ])
        );
      }
    },
    dailyKeys() {
      return this.result ? Object.keys(this.result.strategies) : [];
    },
    strategyColors() {
      return [Charts.COLORS.teal, Charts.COLORS.blue, Charts.COLORS.orange, "#8B5CF6"];
    },
    strategyName(k) {
      return {
        cost_aware: "Cost-aware optimizer",
        cost_free: "Cost-free optimizer",
        equal_weight: "Equal-weight quarterly",
        buy_hold: "Buy-and-hold",
      }[k] || k;
    },
  },
  template: `
    <div>
      <div class="banner-info">All four strategies are evaluated on the identical ETF universe, signal/execution dates, initial capital and price basis — a hard consistency requirement. Net (after costs) and gross (before costs) are reported separately.</div>

      <div class="card">
        <div class="tabs">
          <div v-for="t in tabs" :key="t.id" class="tab-item" :class="{ active: activeTab === t.id }" @click="switchTab(t)">{{ t.label }}</div>
        </div>

        <div class="grid-2 mt-8">
          <div class="field"><label>Initial capital (USD)</label><input type="number" class="input" v-model.number="config.capital" min="1"></div>
          <div class="field"><label>Cost rate cᵢ (bps)</label><input type="number" class="input" v-model.number="config.costBps" min="0" step="1"></div>
        </div>
        <div class="grid-2">
          <div class="field"><label>Risk-aversion γ</label><input type="number" class="input" v-model.number="config.gamma" min="0.1" step="0.5"></div>
          <div class="field"><label>Cost penalty τ</label><input type="number" class="input" v-model.number="config.tau" min="0" step="0.5"></div>
        </div>
        <div class="grid-2">
          <div class="field"><label>End date (empty = last price date)</label><input type="date" class="input" v-model="config.endDate"></div>
          <div class="field"><label><input type="checkbox" v-model="config.includeSensitivity"> Include cost & γ sensitivity sweeps</label></div>
        </div>
        <div class="flex-between mt-8">
          <div class="small muted">Signals {{ result ? result.signals[0] + " → " + result.signals[result.signals.length - 1] : "—" }} · executions {{ result ? result.executions[0] + " → " + result.executions[result.executions.length - 1] : "—" }}</div>
          <button class="btn btn-primary" :disabled="running" @click="run">
            <span v-if="running" class="spin"></span> {{ running ? "Comparing…" : "Run Comparison" }}
          </button>
        </div>

        <div v-if="error" class="banner-demo mt-8">⚠ {{ error }}</div>
        <div v-if="result" class="mt-8">
          <div class="badge teal mb-8">● Computed by real C2 engine · γ={{ config.gamma }} · c={{ config.costBps }} bps · τ={{ config.tau }}</div>
        </div>

        <template v-if="result">
          <div v-show="activeTab === 1">
            <div class="flex-between mt-8">
              <div class="card-title" style="margin:0;">Growth of $1 ({{ seriesMode }})</div>
              <div style="display:flex;gap:8px;">
                <span class="badge" :class="seriesMode === 'net' ? 'teal' : 'grey'" style="cursor:pointer;" @click="seriesMode = 'net'; $nextTick(renderCharts)">Net</span>
                <span class="badge" :class="seriesMode === 'gross' ? 'blue' : 'grey'" style="cursor:pointer;" @click="seriesMode = 'gross'; $nextTick(renderCharts)">Gross</span>
              </div>
            </div>
            <div ref="chartDaily" class="chart-box mt-8" style="height:320px;"></div>

            <div class="card mt-16">
              <div class="card-title">Performance Metrics — Net (after transaction costs)</div>
              <table class="table">
                <thead><tr><th>Strategy</th><th class="num">CAGR</th><th class="num">Vol</th><th class="num">Sharpe</th><th class="num">Max DD</th><th class="num">Cum. ret.</th><th class="num">Final value</th></tr></thead>
                <tbody>
                  <tr v-for="(s, k) in result.strategies" :key="k">
                    <td>{{ strategyName(k) }}</td>
                    <td class="num">{{ Fmt.pct(s.metrics_net.annualized_return, 2) }}</td>
                    <td class="num">{{ Fmt.pct(s.metrics_net.annualized_volatility, 2) }}</td>
                    <td class="num">{{ Fmt.num(s.metrics_net.sharpe, 3) }}</td>
                    <td class="num neg">{{ Fmt.pct(s.metrics_net.max_drawdown, 2) }}</td>
                    <td class="num">{{ Fmt.pct(s.metrics_net.cumulative_return, 2) }}</td>
                    <td class="num">{{ Fmt.money(s.metrics_net.final_value) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>

            <div class="card mt-16">
              <div class="card-title">Performance Metrics — Gross (before costs, same trades)</div>
              <table class="table">
                <thead><tr><th>Strategy</th><th class="num">CAGR</th><th class="num">Vol</th><th class="num">Sharpe</th><th class="num">Max DD</th><th class="num">Cum. ret.</th><th class="num">Final value</th></tr></thead>
                <tbody>
                  <tr v-for="(s, k) in result.strategies" :key="k">
                    <td>{{ strategyName(k) }}</td>
                    <td class="num">{{ Fmt.pct(s.metrics_gross.annualized_return, 2) }}</td>
                    <td class="num">{{ Fmt.pct(s.metrics_gross.annualized_volatility, 2) }}</td>
                    <td class="num">{{ Fmt.num(s.metrics_gross.sharpe, 3) }}</td>
                    <td class="num neg">{{ Fmt.pct(s.metrics_gross.max_drawdown, 2) }}</td>
                    <td class="num">{{ Fmt.pct(s.metrics_gross.cumulative_return, 2) }}</td>
                    <td class="num">{{ Fmt.money(s.metrics_gross.final_value) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>

            <div class="card mt-16">
              <div class="card-title">Turnover & Transaction Costs</div>
              <table class="table">
                <thead><tr><th>Strategy</th><th class="num">One-way turnover</th><th class="num">Cumulative costs</th><th class="num">Costs % of V0</th><th class="num">Establishment cost</th><th class="num">Periods</th></tr></thead>
                <tbody>
                  <tr v-for="(s, k) in result.strategies" :key="k">
                    <td>{{ strategyName(k) }}</td>
                    <td class="num">{{ Fmt.num(s.total_turnover, 3) }}</td>
                    <td class="num">{{ Fmt.money(s.cumulative_costs, 2) }}</td>
                    <td class="num">{{ Fmt.pct(s.cumulative_costs_pct, 3) }}</td>
                    <td class="num">{{ Fmt.money(s.establishment_cost, 2) }}</td>
                    <td class="num">{{ s.n_periods }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          <div v-show="activeTab === 2">
            <template v-if="d_sens">
              <div class="card-title mt-8">Cost Sensitivity (net CAGR, γ={{ config.gamma }}, τ={{ config.tau }})</div>
              <div ref="chartCost" class="chart-box mt-8" style="height:300px;"></div>
              <table class="table mt-16">
                <thead><tr><th class="num">Cost (bps)</th><th class="num">Cost-aware CAGR</th><th class="num">Cost-aware Sharpe</th><th class="num">Cost-aware turnover</th><th class="num">Cost-free CAGR</th><th class="num">Cost-free Sharpe</th><th class="num">Cost-free turnover</th></tr></thead>
                <tbody>
                  <tr v-for="r in d_sens.cost_sweep" :key="r.cost_bps">
                    <td class="num">{{ r.cost_bps }}</td>
                    <td class="num">{{ Fmt.pct(r.cost_aware_net_cagr, 2) }}</td>
                    <td class="num">{{ Fmt.num(r.cost_aware_net_sharpe, 3) }}</td>
                    <td class="num">{{ Fmt.num(r.cost_aware_turnover, 3) }}</td>
                    <td class="num">{{ Fmt.pct(r.cost_free_net_cagr, 2) }}</td>
                    <td class="num">{{ Fmt.num(r.cost_free_net_sharpe, 3) }}</td>
                    <td class="num">{{ Fmt.num(r.cost_free_turnover, 3) }}</td>
                  </tr>
                </tbody>
              </table>
            </template>
            <div v-else class="empty-state mt-8"><div class="big">Sensitivity not included</div>Enable “Include cost & γ sensitivity sweeps” and run again.</div>
          </div>

          <div v-show="activeTab === 3">
            <template v-if="d_sens">
              <div class="card-title mt-8">Risk-Aversion Sensitivity (net CAGR, c={{ config.costBps }} bps, τ={{ config.tau }})</div>
              <div ref="chartGamma" class="chart-box mt-8" style="height:300px;"></div>
              <table class="table mt-16">
                <thead><tr><th class="num">γ</th><th class="num">Cost-aware CAGR</th><th class="num">Cost-aware vol</th><th class="num">Cost-aware Sharpe</th><th class="num">Cost-free CAGR</th><th class="num">Cost-free vol</th><th class="num">Cost-free Sharpe</th></tr></thead>
                <tbody>
                  <tr v-for="r in d_sens.gamma_sweep" :key="r.gamma">
                    <td class="num">{{ r.gamma }}</td>
                    <td class="num">{{ Fmt.pct(r.cost_aware_net_cagr, 2) }}</td>
                    <td class="num">{{ Fmt.pct(r.cost_aware_net_vol, 2) }}</td>
                    <td class="num">{{ Fmt.num(r.cost_aware_net_sharpe, 3) }}</td>
                    <td class="num">{{ Fmt.pct(r.cost_free_net_cagr, 2) }}</td>
                    <td class="num">{{ Fmt.pct(r.cost_free_net_vol, 2) }}</td>
                    <td class="num">{{ Fmt.num(r.cost_free_net_sharpe, 3) }}</td>
                  </tr>
                </tbody>
              </table>
            </template>
            <div v-else class="empty-state mt-8"><div class="big">Sensitivity not included</div>Enable “Include cost & γ sensitivity sweeps” and run again.</div>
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
    </div>
  `,
  computed: {
    d_sens() {
      return this.result ? this.result.sensitivity : null;
    },
  },
});
