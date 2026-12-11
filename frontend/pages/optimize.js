/* Page: Optimization — real C1 engine via POST /api/optimize.
   All results are computed by the backend cost-aware optimizer on real
   historical adjusted closes. Research disclosures are shown with results. */
window.registerPage("optimize", {
  data() {
    return {
      tickers: ["SPY", "QQQ", "IWM", "EFA", "GLD", "AGG"],
      config: {
        asOf: "",
        lookback: 756,
        gamma: 2,
        tau: 1,
        costBps: 10,
        capital: 1000000,
      },
      wOld: {},
      running: false,
      result: null,
      error: null,
      charts: null,
    };
  },
  mounted() {
    const w = {};
    this.tickers.forEach((t) => { w[t] = 1 / this.tickers.length; });
    this.wOld = w;
  },
  beforeUnmount() {
    if (this.charts) Object.values(this.charts).forEach((c) => Charts.dispose(c));
  },
  methods: {
    weightSum() {
      return Object.values(this.wOld).reduce((a, b) => a + (Number(b) || 0), 0);
    },
    async run() {
      this.running = true;
      this.result = null;
      this.error = null;
      try {
        // Normalize current weights to sum to 1 (long-only) before sending.
        const s = this.weightSum();
        if (s <= 0) throw new Error("Current weights must be positive and sum to 1.");
        const wOld = {};
        Object.keys(this.wOld).forEach((t) => { wOld[t] = Number(this.wOld[t]) / s; });
        const res = await API.post("/api/optimize", {
          tickers: this.tickers,
          start_date: null,
          end_date: this.config.asOf || null,
          lookback_days: this.config.lookback || null,
          gamma: this.config.gamma,
          tau: this.config.tau,
          cost_bps: this.config.costBps,
          w_old: this.tickers.map((t) => wOld[t]),
          cash_mode: "separate",
          shrink: true,
          portfolio_value: this.config.capital,
        });
        if (res.status === "ok") {
          this.result = res.data;
          this.$nextTick(() => this.renderCharts());
        } else {
          this.error = res.message || "Optimization failed.";
        }
      } catch (err) {
        this.error = err.message;
      } finally {
        this.running = false;
      }
    },
    renderCharts() {
      const d = this.result;
      const tickers = d.universe;
      if (!this.charts) this.charts = {};
      const donutEl = this.$refs.chartTarget;
      if (donutEl) {
        if (!this.charts.target) this.charts.target = Charts.baseChart(donutEl);
        this.charts.target.setOption(
          Charts.donutOption(tickers, tickers.map((t) => d.weights[t]))
        );
      }
      const barEl = this.$refs.chartWeights;
      if (barEl) {
        if (!this.charts.weights) this.charts.weights = Charts.baseChart(barEl);
        this.charts.weights.setOption(
          Charts.barOption(tickers, [
            { name: "Current", data: tickers.map((t) => d.w_old[t] || 0), color: Charts.COLORS.grey },
            { name: "Target", data: tickers.map((t) => d.weights[t]), color: Charts.COLORS.teal },
          ])
        );
      }
    },
  },
  template: `
    <div>
      <div class="banner-info">Single-period cost-aware optimization using the real C1 engine (CVXPY QP, Ledoit-Wolf shrinkage) on real historical adjusted closes from <code>data/market/</code>. Results are computed on demand — nothing is hardcoded.</div>

      <div class="grid-main-side">
        <div>
          <div class="card">
            <div class="card-title">Optimization Configuration</div>
            <div class="row-line"><span class="k">ETF universe</span><span class="v">{{ tickers.join(", ") }}</span></div>
            <div class="grid-2">
              <div class="field"><label>As-of date (empty = last price date)</label><input type="date" class="input" v-model="config.asOf"></div>
              <div class="field"><label>Design window, days (empty = all history)</label><input type="number" class="input" v-model.number="config.lookback" min="60" step="21"></div>
            </div>
            <div class="grid-2">
              <div class="field"><label>Risk-aversion γ</label><input type="number" class="input" v-model.number="config.gamma" min="0.1" step="0.5"></div>
              <div class="field"><label>Cost penalty τ</label><input type="number" class="input" v-model.number="config.tau" min="0" step="0.5"></div>
            </div>
            <div class="grid-2">
              <div class="field"><label>Cost rate cᵢ (bps)</label><input type="number" class="input" v-model.number="config.costBps" min="0" step="1"></div>
              <div class="field"><label>Portfolio value (USD)</label><input type="number" class="input" v-model.number="config.capital" min="1"></div>
            </div>
            <div class="card-title mt-8">Current weights w_old (auto-normalized to sum to 1)</div>
            <table class="table">
              <thead><tr><th>Ticker</th><th class="num">Weight</th></tr></thead>
              <tbody>
                <tr v-for="t in tickers" :key="t">
                  <td>{{ t }}</td>
                  <td class="num"><input type="number" class="input" style="width:110px;text-align:right;" v-model.number="wOld[t]" min="0" max="1" step="0.01"></td>
                </tr>
              </tbody>
            </table>
            <p class="muted small mt-8">Weights sum: {{ Fmt.num(weightSum(), 4) }} — sent normalized.</p>
          </div>

          <div class="card mt-16">
            <div class="flex-between">
              <div class="card-title" style="margin:0;">Run Cost-Aware Optimization</div>
              <button class="btn btn-primary" :disabled="running" @click="run">
                <span v-if="running" class="spin"></span> {{ running ? "Optimizing…" : "Run Optimization" }}
              </button>
            </div>
            <p class="muted small mt-8">Objective: min_w (γ/2)·wᵀΣw − μᵀw + τ·Σᵢcᵢ·|wᵢ−wᵢ_old|, long-only and fully invested. Realized cost = V·Σᵢcᵢ·|Δwᵢ| (independent of τ).</p>
            <div v-if="error" class="banner-demo mt-8">⚠ {{ error }}</div>
            <div v-if="result" class="mt-8">
              <div class="badge teal mb-8">● Computed by real C1 engine · solver {{ result.solver }} · as of {{ result.as_of_date }}</div>
            </div>
          </div>

          <template v-if="result">
            <div class="card mt-16">
              <div class="card-title">Current vs Target Allocation</div>
              <div class="grid-2">
                <div><div ref="chartTarget" class="chart-box" style="height:260px;"></div></div>
                <div><div ref="chartWeights" class="chart-box" style="height:260px;"></div></div>
              </div>
            </div>

            <div class="card mt-16">
              <div class="card-title">Buy / Sell Transactions</div>
              <table class="table">
                <thead><tr><th>Asset</th><th>Direction</th><th class="num">Δw</th><th class="num">Notional</th><th class="num">Cost</th></tr></thead>
                <tbody>
                  <tr v-for="leg in result.trade.legs" :key="leg.asset">
                    <td>{{ leg.asset }}</td>
                    <td><span class="badge" :class="leg.direction === 'buy' ? 'teal' : (leg.direction === 'sell' ? 'orange' : 'grey')">{{ leg.direction }}</span></td>
                    <td class="num">{{ Fmt.num(leg.weight_change, 4) }}</td>
                    <td class="num">{{ Fmt.money(leg.notional) }}</td>
                    <td class="num">{{ Fmt.money(leg.cost_amount, 2) }}</td>
                  </tr>
                </tbody>
              </table>
              <div class="row-line mt-8"><span class="k">One-way turnover</span><span class="v">{{ Fmt.num(result.trade.one_way_turnover, 4) }}</span></div>
              <div class="row-line"><span class="k">Realized cost (V·Σcᵢ|Δwᵢ|)</span><span class="v">{{ Fmt.money(result.trade.realized_cost, 2) }}</span></div>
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

        <div>
          <div class="card">
            <div class="card-title">Expected Outcome</div>
            <div class="row-line"><span class="k">Expected return (ann.)</span><span class="v">{{ result ? Fmt.pct(result.expected_return, 2) : "—" }}</span></div>
            <div class="row-line"><span class="k">Expected volatility (ann.)</span><span class="v">{{ result ? Fmt.pct(result.expected_volatility, 2) : "—" }}</span></div>
            <div class="row-line"><span class="k">Objective value</span><span class="v">{{ result ? Fmt.num(result.objective, 4) : "—" }}</span></div>
            <div class="row-line"><span class="k">Est. transaction cost</span><span class="v">{{ result ? Fmt.money(result.trade.realized_cost, 2) : "—" }}</span></div>
            <div class="row-line"><span class="k">Turnover</span><span class="v">{{ result ? Fmt.num(result.trade.one_way_turnover, 4) : "—" }}</span></div>
            <div class="row-line"><span class="k">Solver</span><span class="v">{{ result ? result.solver : "—" }}</span></div>
            <div class="row-line"><span class="k">Estimation window</span><span class="v">{{ result ? result.estimation.n_obs + " return obs" : "—" }}</span></div>
            <div class="row-line"><span class="k">Shrinkage</span><span class="v">{{ result ? (result.estimation.shrinkage ? "Ledoit-Wolf" : "none") : "—" }}</span></div>
          </div>
          <div class="card mt-16">
            <div class="card-title">Notes</div>
            <p class="muted small">The button calls the real backend <code>POST /api/optimize</code>. The optimizer uses only data up to the as-of date (no look-ahead). Adjusted closes exclude distributions; see disclosures.</p>
          </div>
        </div>
      </div>
    </div>
  `,
});
