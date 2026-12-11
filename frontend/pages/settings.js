/* Page: Risk & Cost Settings — gamma, transaction costs, per-ETF costs,
   max position and turnover constraints. Local state only in Stage B;
   explanations describe how each parameter will influence the engine. */
window.registerPage("settings", {
  data() {
    return {
      gamma: 3,
      globalCostBps: 10,
      usePerEtfCosts: false,
      perEtfCosts: {
        SPY: 5, QQQ: 5, IWM: 8, EFA: 8, GLD: 10, AGG: 3,
      },
      maxWeight: 0,       // 0 = off
      turnoverLimit: 0,   // 0 = off
      frequency: "quarterly",
      applied: false,
    };
  },
  computed: {
    gammaText() {
      if (this.gamma < 2) return "Low — risk-tolerant, favours expected return";
      if (this.gamma < 5) return "Moderate — balanced risk/return";
      if (this.gamma < 8) return "High — risk-averse, shrinks volatile positions";
      return "Very high — strongly minimises variance";
    },
  },
  methods: {
    apply() {
      // Stage B: settings are kept in the browser session only.
      this.applied = true;
      setTimeout(() => { this.applied = false; }, 2500);
    },
  },
  template: `
    <div>
      <div class="banner-info">Settings are stored in this browser session for Stage B. They will be submitted with optimisation and backtesting requests once the engine is implemented.</div>

      <div class="grid-2">
        <div class="card">
          <div class="card-title">Risk-Aversion Coefficient (γ)</div>
          <div class="flex-between">
            <span class="badge blue">γ = {{ gamma }}</span>
            <span class="small muted">{{ gammaText }}</span>
          </div>
          <input type="range" min="0.5" max="10" step="0.5" v-model.number="gamma" class="mt-8">
          <p class="muted small mt-8">The objective minimises (γ/2)·wᵀΣw − μᵀw + τ·Σᵢcᵢ·|wᵢ−wᵢ_old|. Higher γ increases the penalty on portfolio variance — allocations shift toward low-volatility, low-correlation assets and away from the pure expected-return maximum. This is RQ2 (risk preference).</p>
        </div>

        <div class="card">
          <div class="card-title">Transaction Costs — actual cost rate (cᵢ)</div>
          <div class="field">
            <label>Global cost assumption (basis points per unit of traded value)</label>
            <div class="flex-between"><span class="badge orange">{{ globalCostBps }} bps</span><span class="small muted">0.00{{ (globalCostBps/100).toFixed(2) }} fraction</span></div>
            <input type="range" min="0" max="50" step="1" v-model.number="globalCostBps" class="mt-8">
          </div>
          <div class="field">
            <label><input type="checkbox" v-model="usePerEtfCosts"> Use per-ETF cost rates (overrides global)</label>
          </div>
          <table v-if="usePerEtfCosts" class="table">
            <thead><tr><th>Ticker</th><th class="num">Cost (bps)</th></tr></thead>
            <tbody>
              <tr v-for="(v, tk) in perEtfCosts" :key="tk">
                <td>{{ tk }}</td>
                <td class="num"><input type="number" class="input" style="width:90px;text-align:right;" v-model.number="perEtfCosts[tk]" min="0"></td>
              </tr>
            </tbody>
          </table>
          <p class="muted small mt-8">The actual cost of a rebalance is computed as V·Σᵢcᵢ·|Δwᵢ| — independent of the penalty parameter τ. cᵢ is a cost <i>rate</i>; τ only scales how strongly costs influence the optimisation decision. This separation (decision penalty vs realised cost) is documented in <code>docs/financial_decisions.md</code>.</p>
        </div>

        <div class="card">
          <div class="card-title">Portfolio Constraints (optional)</div>
          <div class="field">
            <label>Maximum position weight (0 = no limit)</label>
            <input type="number" class="input" v-model.number="maxWeight" min="0" max="1" step="0.05">
          </div>
          <div class="field">
            <label>Maximum one-way turnover per rebalance (0 = no limit)</label>
            <input type="number" class="input" v-model.number="turnoverLimit" min="0" max="1" step="0.05">
          </div>
          <div class="field">
            <label>Rebalancing frequency</label>
            <select class="select" v-model="frequency">
              <option value="weekly">Weekly</option>
              <option value="monthly">Monthly</option>
              <option value="quarterly">Quarterly</option>
              <option value="semi_annual">Semi-annual</option>
              <option value="annual">Annual</option>
            </select>
          </div>
          <button class="btn btn-primary" @click="apply">Apply Settings</button>
          <span v-if="applied" class="badge teal ml-8">Saved to session</span>
        </div>

        <div class="card">
          <div class="card-title">Why these parameters matter</div>
          <div class="row-line"><span class="k">γ ↑</span><span class="v small">Portfolio tilts to lower volatility; fewer aggressive bets (RQ2)</span></div>
          <div class="row-line"><span class="k">cᵢ ↑</span><span class="v small">Larger trades become more expensive; optimizer avoids turnover (RQ1)</span></div>
          <div class="row-line"><span class="k">τ ↑</span><span class="v small">Cost penalty dominates → more "hold" decisions</span></div>
          <div class="row-line"><span class="k">Max weight</span><span class="v small">Enforces diversification limits on single ETFs</span></div>
          <div class="row-line"><span class="k">Turnover limit</span><span class="v small">Caps the amount of trading at each rebalance</span></div>
          <div class="row-line"><span class="k">Frequency</span><span class="v small">How often the walk-forward loop rebalances (RQ3)</span></div>
        </div>
      </div>
    </div>
  `,
});
