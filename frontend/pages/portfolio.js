/* Page: Portfolio Configuration — ETF management, weights, capital/cash,
   evaluation period, rebalancing frequency, CSV upload and validation. */
window.registerPage("portfolio", {
  data() {
    return {
      tickerInput: "",
      tickers: ["SPY", "QQQ", "IWM", "EFA", "GLD", "AGG"],
      weights: [1 / 6, 1 / 6, 1 / 6, 1 / 6, 1 / 6, 1 / 6],
      initialCapital: 100000,
      availableCash: 10000,
      startDate: "2023-01-02",
      endDate: "2025-11-28",
      frequency: "quarterly",
      validation: null,
      validating: false,
      uploadSummary: null,
      uploadError: null,
      uploading: false,
    };
  },
  computed: {
    weightSum() {
      const sum = this.weights.reduce((a, b) => a + Number(b || 0), 0);
      return sum;
    },
  },
  methods: {
    addTicker() {
      const token = this.tickerInput.trim().toUpperCase();
      if (!token) return;
      if (this.tickers.includes(token)) return;
      this.tickers.push(token);
      this.weights.push(0);
      this.tickerInput = "";
    },
    removeTicker(i) {
      this.tickers.splice(i, 1);
      this.weights.splice(i, 1);
    },
    setEqualWeights() {
      const n = this.tickers.length || 1;
      this.weights = this.tickers.map(() => +(1 / n).toFixed(4));
      this.weights[this.weights.length - 1] = +(1 - (n - 1) * (1 / n)).toFixed(4);
    },
    buildPayload() {
      return {
        tickers: this.tickers,
        weights: this.weights.map((w) => Number(w || 0)),
        initial_capital: Number(this.initialCapital),
        available_cash: Number(this.availableCash),
        start_date: this.startDate || null,
        end_date: this.endDate || null,
        rebalance_frequency: this.frequency,
      };
    },
    async runValidation() {
      this.validating = true;
      this.validation = null;
      try {
        const res = await API.post("/api/portfolio/validate", this.buildPayload());
        if (res.status === "ok") {
          this.validation = res.data;
        } else {
          this.validation = { valid: false, errors: [res.message], warnings: [] };
        }
      } catch (err) {
        this.validation = { valid: false, errors: [err.message], warnings: [] };
      } finally {
        this.validating = false;
      }
    },
    async onUpload(ev) {
      const file = ev.target.files && ev.target.files[0];
      if (!file) return;
      const fd = new FormData();
      fd.append("file", file);
      this.uploading = true;
      this.uploadError = null;
      this.uploadSummary = null;
      try {
        const res = await API.upload("/api/data/upload", fd);
        if (res.status === "ok") {
          this.uploadSummary = res.data;
        } else {
          this.uploadError = res.message || "Upload failed.";
        }
      } catch (err) {
        this.uploadError = err.message;
      } finally {
        this.uploading = false;
        ev.target.value = "";
      }
    },
  },
  template: `
    <div>
      <div class="banner-info">Portfolio configuration is validated by the backend. The optimisation engine consumes this configuration in a later stage.</div>

      <div class="grid-2">
        <div class="card">
          <div class="card-title">1 · ETFs & Initial Weights</div>
          <div v-for="(tk, i) in tickers" :key="tk" class="etf-row">
            <span class="etf-tag">{{ tk }}</span>
            <input type="number" class="input" style="width:110px;"
                   v-model.number="weights[i]" min="0" step="0.01" placeholder="weight">
            <button class="btn btn-danger" style="padding:5px 10px;font-size:12px;" @click="removeTicker(i)">Remove</button>
          </div>
          <div class="etf-row">
            <input class="input" style="width:140px;" v-model="tickerInput"
                   placeholder="Ticker, e.g. SPY" @keyup.enter="addTicker">
            <button class="btn" @click="addTicker">Add ETF</button>
            <button class="btn" @click="setEqualWeights">Set Equal Weights</button>
          </div>
          <div class="row-line mt-8"><span class="k">Weight sum</span><span class="v" :class="Math.abs(weightSum - 1) < 0.02 ? 'pos' : 'neg'">{{ Fmt.num(weightSum, 4) }}</span></div>
          <p class="muted small mt-8">Weights are fractions of invested capital. Long-only, fully invested: sum = 1.0.</p>
        </div>

        <div class="card">
          <div class="card-title">2 · Capital, Cash & Period</div>
          <div class="field">
            <label>Initial investment amount (USD)</label>
            <input type="number" class="input" v-model.number="initialCapital" min="0" step="1000">
          </div>
          <div class="field">
            <label>Available cash (USD)</label>
            <input type="number" class="input" v-model.number="availableCash" min="0" step="1000">
          </div>
          <div class="grid-2">
            <div class="field"><label>Evaluation start</label><input type="date" class="input" v-model="startDate"></div>
            <div class="field"><label>Evaluation end</label><input type="date" class="input" v-model="endDate"></div>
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
          <button class="btn btn-primary" :disabled="validating" @click="runValidation">
            <span v-if="validating" class="spin"></span> Validate Configuration
          </button>
        </div>
      </div>

      <div class="card mt-16">
        <div class="card-title">3 · Upload Historical Price CSV (adjusted close)</div>
        <p class="muted small mb-8">Wide format: first column <b>Date</b> (YYYY-MM-DD), then one column per ticker with adjusted close prices. Backend validates dates, tickers and missing values.</p>
        <input type="file" accept=".csv" class="input" @change="onUpload" style="max-width:420px;">
        <div v-if="uploading" class="small muted mt-8"><span class="spin"></span> Uploading…</div>
        <div v-if="uploadError" class="banner-demo mt-8">{{ uploadError }}</div>
        <div v-if="uploadSummary" class="mt-8">
          <div class="badge teal mb-8">Upload parsed OK</div>
          <table class="table">
            <thead><tr><th>Item</th><th class="num">Value</th></tr></thead>
            <tbody>
              <tr><td>File</td><td>{{ uploadSummary.filename }}</td></tr>
              <tr><td>Rows</td><td class="num">{{ uploadSummary.rows }}</td></tr>
              <tr><td>Tickers</td><td>{{ uploadSummary.tickers.join(", ") }}</td></tr>
              <tr><td>Period</td><td>{{ uploadSummary.start_date }} → {{ uploadSummary.end_date }}</td></tr>
              <tr><td>Missing values</td><td class="num">{{ uploadSummary.missing_value_count }}</td></tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="card mt-16">
        <div class="card-title">Validation Result</div>
        <div v-if="!validation" class="muted small">Run validation to check tickers, weights, capital, cash, dates and frequency.</div>
        <template v-else>
          <div :class="validation.valid ? 'badge teal' : 'badge orange'" class="mb-8">{{ validation.valid ? "Configuration valid" : "Configuration has errors" }}</div>
          <ul v-if="validation.errors && validation.errors.length" class="small" style="color:#FCD34D;margin-left:18px;">
            <li v-for="e in validation.errors" :key="e">{{ e }}</li>
          </ul>
          <ul v-if="validation.warnings && validation.warnings.length" class="small muted" style="margin-left:18px;">
            <li v-for="w in validation.warnings" :key="w">⚠ {{ w }}</li>
          </ul>
        </template>
      </div>
    </div>
  `,
});
