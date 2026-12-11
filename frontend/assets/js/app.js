/* Root application: page registry, hash router, layout shell.
   Pages register themselves via window.registerPage(name, component)
   before window.bootApp() is invoked at the end of index.html. */

window.PAGES = {};
window.registerPage = function (name, def) { window.PAGES[name] = def; };

const ROUTES = {
  "#/": "dashboard",
  "#/portfolio": "portfolio",
  "#/settings": "settings",
  "#/optimize": "optimize",
  "#/compare": "compare",
  "#/backtest": "backtest",
  "#/analyst": "analyst",
  "#/reports": "reports",
};

window.bootApp = function () {
  const app = Vue.createApp({
    data() {
      return {
        current: "dashboard",
        nav: [
          { id: "dashboard", hash: "#/", label: "Dashboard", icon: "▦" },
          { id: "portfolio", hash: "#/portfolio", label: "Portfolio", icon: "▤" },
          { id: "settings", hash: "#/settings", label: "Risk & Cost", icon: "⚙" },
          { id: "optimize", hash: "#/optimize", label: "Optimize", icon: "◎" },
          { id: "compare", hash: "#/compare", label: "Compare", icon: "⇄" },
          { id: "backtest", hash: "#/backtest", label: "Backtest", icon: "↻" },
          { id: "analyst", hash: "#/analyst", label: "AI Analyst", icon: "✦" },
          { id: "reports", hash: "#/reports", label: "Reports", icon: "⤓" },
        ],
      };
    },
    created() {
      window.addEventListener("hashchange", this.syncRoute);
      this.syncRoute();
    },
    unmounted() { window.removeEventListener("hashchange", this.syncRoute); },
    methods: {
      syncRoute() {
        const route = window.location.hash || "#/";
        this.current = ROUTES[route] || "dashboard";
        window.scrollTo(0, 0);
      },
    },
    template: `
      <div class="app-shell">
        <aside class="sidebar">
          <div class="brand">
            <div class="brand-mark">R</div>
            <div>
              <div class="brand-name">ETF Rebalance</div>
              <div class="brand-sub">IEDA4000H · Cost-Aware</div>
            </div>
          </div>
          <nav>
            <a v-for="item in nav" :key="item.id" class="nav-item"
               :class="{ active: current === item.id }" :href="item.hash">
              <span class="nav-icon">{{ item.icon }}</span>
              <span>{{ item.label }}</span>
            </a>
          </nav>
        </aside>

        <main class="main">
          <div class="topbar">
            <div>
              <div class="page-title">{{ currentTitle }}</div>
              <div class="page-subtitle">Cost-aware ETF portfolio rebalancing — university research demonstration (IEDA4000H)</div>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              <span class="badge orange">● RESEARCH DEMO — NOT LIVE TRADING</span>
              <span class="badge blue">Engine: C3 wired</span>
              <span class="badge grey">v0.3.0</span>
            </div>
          </div>
          <component :is="current"></component>
        </main>
      </div>
    `,
    computed: {
      currentTitle() {
        const found = this.nav.find((n) => n.id === this.current);
        return found ? found.label : "Dashboard";
      },
    },
  });

  // Expose global helpers to templates.
  app.config.globalProperties.Fmt = window.Fmt;
  app.config.globalProperties.Charts = window.Charts;

  Object.keys(window.PAGES).forEach((name) => app.component(name, window.PAGES[name]));
  app.mount("#app");
};
